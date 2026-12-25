"""인증 API (계약 2.1)."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.boards.models import Board, BoardPermission
from apps.cms.models import Page, ResourcePermission
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

AUTH = "/api/v1/admin/auth"


def _csrf_client() -> tuple[APIClient, str]:
    client = APIClient(enforce_csrf_checks=True)
    response = client.get(f"{AUTH}/csrf")
    assert response.status_code == 200
    assert "csrftoken" in response.cookies
    return client, response.json()["csrfToken"]


def _login(client: APIClient, username: str, password: str = PASSWORD, **extra: Any) -> Any:
    return client.post(f"{AUTH}/login", {"username": username, "password": password}, format="json", **extra)


def test_login_requires_csrf(sysadmin: User) -> None:
    client = APIClient(enforce_csrf_checks=True)
    response = _login(client, "sysadmin")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert "_auth_user_id" not in client.session

    client, token = _csrf_client()
    response = _login(client, "sysadmin", HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "sysadmin"
    assert "user.manage" in body["capabilities"]
    assert body["roles"] == [{"code": "sysadmin", "name": "시스템 관리자"}]
    assert "password" not in body
    assert AuditLog.objects.filter(action="auth.login", actor=sysadmin).count() == 1


def test_authenticated_writes_require_csrf(sysadmin: User) -> None:
    client, token = _csrf_client()
    assert _login(client, "sysadmin", HTTP_X_CSRFTOKEN=token).status_code == 200
    assert client.post(f"{AUTH}/logout").status_code == 403
    payload = {"old_password": PASSWORD, "new_password": "Another-pass-9876!"}
    assert client.post(f"{AUTH}/password", payload, format="json").status_code == 403
    # 로그인하면 CSRF 토큰이 회전하므로 새 쿠키 값을 쓴다.
    fresh = client.cookies["csrftoken"].value
    assert client.post(f"{AUTH}/logout", HTTP_X_CSRFTOKEN=fresh).status_code == 204


def test_login_failures_are_identical(sysadmin: User, make_user: Any) -> None:
    make_user("inactive", "sysadmin")
    User.objects.filter(username="inactive").update(is_active=False)
    make_user("nonstaff", staff=False)

    attempts = [
        ("sysadmin", "wrong-password-xyz"),
        ("nobody", PASSWORD),
        ("inactive", PASSWORD),
        ("nonstaff", PASSWORD),
    ]
    bodies = []
    for username, password in attempts:
        client = APIClient()
        response = _login(client, username, password, HTTP_X_REQUEST_ID="fixed-request-id")
        assert response.status_code == 400
        assert "_auth_user_id" not in client.session
        bodies.append(response.content)
    assert len(set(bodies)) == 1
    assert b'"code":"invalid_credentials"' in bodies[0]

    failed = AuditLog.objects.filter(action="auth.login_failed")
    assert sorted(entry.summary["username"] for entry in failed) == ["inactive", "nobody", "nonstaff", "sysadmin"]
    dumped = str(list(AuditLog.objects.values()))
    assert PASSWORD not in dumped
    assert "wrong-password-xyz" not in dumped


def test_login_throttled_by_ip(monkeypatch: pytest.MonkeyPatch, sysadmin: User) -> None:
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "login", "3/min")
    client = APIClient()
    for index in range(3):
        assert _login(client, f"user{index}", "bad").status_code == 400
    response = _login(client, "sysadmin")
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "throttled"


def test_login_throttle_not_bypassed_by_forwarded_for(monkeypatch: pytest.MonkeyPatch, sysadmin: User) -> None:
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "login", "3/min")
    client = APIClient()
    for index in range(3):
        assert _login(client, "sysadmin", "bad", HTTP_X_FORWARDED_FOR=f"10.0.0.{index}").status_code == 400
    assert _login(client, "SysAdmin", HTTP_X_FORWARDED_FOR="10.0.0.99").status_code == 429


@pytest.fixture
def behind_proxy(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """운영처럼 앞단 프록시가 알려 준 주소로 방문자를 구분한다. 한 곳의 한도는 분당 3회."""
    settings.NUM_PROXIES = 1
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "login", "3/min")


def test_one_attacker_cannot_lock_the_owner_out(behind_proxy: None, sysadmin: User) -> None:
    client = APIClient()
    codes = [_login(client, "sysadmin", "bad", HTTP_X_FORWARDED_FOR="203.0.113.5").status_code for _ in range(30)]
    assert codes == [400] * 3 + [429] * 27
    assert _login(client, "sysadmin", HTTP_X_FORWARDED_FOR="203.0.113.9").status_code == 200


def test_guessing_one_account_from_many_places_is_stopped(behind_proxy: None, sysadmin: User) -> None:
    client = APIClient()
    codes = [_login(client, "sysadmin", "bad", HTTP_X_FORWARDED_FOR=f"203.0.113.{i}").status_code for i in range(17)]
    assert codes == [400] * 15 + [429] * 2
    # 맞는 비밀번호라도, 대소문자를 바꿔도 잠시 기다려야 한다. 다른 계정은 상관없다.
    assert _login(client, "SysAdmin", HTTP_X_FORWARDED_FOR="198.51.100.1").status_code == 429
    assert _login(client, "someone", "bad", HTTP_X_FORWARDED_FOR="198.51.100.2").status_code == 400


def test_logout_invalidates_session(sysadmin: User) -> None:
    client = APIClient()
    assert _login(client, "sysadmin").status_code == 200
    old_key = client.cookies["sessionid"].value
    assert client.get(f"{AUTH}/me").status_code == 200
    assert client.post(f"{AUTH}/logout").status_code == 204
    assert client.get(f"{AUTH}/me").status_code == 401

    replay = APIClient()
    replay.cookies["sessionid"] = old_key
    assert replay.get(f"{AUTH}/me").status_code == 401
    assert AuditLog.objects.filter(action="auth.logout", actor=sysadmin).exists()


def test_login_rotates_session_key(sysadmin: User) -> None:
    client = APIClient()
    session = client.session
    session["seed"] = 1
    session.save()
    before = session.session_key
    client.cookies["sessionid"] = before
    assert _login(client, "sysadmin").status_code == 200
    assert client.cookies["sessionid"].value != before


def test_password_change(sysadmin: User, client_for: Any) -> None:
    User.objects.filter(pk=sysadmin.pk).update(must_change_password=True)
    client = APIClient()
    assert _login(client, "sysadmin").status_code == 200
    other_session = APIClient()
    assert _login(other_session, "sysadmin").status_code == 200

    url = f"{AUTH}/password"
    bad = client.post(url, {"old_password": "nope", "new_password": "Another-pass-9876!"}, format="json")
    assert bad.status_code == 400
    assert "old_password" in bad.json()["error"]["fields"]
    weak = client.post(url, {"old_password": PASSWORD, "new_password": "1234"}, format="json")
    assert weak.status_code == 400
    assert "new_password" in weak.json()["error"]["fields"]

    ok = client.post(url, {"old_password": PASSWORD, "new_password": "Another-pass-9876!"}, format="json")
    assert ok.status_code == 204
    me = client.get(f"{AUTH}/me")
    assert me.status_code == 200
    assert me.json()["must_change_password"] is False
    assert other_session.get(f"{AUTH}/me").status_code == 401
    assert _login(APIClient(), "sysadmin").status_code == 400
    assert _login(APIClient(), "sysadmin", "Another-pass-9876!").status_code == 200

    entry = AuditLog.objects.get(action="auth.password_changed")
    assert "Another-pass-9876!" not in str(entry.summary)


def test_me_lists_grants(dept_editor: User, client_for: Any, roles: Any) -> None:
    role = roles["dept-editor"]
    board = Board.objects.create(slug="youth", name="청년부")
    page = Page.objects.create(slug="youth-page", title="청년부 소개")
    BoardPermission.objects.create(role=role, board=board, action="post.edit", scope="own")
    ResourcePermission.objects.create(role=role, page=page, action="page.edit")

    body = client_for(dept_editor).get(f"{AUTH}/me").json()
    assert body["capabilities"] == []
    assert body["board_grants"] == [{"board_id": board.pk, "action": "post.edit", "scope": "own"}]
    assert body["page_grants"] == [{"page_id": page.pk, "action": "page.edit"}]


@pytest.mark.parametrize(("method", "path"), [("get", "me"), ("post", "logout"), ("post", "password")])
def test_auth_endpoints_reject_anonymous_and_non_staff(
    method: str, path: str, anon: APIClient, make_user: Any, client_for: Any
) -> None:
    assert getattr(anon, method)(f"{AUTH}/{path}").status_code == 401
    outsider = make_user("outsider", staff=False)
    assert getattr(client_for(outsider), method)(f"{AUTH}/{path}").status_code == 403
