"""메뉴 트리·사이트 설정·테마."""

from __future__ import annotations

import json
from typing import Any

import pytest

from apps.boards.models import Board
from apps.cms.models import Menu, Page, SiteSetting
from apps.seo.services import set_primary_route

from .helpers import ADMIN, PUBLIC, asset, create, publish_new, save, text

pytestmark = pytest.mark.django_db


@pytest.fixture
def boss(client_for: Any, editor_publisher: Any) -> Any:
    return client_for(editor_publisher)


@pytest.fixture
def root(client_for: Any, sysadmin: Any) -> Any:
    return client_for(sysadmin)


def menu(client: Any, label: str, **extra: Any) -> int:
    response = client.post(f"{ADMIN}/menus", {"label": label, **extra})
    assert response.status_code == 201, response.json()
    return response.json()["id"]


def labels(nodes: list[dict[str, Any]]) -> list[str]:
    return [x for n in nodes for x in [n["label"], *labels(n["children"])]]


def test_public_menu_rules(boss: Any, anon: Any) -> None:
    open_page = publish_new(boss, "open")
    closed = publish_new(boss, "closed", access="restricted")
    draft = create(boss, "draft")["id"]
    board = Board.objects.create(slug="b", name="b", access="restricted")
    set_primary_route(board, "/b/b")

    top = menu(boss, "소개", page_id=draft)
    menu(boss, "공개", parent_id=top, target_type="page", page_id=open_page)
    menu(boss, "제한", parent_id=top, target_type="page", page_id=closed)
    menu(boss, "초안", parent_id=top, target_type="page", page_id=draft)
    menu(boss, "제한게시판", parent_id=top, target_type="board", board_id=board.pk)
    menu(boss, "빈컨테이너")
    hidden = menu(boss, "숨김", visible=False)
    menu(boss, "숨김자식", parent_id=hidden, target_type="external", external_url="https://example.com")

    items = anon.get(f"{PUBLIC}/menus").json()["items"]
    assert labels(items) == ["소개", "공개", "제한", "제한게시판"]
    assert items[0]["href"] is None
    flags = {n["label"]: (n["restricted"], n["href"]) for n in items[0]["children"]}
    assert flags == {"공개": (False, "/t/open"), "제한": (True, "/t/closed"), "제한게시판": (True, "/b/b")}

    admin = boss.get(f"{ADMIN}/menus").json()["items"]
    states = {n["label"]: n["public_state"] for n in admin[0]["children"]}
    assert states == {"공개": "ok", "제한": "restricted", "초안": "unpublished", "제한게시판": "restricted"}
    assert admin[2]["children"][0]["public_state"] == "hidden"


def test_menu_tree_validation_and_delete(boss: Any, client_for: Any, publisher: Any) -> None:
    page_id = publish_new(boss, "keep")
    a = menu(boss, "a")
    b = menu(boss, "b", parent_id=a)
    c = menu(boss, "c", parent_id=b, target_type="page", page_id=page_id)
    d = menu(boss, "d")
    assert boss.post(f"{ADMIN}/menus", {"label": "e", "parent_id": c}).status_code == 400

    def reorder(*items: tuple[int, int | None, int]) -> Any:
        rows = [{"id": i, "parent_id": p, "sort_order": s} for i, p, s in items]
        return boss.post(f"{ADMIN}/menus/reorder", {"items": rows})

    assert reorder((a, c, 0)).status_code == 400
    assert reorder((a, a, 0)).status_code == 400
    assert reorder((a, d, 0)).status_code == 400  # 깊이 4
    assert reorder((d, c, 0)).status_code == 400
    assert reorder((999, None, 0)).status_code == 400
    assert Menu.objects.get(pk=a).parent_id is None
    assert reorder((d, None, 0), (a, None, 1)).status_code == 200
    assert [n["label"] for n in boss.get(f"{ADMIN}/menus").json()["items"]] == ["d", "a"]
    assert boss.patch(f"{ADMIN}/menus/{a}", {"parent_id": c}).status_code == 400
    assert boss.patch(f"{ADMIN}/menus/{d}", {"parent_id": c}).status_code == 400
    for bad in (
        {"target_type": "page"},
        {"target_type": "board"},
        {"target_type": "external", "external_url": "javascript:1"},
        {"target_type": "container", "external_url": "https://x.example"},
    ):
        assert boss.patch(f"{ADMIN}/menus/{d}", bad).status_code == 400, bad

    blocked = boss.delete(f"{ADMIN}/menus/{a}")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "has_children"
    assert boss.delete(f"{ADMIN}/menus/{c}").status_code == 204
    assert Page.objects.filter(pk=page_id, deleted_at__isnull=True).exists()
    assert client_for(publisher).post(f"{ADMIN}/menus", {"label": "x"}).status_code == 403


def test_site_settings_and_theme(root: Any, boss: Any, anon: Any) -> None:
    logo = asset(1)
    assert boss.get(f"{ADMIN}/site").status_code == 403
    assert boss.patch(f"{ADMIN}/theme", {"tokens": {}, "revision": 0}).status_code == 403

    def patch(key: str, value: Any, revision: int) -> Any:
        return root.patch(f"{ADMIN}/site/{key}", {"value": value, "revision": revision})

    ok = patch("identity", {"name": "영흥교회", "logo_asset_id": str(logo.id)}, 0)
    assert ok.status_code == 200 and ok.json()["revision"] == 1
    stale = patch("identity", {"name": "x"}, 0)
    assert stale.status_code == 409 and stale.json()["error"]["current_revision"] == 1
    assert patch("secret", {}, 0).status_code == 404
    assert patch("identity", {"api_key": "x"}, 1).status_code == 400
    assert patch("identity", {"logo_asset_id": str(asset(2, visibility="private").id)}, 1).status_code == 400
    assert patch("identity", {"logo_asset_id": str(asset(3, kind="document").id)}, 1).status_code == 400
    assert patch("footer", {"links": [{"label": "a", "href": "javascript:1"}]}, 0).status_code == 400
    assert patch("social", {"youtube": "mailto:a@b.c"}, 0).status_code == 400
    assert patch("home", {"page_id": 999}, 0).status_code == 400
    assert not SiteSetting.objects.filter(key__in=["footer", "social", "home"]).exists()

    draft = create(boss, "home")["id"]
    assert save(boss, draft, [text("<p>초안홈</p>")], title="초안홈").status_code == 200
    assert patch("home", {"page_id": draft}, 0).status_code == 200
    # 등록되지 않은 key 는 공개하지 않는다.
    SiteSetting.objects.create(key="internal", value={"token": "s3cret"})

    theme = root.patch(f"{ADMIN}/theme", {"tokens": {"color_primary": "#000000"}, "revision": 0})
    assert theme.status_code == 200 and theme.json()["revision"] == 1
    assert root.patch(f"{ADMIN}/theme", {"tokens": {}, "revision": 0}).status_code == 409
    for tokens in ({"css": "x"}, {"color_primary": "red"}, {"color_primary": "#000000\n"}, {"radius": "xl"}):
        assert root.patch(f"{ADMIN}/theme", {"tokens": tokens, "revision": 1}).status_code == 400, tokens

    site = anon.get(f"{PUBLIC}/site").json()
    assert site["identity"]["logo"]["id"] == str(logo.id)
    assert site["theme"]["color_primary"] == "#000000" and site["theme"]["radius"] == "md"
    assert site["home_page_slug"] is None
    dumped = json.dumps(site, ensure_ascii=False)
    assert "s3cret" not in dumped and "초안홈" not in dumped and "revision" not in dumped
    assert anon.get(f"{PUBLIC}/home").status_code == 404
    assert "초안홈" not in json.dumps(anon.get(f"{PUBLIC}/menus").json(), ensure_ascii=False)
