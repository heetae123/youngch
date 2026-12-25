"""PostgreSQL 백업: pg_dump·pg_restore 를 쓴다."""

from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from django.conf import settings
from django.db import connections
from django.db.backends.postgresql.client import DatabaseClient
from psycopg import sql

from . import BackupError

SUFFIX = ".dump"


def _tool(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise BackupError(
            f"{name} 를 찾을 수 없습니다. PostgreSQL 17 클라이언트 도구를 설치하고 PATH 에 추가해 주세요."
        )
    return found


def require_tools() -> None:
    _tool("pg_dump")
    _tool("pg_restore")


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except psycopg.Error as exc:
        raise BackupError(f"PostgreSQL 오류: {exc}") from exc


def _db_settings() -> dict[str, Any]:
    return settings.DATABASES["default"]


def _conn_args() -> list[str]:
    db = _db_settings()
    return ["--no-password", "--host", str(db["HOST"]), "--port", str(db["PORT"]), "--username", str(db["USER"])]


def _run(args: list[str]) -> None:
    """비밀번호와 접속 옵션(sslmode 등)은 하위 프로세스의 환경 변수로만 전달한다(명령행·로그에 남기지 않음)."""
    _, secrets = DatabaseClient.settings_to_cmd_args_env(_db_settings(), [])
    env = {**os.environ, **(secrets or {})}
    try:
        subprocess.run(args, check=True, env=env, capture_output=True)  # noqa: S603 - 고정 도구 + 인자 목록
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip()[-500:]
        raise BackupError(f"{Path(args[0]).stem} 실행에 실패했습니다: {detail}") from None


def _connect(dbname: str, **kwargs: Any) -> psycopg.Connection[Any]:
    db = _db_settings()
    options = {**db["OPTIONS"], **kwargs}
    return psycopg.connect(
        host=db["HOST"], port=db["PORT"], user=db["USER"], password=db["PASSWORD"], dbname=dbname, **options
    )


def _counts(conn: psycopg.Connection[Any], tables: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in tables:
        row = conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()
        assert row is not None
        counts[table] = int(row[0])
    return counts


@contextmanager
def _temporary_database() -> Iterator[str]:
    name = f"ych_verify_{uuid.uuid4().hex[:12]}"
    current = str(_db_settings()["NAME"])
    with _connect(current, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    try:
        yield name
    finally:
        with _connect(current, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


@_errors()
def dump(target: Path, tables: list[str]) -> dict[str, int]:
    pg_dump = _tool("pg_dump")
    name = str(_db_settings()["NAME"])
    # 건수 기록과 덤프가 같은 시점을 보도록 스냅샷을 공유한다.
    with _connect(name) as conn:
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        row = conn.execute("SELECT pg_export_snapshot()").fetchone()
        assert row is not None
        counts = _counts(conn, tables)
        args = [pg_dump, "--format=custom", f"--snapshot={row[0]}", f"--file={target}", *_conn_args()]
        _run([*args, f"--dbname={name}"])
    return counts


@_errors()
def trial_restore(path: Path, tables: list[str]) -> dict[str, int]:
    options = ["--no-owner", "--no-privileges", "--exit-on-error"]
    with _temporary_database() as name:
        _run([_tool("pg_restore"), *options, *_conn_args(), f"--dbname={name}", str(path)])
        with _connect(name) as conn:
            return _counts(conn, tables)


@_errors()
def restore(path: Path) -> None:
    connections.close_all()
    options = ["--clean", "--if-exists", "--no-owner", "--no-privileges", "--single-transaction", "--exit-on-error"]
    _run([_tool("pg_restore"), *options, *_conn_args(), f"--dbname={_db_settings()['NAME']}", str(path)])
