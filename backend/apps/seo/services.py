"""주소(route)·SEO 공통 서비스. 다른 앱은 UrlRoute 를 직접 만지지 말고 이 함수를 쓴다."""

from __future__ import annotations

import html
import re
from collections.abc import Iterable
from datetime import datetime
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.permissions import can_page, can_post, has_cap
from apps.boards.models import Board, Post
from apps.boards.selectors import public_boards, public_posts
from apps.cms.models import Page, PageBlock, SiteSetting
from apps.cms.selectors import public_pages
from apps.core.exceptions import ConflictError, DeniedWithReason
from apps.core.sanitize import strip_tags
from apps.media.models import MediaAsset
from apps.media.services import public_url, visible_assets_for

from .models import SeoMetadata, UrlRedirect, UrlRoute
from .paths import (
    has_control_or_space,
    is_safe_redirect_target,
    normalize_path,
    split_target,
    strip_tracking_params,
    validate_route_path,
)

RouteTarget = Page | Board


def _target_filter(target: RouteTarget) -> dict[str, Any]:
    if isinstance(target, Page):
        return {"target_type": UrlRoute.TargetType.PAGE, "page": target}
    return {"target_type": UrlRoute.TargetType.BOARD, "board": target}


def primary_path(target: RouteTarget) -> str | None:
    """대상의 대표(canonical) 경로. 없으면 None."""
    route = UrlRoute.objects.filter(**_target_filter(target), is_primary=True, is_active=True).first()
    return route.path if route else None


def page_paths(page_ids: Iterable[int]) -> dict[int, str]:
    rows = UrlRoute.objects.filter(page_id__in=list(page_ids), is_primary=True, is_active=True)
    return {row.page_id: row.path for row in rows if row.page_id is not None}


def board_paths(board_ids: Iterable[int]) -> dict[int, str]:
    rows = UrlRoute.objects.filter(board_id__in=list(board_ids), is_primary=True, is_active=True)
    return {row.board_id: row.path for row in rows if row.board_id is not None}


def post_path(post: Post, board_path: str | None = None) -> str | None:
    """게시글 대표 경로 = '<게시판 대표 경로>/<post.id>'. 게시판에 주소가 없으면 None."""
    base = board_path if board_path is not None else board_paths([post.board_id]).get(post.board_id)
    return f"{base}/{post.pk}" if base else None


def absolute_url(path: str) -> str:
    return f"{settings.PUBLIC_SITE_URL}{path}"


@transaction.atomic
def set_primary_route(target: RouteTarget, raw_path: str) -> UrlRoute:
    """대상의 대표 주소를 정한다.

    - 같은 경로를 다른 대상이 쓰고 있으면 거부한다(URL 충돌 검사).
    - 기존 대표 주소는 지우지 않고 비대표(alias)로 내려 대표 주소로 301 되게 한다(P04-2).
    - 같은 경로의 명시적 리디렉션이 있으면 route 가 가려 버리므로 거부한다.
    """
    path = validate_route_path(raw_path)
    owner_filter = _target_filter(target)
    existing = UrlRoute.objects.select_for_update().filter(path=path).first()
    if existing is not None:
        same_target = (isinstance(target, Page) and existing.page_id == target.pk) or (
            isinstance(target, Board) and existing.board_id == target.pk
        )
        if not same_target:
            raise ValidationError({"path": "이미 다른 페이지·게시판이 사용하는 주소입니다."})
    if UrlRedirect.objects.filter(source_path=path, source_query="", is_active=True).exists():
        raise ValidationError({"path": "같은 주소의 리디렉션이 등록되어 있습니다. 리디렉션을 먼저 정리해 주세요."})

    UrlRoute.objects.filter(**owner_filter, is_primary=True).exclude(path=path).update(is_primary=False)
    if existing is not None:
        existing.is_primary = True
        existing.is_active = True
        existing.save(update_fields=["is_primary", "is_active", "updated_at"])
        return existing
    return UrlRoute.objects.create(path=path, is_primary=True, is_active=True, **owner_filter)


def _og_image_url(asset: MediaAsset | None) -> str | None:
    if asset is None or asset.deleted_at is not None or asset.visibility != MediaAsset.Visibility.PUBLIC:
        return None
    return absolute_url(public_url(asset))


def seo_dict(
    target: Page | Board | Post,
    *,
    path: str | None,
    fallback_title: str,
    fallback_description: str = "",
) -> dict[str, Any]:
    """공개 응답에 싣는 SEO 값. canonical 은 항상 대표 경로의 절대 URL."""
    meta: SeoMetadata | None = SeoMetadata.objects.select_related("og_asset").filter(**_seo_filter(target)).first()
    return {
        "title": (meta.title if meta and meta.title else fallback_title),
        "description": (meta.description if meta and meta.description else fallback_description)[:300],
        "canonical": absolute_url(path) if path else None,
        "og_image": _og_image_url(meta.og_asset) if meta else None,
        "noindex": bool(meta.noindex) if meta else False,
    }


def _seo_filter(target: Page | Board | Post) -> dict[str, Any]:
    if isinstance(target, Page):
        return {"page": target}
    if isinstance(target, Board):
        return {"board": target}
    return {"post": target}


# --- 주소 관리 ---------------------------------------------------------------


def _route_shadows(path: str) -> bool:
    """쿼리 없는 이 경로를 route(또는 게시판 route 아래 게시글 주소)가 먼저 가져가는가."""
    if path == "/":
        return True
    active = UrlRoute.objects.filter(is_active=True)
    if active.filter(path=path).exists():
        return True
    match = re.match(r"^(/.+)/[0-9]{1,18}$", path)
    if match is None:
        return False
    return active.filter(path=match.group(1), target_type=UrlRoute.TargetType.BOARD).exists()


@transaction.atomic
def set_route_active(route: UrlRoute, is_active: bool) -> UrlRoute:
    if (
        is_active
        and not route.is_active
        and UrlRedirect.objects.filter(source_path=route.path, source_query="", is_active=True).exists()
    ):
        raise ValidationError({"is_active": "같은 주소의 리디렉션이 등록되어 있습니다. 리디렉션을 먼저 정리해 주세요."})
    route.is_active = is_active
    route.save(update_fields=["is_active", "updated_at"])
    return route


def delete_route(route: UrlRoute) -> None:
    """비대표(alias) 주소만 지울 수 있다."""
    deleted, _ = UrlRoute.objects.filter(pk=route.pk, is_primary=False).delete()
    if not deleted:
        raise ConflictError(
            "대표 주소는 삭제할 수 없습니다. 다른 대표 주소를 먼저 지정해 주세요.", code="primary_route"
        )


def release_page_routes(page: Page) -> list[str]:
    """삭제하는 페이지의 주소(대표·alias)를 모두 풀어 다른 대상이 다시 쓸 수 있게 한다."""
    routes = UrlRoute.objects.filter(**_target_filter(page))
    paths = sorted(routes.values_list("path", flat=True))
    routes.delete()
    return paths


# --- 리디렉션 ----------------------------------------------------------------

REDIRECT_FIELDS = ("source_path", "source_query", "target_path", "status_code", "is_active", "note")


def redirect_target_key(target_path: str) -> tuple[str, str]:
    """대상 경로를 리디렉션 출발점과 같은 형태(경로, 정규화 쿼리)로 바꾼다."""
    path, query = split_target(target_path)
    return path, strip_tracking_params(query)


def _clean_source(raw_path: str, raw_query: str) -> tuple[str, str]:
    stripped = raw_path.strip()
    if "?" in stripped or "#" in stripped:
        raise ValidationError({"source_path": "쿼리 문자열은 source_query 에 따로 입력해 주세요."})
    if "://" in stripped or "\\" in stripped or has_control_or_space(stripped):
        raise ValidationError({"source_path": "도메인을 뺀 경로만 입력해 주세요. 예: /board/view.do"})
    path = normalize_path(stripped)
    query = strip_tracking_params(raw_query.strip())
    if path == "/":
        raise ValidationError({"source_path": "루트(/) 주소는 홈 화면 전용입니다."})
    if len(path) > 255:
        raise ValidationError({"source_path": "경로가 너무 깁니다."})
    if len(query) > 500:
        raise ValidationError({"source_query": "쿼리가 너무 깁니다."})
    return path, query


def _clean_target(raw: str) -> str:
    error = ValidationError({"target_path": "사이트 내부 경로(/ 로 시작)만 입력할 수 있습니다."})
    value = raw.strip()
    if not is_safe_redirect_target(value):
        raise error
    path_part, mark, rest = value, "", ""
    found = re.search(r"[?#]", value)
    if found:
        path_part, mark, rest = value[: found.start()], found.group(0), value[found.end() :]
    cleaned = f"{normalize_path(path_part)}{mark}{rest}"
    if not is_safe_redirect_target(cleaned):
        raise error
    if len(cleaned) > 500:
        raise ValidationError({"target_path": "경로가 너무 깁니다."})
    return cleaned


@transaction.atomic
def save_redirect(data: dict[str, Any], *, actor: Any, instance: UrlRedirect | None = None) -> UrlRedirect:
    """생성·수정 공통 검증 후 저장. data 에 없는 항목은 기존 값(또는 기본값)을 쓴다."""
    entry = instance or UrlRedirect(created_by=actor)
    values: dict[str, Any] = {field: data.get(field, getattr(entry, field)) for field in REDIRECT_FIELDS}
    gone = values["status_code"] == UrlRedirect.Status.GONE
    if gone and "target_path" not in data:
        values["target_path"] = ""

    source = _clean_source(values["source_path"], values["source_query"])
    values["source_path"], values["source_query"] = source

    if gone:
        if values["target_path"].strip():
            raise ValidationError({"target_path": "410(삭제됨)은 대상 경로를 비워야 합니다."})
        values["target_path"] = ""
    else:
        values["target_path"] = _clean_target(values["target_path"])

    others = UrlRedirect.objects.exclude(pk=entry.pk)
    if others.filter(source_path=source[0], source_query=source[1]).exists():
        raise ValidationError({"source_path": "같은 출발 주소의 리디렉션이 이미 있습니다."})

    target_key = None if gone else redirect_target_key(values["target_path"])
    if target_key == source:
        raise ValidationError({"target_path": "출발 주소와 도착 주소가 같습니다(순환)."})

    if values["is_active"]:
        active = others.filter(is_active=True)
        if target_key and active.filter(source_path=target_key[0], source_query=target_key[1]).exists():
            raise ValidationError({"target_path": "도착 주소가 다시 리디렉션됩니다(체인). 최종 주소를 입력해 주세요."})
        candidates = active.exclude(target_path="").filter(target_path__startswith=source[0])
        if any(redirect_target_key(other.target_path) == source for other in candidates):
            raise ValidationError({"source_path": "다른 리디렉션이 이 주소로 보내고 있습니다(체인)."})
        if source[1] == "" and _route_shadows(source[0]):
            raise ValidationError({"source_path": "사용 중인 페이지·게시판 주소라 리디렉션이 동작하지 않습니다."})

    for field, value in values.items():
        setattr(entry, field, value)
    try:
        with transaction.atomic():
            entry.save()
    except IntegrityError:
        raise ValidationError({"source_path": "같은 출발 주소의 리디렉션이 이미 있습니다."}) from None
    return entry


# --- SEO 메타 ----------------------------------------------------------------


def get_seo_metadata(target: Page | Board | Post) -> dict[str, Any]:
    meta = SeoMetadata.objects.filter(**_seo_filter(target)).first()
    return {
        "title": meta.title if meta else "",
        "description": meta.description if meta else "",
        "og_asset_id": str(meta.og_asset_id) if meta and meta.og_asset_id else None,
        "noindex": meta.noindex if meta else False,
    }


def _check_new_og_image(target: Page | Board | Post, asset_id: Any, actor: User | None) -> None:
    """대표 이미지를 새로 지정하면 그 파일이 익명에게 공개된다. 게시와 같은 권한을 요구한다."""
    stored = SeoMetadata.objects.filter(**_seo_filter(target)).values_list("og_asset_id", flat=True).first()
    if stored is not None and str(stored) == str(asset_id):
        return
    if actor is None:
        raise ValueError("og_asset_id 를 바꾸려면 save_seo_metadata 에 actor 를 넘겨야 합니다.")
    if not visible_assets_for(actor).filter(pk=asset_id, kind=MediaAsset.Kind.IMAGE).exists():
        raise ValidationError({"og_asset_id": "고를 수 없는 이미지입니다."})
    if isinstance(target, Page):
        allowed = can_page(actor, "page.publish", target)
    elif isinstance(target, Post):
        allowed = can_post(actor, "post.publish", target)
    else:
        allowed = has_cap(actor, "post.publish")
    if not allowed:
        raise DeniedWithReason("대표 이미지를 바꾸려면 게시 권한이 필요합니다.")


def save_seo_metadata(
    target: Page | Board | Post, data: dict[str, Any], *, actor: User | None = None
) -> dict[str, Any]:
    """actor 는 og_asset_id 를 새 값으로 바꿀 때 필수다(그 외에는 생략 가능 — seed 등)."""
    if data.get("og_asset_id"):
        _check_new_og_image(target, data["og_asset_id"], actor)
    asset = None
    if data.get("og_asset_id"):
        asset = MediaAsset.objects.filter(
            pk=data["og_asset_id"],
            deleted_at__isnull=True,
            visibility=MediaAsset.Visibility.PUBLIC,
            kind=MediaAsset.Kind.IMAGE,
        ).first()
        if asset is None:
            raise ValidationError({"og_asset_id": "공개 가능한 이미지를 선택해 주세요."})
    SeoMetadata.objects.update_or_create(
        **_seo_filter(target),
        defaults={
            "title": data.get("title", ""),
            "description": data.get("description", ""),
            "og_asset": asset,
            "noindex": data.get("noindex", False),
        },
    )
    return get_seo_metadata(target)


# --- sitemap · 검색 -----------------------------------------------------------


def home_page_id() -> int | None:
    value = SiteSetting.objects.filter(key="home").values_list("value", flat=True).first()
    page_id = value.get("page_id") if isinstance(value, dict) else None
    return page_id if isinstance(page_id, int) else None


def _iso(value: datetime) -> str:
    return timezone.localtime(value).isoformat()


def sitemap_urls() -> list[dict[str, str]]:
    """색인 가능한 공개 대표 주소만. 공개 selector 만 쓴다."""
    noindex = SeoMetadata.objects.filter(noindex=True)
    pages = list(public_pages().exclude(pk__in=noindex.exclude(page=None).values("page_id")))
    boards = list(public_boards())
    hidden_boards = set(noindex.exclude(board=None).values_list("board_id", flat=True))
    urls: list[dict[str, str]] = []

    home_id = home_page_id()
    for page in pages:
        if page.pk == home_id:
            urls.append({"path": "/", "lastmod": _iso(page.published_at or page.updated_at)})

    paths = page_paths(page.pk for page in pages)
    urls.extend(
        {"path": paths[page.pk], "lastmod": _iso(page.published_at or page.updated_at)}
        for page in pages
        if page.pk in paths
    )
    board_map = board_paths(board.pk for board in boards)
    urls.extend(
        {"path": board_map[board.pk], "lastmod": _iso(board.updated_at)}
        for board in boards
        if board.pk in board_map and board.pk not in hidden_boards
    )
    posts = (
        public_posts()
        .filter(board_id__in=list(board_map))
        .exclude(pk__in=noindex.exclude(post=None).values("post_id"))
        .values_list("pk", "board_id", "updated_at")
    )
    urls.extend({"path": f"{board_map[board_id]}/{pk}", "lastmod": _iso(updated)} for pk, board_id, updated in posts)
    return urls


SEARCH_MIN_LENGTH = 2
SEARCH_MAX_LENGTH = 100
_EXCERPT_LENGTH = 140
_BLOCK_END = re.compile(r"</(?:p|h2|h3|h4|li|tr|td|th|blockquote|figcaption)>|<br\s*/?>", re.IGNORECASE)


def _plain(markup: str) -> str:
    return html.unescape(strip_tags(_BLOCK_END.sub(" ", markup)))


def _excerpt(text: str, needle: str) -> str:
    position = text.casefold().find(needle.casefold())
    start = max(position - 40, 0)
    return text[start : start + _EXCERPT_LENGTH].strip()


def _page_text(blocks: Iterable[Any]) -> str:
    """텍스트 블록(열 블록 안 포함)의 평문."""
    parts: list[str] = []
    for block_type, config in blocks:
        if not isinstance(config, dict):
            continue
        if block_type == "text":
            heading = config.get("heading") or ""
            parts.append(f"{heading} {_plain(str(config.get('html') or ''))}".strip())
        elif block_type == "columns":
            for column in config.get("columns") or []:
                parts.append(_page_text((c.get("type"), c.get("config")) for c in column.get("blocks") or []))
    return " ".join(part for part in parts if part)


def search_public(query: str) -> list[dict[str, Any]]:
    """공개 페이지·게시글 검색 결과(최신순). 게시 리비전만 본다."""
    needle = query.casefold()
    results: list[tuple[datetime | None, dict[str, Any]]] = []

    text_blocks = PageBlock.objects.filter(type__in=("text", "columns")).order_by("position", "id")
    pages = list(public_pages().prefetch_related(Prefetch("published_revision__blocks", queryset=text_blocks)))
    paths = page_paths(page.pk for page in pages)
    home_id = home_page_id()
    for page in pages:
        path = paths.get(page.pk) or ("/" if page.pk == home_id else None)
        revision = page.published_revision
        if path is None or revision is None:
            continue
        body = _page_text((block.type, block.config) for block in revision.blocks.all())
        if needle not in revision.title.casefold() and needle not in body.casefold():
            continue
        item = {"type": "page", "title": revision.title, "path": path, "excerpt": _excerpt(body, query)}
        results.append((page.published_at, {**item, "board_name": None}))

    # 본문 평문에 엔티티(&amp; 등)가 남아 있어도 찾을 수 있게 한 번 더 비교한다.
    escaped = html.escape(query, quote=False)
    posts = list(
        public_posts().filter(
            Q(published_revision__title__icontains=query)
            | Q(published_revision__body_text__icontains=query)
            | Q(published_revision__body_text__icontains=escaped)
        )
    )
    board_map = board_paths({post.board_id for post in posts})
    for post in posts:
        post_revision = post.published_revision
        if post.board_id not in board_map or post_revision is None:
            continue
        results.append(
            (
                post.published_at,
                {
                    "type": "post",
                    "title": post_revision.title,
                    "path": f"{board_map[post.board_id]}/{post.pk}",
                    "excerpt": _excerpt(html.unescape(post_revision.body_text), query),
                    "board_name": post.board.name,
                },
            )
        )

    results.sort(key=lambda row: row[0].timestamp() if row[0] else 0.0, reverse=True)
    return [{**item, "published_at": _iso(when) if when else None} for when, item in results]
