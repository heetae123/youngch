"""백업·복원 CLI. DB 백업은 실제 pg_dump/pg_restore 로 검증한다."""

from __future__ import annotations

import json
import shutil
import subprocess
import tarfile
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import connection

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.ops import services
from apps.ops.models import BackupCatalog

needs_pg = pytest.mark.skipif(shutil.which("pg_dump") is None, reason="pg_dump 없음")


def _media_file(name: str, data: bytes) -> Path:
    path = Path(settings.MEDIA_STORAGE_ROOT) / "2026" / "01" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _backup_path(entry: BackupCatalog) -> Path:
    return Path(settings.BACKUP_ROOT) / entry.path


@pytest.mark.django_db
def test_media_backup_verify_restore() -> None:
    original = _media_file("a.txt", b"hello")
    call_command("backup_create", "--kind", "media")
    entry = BackupCatalog.objects.get()
    assert entry.size == _backup_path(entry).stat().st_size and len(entry.sha256) == 64
    with tarfile.open(_backup_path(entry)) as archive:
        assert archive.getnames() == ["media/2026/01/a.txt"]

    call_command("backup_verify", str(entry.pk))
    entry.refresh_from_db()
    assert entry.verify_status == "passed" and entry.verified_at is not None

    original.write_bytes(b"changed")
    with pytest.raises(CommandError, match="--confirm"):
        call_command("backup_restore", str(entry.pk))
    assert original.read_bytes() == b"changed"
    call_command("backup_restore", str(entry.pk), "--confirm")
    assert original.read_bytes() == b"hello"
    assert set(AuditLog.objects.values_list("action", flat=True)) == {
        "backup.create",
        "backup.verify",
        "backup.restore",
    }


@pytest.mark.django_db
def test_tampered_backup_fails_and_is_not_restored() -> None:
    original = _media_file("a.txt", b"hello")
    call_command("backup_create", "--kind", "media")
    entry = BackupCatalog.objects.get()
    _backup_path(entry).write_bytes(b"garbage")
    original.write_bytes(b"current")
    with pytest.raises(CommandError, match="sha256"):
        call_command("backup_verify", str(entry.pk))
    entry.refresh_from_db()
    assert entry.verify_status == "failed"
    with pytest.raises(CommandError, match="sha256"):
        call_command("backup_restore", str(entry.pk), "--confirm")
    assert original.read_bytes() == b"current"


@pytest.mark.django_db
def test_restore_refuses_prod(settings: Any) -> None:
    original = _media_file("a.txt", b"hello")
    call_command("backup_create", "--kind", "media")
    entry = BackupCatalog.objects.get()
    original.write_bytes(b"current")
    settings.ENVIRONMENT = "prod"
    with pytest.raises(CommandError, match="운영 환경"):
        call_command("backup_restore", str(entry.pk), "--confirm")
    assert original.read_bytes() == b"current"
    call_command("backup_restore", str(entry.pk), "--confirm", "--i-understand-this-overwrites-prod")
    assert original.read_bytes() == b"hello"


@pytest.mark.django_db
def test_missing_tools_and_unknown_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(services.shutil, "which", lambda name: None)
    with pytest.raises(CommandError, match="pg_dump 를 찾을 수 없습니다"):
        call_command("backup_create", "--kind", "db")
    assert not BackupCatalog.objects.exists()
    assert not list(Path(settings.BACKUP_ROOT).rglob("*.dump"))
    with pytest.raises(CommandError):
        call_command("backup_verify", "12345")


@needs_pg
@pytest.mark.django_db(transaction=True)
def test_db_backup_verify_restore(monkeypatch: pytest.MonkeyPatch) -> None:
    # 복원은 덮어쓰기이므로 반드시 테스트 DB 를 가리키는지 먼저 확인한다.
    name = settings.DATABASES["default"]["NAME"]
    assert str(name).startswith("test_")
    calls: list[list[str]] = []
    real_run = subprocess.run

    def spy(args: list[str], **kwargs: Any) -> Any:
        calls.append(args)
        return real_run(args, **kwargs)

    monkeypatch.setattr(services.subprocess, "run", spy)
    Role.objects.create(code="before-backup", name="before")

    call_command("backup_create", "--kind", "db")
    entry = BackupCatalog.objects.get()
    sidecar = json.loads(Path(f"{_backup_path(entry)}.json").read_text(encoding="utf-8"))
    assert sidecar["tables"]["roles"] == Role.objects.count()

    call_command("backup_verify", str(entry.pk))
    entry.refresh_from_db()
    assert entry.verify_status == "passed"
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_database WHERE datname LIKE 'ych_verify_%%'")
        assert cursor.fetchone() == (0,)

    Role.objects.create(code="after-backup", name="after")
    call_command("backup_restore", str(entry.pk), "--confirm")
    assert set(Role.objects.values_list("code", flat=True)) == {"before-backup"}

    password = settings.DATABASES["default"]["PASSWORD"]
    assert len(calls) == 3
    assert not any(password in arg for args in calls for arg in args if not arg.startswith(("--username", "--dbname")))


@needs_pg
@pytest.mark.django_db(transaction=True)
def test_db_verify_detects_count_mismatch() -> None:
    call_command("backup_create", "--kind", "db")
    entry = BackupCatalog.objects.get()
    sidecar = Path(f"{_backup_path(entry)}.json")
    data = json.loads(sidecar.read_text(encoding="utf-8"))
    data["tables"]["roles"] += 1
    sidecar.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(CommandError, match="건수"):
        call_command("backup_verify", str(entry.pk))
    entry.refresh_from_db()
    assert entry.verify_status == "failed"
