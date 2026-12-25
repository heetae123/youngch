"""seed_demo 검증: 결과를 공개 API(익명)와 관리 API 로그인 흐름으로 확인한다."""

from __future__ import annotations

from io import StringIO
from typing import Any
from urllib.parse import quote

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.boards.models import Board, Post, PostRevision
from apps.cms.blocks import BLOCK_TYPES
from apps.cms.models import Menu, Page
from apps.media.models import MediaAsset

pytestmark = pytest.mark.django_db

PASSWORD = "Seed-pass-1234!"
PUBLIC = "/api/v1/public"
RESTRICTED_PATHS = {
    "/about/building-archive",
    "/about/directory",
    "/worship/counseling",
    "/ministry/overseas/status",
    "/nextgen/kindergarten/board",
    "/nextgen/elementary/board",
    "/nextgen/youth/board",
    "/news/free",
    "/news/new-family",
    "/news/prayer",
}
NOTICE_PUBLISHED = "[샘플] 차량 운행 안내"
NOTICE_PENDING = "[샘플] 수정 중인 제목 (게시 전)"
NOTICE_DRAFT = "[샘플] 작성 중인 공지 (초안)"


def _seed(**options: Any) -> str:
    out = StringIO()
    call_command("seed_demo", password=PASSWORD, stdout=out, **options)
    return out.getvalue()


@pytest.fixture
def seeded(db: Any) -> str:
    return _seed()


def _get(url: str, **params: Any) -> Any:
    return APIClient().get(url, params)


def _ok(url: str, **params: Any) -> Any:
    response = _get(url, **params)
    assert response.status_code == 200, (url, response.status_code)
    return response.json()


def _leaves(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for node in nodes:
        result += _leaves(node["children"]) if node["children"] else [node]
    return result


def _counts() -> dict[str, int]:
    models = (Page, Board, Post, Menu, MediaAsset, PostRevision, User)
    return {model.__name__: model.objects.count() for model in models}


def _posts(slug: str) -> list[dict[str, Any]]:
    first = _ok(f"{PUBLIC}/boards/{slug}/posts")
    results = list(first["results"])
    for page in range(2, first["total_pages"] + 1):
        results += _ok(f"{PUBLIC}/boards/{slug}/posts", page=page)["results"]
    return results


def test_menu_tree_and_every_leaf_resolves(seeded: str) -> None:
    items = _ok(f"{PUBLIC}/menus")["items"]
    assert len(items) == 5
    leaves = _leaves(items)
    assert len(leaves) == 41
    assert {leaf["href"] for leaf in leaves if leaf["restricted"]} == RESTRICTED_PATHS

    for leaf in leaves:
        resolved = _ok(f"{PUBLIC}/resolve", path=leaf["href"])
        if not leaf["restricted"]:
            kind = resolved["kind"]
            assert kind in {"page", "board"}, leaf["href"]
            _ok(f"{PUBLIC}/{kind}s/{resolved[f'{kind}_slug']}")
            continue
        assert resolved["kind"] == "restricted", leaf["href"]
        page = Page.objects.filter(routes__path=leaf["href"]).first()
        url = (
            f"{PUBLIC}/pages/{page.slug}"
            if page
            else f"{PUBLIC}/boards/{Board.objects.get(routes__path=leaf['href']).slug}"
        )
        assert _get(url).status_code == 404, url


def test_home_and_all_block_types(seeded: str) -> None:
    home = _ok(f"{PUBLIC}/home")
    assert len(home["blocks"]) >= 5
    latest = [b for b in home["blocks"] if b["type"] == "board_latest"]
    assert [len(b["data"]["posts"]) for b in latest] == [5, 3]
    assert all(post["cover"] for post in latest[1]["data"]["posts"])
    gallery = next(b for b in home["blocks"] if b["type"] == "gallery")
    assert len(gallery["data"]["posts"]) == 5

    used: set[str] = set()
    for slug in Page.objects.values_list("slug", flat=True):
        response = _get(f"{PUBLIC}/pages/{slug}")
        if response.status_code != 200:
            continue
        blocks = response.json()["blocks"]
        assert len(blocks) >= 2, slug
        for block in blocks:
            used.add(block["type"])
            for column in block["config"].get("columns", []) if block["type"] == "columns" else []:
                used.update(child["type"] for child in column["blocks"])
    assert used == set(BLOCK_TYPES)


def test_board_lists_hide_drafts_and_paginate(seeded: str) -> None:
    first = _ok(f"{PUBLIC}/boards/notice/posts")
    assert first["total_pages"] >= 2
    assert [p["pinned"] for p in first["results"][:3]] == [True, True, False]
    titles = [p["title"] for p in _posts("notice")]
    assert len(titles) == 14
    assert NOTICE_PUBLISHED in titles
    assert NOTICE_PENDING not in titles and NOTICE_DRAFT not in titles
    assert max(len(t) for t in titles) >= 60

    assert _posts("domestic-status") == []
    assert len(_posts("evangelism-status")) == 1
    assert len(_posts("bulletin")) == 6
    sermon = _posts("sermons")[0]
    assert sermon["sermon"]["external_video_id"] == "M7lc1UVf-VE" and sermon["cover"]


def test_attachment_exposure(seeded: str) -> None:
    post = _posts("bulletin")[0]
    detail = _ok(f"{PUBLIC}/boards/bulletin/posts/{post['id']}")
    download = _get(detail["files"][0]["url"])
    assert download.status_code == 200
    assert b"".join(download.streaming_content).startswith(b"%PDF-")

    restricted = MediaAsset.objects.filter(post_refs__revision__post__board__slug="free")
    assert restricted.count() == 2
    for asset in restricted:
        url = f"{PUBLIC}/files/{asset.id}/{quote(asset.original_filename)}"
        assert _get(url).status_code == 404


def test_legacy_addresses(seeded: str) -> None:
    notice = Post.objects.get(board__slug="notice", revisions__title="[샘플] 새해 예배 시간 안내")
    moved = _ok(f"{PUBLIC}/resolve", path="/board/6051")
    assert moved == {"kind": "redirect", "location": f"/news/notice/{notice.pk}", "status": 301}
    listing = _ok(f"{PUBLIC}/resolve", path="/board/list.do", query="iboardgroupseq=2&iboardmanagerseq=38")
    assert listing == {"kind": "redirect", "location": "/news/notice", "status": 301}
    assert _ok(f"{PUBLIC}/resolve", path="/old-page") == {"kind": "gone"}


def test_second_run_creates_nothing(seeded: str) -> None:
    before = _counts()
    output = _seed()
    assert _counts() == before
    rows = [line.split(" | ") for line in output.splitlines() if line.count(" | ") == 2]
    assert rows[1:] and all(created == "0" for _, created, _ in rows[1:])


def test_lost_password_can_be_replaced(seeded: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """이미 있는 계정의 비밀번호는 보여 줄 수 없으므로, 다시 만드는 방법을 알려 주고 그 방법이 실제로 되어야 한다."""
    assert "--reset-users" not in seeded
    assert "manage.py seed_demo --reset-users --yes" in _seed()

    monkeypatch.delenv("YCH_SEED_PASSWORD", raising=False)
    out = StringIO()
    call_command("seed_demo", reset_users=True, yes=True, stdout=out)
    shown = out.getvalue().split("표시): ")[1].split()[0]
    assert User.objects.get(username="admin").check_password(shown)


def test_reset_rebuilds_same_content_and_delegation(seeded: str) -> None:
    before = _counts()
    admin_id = User.objects.get(username="admin").pk
    with pytest.raises(CommandError):
        _seed(reset=True)
    _seed(reset=True, yes=True)
    assert _counts() == before
    assert User.objects.get(username="admin").pk == admin_id
    assert len(_leaves(_ok(f"{PUBLIC}/menus")["items"])) == 41
    _assert_youth_scope()

    _seed(reset=True, reset_users=True, yes=True)
    assert _counts() == before
    assert User.objects.get(username="admin").pk != admin_id


def _login(username: str) -> APIClient:
    client = APIClient(enforce_csrf_checks=True)
    token = client.get("/api/v1/admin/auth/csrf").json()["csrfToken"]
    response = client.post(
        "/api/v1/admin/auth/login",
        {"username": username, "password": PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 200, response.content
    return client


def _assert_youth_scope() -> None:
    youth = _login("youth")
    boards = youth.get("/api/v1/admin/boards").json()
    assert [b["slug"] for b in boards] == ["young-adults-board"]
    pages = youth.get("/api/v1/admin/pages").json()
    rows = pages["results"] if isinstance(pages, dict) else pages
    assert [p["slug"] for p in rows] == ["young-adults"]


def test_accounts_login_and_scope(seeded: str) -> None:
    me = _login("manager").get("/api/v1/admin/auth/me")
    assert me.status_code == 200
    assert {"page.edit", "page.publish", "post.publish"} <= set(me.json()["capabilities"])
    _assert_youth_scope()
    assert PASSWORD not in seeded


@pytest.mark.parametrize(("environment", "options"), [("prod", {}), ("staging", {"reset": True, "yes": True})])
def test_refuses_outside_allowed_environment(settings: Any, environment: str, options: dict[str, Any]) -> None:
    settings.ENVIRONMENT = environment
    with pytest.raises(CommandError):
        _seed(**options)
    assert Page.objects.count() == 0
