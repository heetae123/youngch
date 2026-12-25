"""백업·복원 CLI. 지금 쓰는 DB(기본 SQLite, 선택 PostgreSQL)에서 실제로 백업하고 되돌려 검증한다."""

from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import tarfile
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import connection

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.ops import engines, services
from apps.ops.models import BackupCatalog

ENGINE = settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1]
only_sqlite = pytest.mark.skipif(ENGINE != "sqlite3", reason="SQLite 전용")
only_postgres = pytest.mark.skipif(ENGINE != "postgresql", reason="PostgreSQL 전용")
needs_tools = pytest.mark.skipif(ENGINE == "postgresql" and shutil.which("pg_dump") is None, reason="pg_dump 없음")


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
def test_media_restore_keeps_files_when_the_folder_is_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    original = _media_file("a.txt", b"hello")
    call_command("backup_create", "--kind", "media")
    entry = BackupCatalog.objects.get()
    original.write_bytes(b"current")
    rename = Path.rename

    def busy(self: Path, target: Path) -> Path:
        if ".restore-" in str(self):  # 압축을 푼 새 폴더를 제자리로 옮기는 순간
            raise PermissionError("사용 중")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", busy)
    with pytest.raises(CommandError, match="기존 파일은 그대로"):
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
def test_unknown_id() -> None:
    with pytest.raises(CommandError, match="해당 번호의 백업이 없습니다"):
        call_command("backup_verify", "12345")


@needs_tools
@pytest.mark.django_db(transaction=True)
def test_db_backup_verify_restore_and_undo() -> None:
    # 복원은 덮어쓰기이므로 반드시 테스트 DB 를 가리키는지 먼저 확인한다.
    assert Path(str(settings.DATABASES["default"]["NAME"])).name.startswith("test_")

    def roles() -> set[str]:
        return set(Role.objects.values_list("code", flat=True))

    defaults = roles()  # migrate 가 만든 기본 역할
    Role.objects.create(code="before-backup", name="before")
    call_command("backup_create", "--kind", "db")
    entry = BackupCatalog.objects.get()
    folder = _backup_path(entry).parent
    assert sorted(p.name for p in folder.iterdir()) == [Path(entry.path).name, f"{Path(entry.path).name}.json"]
    sidecar = json.loads(Path(f"{_backup_path(entry)}.json").read_text(encoding="utf-8"))
    assert sidecar["tables"]["roles"] == len(defaults) + 1

    call_command("backup_verify", str(entry.pk))
    entry.refresh_from_db()
    assert entry.verify_status == "passed"

    Role.objects.create(code="after-backup", name="after")
    call_command("backup_create", "--kind", "media")
    listed = list(BackupCatalog.objects.order_by("pk").values())
    call_command("backup_restore", str(entry.pk), "--confirm")
    assert roles() == defaults | {"before-backup"}

    # 목록은 과거로 돌아가지 않는다: 그 뒤에 만든 백업과 복원 직전 자동 백업이 모두 남는다.
    rows = list(BackupCatalog.objects.order_by("pk").values())
    assert rows[:-1] == listed
    safety = BackupCatalog.objects.order_by("pk").last()
    assert safety is not None and f"#{entry.pk} 복원 직전" in safety.note

    # 잘못 복원했다면 자동 백업으로 되돌아온다. 새 백업 번호도 겹치지 않는다.
    call_command("backup_restore", str(safety.pk), "--confirm")
    assert roles() == defaults | {"before-backup", "after-backup"}
    call_command("backup_create", "--kind", "db")
    assert BackupCatalog.objects.count() == len(listed) + 3


@needs_tools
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


@pytest.mark.django_db
def test_backup_from_another_database_kind_is_refused() -> None:
    entry = BackupCatalog.objects.create(kind="db", path=f"db/old{'.dump' if ENGINE == 'sqlite3' else '.sqlite3'}")
    with pytest.raises(CommandError, match="지금 DB"):
        call_command("backup_verify", str(entry.pk))
    entry.refresh_from_db()
    assert entry.verify_status == "pending"


@only_sqlite
@pytest.mark.django_db(transaction=True)
def test_sqlite_backup_while_someone_is_writing() -> None:
    """저장 중인 사람이 있어도 기다리지 않고, 저장이 끝난 내용만 담는다."""
    before = list(Role.objects.order_by("id").values_list("name"))
    assert before
    with closing(sqlite3.connect(settings.DATABASES["default"]["NAME"], isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        other.execute("UPDATE roles SET name = 'half-written'")
        entry_path = Path(settings.BACKUP_ROOT) / "live.sqlite3"
        entry_path.parent.mkdir(parents=True)
        assert engines.current().dump(entry_path, ["roles"]) == {"roles": len(before)}
        other.execute("ROLLBACK")
    with closing(sqlite3.connect(entry_path)) as copy:
        assert copy.execute("SELECT name FROM roles ORDER BY id").fetchall() == before


@only_sqlite
@pytest.mark.django_db(transaction=True)
def test_sqlite_restore_gives_up_when_locked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """쓰기 잠금이 풀리지 않으면 끝없이 기다리지 않고 멈추며, 현재 DB 는 그대로 둔다."""
    from apps.ops.engines import sqlite as engine

    monkeypatch.setattr(engine, "WAIT_SECONDS", 0.5)
    target = tmp_path / "old.sqlite3"
    engine.dump(target, ["roles"])
    Role.objects.create(code="current", name="current")
    with closing(sqlite3.connect(settings.DATABASES["default"]["NAME"], isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(services.BackupError, match="쓰고 있어"):
            engine.restore(target)
        other.execute("ROLLBACK")
    assert Role.objects.filter(code="current").exists()


@only_sqlite
@pytest.mark.django_db
def test_sqlite_verify_detects_damaged_file(tmp_path: Path) -> None:
    target = tmp_path / "damaged.sqlite3"
    tables = ["roles", "users"]
    engines.current().dump(target, tables)
    assert engines.current().trial_restore(target, tables) == {"roles": Role.objects.count(), "users": 0}
    data = bytearray(target.read_bytes())
    data[4096:12288] = b"\xff" * 8192
    target.write_bytes(data)
    with pytest.raises(services.BackupError):
        engines.current().trial_restore(target, tables)


@only_postgres
@pytest.mark.django_db
def test_postgres_missing_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("apps.ops.engines.postgres.shutil.which", lambda name: None)
    with pytest.raises(CommandError, match="pg_dump 를 찾을 수 없습니다"):
        call_command("backup_create", "--kind", "db")
    assert not BackupCatalog.objects.exists()
    assert not list(Path(settings.BACKUP_ROOT).rglob("*.dump"))


@only_postgres
@needs_tools
@pytest.mark.django_db(transaction=True)
def test_postgres_hides_password_and_cleans_up(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    real_run = subprocess.run

    def spy(args: list[str], **kwargs: Any) -> Any:
        calls.append(args)
        return real_run(args, **kwargs)

    monkeypatch.setattr("apps.ops.engines.postgres.subprocess.run", spy)
    call_command("backup_create", "--kind", "db")
    call_command("backup_verify", str(BackupCatalog.objects.get().pk))
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_database WHERE datname LIKE 'ych_verify_%%'")
        assert cursor.fetchone() == (0,)
    password = settings.DATABASES["default"]["PASSWORD"]
    assert len(calls) == 2
    assert not any(password in arg for args in calls for arg in args if not arg.startswith(("--username", "--dbname")))
