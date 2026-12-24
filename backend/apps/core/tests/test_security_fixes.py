"""적대적 리뷰에서 확인된 결함(F1~F11)의 회귀 테스트. 상태는 모두 API 로 만든다."""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from django.contrib.sessions.models import Session
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import Role, User, UserRole
from apps.audit.models import AuditLog
from apps.cms.models import Page
from apps.core.checks import check_trusted_proxy
from apps.core.middleware import SESSION_REFRESH_KEY
from apps.core.net import client_ip
from apps.seo.models import UrlRoute
from apps.seo.services import save_seo_metadata
from config.urls import django_admin_patterns
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

A = "/api/v1/admin"
P = "/api/v1/public"
WRONG = "wrong-pass"

ClientFor = Callable[..., APIClient]
MakeUser = Callable[..., User]


# --- 도우미 ------------------------------------------------------------------


def png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 3), (1, 2, 3)).save(buffer, format="PNG")
    return buffer.getvalue()


def pdf() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 3), (4, 5, 6)).save(buffer, format="PDF")
    return buffer.getvalue()


def upload(
    client: APIClient, name: str = "a.png", data: bytes | None = None, mime: str = "image/png"
) -> dict[str, Any]:
    response = client.post(
        f"{A}/media", {"file": SimpleUploadedFile(name, data or png(), content_type=mime)}, format="multipart"
    )
    assert response.status_code == 201, response.content
    return response.json()


def make_board(client: APIClient, slug: str = "notice", **extra: Any) -> dict[str, Any]:
    body = {"slug": slug, "name": slug, "type": "general", "path": f"/news/{slug}", "access": "public", **extra}
    response = client.post(f"{A}/boards", body)
    assert response.status_code == 201, response.json()
    return response.json()


def lock_of(client: APIClient, kind: str, pk: int) -> int:
    response = client.get(f"{A}/{kind}/{pk}")
    assert response.status_code == 200, response.json()
    return response.json()["lock_version"]


def publish(client: APIClient, kind: str, pk: int) -> Any:
    return client.post(f"{A}/{kind}/{pk}/publish", {"lock_version": lock_of(client, kind, pk)})


def published_post(client: APIClient, board: dict[str, Any], **extra: Any) -> int:
    response = client.post(f"{A}/posts", {"board_id": board["id"], "title": "글", **extra})
    assert response.status_code == 201, response.json()
    post_id = response.json()["id"]
    assert publish(client, "posts", post_id).status_code == 200
    return post_id


def published_page(client: APIClient, slug: str = "about", **extra: Any) -> int:
    response = client.post(f"{A}/pages", {"title": "소개", "slug": slug, "path": f"/{slug}", **extra})
    assert response.status_code == 201, response.json()
    page_id = response.json()["id"]
    saved = client.put(
        f"{A}/pages/{page_id}/draft", {"title": "소개", "blocks": [], "lock_version": response.json()["lock_version"]}
    )
    assert saved.status_code == 200, saved.json()
    assert publish(client, "pages", page_id).status_code == 200
    return page_id


@pytest.fixture
def chief(client_for: ClientFor, editor_publisher: User) -> APIClient:
    return client_for(editor_publisher)


@pytest.fixture
def role_client(client_for: ClientFor, make_user: MakeUser) -> Callable[..., APIClient]:
    def _make(code: str, capabilities: list[str]) -> APIClient:
        role = Role.objects.create(code=code, name=code, capabilities=capabilities)
        user = make_user(code)
        UserRole.objects.create(user=user, role=role)
        return client_for(user)

    return _make


# --- F1: SEO·사이트 설정의 이미지 참조는 게시 우회로가 아니다 ----------------------


def _restricted_photo(chief: APIClient) -> dict[str, Any]:
    board = make_board(chief, slug="yoram", access="restricted")
    photo = upload(chief, "member.png")
    published_post(chief, board, attachments=[{"asset_id": photo["id"], "role": "image"}])
    return photo


def test_seo_only_account_cannot_expose_restricted_image(
    chief: APIClient, role_client: Callable[..., APIClient], anon: APIClient
) -> None:
    photo = _restricted_photo(chief)
    page_id = published_page(chief)
    seo = role_client("seo-only", ["seo.manage"])
    response = seo.put(f"{A}/seo/page/{page_id}", {"og_asset_id": photo["id"]})
    assert response.status_code == 400
    assert "og_asset_id" in response.json()["error"]["fields"]
    assert anon.get(photo["url"]).status_code == 404


@pytest.mark.parametrize("kind", ["page", "post", "board"])
def test_content_manager_cannot_set_og_image_without_publish(
    chief: APIClient, client_for: ClientFor, manager: User, anon: APIClient, kind: str
) -> None:
    board = make_board(chief)
    targets = {"page": published_page(chief), "post": published_post(chief, board), "board": board["id"]}
    secret = upload(chief, "draft-only.png")
    response = client_for(manager).put(f"{A}/seo/{kind}/{targets[kind]}", {"og_asset_id": secret["id"]})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert "게시 권한" in response.json()["error"]["message"]
    assert anon.get(secret["url"]).status_code == 404


def test_publisher_sets_og_image_and_seo_only_keeps_or_clears_it(
    chief: APIClient, role_client: Callable[..., APIClient], anon: APIClient
) -> None:
    page_id = published_page(chief)
    image = upload(chief)
    assert chief.put(f"{A}/seo/page/{page_id}", {"og_asset_id": image["id"]}).status_code == 200
    assert anon.get(image["url"]).status_code == 200

    seo = role_client("seo-only", ["seo.manage"])
    kept = seo.put(f"{A}/seo/page/{page_id}", {"title": "새 제목", "og_asset_id": image["id"]})
    assert kept.status_code == 200, kept.json()
    assert seo.put(f"{A}/seo/page/{page_id}", {"og_asset_id": None}).status_code == 200
    assert anon.get(image["url"]).status_code == 404


def test_save_seo_metadata_requires_actor_to_change_image(chief: APIClient) -> None:
    page = Page.objects.get(pk=published_page(chief))
    image = upload(chief)
    with pytest.raises(ValueError, match="actor"):
        save_seo_metadata(page, {"og_asset_id": image["id"]})
    save_seo_metadata(page, {"title": "actor 없이도 다른 항목은 저장된다"})


@pytest.mark.parametrize(("key", "field"), [("identity", "logo_asset_id"), ("seo", "og_asset_id")])
def test_site_setting_rejects_invisible_asset(
    chief: APIClient,
    client_for: ClientFor,
    sysadmin: User,
    role_client: Callable[..., APIClient],
    anon: APIClient,
    key: str,
    field: str,
) -> None:
    secret = upload(chief, "secret.png")
    site_only = role_client("site-only", ["site.manage"])

    def patch(client: APIClient, value: dict[str, Any]) -> Any:
        revision = client.get(f"{A}/site").json()["settings"][key]["revision"]
        return client.patch(f"{A}/site/{key}", {"value": value, "revision": revision})

    denied = patch(site_only, {field: secret["id"]})
    assert denied.status_code == 400
    assert field in denied.json()["error"]["fields"]
    assert anon.get(secret["url"]).status_code == 404

    assert patch(client_for(sysadmin), {field: secret["id"]}).status_code == 200
    assert anon.get(secret["url"]).status_code == 200
    # 이미 들어 있는 값은 그대로 두고 다른 항목을 고칠 수 있다.
    assert patch(site_only, {field: secret["id"]}).status_code == 200


# --- F2: 세션 ----------------------------------------------------------------


@pytest.mark.parametrize("url", ["/api/v1/health", f"{P}/site"])
def test_bogus_session_cookie_creates_nothing(url: str) -> None:
    client = APIClient()
    client.cookies["sessionid"] = "a" * 32
    response = client.get(url)
    assert response.status_code == 200
    assert not response.cookies
    assert Session.objects.count() == 0


def test_public_file_never_sets_cookie(chief: APIClient, anon: APIClient) -> None:
    board = make_board(chief)
    image = upload(chief)
    published_post(chief, board, attachments=[{"asset_id": image["id"], "role": "file"}])
    staff = APIClient()
    login = staff.post(f"{A}/auth/login", {"username": "chief", "password": PASSWORD})
    assert login.status_code == 200
    response = staff.get(image["url"])
    assert response.status_code == 200
    assert not response.cookies


def test_admin_session_expiry_slides_at_most_every_five_minutes(sysadmin: User) -> None:
    client = APIClient()
    assert client.post(f"{A}/auth/login", {"username": "sysadmin", "password": PASSWORD}).status_code == 200
    assert client.get(f"{A}/auth/me").status_code == 200
    assert "sessionid" not in client.get(f"{A}/auth/me").cookies

    session = client.session
    session[SESSION_REFRESH_KEY] = 0
    session.save()
    soon = timezone.now() + timedelta(minutes=1)
    Session.objects.filter(pk=session.session_key).update(expire_date=soon)

    refreshed = client.get(f"{A}/auth/me")
    assert refreshed.status_code == 200
    assert "sessionid" in refreshed.cookies
    assert Session.objects.get(pk=session.session_key).expire_date > soon + timedelta(hours=7)


# --- F3: 클라이언트 IP --------------------------------------------------------


def _login(client: APIClient, username: str, password: str = WRONG, **extra: Any) -> Any:
    return client.post(f"{A}/auth/login", {"username": username, "password": password}, format="json", **extra)


@pytest.mark.parametrize("proxies", [0, 1])
def test_garbage_forwarded_for_does_not_500(settings: Any, sysadmin: User, proxies: int) -> None:
    settings.NUM_PROXIES = proxies
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": proxies}
    client = APIClient()
    assert _login(client, "sysadmin", HTTP_X_FORWARDED_FOR="not-an-ip").status_code == 400
    assert _login(client, "sysadmin", PASSWORD, HTTP_X_FORWARDED_FOR="unknown").status_code == 200
    assert set(AuditLog.objects.values_list("ip_address", flat=True)) == {"127.0.0.1"}


def test_rotating_forwarded_for_does_not_bypass_ip_throttle(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "login", "3/min")
    client = APIClient()
    codes = [_login(client, f"user{i}", HTTP_X_FORWARDED_FOR=f"203.0.113.{i}").status_code for i in range(5)]
    assert codes == [400, 400, 400, 429, 429]


def test_one_proxy_uses_last_entry_only(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    settings.NUM_PROXIES = 1
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "login", "3/min")
    client = APIClient()
    codes = [_login(client, f"user{i}", HTTP_X_FORWARDED_FOR=f"10.9.9.{i}, 198.51.100.7").status_code for i in range(4)]
    assert codes == [400, 400, 400, 429]
    assert set(AuditLog.objects.values_list("ip_address", flat=True)) == {"198.51.100.7"}


@pytest.mark.parametrize(
    ("proxies", "forwarded", "remote", "expected"),
    [
        (0, "1.2.3.4", "10.0.0.1", "10.0.0.1"),
        (1, "1.2.3.4, 5.6.7.8", "10.0.0.1", "5.6.7.8"),
        (2, "1.2.3.4, 5.6.7.8", "10.0.0.1", "1.2.3.4"),
        (1, "1.2.3.4, ", "10.0.0.1", "10.0.0.1"),
        (1, "fe80::1%eth0", "10.0.0.1", "10.0.0.1"),
        (1, "junk", "also junk", None),
    ],
)
def test_client_ip_always_valid_or_none(
    settings: Any, proxies: int, forwarded: str, remote: str, expected: str | None
) -> None:
    settings.NUM_PROXIES = proxies
    request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR=forwarded, REMOTE_ADDR=remote)
    assert client_ip(request) == expected


def test_prod_without_proxy_warns(settings: Any) -> None:
    settings.ENVIRONMENT = "prod"
    settings.NUM_PROXIES = 0
    assert [w.id for w in check_trusted_proxy(None)] == ["core.W001"]
    settings.NUM_PROXIES = 1
    assert check_trusted_proxy(None) == []


# --- F4: /django-admin/ ------------------------------------------------------


def test_django_admin_url_is_mounted_only_when_enabled() -> None:
    assert django_admin_patterns(False) == []
    assert [str(p.pattern) for p in django_admin_patterns(True)] == ["django-admin/"]


def test_django_admin_is_superuser_only(manager: User, sysadmin: User, make_user: MakeUser) -> None:
    make_user("owner", superuser=True)

    def login(client: Client, username: str) -> Any:
        body = {"username": username, "password": PASSWORD, "next": "/django-admin/"}
        return client.post("/django-admin/login/", body)

    staff = Client()
    assert login(staff, "manager").status_code == 200  # 폼 오류로 다시 표시
    assert "_auth_user_id" not in staff.session
    assert staff.get(f"{A}/auth/me").status_code == 401
    staff.force_login(manager)
    assert staff.get("/django-admin/").status_code == 302

    # sysadmin 역할이어도 superuser 가 아니면 못 들어온다.
    assert login(Client(), "sysadmin").status_code == 200

    root = Client()
    assert login(root, "owner").status_code == 302
    assert root.get("/django-admin/").status_code == 200


# --- F5: 게시판 공개 전환 ------------------------------------------------------


def test_opening_a_board_needs_publish_authority(
    chief: APIClient, client_for: ClientFor, manager: User, sysadmin: User, anon: APIClient
) -> None:
    board = make_board(chief, slug="counsel", access="restricted")
    published_post(chief, board)
    mgr = client_for(manager)
    url = f"{A}/boards/{board['id']}"

    assert mgr.get(url).json()["can_change_access"] is False
    assert [b["can_change_access"] for b in mgr.get(f"{A}/boards").json()] == [False]
    denied = mgr.patch(url, {"access": "public"})
    assert denied.status_code == 403
    assert "게시 권한" in denied.json()["error"]["message"]
    assert anon.get(f"{P}/boards/counsel").status_code == 404

    created = mgr.post(f"{A}/boards", {"slug": "x", "name": "x", "type": "general", "access": "public"})
    assert created.status_code == 403
    # 닫는 방향은 board.manage 만으로 되지만, 다시 여는 것은 안 된다.
    assert mgr.patch(url, {"status": "hidden"}).status_code == 200
    assert mgr.patch(url, {"status": "active"}).status_code == 403

    root = client_for(sysadmin)
    assert root.get(url).json()["can_change_access"] is True
    assert root.patch(url, {"status": "active", "access": "public"}).status_code == 200
    assert anon.get(f"{P}/boards/counsel").status_code == 200


# --- F6: 페이지 삭제는 주소·slug 를 비운다 --------------------------------------


@pytest.mark.parametrize("slug", ["greeting", "g" * 80])
def test_deleted_page_frees_path_and_slug(client_for: ClientFor, sysadmin: User, anon: APIClient, slug: str) -> None:
    root = client_for(sysadmin)
    page_id = published_page(root, slug, path="/about/greeting")
    assert root.put(f"{A}/routes/target/page/{page_id}", {"path": "/about/hello"}).status_code == 200
    assert root.delete(f"{A}/pages/{page_id}").status_code == 204

    assert not UrlRoute.objects.filter(page_id=page_id).exists()
    for path in ("/about/greeting", "/about/hello"):
        assert anon.get(f"{P}/resolve", {"path": path}).json()["kind"] == "not_found"
    assert anon.get(f"{P}/pages/{slug}").status_code == 404
    assert anon.get(f"{P}/sitemap").json()["urls"] == []
    assert anon.get(f"{P}/menus").status_code == 200
    entry = AuditLog.objects.get(action="page.delete")
    assert entry.summary["slug"] == slug
    assert entry.summary["paths"] == ["/about/greeting", "/about/hello"]

    again = published_page(root, slug, path="/about/greeting")
    assert again != page_id
    assert anon.get(f"{P}/resolve", {"path": "/about/greeting"}).json()["kind"] == "page"


# --- F7: 페이지 설정 권한 ------------------------------------------------------


def test_page_settings_permissions(client_for: ClientFor, sysadmin: User, publisher: User, manager: User) -> None:
    root = client_for(sysadmin)
    page_id = root.post(f"{A}/pages", {"title": "요람", "slug": "yoram", "access": "restricted"}).json()["id"]
    pub, mgr = client_for(publisher), client_for(manager)

    def patch(client: APIClient, **data: Any) -> int:
        lock = lock_of(root, "pages", page_id)
        return client.patch(f"{A}/pages/{page_id}", {**data, "lock_version": lock}).status_code

    assert patch(mgr, access="public") == 403
    assert patch(pub, title="게시 담당이 바꿈") == 403  # 첫 게시 전 이름은 편집 권한
    assert patch(mgr, title="편집 담당이 바꿈") == 200
    assert patch(pub, access="public") == 200
    assert publish(pub, "pages", page_id).status_code == 200
    assert patch(mgr, slug="yoram2") == 403
    assert patch(pub, slug="yoram2") == 200


# --- F8: 서로게이트 문자 -------------------------------------------------------


@pytest.mark.parametrize(
    "fragment",
    [
        '"metadata": {"sermon": {"preacher": "\\ud800"}}',
        '"metadata": {"sermon": {"\\ud800": "x"}}',
        '"metadata": {"\\ud800": 1}',
        '"body": "\\ud800"',
        '"attachments": [{"asset_id": "\\ud800"}]',
    ],
)
def test_surrogates_in_post_input_are_400(chief: APIClient, fragment: str) -> None:
    board = make_board(chief, slug="sermon", type="video")
    body = f'{{"board_id": {board["id"]}, "title": "t", {fragment}}}'
    response = chief.post(f"{A}/posts", data=body, content_type="application/json")
    assert response.status_code == 400, response.content
    json.loads(response.content)


def test_surrogate_in_board_settings_is_400(chief: APIClient) -> None:
    board = make_board(chief)
    response = chief.patch(
        f"{A}/boards/{board['id']}", data='{"settings": {"\\ud800": 1}}', content_type="application/json"
    )
    assert response.status_code == 400, response.content


# --- F9·F10: 공개 파일 ---------------------------------------------------------


def test_public_file_headers_and_url_forms(chief: APIClient, anon: APIClient) -> None:
    board = make_board(chief)
    image = upload(chief)
    document = upload(chief, "doc.pdf", pdf(), "application/pdf")
    published_post(
        chief,
        board,
        attachments=[{"asset_id": image["id"], "role": "file"}, {"asset_id": document["id"], "role": "file"}],
    )
    assert anon.get(image["url"])["Content-Security-Policy"] == "default-src 'none'; sandbox"
    inline_pdf = anon.get(document["url"])
    assert inline_pdf["Content-Security-Policy"] == "default-src 'none'"
    assert inline_pdf["Content-Disposition"].startswith("inline")
    assert inline_pdf["X-Content-Type-Options"] == "nosniff"
    for suffix in ("", "/", "/a.png"):
        assert anon.get(f"{P}/files/{image['id']}{suffix}").status_code == 200, suffix


# --- F11: 감사 IP·비밀번호 변경 강제 --------------------------------------------


def test_service_level_audit_records_caller_ip(chief: APIClient, editor_publisher: User) -> None:
    board = make_board(chief)
    post_id = chief.post(f"{A}/posts", {"board_id": board["id"], "title": "t"}).json()["id"]
    body = {"lock_version": lock_of(chief, "posts", post_id)}
    response = chief.post(
        f"{A}/posts/{post_id}/publish", body, REMOTE_ADDR="203.0.113.9", HTTP_X_REQUEST_ID="trace-publish-1"
    )
    assert response.status_code == 200
    entry = AuditLog.objects.get(action="post.publish")
    assert (entry.ip_address, entry.request_id, entry.actor) == ("203.0.113.9", "trace-publish-1", editor_publisher)


def test_temporary_password_blocks_admin_api_until_changed(
    client_for: ClientFor, sysadmin: User, editor_publisher: User
) -> None:
    temporary, fresh = "Temp-pass-4321!", "Fresh-pass-8765!"
    reset = client_for(sysadmin).post(f"{A}/users/{editor_publisher.pk}/set-password", {"new_password": temporary})
    assert reset.status_code == 204

    client = APIClient()
    assert client.post(f"{A}/auth/login", {"username": "chief", "password": temporary}).status_code == 200
    # 기본 permission, require() permission, 조합 permission 모두 막힌다.
    for url in ("dashboard", "boards", "pages", "media", "site", "seo/check"):
        blocked = client.get(f"{A}/{url}")
        assert blocked.status_code == 403, url
        assert blocked.json()["error"]["code"] == "password_change_required", url
        assert blocked.json()["error"]["message"] == "비밀번호를 먼저 변경해 주세요."
    assert client.get(f"{A}/auth/me").status_code == 200
    assert client.get(f"{A}/auth/csrf").status_code == 200
    changed = client.post(f"{A}/auth/password", {"old_password": temporary, "new_password": fresh})
    assert changed.status_code == 204
    assert client.get(f"{A}/dashboard").status_code == 200
    assert client.post(f"{A}/auth/logout").status_code == 204
