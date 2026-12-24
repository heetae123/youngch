"""GET /public/resolve 판정 (계약 1.3)."""

from __future__ import annotations

from typing import Any

import pytest

from apps.legacy.models import LegacyIdMap
from apps.seo.models import UrlRedirect
from apps.seo.services import set_primary_route

from .factories import make_board, make_page, make_post

pytestmark = pytest.mark.django_db


def resolve(client: Any, path: str, query: str = "") -> dict[str, Any]:
    response = client.get("/api/v1/public/resolve", {"path": path, "query": query})
    assert response.status_code == 200
    return response.json()


NOT_FOUND = {"kind": "not_found"}


def test_home_page_board_post(anon: Any) -> None:
    make_page("greeting", path="/about/greeting")
    board = make_board("notice", path="/news/notice")
    post = make_post(board)
    assert resolve(anon, "/") == {"kind": "home"}
    assert resolve(anon, "//about/greeting/") == {
        "kind": "page",
        "canonical_path": "/about/greeting",
        "page_slug": "greeting",
    }
    assert resolve(anon, "/news/notice") == {"kind": "board", "canonical_path": "/news/notice", "board_slug": "notice"}
    assert resolve(anon, f"/news/notice/{post.pk}") == {
        "kind": "post",
        "canonical_path": f"/news/notice/{post.pk}",
        "board_slug": "notice",
        "post_id": post.pk,
    }
    assert resolve(anon, f"/news/notice/0{post.pk}")["location"] == f"/news/notice/{post.pk}"


def test_aliases_redirect_to_primary(anon: Any) -> None:
    page = make_page("greeting", path="/old/greeting")
    board = make_board("notice", path="/old/notice")
    post = make_post(board)
    set_primary_route(page, "/about/greeting")
    set_primary_route(board, "/news/notice")
    assert resolve(anon, "/old/greeting") == {"kind": "redirect", "location": "/about/greeting", "status": 301}
    assert resolve(anon, "/old/notice")["location"] == "/news/notice"
    assert resolve(anon, f"/old/notice/{post.pk}") == {
        "kind": "redirect",
        "location": f"/news/notice/{post.pk}",
        "status": 301,
    }
    assert resolve(anon, "/old/notice/999999") == NOT_FOUND
    page.status = "hidden"
    page.save()
    assert resolve(anon, "/old/greeting") == NOT_FOUND


def test_non_public_states(anon: Any) -> None:
    make_page("yoram", title="온라인요람", access="restricted", path="/yoram")
    make_page("draft", status="draft", access="restricted", path="/draft")
    make_page("hidden", status="hidden", path="/hidden")
    make_page("gone", deleted=True, path="/deleted")
    secret = make_board("counsel", name="신앙상담", access="restricted", path="/counsel")
    post = make_post(secret)
    closed = make_board("closed", status="hidden", access="restricted", path="/closed")
    hidden_post = make_post(closed)
    assert resolve(anon, "/yoram") == {"kind": "restricted", "title": "온라인요람"}
    for path in ("/draft", "/hidden", "/deleted", "/closed", f"/closed/{hidden_post.pk}"):
        assert resolve(anon, path) == NOT_FOUND, path
    expected = {"kind": "restricted", "title": "신앙상담"}
    assert resolve(anon, "/counsel") == expected
    # 있는 글과 없는 글의 응답이 같아야 한다.
    assert resolve(anon, f"/counsel/{post.pk}") == expected
    assert resolve(anon, "/counsel/999999") == expected


def test_draft_and_other_board_posts_are_not_found(anon: Any) -> None:
    board = make_board("notice", path="/news/notice")
    other = make_board("free", path="/news/free")
    draft = make_post(board, status="draft")
    elsewhere = make_post(other)
    assert resolve(anon, f"/news/notice/{draft.pk}") == NOT_FOUND
    assert resolve(anon, f"/news/notice/{elsewhere.pk}") == NOT_FOUND


def _legacy(entity: str, legacy_id: str, target_id: int) -> None:
    LegacyIdMap.objects.create(
        source_system="kaya", entity_type=entity, legacy_id=legacy_id, target_type=entity, target_id=str(target_id)
    )


def test_legacy_post_and_board(anon: Any) -> None:
    board = make_board("notice", path="/news/notice")
    post = make_post(board)
    _legacy("post", "6051", post.pk)
    _legacy("board", "38", board.pk)
    assert resolve(anon, "/board/6051") == {"kind": "redirect", "location": f"/news/notice/{post.pk}", "status": 301}
    for query in ("iboardgroupseq=2&iboardmanagerseq=38", "iboardmanagerseq=38&iboardgroupseq=2&utm_source=x"):
        assert resolve(anon, "/board/list.do", query) == {"kind": "redirect", "location": "/news/notice", "status": 301}
    assert resolve(anon, "/board/list.do", "iboardmanagerseq=99") == NOT_FOUND
    assert resolve(anon, "/board/list.do", "iboardmanagerseq=38&iboardmanagerseq=39") == NOT_FOUND
    assert resolve(anon, "/board/view.do", "iboardmanagerseq=38") == NOT_FOUND
    assert resolve(anon, "/board/6052") == NOT_FOUND


@pytest.mark.parametrize(
    ("post_status", "board_access", "board_status"),
    [("draft", "public", "active"), ("hidden", "public", "active"),
     ("published", "restricted", "active"), ("published", "public", "hidden")],
)  # fmt: skip
def test_legacy_never_reveals_non_public(anon: Any, post_status: str, board_access: str, board_status: str) -> None:
    board = make_board("b", access=board_access, status=board_status, path="/news/b")
    post = make_post(board, status=post_status)
    _legacy("post", "6051", post.pk)
    _legacy("board", "38", board.pk)
    assert resolve(anon, "/board/6051") == NOT_FOUND
    if board_access != "public" or board_status != "active":
        assert resolve(anon, "/board/list.do", "iboardmanagerseq=38") == NOT_FOUND


def test_explicit_redirects(anon: Any) -> None:
    make_page("greeting", path="/about/greeting")
    entry = UrlRedirect.objects.create(source_path="/intro.asp", source_query="a=1&b=2", target_path="/about/greeting")
    UrlRedirect.objects.create(source_path="/plain", target_path="/about/greeting", status_code=308)
    UrlRedirect.objects.create(source_path="/removed", status_code=410)
    expected = {"kind": "redirect", "location": "/about/greeting", "status": 301}
    assert resolve(anon, "/intro.asp", "b=2&utm_source=n&fbclid=1&n_media=2&NaPm=x&gclid=3&a=1") == expected
    assert resolve(anon, "/intro.asp", "a=1") == NOT_FOUND
    assert resolve(anon, "/intro.asp") == NOT_FOUND
    assert resolve(anon, "/plain", "utm_medium=x")["status"] == 308
    assert resolve(anon, "/plain", "page=2") == NOT_FOUND
    assert resolve(anon, "/removed") == {"kind": "gone"}
    entry.refresh_from_db()
    assert entry.hit_count == 1 and entry.last_hit_at is not None
    resolve(anon, "/intro.asp", "a=1&b=2")
    entry.refresh_from_db()
    assert entry.hit_count == 2


@pytest.mark.parametrize(
    "target",
    ["https://evil.example", "//evil.example", "/\\evil.example", "/\t/evil.example", "/x/../y"],
)
def test_unsafe_stored_redirect_is_never_emitted(anon: Any, target: str) -> None:
    UrlRedirect.objects.create(source_path="/bad", target_path=target)
    assert resolve(anon, "/bad") == NOT_FOUND


def test_redirect_to_hidden_content_is_suppressed(anon: Any) -> None:
    make_page("secret", status="hidden", path="/secret")
    board = make_board("b", path="/news/b")
    draft = make_post(board, status="draft")
    UrlRedirect.objects.create(source_path="/a", target_path="/secret")
    UrlRedirect.objects.create(source_path="/c", target_path=f"/news/b/{draft.pk}?x=1")
    assert resolve(anon, "/a") == NOT_FOUND
    assert resolve(anon, "/c") == NOT_FOUND


@pytest.mark.parametrize(
    "path",
    ["", "/../../etc/passwd", "/%00", "/a\x00b", "https://evil.example", "//evil.example", "/" + "a" * 3000,
     "/news/notice/" + "9" * 40, "/board/" + "9" * 40, "/x/١٢"],
)  # fmt: skip
def test_hostile_paths_do_not_error(anon: Any, path: str) -> None:
    make_board("notice", path="/news/notice")
    assert resolve(anon, path, "a=%00&b=%ff")["kind"] in {"home", "not_found"}


def test_resolve_ignores_accept_header_and_auth(client_for: Any, manager: Any) -> None:
    make_page("d", status="draft", path="/draft")
    client = client_for(manager)
    response = client.get("/api/v1/public/resolve?path=/draft&format=xml", HTTP_ACCEPT="text/html")
    assert response.status_code == 200 and response.json() == NOT_FOUND
