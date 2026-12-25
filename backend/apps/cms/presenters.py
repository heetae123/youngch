"""공개·관리 응답 표현.

공개 표현 함수는 public_pages()/public_boards()/public_posts() 를 거친 값과 게시 리비전만 읽는다.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.permissions import can_page
from apps.boards.models import Board
from apps.boards.presenters import public_post_summaries
from apps.boards.selectors import public_boards, public_posts
from apps.core.sanitize import INTERNAL_FILE_PREFIX
from apps.media.models import MediaAsset
from apps.media.services import admin_asset_dict, asset_public_dict, extract_asset_ids, public_asset_map, public_url
from apps.seo.services import absolute_url, board_paths, page_paths, seo_dict

from . import site_schema
from .blocks import block_plain_text, parse_window, resanitize_config
from .models import Menu, Page, PageBlock, PageRevision, SiteSetting, ThemeSetting
from .selectors import public_pages


def _iso(value: Any) -> str | None:
    return timezone.localtime(value).isoformat() if value else None


def _person(user: User | None) -> dict[str, Any] | None:
    return {"id": user.pk, "name": user.label} if user else None


def home_page_id() -> int | None:
    value = SiteSetting.objects.filter(key="home").values_list("value", flat=True).first()
    return (value or {}).get("page_id")


# --- 공개: 사이트·메뉴 -------------------------------------------------------


def public_site() -> dict[str, Any]:
    stored = dict(SiteSetting.objects.filter(key__in=site_schema.SITE_SETTINGS).values_list("key", "value"))
    values = {key: site_schema.normalise_value(key, stored.get(key)) for key in site_schema.SITE_SETTINGS}
    theme = ThemeSetting.objects.filter(key="default").first()

    identity = values["identity"]
    logo = site_schema.public_image(identity.pop("logo_asset_id"))
    identity["logo"] = asset_public_dict(logo) if logo else None
    seo = values["seo"]
    seo["default_title"] = seo["default_title"].strip() or identity["name"]
    og = site_schema.public_image(seo.pop("og_asset_id"))
    seo["og_image"] = absolute_url(public_url(og)) if og else None

    page_id = values.pop("home")["page_id"]
    home_slug = public_pages().filter(pk=page_id).values_list("slug", flat=True).first() if page_id else None
    return {**values, "theme": site_schema.theme_tokens(theme.tokens if theme else None), "home_page_slug": home_slug}


def public_menu_tree() -> list[dict[str, Any]]:
    menus = list(Menu.objects.select_related("page", "board").order_by("sort_order", "id"))
    page_ids = {m.page_id for m in menus if m.page_id}
    board_ids = {m.board_id for m in menus if m.board_id}
    pages_public = set(public_pages().filter(pk__in=page_ids).values_list("pk", flat=True))
    boards_public = set(public_boards().filter(pk__in=board_ids).values_list("pk", flat=True))
    p_paths = page_paths(page_ids)
    b_paths = board_paths(board_ids)

    children: dict[int | None, list[Menu]] = {}
    for menu in menus:
        children.setdefault(menu.parent_id, []).append(menu)

    def target(menu: Menu) -> tuple[str | None, bool] | None:
        """(href, restricted). None 이면 이 항목(과 하위)을 내보내지 않는다."""
        if menu.target_type == Menu.TargetType.CONTAINER:
            landing = menu.page_id if menu.page_id in pages_public else None
            return (p_paths.get(landing) if landing else None), False
        if menu.target_type == Menu.TargetType.EXTERNAL:
            return menu.external_url, False
        if menu.target_type == Menu.TargetType.PAGE:
            page = menu.page
            if page is None or page.pk not in p_paths:
                return None
            if page.pk in pages_public:
                return p_paths[page.pk], False
            restricted = (
                page.access == Page.Access.RESTRICTED
                and page.status == Page.Status.PUBLISHED
                and page.published_revision_id is not None
                and page.deleted_at is None
            )
            return (p_paths[page.pk], True) if restricted else None
        board = menu.board
        if board is None or board.pk not in b_paths:
            return None
        if board.pk in boards_public:
            return b_paths[board.pk], False
        restricted = board.access == Board.Access.RESTRICTED and board.status == Board.Status.ACTIVE
        return (b_paths[board.pk], True) if restricted else None

    def build(parent_id: int | None) -> list[dict[str, Any]]:
        nodes = []
        for menu in children.get(parent_id, []):
            if not menu.visible or (resolved := target(menu)) is None:
                continue
            href, restricted = resolved
            kids = build(menu.pk)
            if menu.target_type == Menu.TargetType.CONTAINER and not kids and href is None:
                continue
            nodes.append(
                {
                    "id": menu.pk,
                    "label": menu.label,
                    "type": menu.target_type,
                    "href": href,
                    "new_tab": menu.open_in_new_tab,
                    "restricted": restricted,
                    "children": kids,
                }
            )
        return nodes

    return build(None)


# --- 공개: 페이지 ------------------------------------------------------------


def _outside_window(config: dict[str, Any]) -> bool:
    now = timezone.now()
    starts, ends = config.get("starts_at"), config.get("ends_at")
    return bool((starts and now < parse_window(starts)) or (ends and now >= parse_window(ends)))


def _board_source(block: PageBlock) -> int | None:
    if block.type == "board_latest" or (block.type == "gallery" and block.config.get("source") == "board"):
        return block.config.get("board_id")
    return None


def _is_board_block(block: PageBlock) -> bool:
    return block.type == "board_latest" or (block.type == "gallery" and block.config.get("source") == "board")


_PUBLIC_FILE_RE = re.compile(re.escape(INTERNAL_FILE_PREFIX) + r"([0-9a-fA-F-]{36})(?:/[^\s\"'<>]*)?")


def _preview_files(node: Any) -> Any:
    """미리보기 본문 속 공개 파일 주소를 권한 검사 다운로드 주소로 바꾼다."""
    if isinstance(node, str):
        return _PUBLIC_FILE_RE.sub(r"/api/v1/admin/media/\1/download", node)
    if isinstance(node, dict):
        return {key: _preview_files(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_preview_files(value) for value in node]
    return node


def _hydrate(blocks: Sequence[PageBlock], *, preview: bool) -> list[dict[str, Any]]:
    """블록에 data 를 붙인다. 게시글은 공개 게시판의 공개 글만 싣는다(미리보기도 동일)."""
    block_assets = {block.pk: {str(i) for i in extract_asset_ids(block.config)} for block in blocks}
    assets = public_asset_map(set().union(*block_assets.values()))
    if preview:
        # 초안 전용 파일은 공개 URL 로는 404 이므로 미리보기는 권한 검사 다운로드 주소를 쓴다.
        for asset_id, item in assets.items():
            item["url"] = f"/api/v1/admin/media/{asset_id}/download"

    wanted = {board_id for block in blocks if (board_id := _board_source(block))}
    boards = {board.pk: board for board in public_boards().filter(pk__in=wanted)}
    paths = board_paths(boards)

    result = []
    for block in blocks:
        config = resanitize_config(block.type, block.config)
        if preview:
            config = _preview_files(config)
        data: dict[str, Any] = {"assets": {i: assets[i] for i in sorted(block_assets[block.pk]) if i in assets}}
        if _is_board_block(block):
            board = boards.get(_board_source(block) or 0)
            data["posts"] = []
            data["board"] = None
            if board is not None:
                count = block.config.get("count") or 12
                data["board"] = {"slug": board.slug, "name": board.name, "path": paths.get(board.pk)}
                data["posts"] = public_post_summaries(
                    public_posts(board)[:count],
                    board_path=paths.get(board.pk),
                )
        if preview and block.type == "hero":
            data["outside_window"] = _outside_window(block.config)
        result.append({"id": block.pk, "type": block.type, "config": config, "data": data})
    return result


def render_page(page: Page, revision: PageRevision, *, preview: bool = False) -> dict[str, Any]:
    """공개 페이지 응답(계약 1.4). preview=True 면 지정 리비전을 같은 형태로 만든다."""
    blocks = list(revision.blocks.all())
    if not preview:
        blocks = [b for b in blocks if not (b.type == "hero" and _outside_window(b.config))]
    is_home = home_page_id() == page.pk
    path = page_paths([page.pk]).get(page.pk) or ("/" if is_home else None)
    description = " ".join(filter(None, (block_plain_text(b.type, b.config) for b in blocks)))[:160]
    return {
        "id": page.pk,
        "slug": page.slug,
        "title": revision.title,
        "path": path,
        "updated_at": _iso(revision.updated_at if preview else page.published_at),
        "blocks": _hydrate(blocks, preview=preview),
        "seo": seo_dict(
            page,
            path="/" if is_home else path,
            fallback_title=revision.title,
            fallback_description=description,
        ),
    }


# --- 관리 --------------------------------------------------------------------


def revision_blocks(revision: PageRevision) -> list[dict[str, Any]]:
    return [{"id": b.pk, "type": b.type, "config": b.config} for b in revision.blocks.all()]


def admin_assets(revision: PageRevision) -> dict[str, dict[str, Any]]:
    ids = extract_asset_ids([b.config for b in revision.blocks.all()])
    rows = MediaAsset.objects.filter(id__in=ids).select_related("created_by")
    return {str(asset.id): admin_asset_dict(asset) for asset in rows}


def open_drafts(pages: QuerySet[Page] | Sequence[Page]) -> dict[int, PageRevision]:
    rows = PageRevision.objects.filter(page__in=pages, frozen_at__isnull=True)
    return {row.page_id: row for row in rows}


def page_option(page: Page, *, path: str | None, is_home: bool) -> dict[str, Any]:
    """고르기 목록용. 이름과 주소만 담고 초안 내용·권한은 담지 않는다."""
    return {
        "id": page.pk,
        "title": page.title,
        "status": page.status,
        "access": page.access,
        "path": path,
        "is_home": is_home,
    }


def page_summary(
    user: User, page: Page, *, path: str | None, draft: PageRevision | None, is_home: bool
) -> dict[str, Any]:
    return {
        "id": page.pk,
        "slug": page.slug,
        "title": page.title,
        "status": page.status,
        "access": page.access,
        "path": path,
        "lock_version": page.lock_version,
        "published_at": _iso(page.published_at),
        "updated_at": _iso(max(page.updated_at, draft.updated_at) if draft else page.updated_at),
        "has_unpublished_changes": draft is not None,
        "can_edit": can_page(user, "page.edit", page),
        "can_publish": can_page(user, "page.publish", page),
        "is_home": is_home,
    }


def page_detail(user: User, page: Page) -> dict[str, Any]:
    draft = PageRevision.objects.select_related("created_by").filter(page=page, frozen_at__isnull=True).first()
    published = page.published_revision
    editing = draft or published
    path = page_paths([page.pk]).get(page.pk)
    data = page_summary(user, page, path=path, draft=draft, is_home=page.pk == home_page_id())
    data["editing"] = (
        {
            "revision_id": editing.pk,
            "version": editing.version,
            "is_draft": draft is not None,
            "title": editing.title,
            "change_note": editing.change_note,
            "blocks": revision_blocks(editing),
            "assets": admin_assets(editing),
            "updated_at": _iso(editing.updated_at),
            "updated_by": _person(editing.created_by),
        }
        if editing
        else None
    )
    data["published"] = (
        {"revision_id": published.pk, "version": published.version, "published_at": _iso(page.published_at)}
        if published
        else None
    )
    data["routes"] = [
        {"id": r.pk, "path": r.path, "is_primary": r.is_primary, "is_active": r.is_active} for r in page.routes.all()
    ]
    return data


def revision_summary(page: Page, revision: PageRevision) -> dict[str, Any]:
    source = revision.restored_from
    return {
        "id": revision.pk,
        "version": revision.version,
        "title": revision.title,
        "change_note": revision.change_note,
        "created_by": _person(revision.created_by),
        "created_at": _iso(revision.created_at),
        "frozen_at": _iso(revision.frozen_at),
        "is_published": page.published_revision_id == revision.pk,
        "restored_from_version": source.version if source else None,
    }


def admin_menu_tree() -> list[dict[str, Any]]:
    menus = list(Menu.objects.select_related("page", "board").order_by("sort_order", "id"))
    p_paths = page_paths({m.page_id for m in menus if m.page_id})
    b_paths = board_paths({m.board_id for m in menus if m.board_id})
    children: dict[int | None, list[Menu]] = {}
    for menu in menus:
        children.setdefault(menu.parent_id, []).append(menu)

    def state(menu: Menu, ancestor_hidden: bool) -> str:
        if ancestor_hidden or not menu.visible:
            return "hidden"
        if menu.page is not None:
            page = menu.page
            if page.deleted_at or page.status != Page.Status.PUBLISHED:
                return "unpublished"
            if page.pk not in p_paths:
                return "no_route"
            return "restricted" if page.access == Page.Access.RESTRICTED else "ok"
        if menu.board is not None:
            board = menu.board
            if board.status != Board.Status.ACTIVE:
                return "unpublished"
            if board.pk not in b_paths:
                return "no_route"
            return "restricted" if board.access == Board.Access.RESTRICTED else "ok"
        return "ok"

    def build(parent_id: int | None, ancestor_hidden: bool) -> list[dict[str, Any]]:
        nodes = []
        for menu in children.get(parent_id, []):
            page, board = menu.page, menu.board
            nodes.append(
                {
                    "id": menu.pk,
                    "parent_id": menu.parent_id,
                    "label": menu.label,
                    "target_type": menu.target_type,
                    "page": {
                        "id": page.pk,
                        "title": page.title,
                        "status": page.status,
                        "access": page.access,
                        "path": p_paths.get(page.pk),
                    }
                    if page
                    else None,
                    "board": {
                        "id": board.pk,
                        "name": board.name,
                        "status": board.status,
                        "access": board.access,
                        "path": b_paths.get(board.pk),
                    }
                    if board
                    else None,
                    "external_url": menu.external_url,
                    "open_in_new_tab": menu.open_in_new_tab,
                    "sort_order": menu.sort_order,
                    "visible": menu.visible,
                    "requirement_id": menu.requirement_id,
                    "public_state": state(menu, ancestor_hidden),
                    "children": build(menu.pk, ancestor_hidden or not menu.visible),
                }
            )
        return nodes

    return build(None, False)


def find_menu_node(nodes: list[dict[str, Any]], menu_id: int) -> dict[str, Any] | None:
    for node in nodes:
        if node["id"] == menu_id:
            return node
        if found := find_menu_node(node["children"], menu_id):
            return found
    return None
