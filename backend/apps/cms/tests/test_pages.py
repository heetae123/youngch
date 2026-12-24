"""페이지 게시 흐름·권한·초안 누출 (A03·A04·A05)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.cms.models import Page, PageAssetRef, PageRevision, ResourcePermission

from .helpers import ADMIN, PUBLIC, act, asset, create, detail, publish_new, save, text

pytestmark = pytest.mark.django_db


@pytest.fixture
def boss(client_for: Any, editor_publisher: Any) -> Any:
    return client_for(editor_publisher)


def public_html(anon: Any, slug: str) -> list[str]:
    response = anon.get(f"{PUBLIC}/pages/{slug}")
    assert response.status_code == 200, response.json()
    return [b["config"]["html"] for b in response.json()["blocks"]]


def test_journey_draft_publish_restore(boss: Any, anon: Any) -> None:
    page_id = create(boss, "greet")["id"]
    assert anon.get(f"{PUBLIC}/pages/greet").status_code == 404
    assert save(boss, page_id, [text("<p>v1</p>")], title="첫 제목").status_code == 200
    assert anon.get(f"{PUBLIC}/pages/greet").status_code == 404
    assert act(boss, page_id, "publish").status_code == 200
    assert public_html(anon, "greet") == ["<p>v1</p>"]

    assert save(boss, page_id, [text("<p>v2-secret</p>")], title="비밀 제목").status_code == 200
    body = anon.get(f"{PUBLIC}/pages/greet").json()
    assert "v2-secret" not in json.dumps(body, ensure_ascii=False)
    assert body["title"] == "첫 제목"
    assert Page.objects.get(pk=page_id).title == "첫 제목"
    assert not {"lock_version", "status", "access", "editing", "routes"} & set(body)

    assert act(boss, page_id, "publish").status_code == 200
    assert public_html(anon, "greet") == ["<p>v2-secret</p>"]

    # 열린 초안이 있어도 복원은 새 리비전을 게시하고 초안은 그대로다.
    assert save(boss, page_id, [text("<p>wip</p>")]).status_code == 200
    revisions = boss.get(f"{ADMIN}/pages/{page_id}/revisions").json()
    v1 = next(r for r in revisions if r["version"] == 1)
    frozen_before = list(PageRevision.objects.get(pk=v1["id"]).blocks.values_list("id", "config"))
    restored = act(boss, page_id, f"revisions/{v1['id']}/restore")
    assert restored.status_code == 200, restored.json()
    assert public_html(anon, "greet") == ["<p>v1</p>"]
    after = boss.get(f"{ADMIN}/pages/{page_id}/revisions").json()
    assert len(after) == len(revisions) + 1
    assert after[0]["restored_from_version"] == 1 and after[0]["is_published"]
    assert restored.json()["editing"]["is_draft"]
    assert restored.json()["editing"]["blocks"][0]["config"]["html"] == "<p>wip</p>"
    assert list(PageRevision.objects.get(pk=v1["id"]).blocks.values_list("id", "config")) == frozen_before

    actions = list(AuditLog.objects.values_list("action", flat=True))
    assert actions.count("page.create") == 1
    assert actions.count("page.publish") == 2
    assert actions.count("page.restore") == 1
    assert actions.count("page.draft_saved") == 3


def test_lock_conflict_and_replay(boss: Any) -> None:
    page_id = create(boss, "lock")["id"]
    stale = detail(boss, page_id)["lock_version"]
    assert save(boss, page_id, [], lock=stale).status_code == 200
    conflict = save(boss, page_id, [], lock=stale)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "conflict"
    assert conflict.json()["error"]["current_lock_version"] == stale + 1
    lock = stale + 1
    assert act(boss, page_id, "publish", lock=lock).status_code == 200
    assert act(boss, page_id, "publish", lock=lock).status_code == 409
    again = act(boss, page_id, "publish")
    assert again.status_code == 409 and again.json()["error"]["code"] == "nothing_to_publish"
    missing = boss.post(f"{ADMIN}/pages/{page_id}/unpublish", {})
    assert missing.status_code == 409 and missing.json()["error"]["code"] == "lock_version_required"


def test_unpublish_republish_and_discard(boss: Any, anon: Any) -> None:
    page_id = create(boss, "hide")["id"]
    lock = detail(boss, page_id)["lock_version"]
    no_published = boss.delete(f"{ADMIN}/pages/{page_id}/draft?lock_version={lock}")
    assert no_published.status_code == 409
    assert act(boss, page_id, "publish").status_code == 200
    assert act(boss, page_id, "unpublish").status_code == 200
    assert anon.get(f"{PUBLIC}/pages/hide").status_code == 404
    assert act(boss, page_id, "publish").status_code == 200
    assert anon.get(f"{PUBLIC}/pages/hide").status_code == 200
    assert save(boss, page_id, [text("<p>x</p>")]).status_code == 200
    lock = detail(boss, page_id)["lock_version"]
    discarded = boss.delete(f"{ADMIN}/pages/{page_id}/draft", {"lock_version": lock})
    assert discarded.status_code == 200 and discarded.json()["has_unpublished_changes"] is False


def test_manager_cannot_publish_or_restore_or_touch_live(client_for: Any, manager: Any, boss: Any, anon: Any) -> None:
    client = client_for(manager)
    page_id = publish_new(boss, "mgr")
    rev = boss.get(f"{ADMIN}/pages/{page_id}/revisions").json()[0]["id"]
    assert save(client, page_id, [text("<p>draft</p>")]).status_code == 200
    lock = detail(client, page_id)["lock_version"]
    for url in ("publish", "unpublish", f"revisions/{rev}/restore"):
        assert client.post(f"{ADMIN}/pages/{page_id}/{url}", {"lock_version": lock}).status_code == 403
    for patch in ({"access": "restricted"}, {"slug": "moved"}, {"title": "바꿈"}):
        assert client.patch(f"{ADMIN}/pages/{page_id}", {**patch, "lock_version": lock}).status_code == 403
    assert client.delete(f"{ADMIN}/pages/{page_id}").status_code == 403
    assert public_html(anon, "mgr") == ["<p>mgr</p>"]


def test_department_editor_is_scoped_to_one_page(
    client_for: Any, dept_editor: Any, boss: Any, roles: dict[str, Role]
) -> None:
    a, b = publish_new(boss, "page-a"), publish_new(boss, "page-b")
    ResourcePermission.objects.create(role=roles["dept-editor"], page_id=a, action="page.edit")
    client = client_for(dept_editor)

    assert [p["id"] for p in client.get(f"{ADMIN}/pages").json()["results"]] == [a]
    assert save(client, a, [text("<p>dept</p>")]).status_code == 200
    assert client.get(f"{ADMIN}/pages/{a}/preview").status_code == 200
    assert act(client, a, "publish").status_code == 403

    rev = PageRevision.objects.filter(page_id=b).first()
    assert rev is not None
    for url in ("", "/preview", f"/preview?revision={rev.pk}", "/revisions", f"/revisions/{rev.pk}"):
        assert client.get(f"{ADMIN}/pages/{b}{url}").status_code == 403, url
    body = {"title": "x", "blocks": [], "lock_version": 0}
    assert client.put(f"{ADMIN}/pages/{b}/draft", body).status_code == 403
    assert client.delete(f"{ADMIN}/pages/{b}/draft", body).status_code == 403
    assert client.patch(f"{ADMIN}/pages/{b}", body).status_code == 403
    assert client.delete(f"{ADMIN}/pages/{b}").status_code == 403
    for url in ("publish", "unpublish", f"revisions/{rev.pk}/restore"):
        assert client.post(f"{ADMIN}/pages/{b}/{url}", body).status_code == 403
    # 다른 페이지의 리비전 ID 를 자기 페이지 경로에 끼워도 보이지 않는다.
    assert client.get(f"{ADMIN}/pages/{a}/revisions/{rev.pk}").status_code == 404
    assert client.get(f"{ADMIN}/pages/{a}/preview?revision={rev.pk}").status_code == 404
    assert client.post(f"{ADMIN}/pages", {"title": "n", "slug": "n"}).status_code == 403


def test_editor_cannot_attach_someone_elses_file(
    client_for: Any, dept_editor: Any, boss: Any, roles: dict[str, Role]
) -> None:
    page_id = create(boss, "files")["id"]
    ResourcePermission.objects.create(role=roles["dept-editor"], page_id=page_id, action="page.edit")
    client = client_for(dept_editor)
    foreign, own = asset(1, visibility="private"), asset(2, created_by=dept_editor)

    def image(a: Any) -> dict[str, Any]:
        return {"type": "image", "config": {"asset_id": str(a.id), "ratio": "auto", "width": "content"}}

    denied = save(client, page_id, [image(foreign)])
    assert denied.status_code == 400 and "0" in denied.json()["error"]["fields"]["blocks"]
    inline = text(f'<img src="/api/v1/public/files/{foreign.id}/a.jpg">')
    assert save(client, page_id, [inline]).status_code == 400
    ok = save(client, page_id, [image(own)])
    assert ok.status_code == 200 and str(own.id) in ok.json()["editing"]["assets"]
    assert list(PageAssetRef.objects.values_list("asset_id", flat=True)) == [own.id]
    # 이미 페이지가 쓰는 파일은 다른 편집자가 그대로 다시 저장할 수 있다.
    assert save(boss, page_id, [image(foreign)]).status_code == 200
    assert save(client, page_id, [image(foreign)]).status_code == 200


def test_preview_shows_draft_with_noindex(boss: Any, anon: Any) -> None:
    page_id = publish_new(boss, "pv")
    picture = asset(5)
    blocks = [
        text(f'<p>new</p><img src="/api/v1/public/files/{picture.id}/5.jpg">'),
        {"type": "image", "config": {"asset_id": str(picture.id), "ratio": "1:1", "width": "wide"}},
        {
            "type": "hero",
            "config": {
                "title": "예정",
                "align": "left",
                "height": "sm",
                "overlay": "none",
                "starts_at": "2999-01-01T00:00:00+09:00",
            },
        },
    ]
    assert save(boss, page_id, blocks).status_code == 200
    preview = boss.get(f"{ADMIN}/pages/{page_id}/preview")
    assert preview["X-Robots-Tag"] == "noindex"
    assert f"/api/v1/admin/media/{picture.id}/download" in preview.json()["blocks"][0]["config"]["html"]
    assert boss.get(f"{ADMIN}/pages?status=%00").status_code == 400
    assert preview.json()["blocks"][2]["data"]["outside_window"] is True
    assert preview.json()["blocks"][1]["data"]["assets"][str(picture.id)]["url"].startswith("/api/v1/admin/media/")
    assert public_html(anon, "pv") == ["<p>pv</p>"]

    assert act(boss, page_id, "publish").status_code == 200
    published = anon.get(f"{PUBLIC}/pages/pv").json()
    assert [b["type"] for b in published["blocks"]] == ["text", "image"]
    assert published["blocks"][1]["data"]["assets"][str(picture.id)]["url"].startswith("/api/v1/public/files/")
    assert published["seo"]["canonical"].endswith("/t/pv")


def test_restricted_page_is_404_publicly(boss: Any, anon: Any) -> None:
    publish_new(boss, "closed", access="restricted")
    assert anon.get(f"{PUBLIC}/pages/closed").status_code == 404
    # 로그인 세션이 있어도 공개 API 결과는 같다.
    assert boss.get(f"{PUBLIC}/pages/closed").status_code == 404


def test_soft_delete_and_in_use(boss: Any, anon: Any) -> None:
    linked, home, free = publish_new(boss, "linked"), publish_new(boss, "home"), publish_new(boss, "free")
    assert boss.post(f"{ADMIN}/menus", {"label": "m", "target_type": "page", "page_id": linked}).status_code == 201
    patch = boss  # site.manage 가 없는 계정은 홈 지정 불가
    assert patch.patch(f"{ADMIN}/site/home", {"value": {"page_id": home}, "revision": 0}).status_code == 403
    from apps.cms.services import set_site_setting

    set_site_setting("home", {"page_id": home}, actor=Page.objects.get(pk=home).created_by)
    for page_id in (linked, home):
        response = boss.delete(f"{ADMIN}/pages/{page_id}")
        assert response.status_code == 409 and response.json()["error"]["code"] == "in_use"
    assert anon.get(f"{PUBLIC}/home").json()["id"] == home
    assert anon.get(f"{PUBLIC}/home").json()["seo"]["canonical"].endswith("/")
    assert boss.delete(f"{ADMIN}/pages/{free}").status_code == 204
    assert anon.get(f"{PUBLIC}/pages/free").status_code == 404
    assert boss.get(f"{ADMIN}/pages/{free}").status_code == 404
    # 삭제한 페이지의 slug 는 다시 쓸 수 있다(F6).
    assert boss.post(f"{ADMIN}/pages", {"title": "t", "slug": "free"}).status_code == 201


def test_bad_route_path_creates_nothing(boss: Any) -> None:
    publish_new(boss, "one")
    for path in ("/t/one", "/api/x", "/"):
        response = boss.post(f"{ADMIN}/pages", {"title": "t", "slug": "two", "path": path})
        assert response.status_code == 400, path
    assert not Page.objects.filter(slug="two").exists()


def test_admin_endpoints_reject_anonymous_and_non_staff(client_for: Any, make_user: Any, anon: Any) -> None:
    outsider = client_for(make_user("outsider", "sysadmin", staff=False))
    urls = [
        ("get", "site"), ("patch", "site/identity"), ("get", "theme"), ("patch", "theme"),
        ("get", "menus"), ("post", "menus"), ("post", "menus/reorder"), ("patch", "menus/1"),
        ("delete", "menus/1"), ("get", "block-types"), ("get", "pages"), ("post", "pages"),
        ("get", "pages/1"), ("patch", "pages/1"), ("delete", "pages/1"), ("put", "pages/1/draft"),
        ("delete", "pages/1/draft"), ("post", "pages/1/publish"), ("post", "pages/1/unpublish"),
        ("get", "pages/1/preview"), ("get", "pages/1/revisions"), ("get", "pages/1/revisions/1"),
        ("post", "pages/1/revisions/1/restore"),
    ]  # fmt: skip
    for method, url in urls:
        assert getattr(anon, method)(f"{ADMIN}/{url}").status_code == 401, (method, url)
        assert getattr(outsider, method)(f"{ADMIN}/{url}").status_code == 403, (method, url)
