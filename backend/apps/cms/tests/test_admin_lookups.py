"""관리 화면이 쓰는 공통값·고르기 목록·홈 화면 조회."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.cms.models import Page, ResourcePermission
from apps.cms.site_schema import THEME_DEFAULTS

from .helpers import ADMIN, PUBLIC, create, publish_new

pytestmark = pytest.mark.django_db

ClientFor = Callable[..., APIClient]


@pytest.fixture
def root(client_for: ClientFor, make_user: Callable[..., User]) -> APIClient:
    return client_for(make_user("root", "sysadmin", "content-manager", "publisher"))


def set_site(client: APIClient, key: str, **value: Any) -> Any:
    revision = client.get(f"{ADMIN}/site").json()["settings"][key]["revision"]
    return client.patch(f"{ADMIN}/site/{key}", {"value": value, "revision": revision})


def test_config(root: APIClient, client_for: ClientFor, make_user: Callable[..., User], settings: Any) -> None:
    url = f"{ADMIN}/config"
    assert client_for(None).get(url).status_code == 401
    assert client_for(make_user("visitor", staff=False)).get(url).status_code == 403
    pending = make_user("pending")
    pending.must_change_password = True
    pending.save()

    assert set_site(root, "identity", name="새 이름 교회").status_code == 200
    settings.MEDIA_MAX_UPLOAD_BYTES = 3 * 1024 * 1024
    config = client_for(pending).get(url).json()
    assert config["site_name"] == "새 이름 교회"
    assert config["upload"]["max_bytes"] == 3 * 1024 * 1024
    extensions = config["upload"]["extensions"]
    assert "jpg" in extensions["image"] and "hwp" in extensions["document"] and extensions["other"] == ["zip"]
    assert config["menu_max_depth"] == 3 and config["password_min_length"] == 10
    # 알려 준 앞부분은 실제로 주소로 쓸 수 없어야 한다.
    for prefix in config["reserved_prefixes"]:
        body = {"title": "t", "slug": "t", "path": f"{prefix}/x"}
        assert root.post(f"{ADMIN}/pages", body).status_code == 400, prefix


def test_home_page_lookup(root: APIClient, client_for: ClientFor, dept_editor: User, publisher: User) -> None:
    url = f"{ADMIN}/pages/home"
    missing = root.get(url)
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "home_not_set"

    draft, other = create(root, "main"), create(root, "other")
    assert set_site(root, "home", page_id=draft["id"]).status_code == 200
    # 게시하기 전에도 찾을 수 있어야 고칠 수 있다.
    home = root.get(url).json()
    assert home["id"] == draft["id"] and home["is_home"] is True and home["editing"] is not None
    flags = {row["id"]: row["is_home"] for row in root.get(f"{ADMIN}/pages").json()["results"]}
    assert flags == {draft["id"]: True, other["id"]: False}
    assert client_for(publisher).get(url).status_code == 200
    assert client_for(dept_editor).get(url).status_code == 403

    Page.objects.filter(pk=draft["id"]).delete()
    assert root.get(url).json()["error"]["code"] == "home_not_set"


def test_page_options_visibility(
    root: APIClient, client_for: ClientFor, make_user: Callable[..., User], dept_editor: User
) -> None:
    one, two = create(root, "one"), create(root, "two", access="restricted")
    url = f"{ADMIN}/pages/options"
    assert client_for(None).get(url).status_code == 401
    assert client_for(dept_editor).get(url).json() == []

    role = Role.objects.get(code="dept-editor")
    ResourcePermission.objects.create(role=role, resource_type="page", page_id=one["id"], action="page.edit")
    options = client_for(dept_editor).get(url).json()
    assert [option["id"] for option in options] == [one["id"]]
    assert set(options[0]) == {"id", "title", "status", "access", "path", "is_home"}

    # 메뉴만 맡은 사람도 연결할 페이지를 고를 수 있다. 내용은 열 수 없다.
    Role.objects.create(code="menus", name="메뉴 담당", capabilities=["menu.manage"])
    menus = client_for(make_user("menus", "menus"))
    assert {option["id"] for option in menus.get(url).json()} == {one["id"], two["id"]}
    assert menus.get(f"{ADMIN}/pages/{two['id']}").status_code == 403


def test_name_cannot_be_blank_and_title_falls_back(root: APIClient, anon: APIClient) -> None:
    for blank in ("", "   "):
        refused = set_site(root, "identity", name=blank)
        assert refused.status_code == 400 and "비워 둘 수 없습니다" in str(refused.json())
    assert set_site(root, "identity", name="새 이름 교회").status_code == 200
    assert set_site(root, "seo", default_title=" ").status_code == 200
    assert anon.get(f"{PUBLIC}/site").json()["seo"]["default_title"] == "새 이름 교회"


def test_theme_defaults_are_the_original_design(root: APIClient, anon: APIClient) -> None:
    before = root.get(f"{ADMIN}/theme").json()
    assert before["tokens"] == before["defaults"] == THEME_DEFAULTS == anon.get(f"{PUBLIC}/site").json()["theme"]
    changed = root.patch(f"{ADMIN}/theme", {"tokens": {"color_primary": "#000000"}, "revision": 0}).json()
    assert changed["tokens"]["color_primary"] == "#000000" and changed["defaults"] == THEME_DEFAULTS


def test_home_with_its_own_path_is_listed_once(root: APIClient, anon: APIClient) -> None:
    home = publish_new(root, "main")
    assert set_site(root, "home", page_id=home).status_code == 200
    page = anon.get(f"{PUBLIC}/pages/main").json()
    paths = [url["path"] for url in anon.get(f"{PUBLIC}/sitemap").json()["urls"]]
    assert paths == ["/"] and page["seo"]["canonical"].endswith("/")
    assert [hit["path"] for hit in anon.get(f"{PUBLIC}/search?q=main").json()["results"]] == ["/"]
