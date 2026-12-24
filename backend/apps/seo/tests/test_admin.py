"""SEO·주소 관리 API (계약 2.11)."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.audit.models import AuditLog
from apps.cms.models import Menu
from apps.legacy.models import LegacyIdMap, MigrationError, MigrationRun
from apps.media.services import store_upload
from apps.seo.models import SeoMetadata, UrlRedirect, UrlRoute

from .factories import image_bytes, make_board, make_page, make_post

pytestmark = pytest.mark.django_db

BASE = "/api/v1/admin"


@pytest.fixture
def client(manager: Any, client_for: Any) -> Any:
    return client_for(manager)


def _create(client: Any, **data: Any) -> Any:
    return client.post(f"{BASE}/redirects", data)


@pytest.mark.parametrize(
    "path", ["seo/page/1", "routes", "redirects", "redirects/1", "seo/check", "legacy-map", "migration-runs"]
)
def test_permissions(path: str, anon: Any, publisher: Any, client_for: Any) -> None:
    assert anon.get(f"{BASE}/{path}").status_code == 401
    assert client_for(publisher).get(f"{BASE}/{path}").status_code == 403


def test_write_permissions(anon: Any, publisher: Any, client_for: Any) -> None:
    page = make_page("p", path="/p")
    route = UrlRoute.objects.get()
    for user_client, expected in ((anon, 401), (client_for(publisher), 403)):
        assert _create(user_client, source_path="/a", target_path="/p").status_code == expected
        assert user_client.put(f"{BASE}/seo/page/{page.pk}", {"title": "x"}).status_code == expected
        assert user_client.put(f"{BASE}/routes/target/page/{page.pk}", {"path": "/q"}).status_code == expected
        assert user_client.patch(f"{BASE}/routes/{route.pk}", {"is_active": False}).status_code == expected
        assert user_client.delete(f"{BASE}/routes/{route.pk}").status_code == expected
    assert not UrlRedirect.objects.exists() and not SeoMetadata.objects.exists()


@pytest.mark.parametrize(
    "target",
    [
        "https://evil.example", "//evil.example", "/\\evil.example", "\\\\evil.example", "javascript:alert(1)",
        "/\t/evil.example", "/\n/evil.example", "/a/../b", "/a/%2e%2e/b", "evil.example", "",
    ],
)  # fmt: skip
def test_redirect_rejects_unsafe_targets(client: Any, target: str) -> None:
    response = _create(client, source_path="/a", target_path=target)
    assert response.status_code == 400, response.json()
    assert not UrlRedirect.objects.exists()


def test_redirect_normalises_and_crud(client: Any) -> None:
    make_page("p", path="/about/greeting")
    response = _create(
        client, source_path="board//view.do/", source_query="b=2&utm_source=x&a=1", target_path="/about//greeting/?x=1"
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["source_path"], body["source_query"], body["target_path"]) == (
        "/board/view.do", "a=1&b=2", "/about/greeting?x=1",
    )  # fmt: skip
    url = f"{BASE}/redirects/{body['id']}"
    assert _create(client, source_path="/board/view.do", source_query="a=1&b=2", target_path="/z").status_code == 400
    assert client.patch(url, {"note": "메모"}).json()["note"] == "메모"
    assert client.patch(url, {"target_path": "//evil.example"}).status_code == 400
    assert client.patch(url, {"status_code": 410, "target_path": "/x"}).status_code == 400
    gone = client.patch(url, {"status_code": 410}).json()
    assert (gone["status_code"], gone["target_path"]) == (410, "")
    assert client.patch(url, {"status_code": 301}).status_code == 400  # 대상 없이 301 불가
    assert client.get(f"{BASE}/redirects?q=view.do").json()["count"] == 1
    assert client.delete(url).status_code == 204
    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"redirect.create", "redirect.update", "redirect.delete"} <= actions


def test_redirect_rejects_loops_chains_and_shadowed(client: Any) -> None:
    make_page("p", path="/about/greeting")
    make_board("b", path="/news/b")
    for data in (
        {"source_path": "/a", "target_path": "/a"},
        {"source_path": "/a", "source_query": "x=1", "target_path": "/a?x=1"},
        {"source_path": "/about/greeting", "target_path": "/elsewhere"},
        {"source_path": "/news/b/5", "target_path": "/elsewhere"},
        {"source_path": "/", "target_path": "/elsewhere"},
        {"source_path": "/a?x=1", "target_path": "/elsewhere"},
        {"source_path": "http://old.example/a", "target_path": "/elsewhere"},
        {"source_path": "/a", "target_path": "/b", "status_code": 410},
    ):
        assert _create(client, **data).status_code == 400, data
    assert _create(client, source_path="/one", target_path="/two").status_code == 201
    assert _create(client, source_path="/two", target_path="/three").status_code == 400  # 앞에서 이어짐
    assert _create(client, source_path="/zero", target_path="/one").status_code == 400  # 뒤로 이어짐
    assert _create(client, source_path="/two", target_path="/one").status_code == 400  # 순환
    inactive = _create(client, source_path="/two", target_path="/three", is_active=False)
    assert inactive.status_code == 201
    assert client.patch(f"{BASE}/redirects/{inactive.json()['id']}", {"is_active": True}).status_code == 400


def test_route_change_keeps_alias_and_primary_is_protected(client: Any, anon: Any) -> None:
    page = make_page("p", path="/old")
    other = make_page("q", path="/taken")
    url = f"{BASE}/routes/target/page/{page.pk}"
    response = client.put(url, {"path": "/new"})
    assert response.status_code == 200 and response.json()["is_primary"] is True
    assert client.put(url, {"path": "/taken"}).status_code == 400
    assert client.put(url, {"path": "/cms/x"}).status_code == 400
    assert client.put(url, {"path": "/x/123"}).status_code == 400
    assert client.put(f"{BASE}/routes/target/post/1", {"path": "/y"}).status_code == 404
    assert client.put(f"{BASE}/routes/target/page/999999", {"path": "/y"}).status_code == 404
    old = UrlRoute.objects.get(path="/old")
    primary = UrlRoute.objects.get(path="/new")
    assert not old.is_primary and old.page_id == page.pk and other.pk != page.pk
    assert anon.get("/api/v1/public/resolve?path=/old").json()["location"] == "/new"
    response = client.delete(f"{BASE}/routes/{primary.pk}")
    assert response.status_code == 409 and response.json()["error"]["code"] == "primary_route"
    assert not AuditLog.objects.filter(action="route.delete").exists()
    listing = client.get(f"{BASE}/routes?q=/old&target_type=page").json()
    assert listing["results"][0]["target"] == {"id": page.pk, "title": "p"}
    assert client.patch(f"{BASE}/routes/{old.pk}", {"is_active": False}).status_code == 200
    UrlRedirect.objects.create(source_path="/old", target_path="/new")
    assert client.patch(f"{BASE}/routes/{old.pk}", {"is_active": True}).status_code == 400
    assert client.delete(f"{BASE}/routes/{old.pk}").status_code == 204


def test_seo_metadata(client: Any, manager: Any, editor_publisher: Any, client_for: Any) -> None:
    page = make_page("p", path="/p")
    post = make_post(make_board("b"))
    image = store_upload(SimpleUploadedFile("a.png", image_bytes()), actor=manager)
    private = store_upload(SimpleUploadedFile("b.png", image_bytes()), actor=manager, visibility="private")
    text = store_upload(SimpleUploadedFile("c.txt", b"x"), actor=manager)
    url = f"{BASE}/seo/page/{page.pk}"
    assert client.get(url).json() == {"title": "", "description": "", "og_asset_id": None, "noindex": False}
    # 대표 이미지를 새로 지정하려면 게시 권한이 있어야 한다(F1).
    assert client.put(url, {"og_asset_id": str(image.id)}).status_code == 403
    chief = client_for(editor_publisher)
    saved = chief.put(url, {"title": "제목", "og_asset_id": str(image.id), "noindex": True})
    assert saved.status_code == 200 and saved.json()["og_asset_id"] == str(image.id)
    for bad in (private.id, text.id, "00000000-0000-4000-8000-000000000000"):
        assert chief.put(url, {"og_asset_id": str(bad)}).status_code == 400
    assert client.put(f"{BASE}/seo/post/{post.pk}", {"description": "설명"}).status_code == 200
    for missing in ("page/999999", "board/999999", "menu/1"):
        assert client.get(f"{BASE}/seo/{missing}").status_code == 404
    assert AuditLog.objects.filter(action="seo.update").count() == 2


def _codes(client: Any) -> set[tuple[str, str]]:
    body = client.get(f"{BASE}/seo/check").json()
    assert body["summary"]["errors"] == sum(i["severity"] == "error" for i in body["issues"])
    return {(i["code"], i["path"]) for i in body["issues"]}


def test_seo_check(client: Any) -> None:
    make_page("ok", path="/ok")
    make_page("noroute")
    hidden = make_page("hidden", status="hidden", path="/hidden")
    make_board("b")
    Menu.objects.create(label="숨김 대상", target_type="page", page=hidden)
    UrlRedirect.objects.create(source_path="/a", target_path="/nowhere")
    UrlRedirect.objects.create(source_path="/ok", target_path="/nowhere2")
    UrlRedirect.objects.create(source_path="/c1", target_path="/c2")
    UrlRedirect.objects.create(source_path="/c2", target_path="/ok")
    UrlRedirect.objects.create(source_path="/l1", target_path="/l2")
    UrlRedirect.objects.create(source_path="/l2", target_path="/l1")
    codes = _codes(client)
    assert ("redirect_target_not_found", "/a") in codes
    assert ("redirect_shadowed", "/ok") in codes
    assert ("redirect_chain", "/c1") in codes
    assert ("redirect_loop", "/l1") in codes
    assert ("menu_target_not_public", "/hidden") in codes
    assert ("page_missing_description", "/ok") in codes
    assert {code for code, _ in codes} >= {"page_without_route", "board_without_route"}
    assert UrlRedirect.objects.filter(hit_count__gt=0).count() == 0


def test_legacy_lists(client: Any, sysadmin: Any, client_for: Any) -> None:
    run = MigrationRun.objects.create(source_system="kaya", mode="dry_run")
    MigrationError.objects.create(run=run, entity_type="post", code="x", message="m")
    MigrationError.objects.create(run=run, entity_type="post", code="y", message="m", severity="warning")
    LegacyIdMap.objects.create(
        source_system="kaya", entity_type="post", legacy_id="6051", target_type="post", target_id="1", run=run
    )
    assert client.get(f"{BASE}/legacy-map?entity_type=post&q=605").json()["results"][0]["run_id"] == run.pk
    assert client.get(f"{BASE}/legacy-map?entity_type=board").json()["count"] == 0
    assert client.get(f"{BASE}/migration-runs").status_code == 403  # seo.manage 만으로는 불가
    row = client_for(sysadmin).get(f"{BASE}/migration-runs").json()["results"][0]
    assert (row["error_count"], row["warning_count"]) == (1, 1)
