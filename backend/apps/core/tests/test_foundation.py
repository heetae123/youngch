from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.accounts import permissions as perms
from apps.core.sanitize import is_safe_link, sanitize_html
from apps.seo.paths import normalize_path, normalize_query, validate_route_path


def test_sanitize_strips_scripts_and_event_handlers() -> None:
    dirty = '<p onclick="x()">안녕<script>alert(1)</script><a href="javascript:alert(1)">링크</a></p>'
    clean = sanitize_html(dirty)
    assert "script" not in clean and "onclick" not in clean and "javascript:" not in clean
    assert "안녕" in clean


def test_sanitize_allows_only_internal_or_https_images() -> None:
    html = (
        '<img src="/api/v1/public/files/abc/a.jpg" alt="a">'
        '<img src="http://evil.example/x.png"><img src="https://img.example/y.png">'
    )
    clean = sanitize_html(html)
    assert "/api/v1/public/files/abc/a.jpg" in clean
    assert "http://evil.example" not in clean
    assert "https://img.example/y.png" in clean


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("/about", True),
        ("https://a.kr/x", True),
        ("mailto:a@b.kr", True),
        ("//evil.kr", False),
        ("/\\evil.kr", False),
        ("/\t/evil.kr", False),
        ("/ok path", False),
        ("javascript:alert(1)", False),
        ("", False),
    ],
)
def test_is_safe_link(value: str, ok: bool) -> None:
    assert is_safe_link(value) is ok


def test_path_normalization() -> None:
    assert normalize_path("about//greeting/") == "/about/greeting"
    assert normalize_path("/board/list.do?x=1#top") == "/board/list.do"
    assert normalize_query("?iboardmanagerseq=38&iboardgroupseq=2") == "iboardgroupseq=2&iboardmanagerseq=38"


@pytest.mark.parametrize("bad", ["/", "/api/x", "/cms", "/About", "/a/../b", "/news/123", "/a b"])
def test_route_path_rejects_reserved_and_malformed(bad: str) -> None:
    with pytest.raises(ValidationError):
        validate_route_path(bad)


def test_route_path_accepts_korean_and_nested() -> None:
    assert validate_route_path("/about/greeting/") == "/about/greeting"
    assert validate_route_path("/교회소개/인사말") == "/교회소개/인사말"


@pytest.mark.django_db
def test_capabilities_default_deny(make_user, roles) -> None:  # type: ignore[no-untyped-def]
    dept = make_user("d1", "dept-editor")
    manager = make_user("m1", "content-manager")
    outsider = make_user("o1", staff=False)
    assert perms.global_capabilities(dept) == frozenset()
    assert perms.has_cap(manager, "page.edit") and not perms.has_cap(manager, "page.publish")
    assert not perms.has_cap(manager, "user.manage")
    assert perms.global_capabilities(outsider) == frozenset()


@pytest.mark.django_db
def test_board_scoped_grant_only_covers_that_board(make_user, roles) -> None:  # type: ignore[no-untyped-def]
    from apps.boards.models import Board, BoardPermission, Post

    dept = make_user("d2", "dept-editor")
    other = make_user("d3")
    youth = Board.objects.create(slug="youth", name="청년부")
    kids = Board.objects.create(slug="kids", name="유치부")
    BoardPermission.objects.create(board=youth, role=roles["dept-editor"], action="post.edit", scope="own")

    assert perms.can_board(dept, "post.edit", youth)
    assert not perms.can_board(dept, "post.edit", kids)
    assert not perms.can_board(dept, "post.publish", youth)
    assert perms.accessible_board_ids(dept) == {youth.pk}

    mine = Post.objects.create(board=youth, author=dept)
    theirs = Post.objects.create(board=youth, author=other)
    assert perms.can_post(dept, "post.edit", mine)
    assert not perms.can_post(dept, "post.edit", theirs)  # scope=own
    assert perms.can_upload_media(dept) and not perms.can_upload_media(other)


@pytest.mark.parametrize(
    ("value", "ok"),
    [("/news/notice", True), ("//evil.kr", False), ("/\\evil.kr", False), ("https://evil.kr", False), ("/a\nb", False)],
)
def test_is_internal_path(value: str, ok: bool) -> None:
    from apps.seo.paths import is_internal_path

    assert is_internal_path(value) is ok
