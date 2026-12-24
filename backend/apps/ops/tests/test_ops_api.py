"""health/ready, 운영 API, 대시보드 (계약 2.4·2.12)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.boards.models import Board, BoardPermission, Post, PostRevision
from apps.cms.models import Page, PageRevision, ResourcePermission
from apps.media.models import MediaAsset
from apps.ops import services
from apps.ops.models import BackupCatalog
from apps.seo.models import UrlRoute

pytestmark = pytest.mark.django_db

DASHBOARD = "/api/v1/admin/dashboard"


def test_health_and_ready(anon: APIClient) -> None:
    assert anon.get("/api/v1/health").json() == {"status": "ok"}
    ready = anon.get("/api/v1/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}


@pytest.mark.parametrize("check", ["check_database", "check_storage"])
def test_ready_returns_503(monkeypatch: pytest.MonkeyPatch, anon: APIClient, check: str) -> None:
    monkeypatch.setattr(services, check, lambda: False)
    response = anon.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_ready_hides_cause(monkeypatch: pytest.MonkeyPatch, anon: APIClient, caplog: pytest.LogCaptureFixture) -> None:
    def boom() -> Any:
        raise RuntimeError("secret-host-10.0.0.5 refused")

    monkeypatch.setattr(services.connection, "cursor", boom)
    response = anon.get("/api/v1/ready")
    assert response.status_code == 503
    assert b"secret-host" not in response.content
    assert "DB 점검 실패" in caplog.text


@pytest.mark.parametrize("path", ["ops/status", "ops/backups"])
def test_ops_requires_capability(
    path: str,
    anon: APIClient,
    manager: User,
    publisher: User,
    dept_editor: User,
    make_user: Any,
    client_for: Callable[..., APIClient],
) -> None:
    url = f"/api/v1/admin/{path}"
    assert anon.get(url).status_code == 401
    nonstaff = make_user("nonstaff", "sysadmin", staff=False)
    for user in (manager, publisher, dept_editor, nonstaff):
        assert client_for(user).get(url).status_code == 403


def test_ops_status_and_backups(sysadmin: User, client_for: Callable[..., APIClient]) -> None:
    client = client_for(sysadmin)
    entry = BackupCatalog.objects.create(kind="media", path="media/x.tar.gz", size=10, sha256="a" * 64)
    body = client.get("/api/v1/admin/ops/status").json()
    assert body["environment"] == "dev"
    assert body["db_ok"] is True and body["storage_ok"] is True
    assert body["pending_migrations"] is False
    assert body["media"] == {"count": 0, "bytes": 0}
    assert body["last_backup"]["db"] is None
    assert body["last_backup"]["media"]["id"] == entry.pk
    listed = client.get("/api/v1/admin/ops/backups").json()
    assert listed["count"] == 1 and listed["results"][0]["verify_status"] == "pending"


# --- 대시보드 -----------------------------------------------------------------


def _post(board: Board, author: User | None, title: str, **kwargs: Any) -> Post:
    post = Post.objects.create(board=board, author=author, **kwargs)
    PostRevision.objects.create(post=post, version=1, title=title, created_by=author)
    return post


def _page(slug: str, **kwargs: Any) -> Page:
    page = Page.objects.create(slug=slug, title=slug, **kwargs)
    PageRevision.objects.create(page=page, version=1, title=slug)
    return page


@pytest.fixture
def content(dept_editor: User, roles: Any, make_user: Any) -> dict[str, Any]:
    other = make_user("other")
    mine = Board.objects.create(slug="mine", name="내 게시판")
    theirs = Board.objects.create(slug="theirs", name="남의 게시판")
    UrlRoute.objects.create(path="/mine", target_type="board", board=mine)
    my_page = _page("my-page")
    _page("their-page", access="restricted")
    _page("deleted-page", deleted_at=timezone.now())
    _post(mine, dept_editor, "내 글")
    _post(mine, other, "같은 게시판 남의 글")
    _post(theirs, other, "다른 게시판 글")
    _post(mine, dept_editor, "삭제한 글", deleted_at=timezone.now())
    MediaAsset.objects.create(
        storage_key="k1", original_filename="a.txt", mime="text/plain", size=1, sha256="a" * 64, created_by=other
    )
    role = roles["dept-editor"]
    BoardPermission.objects.create(role=role, board=mine, action="post.edit", scope="all")
    ResourcePermission.objects.create(role=role, page=my_page, action="page.edit")
    AuditLog.objects.create(actor=other, action="post.create")
    AuditLog.objects.create(actor=dept_editor, action="post.update")
    return {"mine": mine, "theirs": theirs, "role": role}


def _titles(body: dict[str, Any]) -> set[str]:
    return {item["title"] for item in body["pending"]}


def test_dashboard_scoped_to_grants(
    content: dict[str, Any], dept_editor: User, client_for: Callable[..., APIClient]
) -> None:
    body = client_for(dept_editor).get(DASHBOARD).json()
    assert body["counts"] == {"pages": 1, "boards": 1, "posts": 2, "media": 0}
    assert _titles(body) == {"내 글", "같은 게시판 남의 글", "my-page"}
    assert [entry["action"] for entry in body["recent_activity"]] == ["post.update"]
    assert body["restricted"] == []


def test_dashboard_own_scope(content: dict[str, Any], dept_editor: User, client_for: Callable[..., APIClient]) -> None:
    BoardPermission.objects.filter(role=content["role"]).update(scope="own")
    body = client_for(dept_editor).get(DASHBOARD).json()
    assert body["counts"]["posts"] == 1
    assert _titles(body) == {"내 글", "my-page"}


def test_dashboard_sysadmin_sees_all(
    content: dict[str, Any], sysadmin: User, client_for: Callable[..., APIClient]
) -> None:
    body = client_for(sysadmin).get(DASHBOARD).json()
    assert body["counts"] == {"pages": 2, "boards": 2, "posts": 3, "media": 1}
    assert _titles(body) == {"내 글", "같은 게시판 남의 글", "다른 게시판 글", "my-page", "their-page"}
    assert len(body["recent_activity"]) == 2
    restricted = {(item["type"], item["title"], item["path"]) for item in body["restricted"]}
    assert restricted == {
        ("page", "their-page", None),
        ("board", "내 게시판", "/mine"),
        ("board", "남의 게시판", None),
    }


def test_dashboard_board_manage_does_not_expose_drafts(
    content: dict[str, Any], make_user: Any, client_for: Callable[..., APIClient]
) -> None:
    from apps.accounts.models import Role

    Role.objects.create(code="boards-only", name="b", capabilities=["board.manage"])
    body = client_for(make_user("bm", "boards-only")).get(DASHBOARD).json()
    assert body["counts"] == {"pages": 0, "boards": 2, "posts": 0, "media": 0}
    assert body["pending"] == []
    assert {item["type"] for item in body["restricted"]} == {"board"}


def test_dashboard_requires_staff(anon: APIClient, make_user: Any, client_for: Callable[..., APIClient]) -> None:
    assert anon.get(DASHBOARD).status_code == 401
    assert client_for(make_user("nonstaff", "sysadmin", staff=False)).get(DASHBOARD).status_code == 403
