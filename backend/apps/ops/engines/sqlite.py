"""SQLite 백업: 파일 하나로 복사한다. 외부 도구가 필요 없고, 사이트를 켜 둔 채로 실행해도 된다."""

from __future__ import annotations

import sqlite3
import tempfile
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from django.conf import settings
from django.db import connection, connections

from . import BackupError

SUFFIX = ".sqlite3"
#: 다른 작업의 쓰기가 끝나기를 기다리는 최대 시간(초).
WAIT_SECONDS = 30.0


def require_tools() -> None:
    """Python 에 들어 있는 기능만 쓴다."""


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except sqlite3.Error as exc:
        raise BackupError(f"SQLite 오류: {exc}") from exc


def _open_live() -> sqlite3.Connection:
    """Django 연결과 별개의 연결. Django 연결이 트랜잭션 중이면 자기 잠금을 영원히 기다리게 된다."""
    return sqlite3.connect(str(settings.DATABASES["default"]["NAME"]))


def _open_backup(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def _copy(source: sqlite3.Connection, target: sqlite3.Connection) -> None:
    deadline = time.monotonic() + WAIT_SECONDS

    def progress(status: int, remaining: int, total: int) -> None:
        # backup() 은 잠금을 만나면 끝없이 다시 시도하므로 여기서 끊는다.
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) and time.monotonic() > deadline:
            raise BackupError("다른 작업이 DB 에 쓰고 있어 진행하지 못했습니다. 잠시 후 다시 실행해 주세요.")

    source.backup(target, progress=progress)


def _counts(conn: sqlite3.Connection, tables: list[str]) -> dict[str, int]:
    return {
        table: int(conn.execute(f"SELECT count(*) FROM {connection.ops.quote_name(table)}").fetchone()[0])  # noqa: S608
        for table in tables
    }


@_errors()
def dump(target: Path, tables: list[str]) -> dict[str, int]:
    with closing(_open_live()) as source, closing(sqlite3.connect(target)) as copy:
        # 백업하는 동안 누가 저장하더라도 한 시점의 내용만 담긴다.
        _copy(source, copy)
        # 백업은 파일 하나로 완결되어야 한다(-wal 파일이 따로 생기지 않게).
        copy.execute("PRAGMA journal_mode=DELETE")
        return _counts(copy, tables)


@_errors()
def trial_restore(path: Path, tables: list[str]) -> dict[str, int]:
    with (
        tempfile.TemporaryDirectory(prefix="ych-verify-") as folder,
        closing(_open_backup(path)) as source,
        closing(sqlite3.connect(Path(folder) / "restored.sqlite3")) as copy,
    ):
        _copy(source, copy)
        damage = [row[0] for row in copy.execute("PRAGMA integrity_check") if row[0] != "ok"]
        if damage:
            raise BackupError(f"백업 파일이 손상되었습니다: {damage[0]}")
        if copy.execute("PRAGMA foreign_key_check").fetchone():
            raise BackupError("백업 안에서 서로 연결이 끊긴 자료가 발견되었습니다.")
        return _counts(copy, tables)


@_errors()
def restore(path: Path) -> None:
    connections.close_all()
    with closing(_open_backup(path)) as source, closing(_open_live()) as live:
        _copy(source, live)
