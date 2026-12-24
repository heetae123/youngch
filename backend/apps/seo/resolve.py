"""공개 주소 판정 (계약 1.3). 판정 순서를 바꾸지 말 것.

비공개 대상의 존재를 리디렉션으로 드러내지 않는다. 'restricted' 는 접근 제한만 빼면 공개였을 대상에만 쓴다.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs

from django.db.models import F
from django.utils import timezone

from apps.boards.models import Board
from apps.boards.selectors import public_boards, public_posts
from apps.cms.models import Page
from apps.cms.selectors import public_pages
from apps.legacy.models import LegacyIdMap

from .models import UrlRedirect, UrlRoute
from .paths import is_safe_redirect_target, normalize_path, split_target, strip_tracking_params
from .services import primary_path

_POST_PATH = re.compile(r"^(/.+)/([0-9]{1,18})$")
_LEGACY_POST_PATH = re.compile(r"^/board/([0-9]{1,18})$")
_LEGACY_ID = re.compile(r"^[0-9]{1,18}$")
LEGACY_SOURCE = "kaya"


def _not_found() -> dict[str, Any]:
    return {"kind": "not_found"}


def _redirect(location: str, status: int = 301) -> dict[str, Any]:
    return {"kind": "redirect", "location": location, "status": status}


def _restricted(title: str) -> dict[str, Any]:
    return {"kind": "restricted", "title": title}


def _page_result(route: UrlRoute, page: Page) -> dict[str, Any]:
    if public_pages().filter(pk=page.pk).exists():
        outcome = {"kind": "page", "canonical_path": route.path, "page_slug": page.slug}
    elif (
        page.access == Page.Access.RESTRICTED
        and page.status == Page.Status.PUBLISHED
        and page.deleted_at is None
        and page.published_revision_id is not None
    ):
        # 방문자에게는 게시된 리비전의 제목만 보여 준다. page.title 은 게시 뒤에도 바뀔 수 있는 관리용 이름이다.
        published = page.published_revision
        outcome = _restricted(published.title if published else page.title)
    else:
        return _not_found()
    if route.is_primary:
        return outcome
    canonical = primary_path(page)
    return _redirect(canonical) if canonical else _not_found()


def _board_is_restricted(board: Board) -> bool:
    return board.status == Board.Status.ACTIVE and board.access == Board.Access.RESTRICTED


def _board_result(route: UrlRoute, board: Board) -> dict[str, Any]:
    if public_boards().filter(pk=board.pk).exists():
        outcome = {"kind": "board", "canonical_path": route.path, "board_slug": board.slug}
    elif _board_is_restricted(board):
        outcome = _restricted(board.name)
    else:
        return _not_found()
    if route.is_primary:
        return outcome
    canonical = primary_path(board)
    return _redirect(canonical) if canonical else _not_found()


def _post_result(path: str, board: Board, post_id: int) -> dict[str, Any]:
    canonical_base = primary_path(board)
    if canonical_base is None:
        return _not_found()
    canonical = f"{canonical_base}/{post_id}"
    if _board_is_restricted(board):
        # 글의 존재 여부와 무관하게 같은 답을 낸다(제한 게시판의 글 번호를 드러내지 않는다).
        outcome = _restricted(board.name)
    elif public_posts(board).filter(pk=post_id).exists():
        outcome = {"kind": "post", "canonical_path": canonical, "board_slug": board.slug, "post_id": post_id}
    else:
        return _not_found()
    return outcome if path == canonical else _redirect(canonical)


def content_result(path: str) -> dict[str, Any] | None:
    """판정 1~3단계(홈·route·게시글). 콘텐츠 주소가 아니면 None. path 는 정규화된 값."""
    if path == "/":
        return {"kind": "home"}
    routes = UrlRoute.objects.filter(is_active=True).select_related("page", "board")
    route = routes.filter(path=path).first()
    if route is not None:
        if route.page is not None:
            return _page_result(route, route.page)
        assert route.board is not None
        return _board_result(route, route.board)
    match = _POST_PATH.match(path)
    if match:
        base = routes.filter(path=match.group(1), target_type=UrlRoute.TargetType.BOARD).first()
        if base is not None and base.board is not None:
            return _post_result(path, base.board, int(match.group(2)))
    return None


def _explicit_redirect(path: str, query: str, *, record_hit: bool) -> dict[str, Any] | None:
    entry = UrlRedirect.objects.filter(source_path=path, source_query=query, is_active=True).first()
    if entry is None:
        return None
    if entry.status_code == UrlRedirect.Status.GONE:
        result: dict[str, Any] = {"kind": "gone"}
    else:
        # 저장 검증을 거치지 않은 값(이관·직접 입력)도 외부로 내보내지 않는다.
        if not is_safe_redirect_target(entry.target_path):
            return _not_found()
        target = content_result(split_target(entry.target_path)[0])
        if target is not None and target["kind"] == "not_found":
            return _not_found()
        result = _redirect(entry.target_path, entry.status_code)
    if record_hit:
        UrlRedirect.objects.filter(pk=entry.pk).update(hit_count=F("hit_count") + 1, last_hit_at=timezone.now())
    return result


def _legacy_target_id(entity_type: str, legacy_id: str) -> int | None:
    value = (
        LegacyIdMap.objects.filter(
            source_system=LEGACY_SOURCE, entity_type=entity_type, legacy_id=legacy_id, target_type=entity_type
        )
        .values_list("target_id", flat=True)
        .first()
    )
    return int(value) if value and _LEGACY_ID.match(value) else None


def _legacy_redirect(path: str, query: str) -> dict[str, Any] | None:
    """관찰된 카야 주소 두 형태만 연결한다. 대상이 공개 상태일 때만 301."""
    match = _LEGACY_POST_PATH.match(path)
    if match:
        post_id = _legacy_target_id("post", match.group(1))
        post = public_posts().filter(pk=post_id).first() if post_id is not None else None
        base = primary_path(post.board) if post is not None else None
        return _redirect(f"{base}/{post_id}") if base else None
    if path == "/board/list.do":
        values = parse_qs(query).get("iboardmanagerseq", [])
        if len(values) != 1 or not _LEGACY_ID.match(values[0]):
            return None
        board_id = _legacy_target_id("board", values[0])
        board = public_boards().filter(pk=board_id).first() if board_id is not None else None
        base = primary_path(board) if board is not None else None
        return _redirect(base) if base else None
    return None


def resolve_path(raw_path: str, raw_query: str = "", *, record_hit: bool = True) -> dict[str, Any]:
    """주소 하나를 판정한다. 항상 {"kind": ...} 를 돌려주며 예외를 내지 않는다."""
    path = normalize_path(raw_path)
    try:
        path.encode("utf-8")
        query = strip_tracking_params(raw_query)
    except UnicodeError:
        return _not_found()
    if "\x00" in path:
        return _not_found()

    result = content_result(path)
    if result is not None:
        return result
    result = _explicit_redirect(path, query, record_hit=record_hit)
    if result is not None:
        return result
    return _legacy_redirect(path, query) or _not_found()
