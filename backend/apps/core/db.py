"""DB 종류(SQLite·PostgreSQL)에 따라 달라지는 동작을 한곳에 모은다."""

from __future__ import annotations

from django.db import connection
from django.db.transaction import TransactionManagementError


def serialize_writes(key: str) -> None:
    """같은 key 를 쓰는 작업을 트랜잭션이 끝날 때까지 한 줄로 세운다. 트랜잭션 안에서만 부른다.

    SQLite 는 트랜잭션을 시작할 때(BEGIN IMMEDIATE, config/settings.py) DB 전체의 쓰기 잠금을 잡으므로
    이미 한 줄로 서 있다. 같은 이유로 select_for_update() 가 SQLite 에서 아무 일도 하지 않아도 안전하다.
    """
    if not connection.in_atomic_block:
        raise TransactionManagementError("serialize_writes 는 트랜잭션 안에서만 쓸 수 있습니다.")
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [key])
