"""감사 기록 조회 (계약 2.3)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

URL = "/api/v1/admin/audit"


def test_list_and_filters(sysadmin: User, client_for: Callable[..., APIClient]) -> None:
    client = client_for(sysadmin)
    created = client.post(
        "/api/v1/admin/users", {"username": "u1", "password": "Fresh-pass-5678!"}, format="json"
    ).json()
    client.post("/api/v1/admin/roles", {"code": "r1", "name": "r1"}, format="json")

    body = client.get(URL).json()
    assert body["count"] == 2 and body["page"] == 1
    first = body["results"][0]
    assert first["action"] == "role.create"
    assert first["actor"] == {"id": sysadmin.pk, "name": "sysadmin"}
    assert first["request_id"]
    assert "ip_address" not in first

    today = timezone.localdate().isoformat()
    for query, count in [
        ("action=user.create", 1),
        ("resource_type=user", 1),
        (f"resource_type=user&resource_id={created['id']}", 1),
        (f"actor={sysadmin.pk}", 2),
        ("actor=999999", 0),
        (f"date_from={today}&date_to={today}", 2),
        ("date_to=2000-01-01", 0),
        ("date_from=2999-01-01", 0),
        ("action=&actor=", 2),
        ("action=%00", None),
    ]:
        response = client.get(f"{URL}?{query}")
        if count is None:
            assert response.status_code == 400
        else:
            assert response.json()["count"] == count, query
    assert client.get(f"{URL}?actor=abc").status_code == 400
    assert client.get(f"{URL}?date_from=yesterday").status_code == 400


def test_read_only(sysadmin: User, client_for: Callable[..., APIClient]) -> None:
    client = client_for(sysadmin)
    for method in ("post", "put", "patch", "delete"):
        assert getattr(client, method)(URL).status_code == 405


def test_requires_audit_view(
    anon: APIClient,
    manager: User,
    publisher: User,
    dept_editor: User,
    make_user: Any,
    client_for: Callable[..., APIClient],
) -> None:
    assert anon.get(URL).status_code == 401
    assert client_for(manager).get(URL).status_code == 403
    assert client_for(dept_editor).get(URL).status_code == 403
    assert client_for(make_user("nonstaff", "publisher", staff=False)).get(URL).status_code == 403
    assert client_for(publisher).get(URL).status_code == 200


def test_actor_choices(
    sysadmin: User, dept_editor: User, client_for: Callable[..., APIClient], make_user: Callable[..., User]
) -> None:
    quiet = make_user("quiet", "sysadmin")
    client_for(sysadmin).post("/api/v1/admin/roles", {"code": "r1", "name": "r1"}, format="json")
    assert client_for(dept_editor).get(f"{URL}/actors").status_code == 403
    actors = client_for(quiet).get(f"{URL}/actors").json()
    assert actors == [{"id": sysadmin.pk, "name": "sysadmin", "username": "sysadmin"}]
