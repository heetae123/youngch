"""공개 전달 행렬과 관리 API 권한. 음성 케이스 중심."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.boards.models import BoardPermission, PostAttachment, PostRevision
from apps.cms.models import PageAssetRef, PageRevision, ResourcePermission
from apps.media.models import MediaAsset
from apps.media.services import store_upload
from apps.seo.tests.factories import image_bytes, make_board, make_page, make_post

pytestmark = pytest.mark.django_db


def _asset(actor: Any, name: str = "주보 사진.png", data: bytes | None = None, **kwargs: Any) -> MediaAsset:
    return store_upload(SimpleUploadedFile(name, data or image_bytes()), actor=actor, **kwargs)


def _public(anon: Any, asset: MediaAsset, suffix: str = "") -> int:
    response = anon.get(f"/api/v1/public/files/{asset.id}/{suffix}")
    if response.status_code == 200:
        b"".join(response.streaming_content)
    return response.status_code


def test_public_headers_inline_and_attachment(manager: Any, anon: Any) -> None:
    image = _asset(manager)
    document = _asset(manager, "a.txt", b"hello")
    make_page("p", assets=(image, document))
    response = anon.get(f"/api/v1/public/files/{image.id}/whatever/name.png", HTTP_ACCEPT="image/*")
    assert response.status_code == 200
    assert b"".join(response.streaming_content) == image_bytes()
    assert response["Content-Type"] == "image/png"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Cache-Control"] == "public, max-age=300"
    assert response["Content-Security-Policy"] == "default-src 'none'; sandbox"
    assert response["Content-Disposition"] == ("inline; filename*=UTF-8''%EC%A3%BC%EB%B3%B4%20%EC%82%AC%EC%A7%84.png")
    response = anon.get(f"/api/v1/public/files/{document.id}/")
    b"".join(response.streaming_content)
    assert response["Content-Disposition"] == 'attachment; filename="a.txt"'


def test_public_denied_matrix(manager: Any, anon: Any) -> None:
    cases: dict[str, MediaAsset] = {
        name: _asset(manager) for name in ("unreferenced", "draft", "hidden", "restricted", "deleted", "rboard")
    }
    make_page("d", status="draft", assets=(cases["draft"],))
    make_page("h", status="hidden", assets=(cases["hidden"],))
    make_page("r", access="restricted", assets=(cases["restricted"],))
    make_page("x", deleted=True, assets=(cases["deleted"],))
    board = make_board("rb", access="restricted")
    make_post(board, assets=(cases["rboard"],))
    for name, asset in cases.items():
        assert _public(anon, asset) == 404, name
        assert _public(anon, asset, "a.png") == 404, name
    assert anon.get("/api/v1/public/files/00000000-0000-4000-8000-000000000000/").status_code == 404


def test_draft_revision_of_published_content_is_not_public(manager: Any, anon: Any) -> None:
    on_page, on_post = _asset(manager), _asset(manager)
    page = make_page("p")
    draft = PageRevision.objects.create(page=page, version=2, title="t")
    PageAssetRef.objects.create(revision=draft, asset=on_page)
    post = make_post(make_board("b"))
    post_draft = PostRevision.objects.create(post=post, version=2, title="t")
    PostAttachment.objects.create(revision=post_draft, asset=on_post)
    assert _public(anon, on_page) == 404
    assert _public(anon, on_post) == 404


def test_private_soft_deleted_and_missing_bytes(manager: Any, anon: Any) -> None:
    private = _asset(manager, visibility="private")
    deleted, missing, ok = _asset(manager), _asset(manager), _asset(manager)
    make_page("p", assets=(private, deleted, missing, ok))
    MediaAsset.objects.filter(pk=deleted.pk).update(deleted_at=timezone.now())
    default_storage.delete(missing.storage_key)
    assert _public(anon, private) == 404
    assert _public(anon, deleted) == 404
    assert _public(anon, missing) == 404
    assert _public(anon, ok) == 200


def test_anonymous_and_non_staff_are_blocked(manager: Any, make_user: Any, anon: Any, client_for: Any) -> None:
    asset = _asset(manager)
    outsider = client_for(make_user("outsider", staff=False))
    base = f"/api/v1/admin/media/{asset.id}"
    for client, expected in ((anon, 401), (outsider, 403)):
        assert client.get("/api/v1/admin/media").status_code == expected
        upload = {"file": SimpleUploadedFile("a.txt", b"x")}
        assert client.post("/api/v1/admin/media", upload, format="multipart").status_code == expected
        assert client.get(base).status_code == expected
        assert client.patch(base, {"alt_text": "x"}).status_code == expected
        assert client.delete(base).status_code == expected
        assert client.get(f"{base}/download").status_code == expected
    assert MediaAsset.objects.count() == 1


def _dept_on_board(roles: Any, board: Any, action: str = "post.edit", scope: str = "all") -> None:
    BoardPermission.objects.create(board=board, role=roles["dept-editor"], action=action, scope=scope)


def test_dept_editor_limited_to_own(manager: Any, dept_editor: Any, client_for: Any, roles: Any) -> None:
    others = _asset(manager)
    _dept_on_board(roles, make_board("youth"))
    client = client_for(dept_editor)
    mine = _asset(dept_editor, "mine.png")
    body = client.get("/api/v1/admin/media").json()
    assert [row["id"] for row in body["results"]] == [str(mine.id)]
    base = f"/api/v1/admin/media/{others.id}"
    assert client.get(base).status_code == 404
    assert client.patch(base, {"visibility": "private"}).status_code == 404
    assert client.delete(base).status_code == 404
    assert client.get(f"{base}/download").status_code == 403
    others.refresh_from_db()
    assert others.visibility == "public" and others.deleted_at is None


def test_dept_editor_without_grant_cannot_upload(dept_editor: Any, client_for: Any) -> None:
    client = client_for(dept_editor)
    upload = {"file": SimpleUploadedFile("a.txt", b"x")}
    assert client.post("/api/v1/admin/media", upload, format="multipart").status_code == 403
    assert client.get("/api/v1/admin/media").status_code == 403


def test_uploader_without_manage_cannot_modify_others(manager: Any, make_user: Any, client_for: Any) -> None:
    from apps.accounts.models import Role, UserRole

    asset = _asset(manager)
    user = make_user("up")
    role = Role.objects.create(code="uploader", name="u", capabilities=["media.upload"])
    UserRole.objects.create(user=user, role=role)
    client = client_for(user)
    base = f"/api/v1/admin/media/{asset.id}"
    assert client.get(base).status_code == 200
    assert client.patch(base, {"alt_text": "x"}).status_code == 403
    assert client.delete(base).status_code == 403
    assert client.get(f"{base}/download").status_code == 403


def test_download_via_content_rights(
    manager: Any, make_user: Any, dept_editor: Any, client_for: Any, roles: Any
) -> None:
    on_post, on_page, private = _asset(manager), _asset(manager), _asset(manager, visibility="private")
    board = make_board("youth")
    other_board = make_board("other")
    make_post(board, assets=(on_post, private))
    page = make_page("p", assets=(on_page,))
    client = client_for(dept_editor)
    _dept_on_board(roles, other_board)
    assert client.get(f"/api/v1/admin/media/{on_post.id}/download").status_code == 403

    BoardPermission.objects.all().delete()
    _dept_on_board(roles, board, scope="own")  # 남의 글
    client = client_for(type(dept_editor).objects.get(pk=dept_editor.pk))
    assert client.get(f"/api/v1/admin/media/{on_post.id}/download").status_code == 403

    BoardPermission.objects.all().delete()
    _dept_on_board(roles, board, "post.publish")
    ResourcePermission.objects.create(role=roles["dept-editor"], page=page, action="page.edit")
    client = client_for(type(dept_editor).objects.get(pk=dept_editor.pk))
    for asset in (on_post, on_page, private):
        response = client.get(f"/api/v1/admin/media/{asset.id}/download")
        assert response.status_code == 200
        b"".join(response.streaming_content)
        assert response["Content-Disposition"].startswith("attachment;")
        assert response["Cache-Control"] == "private, no-store"


def test_list_filters(manager: Any, publisher: Any, client_for: Any) -> None:
    _asset(manager, "bulletin.txt", b"x")
    _asset(manager, alt_text="성가대")
    client = client_for(manager)
    assert client.get("/api/v1/admin/media?q=bulle").json()["count"] == 1
    assert client.get("/api/v1/admin/media?q=성가").json()["count"] == 1
    assert client.get("/api/v1/admin/media?kind=image&mine=1").json()["count"] == 1
    assert client.get("/api/v1/admin/media?kind=bogus").status_code == 400
    assert client_for(publisher).get("/api/v1/admin/media").status_code == 403


def test_patch_detail_and_delete(manager: Any, client_for: Any) -> None:
    asset = _asset(manager, "photo.png")
    client = client_for(manager)
    base = f"/api/v1/admin/media/{asset.id}"
    response = client.patch(base, {"original_filename": "../evil.html", "alt_text": "설명", "visibility": "private"})
    assert response.status_code == 200
    assert response.json()["filename"] == "evil.html.png"
    assert response.json()["visibility"] == "private"
    assert client.patch(base, {"original_filename": "교회 12.25"}).json()["filename"] == "교회 12.25.png"
    assert client.patch(base, {"visibility": "everyone"}).status_code == 400
    assert client.patch(base, {}).status_code == 400

    page = make_page("p", title="소개", assets=(asset,))
    detail = client.get(base).json()
    assert detail["in_use"] is True
    assert detail["usage"] == [{"type": "page", "id": page.pk, "title": "소개", "published": True}]
    response = client.delete(base)
    assert response.status_code == 409 and response.json()["error"]["code"] == "in_use"

    PageAssetRef.objects.all().delete()
    assert client.delete(base).status_code == 204
    asset.refresh_from_db()
    assert asset.deleted_at is not None
    assert default_storage.exists(asset.storage_key)  # 소프트 삭제
    assert client.get(base).status_code == 404
    assert client.get(f"{base}/download").status_code == 404
    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"media.update", "media.delete"} <= actions
