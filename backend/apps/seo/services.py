"""주소(route)·SEO 공통 서비스. 다른 앱은 UrlRoute 를 직접 만지지 말고 이 함수를 쓴다."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.boards.models import Board, Post
from apps.cms.models import Page
from apps.media.models import MediaAsset
from apps.media.services import public_url

from .models import SeoMetadata, UrlRedirect, UrlRoute
from .paths import validate_route_path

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
