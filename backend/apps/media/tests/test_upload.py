"""업로드 검증·저장 (P08). 실제 API 로 올린다."""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.audit.models import AuditLog
from apps.media.models import MediaAsset
from apps.media.services import store_upload
from apps.media.validation import sanitize_filename
from apps.seo.tests.factories import image_bytes

pytestmark = pytest.mark.django_db

URL = "/api/v1/admin/media"
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
ZIP = b"PK\x03\x04" + b"\x00" * 64


def _upload(client: Any, name: str, data: bytes, content_type: str = "application/octet-stream", **extra: Any) -> Any:
    file = SimpleUploadedFile(name, data, content_type=content_type)
    return client.post(URL, {"file": file, **extra}, format="multipart")


@pytest.mark.parametrize(
    ("name", "data", "mime", "kind"),
    [
        ("a.jpg", image_bytes("JPEG"), "image/jpeg", "image"),
        ("a.JPEG", image_bytes("JPEG"), "image/jpeg", "image"),
        ("a.png", image_bytes("PNG"), "image/png", "image"),
        ("a.gif", image_bytes("GIF"), "image/gif", "image"),
        ("a.webp", image_bytes("WEBP"), "image/webp", "image"),
        ("a.php.jpg", image_bytes("JPEG"), "image/jpeg", "image"),
        ("a.pdf", b"%PDF-1.7\n%%EOF", "application/pdf", "document"),
        ("a.docx", ZIP, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "document"),
        ("주보.hwp", OLE, "application/x-hwp", "document"),
        ("a.zip", ZIP, "application/zip", "other"),
        ("a.txt", "안녕".encode("cp949"), "text/plain", "document"),
    ],
)
def test_accepted_files(manager: Any, client_for: Any, name: str, data: bytes, mime: str, kind: str) -> None:
    response = _upload(client_for(manager), name, data, content_type="text/html")
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["mime"], body["kind"]) == (mime, kind)  # 클라이언트 content type 은 무시
    assert body["sha256"] == hashlib.sha256(data).hexdigest()
    assert body["size"] == len(data)
    assert "storage_key" not in body
    asset = MediaAsset.objects.get(pk=body["id"])
    with default_storage.open(asset.storage_key) as handle:
        assert handle.read() == data
    if kind == "image":
        assert (body["width"], body["height"]) == (4, 3)
    assert AuditLog.objects.filter(action="media.upload", resource_id=body["id"]).exists()


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("a.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("a.html", b"<script>alert(1)</script>"),
        ("a.jpg.html", image_bytes("JPEG")),
        ("a.exe", b"MZ\x90\x00"),
        ("a.php", b"<?php echo 1;"),
        ("a.js", b"alert(1)"),
        ("noextension", b"abc"),
        ("empty.txt", b""),
        ("png.jpg", image_bytes("PNG")),
        ("fake.png", b"<html></html>"),
        ("truncated.png", image_bytes("PNG", (200, 200))[:60]),
        ("text.pdf", b"hello world"),
        ("text.docx", b"hello world"),
        ("text.hwp", b"hello world"),
        ("nul.txt", b"ab\x00cd"),
        ("bin.txt", b"\xff\xfe\xff\xff"),
    ],
)
def test_rejected_files(manager: Any, client_for: Any, name: str, data: bytes) -> None:
    response = _upload(client_for(manager), name, data, content_type="image/png")
    assert response.status_code == 400, response.json()
    assert "file" in response.json()["error"]["fields"]
    assert not MediaAsset.objects.exists()


def test_oversize_and_pixel_bomb(manager: Any, client_for: Any, settings: Any, monkeypatch: Any) -> None:
    client = client_for(manager)
    monkeypatch.setattr("apps.media.validation.MAX_IMAGE_PIXELS", 10)
    assert _upload(client, "a.png", image_bytes()).status_code == 400
    settings.MEDIA_MAX_UPLOAD_BYTES = 10
    assert _upload(client, "a.txt", b"x" * 11).status_code == 400
    assert _upload(client, "a.txt", b"x" * 10).status_code == 201


def test_temporary_file_upload_path(manager: Any, client_for: Any, settings: Any) -> None:
    settings.FILE_UPLOAD_MAX_MEMORY_SIZE = 16
    data = image_bytes("PNG", (64, 64))
    body = _upload(client_for(manager), "big.png", data).json()
    assert body["sha256"] == hashlib.sha256(data).hexdigest()
    with default_storage.open(MediaAsset.objects.get(pk=body["id"]).storage_key) as handle:
        assert handle.read() == data


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../evil.jpg", "evil.jpg"),
        ("..\\..\\evil.jpg", "evil.jpg"),
        ("C:\\x\\.hidden.jpg", "hidden.jpg"),
        (".jpg", "file.jpg"),
        ("a\x00b\r\n\u202ec.jpg", "abc.jpg"),
        ("evil.jpg. ", "evil.jpg"),
        ("\u1100\u1161.png", "\uac00.png"),
        ("", "file"),
    ],
)
def test_sanitize_filename(raw: str, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_long_filename_keeps_extension() -> None:
    name = sanitize_filename("가" * 300 + ".pdf")
    assert len(name) == 255 and name.endswith(".pdf")


@pytest.mark.parametrize("name", ["../../evil.jpg", "..\\..\\evil.jpg"])
def test_storage_key_never_contains_user_input(manager: Any, name: str) -> None:
    upload = SimpleUploadedFile("x.jpg", image_bytes("JPEG"))
    upload._name = name  # UploadedFile 의 basename 처리까지 우회
    asset = store_upload(upload, actor=manager)
    assert asset.original_filename == "evil.jpg"
    assert "evil" not in asset.storage_key and ".." not in asset.storage_key


def test_stored_file_removed_when_insert_fails(manager: Any, monkeypatch: Any, settings: Any) -> None:
    def boom(**kwargs: Any) -> None:
        raise RuntimeError("db down")

    monkeypatch.setattr(MediaAsset.objects, "create", boom)
    with pytest.raises(RuntimeError):
        store_upload(SimpleUploadedFile("a.txt", b"hi"), actor=manager)
    assert not [p for p in settings.MEDIA_STORAGE_ROOT.rglob("*") if p.is_file()]
