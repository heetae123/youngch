"""처음 설치: 기본 역할은 저절로 생기고, 첫 관리자는 명령으로 만든다."""

from __future__ import annotations

import re
from collections.abc import Callable
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from apps.accounts.defaults import DEFAULT_ROLES, ensure_default_roles
from apps.accounts.models import CAPABILITIES, Role, User
from apps.accounts.services import count_active_admins, update_role
from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db

A = "/api/v1/admin"


def test_migrate_creates_missing_roles_and_keeps_edits() -> None:
    assert set(Role.objects.values_list("code", flat=True)) == {spec["code"] for spec in DEFAULT_ROLES}
    assert not User.objects.exists()

    edited = Role.objects.get(code="content-manager")
    update_role(actor=None, role=edited, name="편집 담당", capabilities=["page.edit"])
    Role.objects.filter(code="publisher").delete()
    Role.objects.filter(code="sysadmin").update(capabilities=["user.manage"])  # 새 권한이 추가되기 전 상태
    call_command("migrate", verbosity=0)

    edited.refresh_from_db()
    assert (edited.name, edited.capabilities) == ("편집 담당", ["page.edit"])
    assert Role.objects.filter(code="publisher").exists()
    assert set(Role.objects.get(code="sysadmin").capabilities) == set(CAPABILITIES)
    assert ensure_default_roles().keys() == {spec["code"] for spec in DEFAULT_ROLES}


def test_first_admin_logs_in_and_must_change_password(client_for: Callable[..., APIClient]) -> None:
    out = StringIO()
    call_command("create_admin", "chief", "--name", "관리자", stdout=out)
    found = re.search(r"임시 비밀번호\s+(\S+)", out.getvalue())
    assert found is not None
    password = found.group(1)
    assert count_active_admins() == 1
    assert password not in str(list(AuditLog.objects.values_list("summary", flat=True)))

    client = client_for()
    login = client.post(f"{A}/auth/login", {"username": "chief", "password": password})
    assert login.status_code == 200 and login.json()["must_change_password"] is True
    assert client.get(f"{A}/users").json()["error"]["code"] == "password_change_required"
    changed = client.post(f"{A}/auth/password", {"old_password": password, "new_password": "Brand-new-7731"})
    assert changed.status_code == 204
    assert client.get(f"{A}/users").status_code == 200


@pytest.mark.parametrize("username", ["CHIEF", "공백 있음", ""])
def test_create_admin_refuses_bad_names(username: str) -> None:
    call_command("create_admin", "chief", stdout=StringIO())
    with pytest.raises(CommandError):
        call_command("create_admin", username, stdout=StringIO())
    assert User.objects.count() == 1


def test_new_account_must_replace_the_password_it_was_given(
    client_for: Callable[..., APIClient], sysadmin: User
) -> None:
    body = {"username": "newbie", "password": "Given-pass-5678!", "role_codes": ["content-manager"]}
    created = client_for(sysadmin).post(f"{A}/users", body)
    assert created.status_code == 201 and created.json()["must_change_password"] is True
    client = client_for()
    assert client.post(f"{A}/auth/login", {"username": "newbie", "password": body["password"]}).status_code == 200
    assert client.get(f"{A}/pages").json()["error"]["code"] == "password_change_required"
    # 같은 비밀번호를 다시 쓰면 바꾼 것이 아니다.
    same = {"old_password": body["password"], "new_password": body["password"]}
    assert client.post(f"{A}/auth/password", same).status_code == 400
    assert client.get(f"{A}/pages").status_code == 403
