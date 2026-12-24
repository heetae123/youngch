"""페이지·메뉴·사이트 설정의 상태 변경. 뷰·seed·이관 도구가 모두 이 함수를 쓴다.

- 여러 행을 바꾸는 작업은 한 트랜잭션이고, 페이지 작업은 페이지 행을 잠근다.
- 동결(frozen)된 리비전은 어떤 경로로도 수정하지 않는다.
- 감사 기록은 여기에서 동작당 정확히 한 번 남긴다(뷰에서 다시 남기지 않는다).
"""

from __future__ import annotations

import re
import uuid
from typing import Any
from urllib.parse import urlparse

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import F, Max
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.models import User
from apps.audit.services import record
from apps.boards.models import Board
from apps.core.concurrency import bump_lock_version
from apps.core.exceptions import ConflictError, InUseError
from apps.media.models import MediaAsset
from apps.media.services import extract_asset_ids, visible_assets_for
from apps.seo.services import release_page_routes, set_primary_route

from . import site_schema
from .blocks import MAX_BLOCKS, check_json_strings, is_safe_href, validate_block
from .models import Menu, Page, PageAssetRef, PageBlock, PageRevision, SiteSetting, ThemeSetting

_SLUG_RE = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")
SLUG_MAX_LENGTH = 80  # Page.slug 의 max_length


# --- 공통 --------------------------------------------------------------------


def _clean_text(value: Any, field: str, max_length: int, *, required: bool = True) -> str:
    text = value.strip() if isinstance(value, str) else ""
    check_json_strings(text)
    if required and not text:
        raise ValidationError({field: ["필수 항목입니다."]})
    if len(text) > max_length:
        raise ValidationError({field: [f"{max_length}자 이하로 입력해 주세요."]})
    return text


def _clean_slug(value: Any, *, exclude_pk: int = 0) -> str:
    slug = _clean_text(value, "slug", 80)
    if not _SLUG_RE.fullmatch(slug):
        raise ValidationError({"slug": ["영문 소문자·숫자·하이픈만 쓸 수 있습니다."]})
    if Page.objects.filter(slug=slug).exclude(pk=exclude_pk).exists():
        raise ValidationError({"slug": ["이미 사용 중인 slug 입니다."]})
    return slug


def _check_access(access: str) -> None:
    if access not in Page.Access.values:
        raise ValidationError({"access": ["public 또는 restricted 만 가능합니다."]})


def _lock_page(page: Page, lock_version: int | None) -> Page:
    """페이지 행을 잠그고 lock_version 을 올린다. 반드시 트랜잭션 안에서 호출한다."""
    locked = Page.objects.select_for_update().filter(pk=page.pk, deleted_at__isnull=True).first()
    if locked is None:
        raise NotFound()
    if lock_version is None:
        # 검사 없이 쓰는 내부 호출(seed·이관)도 버전은 올려 화면의 낡은 값이 덮어쓰지 못하게 한다.
        Page.objects.filter(pk=locked.pk).update(lock_version=F("lock_version") + 1)
        locked.lock_version += 1
    else:
        bump_lock_version(locked, lock_version)
    return locked


def _open_draft(page: Page) -> PageRevision | None:
    return PageRevision.objects.select_for_update().filter(page=page, frozen_at__isnull=True).first()


def _next_version(page: Page) -> int:
    current = PageRevision.objects.filter(page=page).aggregate(value=Max("version"))["value"]
    return int(current or 0) + 1


# --- 페이지 ------------------------------------------------------------------


@transaction.atomic
def create_page(*, title: str, slug: str, actor: User, access: str = "public", path: str | None = None) -> Page:
    title = _clean_text(title, "title", 200)
    slug = _clean_slug(slug)
    _check_access(access)
    try:
        with transaction.atomic():
            page = Page.objects.create(title=title, slug=slug, access=access, created_by=actor)
    except IntegrityError:
        raise ValidationError({"slug": ["이미 사용 중인 slug 입니다."]}) from None
    PageRevision.objects.create(page=page, version=1, title=title, created_by=actor)
    if path:
        try:
            set_primary_route(page, path)
        except DjangoValidationError as exc:
            raise ValidationError({"path": exc.messages}) from None
    record(None, "page.create", page, summary={"slug": slug, "access": access, "path": path}, actor=actor)
    return page


@transaction.atomic
def update_page(
    page: Page,
    *,
    actor: User,
    title: str | None = None,
    slug: str | None = None,
    access: str | None = None,
    lock_version: int | None = None,
) -> Page:
    """관리용 이름·slug·공개 범위 변경. 게시 리비전의 제목·본문은 바꾸지 않는다."""
    locked = _lock_page(page, lock_version)
    changes: dict[str, Any] = {}
    if title is not None:
        locked.title = changes["title"] = _clean_text(title, "title", 200)
        PageRevision.objects.filter(page=locked, frozen_at__isnull=True).update(
            title=locked.title, updated_at=timezone.now()
        )
    if slug is not None and slug != locked.slug:
        locked.slug = changes["slug"] = _clean_slug(slug, exclude_pk=locked.pk)
    if access is not None and access != locked.access:
        _check_access(access)
        locked.access = changes["access"] = access
    try:
        with transaction.atomic():
            locked.save(update_fields=["title", "slug", "access", "updated_at"])
    except IntegrityError:
        raise ValidationError({"slug": ["이미 사용 중인 slug 입니다."]}) from None
    record(None, "page.update", locked, summary=changes, actor=actor)
    page.refresh_from_db()
    return page


def _validate_blocks(page: Page, blocks: list[dict[str, Any]], actor: User) -> list[tuple[str, dict[str, Any]]]:
    if not isinstance(blocks, list):
        raise ValidationError({"blocks": ["목록 형식이어야 합니다."]})
    if len(blocks) > MAX_BLOCKS:
        raise ValidationError({"blocks": [f"블록은 {MAX_BLOCKS}개까지 넣을 수 있습니다."]})

    # 새로 참조하는 파일은 이 계정이 미디어 목록에서 볼 수 있어야 한다. 그렇지 않으면 ID 만 알고
    # 남의 파일을 끼워 넣어 내려받거나 게시할 수 있다. 이미 이 페이지가 쓰던 파일은 유지할 수 있다.
    already = set(PageAssetRef.objects.filter(revision__page=page).values_list("asset_id", flat=True))
    visible = visible_assets_for(actor)

    cleaned: list[tuple[str, dict[str, Any]]] = []
    errors: dict[str, list[str]] = {}
    for index, block in enumerate(blocks):
        block_type = block.get("type") if isinstance(block, dict) else None
        label = f"블록 {index + 1}번({block_type})"
        try:
            if not isinstance(block, dict) or set(block) - {"id", "type", "config"}:
                raise ValidationError(["블록 형식이 올바르지 않습니다."])
            config = validate_block(block_type, block.get("config"))
            new_ids: set[uuid.UUID] = extract_asset_ids(config) - already
            if new_ids and visible.filter(id__in=new_ids).count() != len(new_ids):
                raise ValidationError(["사용할 권한이 없는 파일이 포함되어 있습니다."])
        except ValidationError as exc:
            details = exc.detail if isinstance(exc.detail, list) else [exc.detail]
            errors[str(index)] = [f"{label}: {detail}" for detail in details]
        else:
            cleaned.append((str(block_type), config))
    if errors:
        raise ValidationError({"blocks": errors})
    return cleaned


@transaction.atomic
def save_page_draft(
    page: Page,
    *,
    title: str,
    blocks: list[dict[str, Any]],
    actor: User,
    change_note: str = "",
    lock_version: int | None = None,
) -> PageRevision:
    locked = _lock_page(page, lock_version)
    title = _clean_text(title, "title", 200)
    change_note = _clean_text(change_note, "change_note", 255, required=False)
    cleaned = _validate_blocks(locked, blocks, actor)

    draft = _open_draft(locked)
    if draft is None:
        draft = PageRevision(page=locked, version=_next_version(locked))
    draft.title = title
    draft.change_note = change_note
    #: 작업 초안의 created_by 는 "마지막으로 저장한 사람"이다.
    draft.created_by = actor
    draft.save()

    PageAssetRef.objects.filter(revision=draft).delete()
    draft.blocks.all().delete()
    for position, (block_type, config) in enumerate(cleaned):
        row = PageBlock.objects.create(revision=draft, type=block_type, config=config, position=position)
        PageAssetRef.objects.bulk_create(
            PageAssetRef(revision=draft, block=row, asset_id=asset_id) for asset_id in extract_asset_ids(config)
        )

    # 한 번도 게시하지 않은 페이지만 관리용 제목을 초안과 맞춘다(게시된 페이지는 게시할 때 반영).
    if locked.published_revision_id is None:
        Page.objects.filter(pk=locked.pk).update(title=title)
    record(None, "page.draft_saved", locked, summary={"version": draft.version, "blocks": len(cleaned)}, actor=actor)
    page.refresh_from_db()
    return draft


@transaction.atomic
def discard_page_draft(page: Page, *, actor: User, lock_version: int | None = None) -> None:
    locked = _lock_page(page, lock_version)
    if locked.published_revision_id is None:
        raise ConflictError("게시된 버전이 없어 초안을 폐기할 수 없습니다.", code="no_published_revision")
    draft = _open_draft(locked)
    if draft is None:
        raise ConflictError("폐기할 작업 초안이 없습니다.", code="no_draft")
    version = draft.version
    draft.delete()
    record(None, "page.draft_discarded", locked, summary={"version": version}, actor=actor)
    page.refresh_from_db()


def _set_published(page: Page, revision: PageRevision) -> None:
    page.published_revision = revision
    page.title = revision.title
    page.status = Page.Status.PUBLISHED
    page.published_at = timezone.now()
    page.save(update_fields=["published_revision", "title", "status", "published_at", "updated_at"])


@transaction.atomic
def publish_page(page: Page, *, actor: User, lock_version: int | None = None) -> Page:
    locked = _lock_page(page, lock_version)
    draft = _open_draft(locked)
    if draft is not None:
        draft.frozen_at = timezone.now()
        draft.save(update_fields=["frozen_at", "updated_at"])
        revision = draft
    elif locked.status == Page.Status.HIDDEN and locked.published_revision is not None:
        revision = locked.published_revision
    else:
        raise ConflictError("게시할 변경 내용이 없습니다.", code="nothing_to_publish")
    _set_published(locked, revision)
    record(None, "page.publish", locked, summary={"version": revision.version}, actor=actor)
    page.refresh_from_db()
    return page


@transaction.atomic
def unpublish_page(page: Page, *, actor: User, lock_version: int | None = None) -> Page:
    locked = _lock_page(page, lock_version)
    if locked.status != Page.Status.PUBLISHED:
        raise ConflictError("게시 중인 페이지가 아닙니다.", code="not_published")
    locked.status = Page.Status.HIDDEN
    locked.save(update_fields=["status", "updated_at"])
    record(None, "page.unpublish", locked, actor=actor)
    page.refresh_from_db()
    return page


@transaction.atomic
def restore_page_revision(page: Page, revision: PageRevision, *, actor: User, lock_version: int | None = None) -> Page:
    locked = _lock_page(page, lock_version)
    source = PageRevision.objects.filter(pk=revision.pk, page=locked).first()
    if source is None:
        raise NotFound()
    if source.frozen_at is None:
        raise ConflictError("작업 초안은 복원할 수 없습니다.", code="not_restorable")
    copy = PageRevision.objects.create(
        page=locked,
        version=_next_version(locked),
        title=source.title,
        change_note=f"v{source.version} 복원",
        frozen_at=timezone.now(),
        restored_from=source,
        created_by=actor,
    )
    for block in source.blocks.all():
        row = PageBlock.objects.create(
            revision=copy,
            type=block.type,
            config=block.config,
            position=block.position,
            schema_version=block.schema_version,
        )
        PageAssetRef.objects.bulk_create(
            PageAssetRef(revision=copy, block=row, asset_id=asset_id)
            for asset_id in PageAssetRef.objects.filter(block=block).values_list("asset_id", flat=True)
        )
    _set_published(locked, copy)
    record(None, "page.restore", locked, summary={"from_version": source.version, "version": copy.version}, actor=actor)
    page.refresh_from_db()
    return page


@transaction.atomic
def soft_delete_page(page: Page, *, actor: User) -> None:
    locked = _lock_page(page, None)
    if Menu.objects.filter(page=locked).exists():
        raise InUseError("메뉴가 연결하고 있어 삭제할 수 없습니다.")
    home = SiteSetting.objects.filter(key="home").values_list("value", flat=True).first()
    if (home or {}).get("page_id") == locked.pk:
        raise InUseError("홈 화면으로 지정된 페이지는 삭제할 수 없습니다.")
    # 주소와 slug 를 비워 같은 이름으로 다시 만들 수 있게 한다. "--" 는 입력 규칙상 불가능해 겹치지 않는다.
    old_slug = locked.slug
    suffix = f"--deleted-{locked.pk}"
    locked.slug = f"{old_slug[: SLUG_MAX_LENGTH - len(suffix)]}{suffix}"
    paths = release_page_routes(locked)
    locked.deleted_at = timezone.now()
    locked.save(update_fields=["slug", "deleted_at", "updated_at"])
    record(None, "page.delete", locked, summary={"slug": old_slug, "paths": paths}, actor=actor)
    page.refresh_from_db()


# --- 사이트 설정·테마 --------------------------------------------------------


def _check_revision(current: int, expected: int | None) -> None:
    if expected is not None and expected != current:
        raise ConflictError(current_revision=current)


def _check_new_setting_assets(before: dict[str, Any], after: dict[str, Any], actor: User) -> None:
    """설정에 새로 들어오는 파일은 익명에게 공개되므로, 이 계정이 볼 수 있는 이미지만 받는다."""
    for name, asset_id in after.items():
        if not name.endswith("asset_id") or not asset_id or str(before.get(name)) == str(asset_id):
            continue
        if not visible_assets_for(actor).filter(pk=asset_id, kind=MediaAsset.Kind.IMAGE).exists():
            raise ValidationError({name: ["고를 수 없는 이미지입니다."]})


@transaction.atomic
def set_site_setting(key: str, value: dict[str, Any], *, actor: User, revision: int | None = None) -> SiteSetting:
    """value 는 현재 값 위에 덮어쓴다(빠진 필드는 유지)."""
    site_schema.get_spec(key)
    # 행이 없으면 revision 0 으로 만든 뒤 잠근다. 검증·충돌이면 트랜잭션과 함께 사라진다.
    SiteSetting.objects.get_or_create(key=key, defaults={"value": {}, "revision": 0})
    row = SiteSetting.objects.select_for_update().get(key=key)
    _check_revision(row.revision, revision)
    if not isinstance(value, dict):
        raise ValidationError({"value": ["객체 형식이어야 합니다."]})
    current = site_schema.normalise_value(key, row.value)
    merged = site_schema.validate_value(key, {**current, **value})
    _check_new_setting_assets(current, merged, actor)
    row.value = merged
    row.revision += 1
    row.updated_by = actor
    row.save()
    record(
        None,
        "site.update",
        row,
        summary={"key": key, "revision": row.revision, "fields": sorted(value)},
        actor=actor,
    )
    return row


@transaction.atomic
def set_theme(tokens: dict[str, Any], *, actor: User, revision: int | None = None) -> ThemeSetting:
    ThemeSetting.objects.get_or_create(key="default", defaults={"tokens": {}, "revision": 0})
    row = ThemeSetting.objects.select_for_update().get(key="default")
    _check_revision(row.revision, revision)
    changes = site_schema.validate_theme(tokens)
    row.tokens = {**site_schema.theme_tokens(row.tokens), **changes}
    row.revision += 1
    row.updated_by = actor
    row.save()
    record(None, "theme.update", row, summary={"tokens": changes, "revision": row.revision}, actor=actor)
    return row


# --- 메뉴 --------------------------------------------------------------------

_MENU_FIELDS = (
    "parent_id",
    "label",
    "target_type",
    "page_id",
    "board_id",
    "external_url",
    "open_in_new_tab",
    "visible",
    "requirement_id",
)


def _lock_menu_tree() -> None:
    """메뉴 변경을 직렬화한다(동시 이동으로 순환·깊이 초과가 생기지 않도록)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('cms.menu_tree'))")


def _check_tree(parents: dict[int, int | None]) -> None:
    for node in parents:
        seen: set[int] = set()
        current: int | None = node
        while current is not None:
            if current in seen:
                raise ValidationError({"parent_id": ["메뉴를 자기 자신이나 하위 메뉴 아래로 옮길 수 없습니다."]})
            seen.add(current)
            current = parents.get(current)
        if len(seen) > Menu.MAX_DEPTH:
            raise ValidationError({"parent_id": [f"메뉴는 {Menu.MAX_DEPTH}단계까지만 만들 수 있습니다."]})


def _parent_map() -> dict[int, int | None]:
    return dict(Menu.objects.values_list("id", "parent_id"))


def _clean_menu(data: dict[str, Any]) -> dict[str, Any]:
    data["label"] = _clean_text(data["label"], "label", 60)
    data["requirement_id"] = _clean_text(data["requirement_id"], "requirement_id", 10, required=False)
    data["external_url"] = _clean_text(data["external_url"], "external_url", 500, required=False)
    target = data["target_type"]
    if target not in Menu.TargetType.values:
        raise ValidationError({"target_type": ["올바르지 않은 대상 유형입니다."]})

    allowed = {"page": {"page_id"}, "board": {"board_id"}, "external": {"external_url"}, "container": {"page_id"}}
    for field in ("page_id", "board_id", "external_url"):
        if data[field] and field not in allowed[target]:
            raise ValidationError({field: ["이 대상 유형에서는 지정할 수 없습니다."]})
    if target == "page" and not data["page_id"]:
        raise ValidationError({"page_id": ["연결할 페이지를 선택해 주세요."]})
    if target == "board" and not data["board_id"]:
        raise ValidationError({"board_id": ["연결할 게시판을 선택해 주세요."]})
    if target == "external":
        url = data["external_url"]
        if not (is_safe_href(url) and urlparse(url).scheme in {"http", "https"}):
            raise ValidationError({"external_url": ["http(s) 주소를 입력해 주세요."]})
    if data["page_id"] and not (
        Page.objects.select_for_update().filter(pk=data["page_id"], deleted_at__isnull=True).exists()
    ):
        raise ValidationError({"page_id": ["존재하지 않는 페이지입니다."]})
    if data["board_id"] and not Board.objects.filter(pk=data["board_id"]).exists():
        raise ValidationError({"board_id": ["존재하지 않는 게시판입니다."]})
    if data["parent_id"] is not None and not Menu.objects.filter(pk=data["parent_id"]).exists():
        raise ValidationError({"parent_id": ["존재하지 않는 상위 메뉴입니다."]})
    return data


def _next_sort_order(parent_id: int | None) -> int:
    current = Menu.objects.filter(parent_id=parent_id).aggregate(value=Max("sort_order"))["value"]
    return 0 if current is None else int(current) + 1


@transaction.atomic
def create_menu(
    *,
    label: str,
    actor: User,
    parent_id: int | None = None,
    target_type: str = "container",
    page_id: int | None = None,
    board_id: int | None = None,
    external_url: str = "",
    open_in_new_tab: bool = False,
    visible: bool = True,
    requirement_id: str = "",
) -> Menu:
    _lock_menu_tree()
    data = _clean_menu(
        {
            "parent_id": parent_id,
            "label": label,
            "target_type": target_type,
            "page_id": page_id,
            "board_id": board_id,
            "external_url": external_url,
            "open_in_new_tab": open_in_new_tab,
            "visible": visible,
            "requirement_id": requirement_id,
        }
    )
    menu = Menu.objects.create(**data, sort_order=_next_sort_order(parent_id))
    _check_tree(_parent_map())
    record(None, "menu.create", menu, summary=data, actor=actor)
    return menu


@transaction.atomic
def update_menu(menu: Menu, *, actor: User, **changes: Any) -> Menu:
    unknown = set(changes) - set(_MENU_FIELDS)
    if unknown:
        raise ValidationError({name: ["변경할 수 없는 항목입니다."] for name in unknown})
    _lock_menu_tree()
    current = Menu.objects.select_for_update().filter(pk=menu.pk).first()
    if current is None:
        raise NotFound()
    data: dict[str, Any] = {name: getattr(current, name) for name in _MENU_FIELDS}
    if changes.get("target_type", current.target_type) != current.target_type:
        data.update({"page_id": None, "board_id": None, "external_url": ""})
    data.update(changes)
    data = _clean_menu(data)
    if data["parent_id"] != current.parent_id:
        current.sort_order = _next_sort_order(data["parent_id"])
    for name, value in data.items():
        setattr(current, name, value)
    parents = _parent_map()
    parents[current.pk] = data["parent_id"]
    _check_tree(parents)
    current.save()
    record(None, "menu.update", current, summary=changes, actor=actor)
    menu.refresh_from_db()
    return menu


@transaction.atomic
def delete_menu(menu: Menu, *, actor: User) -> None:
    """메뉴만 지운다. 연결된 페이지·게시판은 그대로 남는다."""
    _lock_menu_tree()
    if Menu.objects.filter(parent_id=menu.pk).exists():
        raise ConflictError("하위 메뉴가 있어 삭제할 수 없습니다.", code="has_children")
    record(None, "menu.delete", menu, actor=actor)
    Menu.objects.filter(pk=menu.pk).delete()


@transaction.atomic
def reorder_menus(items: list[dict[str, Any]], *, actor: User) -> None:
    _lock_menu_tree()
    menus = {menu.pk: menu for menu in Menu.objects.select_for_update()}
    ids = [item["id"] for item in items]
    if len(ids) != len(set(ids)):
        raise ValidationError({"items": ["같은 메뉴가 두 번 들어 있습니다."]})
    parents: dict[int, int | None] = {pk: menu.parent_id for pk, menu in menus.items()}
    for item in items:
        if item["id"] not in menus or (item["parent_id"] is not None and item["parent_id"] not in menus):
            raise ValidationError({"items": ["존재하지 않는 메뉴가 포함되어 있습니다."]})
        parents[item["id"]] = item["parent_id"]
    _check_tree(parents)
    now = timezone.now()
    for item in items:
        Menu.objects.filter(pk=item["id"]).update(
            parent_id=item["parent_id"], sort_order=item["sort_order"], updated_at=now
        )
    record(None, "menu.reorder", resource_type="menu", summary={"items": items}, actor=actor)
