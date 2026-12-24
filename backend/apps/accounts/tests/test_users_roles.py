"""계정·역할 API 와 권한 상승 방지 (계약 2.2)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import Role, User, UserRole
from apps.audit.models import AuditLog
from apps.boards.models import Board, BoardPermission
from apps.cms.models import Page, ResourcePermission
from apps.core.exceptions import ConflictError
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

USERS = "/api/v1/admin/users"
ROLES = "/api/v1/admin/roles"
NEW_PASSWORD = "Fresh-pass-5678!"


def _codes(user: User) -> list[str]:
    return sorted(Role.objects.filter(user_roles__user=user).values_list("code", flat=True))


@pytest.fixture
def admin(sysadmin: User, client_for: Callable[..., APIClient]) -> APIClient:
    return client_for(sysadmin)


@pytest.fixture
def limited(make_user: Callable[..., User]) -> User:
    """user.manage 만 가진 계정(다른 전역 권한 없음)."""
    Role.objects.create(code="user-admin", name="계정 담당", capabilities=["user.manage"])
    return make_user("limited", "user-admin")


@pytest.fixture
def limited_client(limited: User, client_for: Callable[..., APIClient]) -> APIClient:
    return client_for(limited)


def _new_user(**overrides: Any) -> dict[str, Any]:
    return {"username": "newbie", "display_name": "새 계정", "password": NEW_PASSWORD, "role_codes": [], **overrides}


def test_user_crud_flow(admin: APIClient) -> None:
    created = admin.post(USERS, _new_user(role_codes=["publisher"], is_superuser=True), format="json")
    assert created.status_code == 201
    body = created.json()
    assert body["is_superuser"] is False
    assert body["roles"] == [{"code": "publisher", "name": "게시 승인자"}]
    assert "password" not in created.content.decode().replace("must_change_password", "")

    listed = admin.get(f"{USERS}?q=newb").json()
    assert listed["count"] == 1
    assert "pbkdf2" not in str(listed)

    patched = admin.patch(f"{USERS}/{body['id']}", {"email": "a@example.com", "is_superuser": True}, format="json")
    assert patched.status_code == 200
    assert patched.json()["email"] == "a@example.com"
    assert patched.json()["is_superuser"] is False

    login = APIClient().post("/api/v1/admin/auth/login", {"username": "newbie", "password": NEW_PASSWORD})
    assert login.status_code == 200

    assert set(AuditLog.objects.values_list("action", flat=True)) >= {"user.create", "user.update"}
    assert NEW_PASSWORD not in str(list(AuditLog.objects.values()))


def test_user_create_validation(admin: APIClient) -> None:
    assert admin.post(USERS, _new_user(password="1234"), format="json").status_code == 400
    assert admin.post(USERS, _new_user(username="SYSADMIN"), format="json").status_code == 400
    unknown = admin.post(USERS, _new_user(role_codes=["nope"]), format="json")
    assert unknown.status_code == 400
    assert not User.objects.filter(username="newbie").exists()


def test_set_password(admin: APIClient, publisher: User, client_for: Callable[..., APIClient]) -> None:
    victim_session = client_for(publisher)
    assert victim_session.get("/api/v1/admin/auth/me").status_code == 200
    url = f"{USERS}/{publisher.pk}/set-password"
    assert admin.post(url, {"new_password": "123"}, format="json").status_code == 400
    assert admin.post(url, {"new_password": NEW_PASSWORD}, format="json").status_code == 204
    publisher.refresh_from_db()
    assert publisher.must_change_password is True
    assert publisher.check_password(NEW_PASSWORD)
    assert victim_session.get("/api/v1/admin/auth/me").status_code == 401
    assert NEW_PASSWORD not in str(list(AuditLog.objects.values()))


def test_cannot_set_own_password_without_old_one(admin: APIClient, sysadmin: User) -> None:
    response = admin.post(f"{USERS}/{sysadmin.pk}/set-password", {"new_password": NEW_PASSWORD}, format="json")
    assert response.status_code == 403
    sysadmin.refresh_from_db()
    assert sysadmin.check_password(PASSWORD)


def test_cannot_change_own_roles_or_active(admin: APIClient, sysadmin: User) -> None:
    url = f"{USERS}/{sysadmin.pk}"
    assert admin.patch(url, {"role_codes": ["sysadmin", "publisher"]}, format="json").status_code == 403
    assert admin.patch(url, {"role_codes": []}, format="json").status_code == 403
    assert admin.patch(url, {"is_active": False}, format="json").status_code == 403
    sysadmin.refresh_from_db()
    assert sysadmin.is_active
    assert _codes(sysadmin) == ["sysadmin"]
    unchanged = {"role_codes": ["sysadmin"], "is_active": True, "display_name": "관리"}
    assert admin.patch(url, unchanged, format="json").status_code == 200


def test_cannot_grant_role_with_capabilities_you_lack(limited_client: APIClient, make_user: Any) -> None:
    response = limited_client.post(USERS, _new_user(role_codes=["sysadmin"]), format="json")
    assert response.status_code == 403
    assert not User.objects.filter(username="newbie").exists()

    plain = make_user("plain")
    for code in ("publisher", "sysadmin"):
        assert limited_client.patch(f"{USERS}/{plain.pk}", {"role_codes": [code]}, format="json").status_code == 403
    assert _codes(plain) == []
    assert limited_client.patch(f"{USERS}/{plain.pk}", {"role_codes": ["user-admin"]}, format="json").status_code == 200


def test_cannot_take_over_more_privileged_account(limited_client: APIClient, sysadmin: User) -> None:
    reset = limited_client.post(f"{USERS}/{sysadmin.pk}/set-password", {"new_password": NEW_PASSWORD}, format="json")
    assert reset.status_code == 403
    for payload in ({"is_active": False}, {"role_codes": []}, {"email": "evil@example.com"}):
        assert limited_client.patch(f"{USERS}/{sysadmin.pk}", payload, format="json").status_code == 403
    sysadmin.refresh_from_db()
    assert sysadmin.is_active and sysadmin.check_password(PASSWORD) and sysadmin.email == ""


def test_non_superuser_cannot_edit_superuser(
    admin: APIClient, make_user: Any, client_for: Callable[..., APIClient]
) -> None:
    root = make_user("root", superuser=True)
    assert admin.patch(f"{USERS}/{root.pk}", {"is_active": False}, format="json").status_code == 403
    assert admin.patch(f"{USERS}/{root.pk}", {"display_name": "x"}, format="json").status_code == 403
    reset = admin.post(f"{USERS}/{root.pk}/set-password", {"new_password": NEW_PASSWORD}, format="json")
    assert reset.status_code == 403
    root.refresh_from_db()
    assert root.is_active and root.check_password(PASSWORD)

    other_root = make_user("root2", superuser=True)
    assert client_for(root).patch(f"{USERS}/{other_root.pk}", {"display_name": "y"}, format="json").status_code == 200


def test_last_admin_protected(admin: APIClient, make_user: Any, roles: Any) -> None:
    """유일한 user.manage 역할에서 그 권한을 빼면 관리자가 0명이 되므로 거부한다."""
    Role.objects.create(code="solo-admin", name="단독", capabilities=["user.manage"])
    solo = make_user("solo", "solo-admin")
    User.objects.filter(username="sysadmin").update(is_active=False)
    client = APIClient()
    client.force_login(solo)
    role = Role.objects.get(code="solo-admin")

    response = client.patch(f"{ROLES}/{role.pk}", {"capabilities": []}, format="json")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "last_admin"
    role.refresh_from_db()
    assert role.capabilities == ["user.manage"]


def test_last_admin_protected_for_system_calls(sysadmin: User) -> None:
    with pytest.raises(ConflictError) as error:
        services.update_user(actor=None, user=sysadmin, is_active=False)
    assert error.value.get_codes() == "last_admin"
    with pytest.raises(ConflictError):
        services.update_user(actor=None, user=sysadmin, role_codes=[])
    sysadmin.refresh_from_db()
    assert sysadmin.is_active and _codes(sysadmin) == ["sysadmin"]


def test_deactivation_kills_session(admin: APIClient, publisher: User, client_for: Callable[..., APIClient]) -> None:
    session = client_for(publisher)
    assert session.get("/api/v1/admin/auth/me").status_code == 200
    assert admin.patch(f"{USERS}/{publisher.pk}", {"is_active": False}, format="json").status_code == 200
    assert session.get("/api/v1/admin/auth/me").status_code == 401


def test_role_change_applies_immediately(
    admin: APIClient, publisher: User, client_for: Callable[..., APIClient]
) -> None:
    session = client_for(publisher)
    assert session.get("/api/v1/admin/audit").status_code == 200
    assert admin.patch(f"{USERS}/{publisher.pk}", {"role_codes": []}, format="json").status_code == 200
    assert session.get("/api/v1/admin/audit").status_code == 403


# --- 역할 ---------------------------------------------------------------------


@pytest.fixture
def board(db: Any) -> Board:
    return Board.objects.create(slug="youth", name="청년부")


@pytest.fixture
def page(db: Any) -> Page:
    return Page.objects.create(slug="youth-page", title="청년부 소개")


def test_role_crud_persists_grants(admin: APIClient, board: Board, page: Page) -> None:
    payload = {
        "code": "youth",
        "name": "청년부 편집",
        "board_permissions": [{"board_id": board.pk, "action": "post.edit", "scope": "own"}],
        "page_permissions": [{"page_id": page.pk, "action": "page.edit"}],
    }
    created = admin.post(ROLES, payload, format="json")
    assert created.status_code == 201, created.content
    role_id = created.json()["id"]
    assert created.json()["board_permissions"] == payload["board_permissions"]
    assert created.json()["page_permissions"] == payload["page_permissions"]
    assert created.json()["is_system"] is False and created.json()["user_count"] == 0

    # 생략한 목록은 유지, 보낸 목록은 전체 교체
    renamed = admin.patch(f"{ROLES}/{role_id}", {"name": "청년"}, format="json")
    assert renamed.json()["board_permissions"] == payload["board_permissions"]
    replaced = admin.patch(
        f"{ROLES}/{role_id}",
        {"board_permissions": [{"board_id": board.pk, "action": "post.publish"}], "page_permissions": []},
        format="json",
    )
    assert replaced.json()["board_permissions"] == [{"board_id": board.pk, "action": "post.publish", "scope": "all"}]
    assert not ResourcePermission.objects.filter(role_id=role_id).exists()
    assert BoardPermission.objects.filter(role_id=role_id).count() == 1

    assert admin.delete(f"{ROLES}/{role_id}").status_code == 204
    assert not BoardPermission.objects.filter(role_id=role_id).exists()
    assert set(AuditLog.objects.values_list("action", flat=True)) >= {"role.create", "role.update", "role.delete"}


@pytest.mark.parametrize(
    "field",
    [
        {"capabilities": ["root.everything"]},
        {"board_permissions": [{"board_id": 999999, "action": "post.edit"}]},
        {"board_permissions": [{"board_id": 0, "action": "post.edit"}]},
        {"page_permissions": [{"page_id": 999999, "action": "page.edit"}]},
        {"page_permissions": [{"page_id": 1, "action": "post.edit"}]},
    ],
)
def test_role_validation(admin: APIClient, field: dict[str, Any]) -> None:
    response = admin.post(ROLES, {"code": "bad", "name": "bad", **field}, format="json")
    assert response.status_code == 400
    assert not Role.objects.filter(code="bad").exists()


def test_role_replace_rolls_back_on_error(admin: APIClient, board: Board) -> None:
    created = admin.post(
        ROLES,
        {"code": "r1", "name": "r1", "board_permissions": [{"board_id": board.pk, "action": "post.edit"}]},
        format="json",
    ).json()
    bad = {"name": "changed", "board_permissions": [{"board_id": board.pk, "action": "post.edit"}] * 2}
    assert admin.patch(f"{ROLES}/{created['id']}", bad, format="json").status_code == 400
    assert Role.objects.get(pk=created["id"]).name == "r1"
    assert BoardPermission.objects.filter(role_id=created["id"]).count() == 1


def test_role_delete_guards(admin: APIClient, make_user: Any, roles: Any) -> None:
    system = admin.delete(f"{ROLES}/{roles['publisher'].pk}")
    assert system.status_code == 409
    assert Role.objects.filter(code="publisher").exists()

    custom = Role.objects.create(code="custom", name="custom")
    make_user("holder", "custom")
    used = admin.delete(f"{ROLES}/{custom.pk}")
    assert used.status_code == 409
    assert used.json()["error"]["code"] == "in_use"
    assert UserRole.objects.filter(role=custom).exists()


def test_sysadmin_capabilities_immutable(admin: APIClient, roles: Any) -> None:
    url = f"{ROLES}/{roles['sysadmin'].pk}"
    assert admin.patch(url, {"capabilities": ["user.manage"]}, format="json").status_code == 403
    assert admin.patch(url, {"code": "renamed"}, format="json").status_code == 403
    same = {"capabilities": roles["sysadmin"].capabilities, "description": "설명"}
    assert admin.patch(url, same, format="json").status_code == 200


def test_cannot_put_capabilities_you_lack_into_role(
    limited_client: APIClient, limited: User, roles: Any, board: Board, page: Page
) -> None:
    assert (
        limited_client.post(ROLES, {"code": "x", "name": "x", "capabilities": ["ops.manage"]}, format="json")
    ).status_code == 403
    own_role = Role.objects.get(code="user-admin")
    escalate = {"capabilities": ["user.manage", "ops.manage"]}
    assert limited_client.patch(f"{ROLES}/{own_role.pk}", escalate, format="json").status_code == 403
    for grants in (
        {"board_permissions": [{"board_id": board.pk, "action": "post.publish"}]},
        {"page_permissions": [{"page_id": page.pk, "action": "page.publish"}]},
    ):
        assert limited_client.patch(f"{ROLES}/{own_role.pk}", grants, format="json").status_code == 403
        assert limited_client.post(ROLES, {"code": "y", "name": "y", **grants}, format="json").status_code == 403
    # 자신보다 권한이 큰 역할은 줄이거나 지우는 것도 할 수 없다.
    publisher_url = f"{ROLES}/{roles['publisher'].pk}"
    assert limited_client.patch(publisher_url, {"capabilities": []}, format="json").status_code == 403
    assert limited_client.delete(publisher_url).status_code == 403
    assert not Role.objects.filter(code__in=["x", "y"]).exists()
    assert not BoardPermission.objects.exists() and not ResourcePermission.objects.exists()


def test_board_scope_cannot_be_widened(make_user: Any, client_for: Callable[..., APIClient], board: Board) -> None:
    role = Role.objects.create(code="lead", name="lead", capabilities=["user.manage"])
    BoardPermission.objects.create(role=role, board=board, action="post.edit", scope="own")
    client = client_for(make_user("lead", "lead"))
    grant = {"board_id": board.pk, "action": "post.edit"}
    wide = {"code": "w", "name": "w", "board_permissions": [{**grant, "scope": "all"}]}
    assert client.post(ROLES, wide, format="json").status_code == 403
    narrow = {"code": "n", "name": "n", "board_permissions": [{**grant, "scope": "own"}]}
    assert client.post(ROLES, narrow, format="json").status_code == 201


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "users"),
        ("post", "users"),
        ("get", "users/1"),
        ("patch", "users/1"),
        ("post", "users/1/set-password"),
        ("get", "roles"),
        ("post", "roles"),
        ("get", "roles/1"),
        ("patch", "roles/1"),
        ("delete", "roles/1"),
    ],
)
def test_admin_endpoints_require_user_manage(
    method: str,
    path: str,
    anon: APIClient,
    manager: User,
    publisher: User,
    make_user: Any,
    client_for: Callable[..., APIClient],
) -> None:
    url = f"/api/v1/admin/{path}"
    assert getattr(anon, method)(url).status_code == 401
    nonstaff = make_user("nonstaff", "sysadmin", staff=False)
    for user in (manager, publisher, nonstaff):
        assert getattr(client_for(user), method)(url).status_code == 403


def test_capabilities_endpoint(
    anon: APIClient, dept_editor: User, make_user: Any, client_for: Callable[..., APIClient]
) -> None:
    url = "/api/v1/admin/capabilities"
    assert anon.get(url).status_code == 401
    assert client_for(make_user("nonstaff", staff=False)).get(url).status_code == 403
    body = client_for(dept_editor).get(url).json()
    assert {"code": "user.manage", "label": "계정·역할·권한 관리"} in body["capabilities"]
    assert [a["code"] for a in body["board_actions"]] == ["post.edit", "post.publish"]
    assert [a["code"] for a in body["page_actions"]] == ["page.edit", "page.publish"]
