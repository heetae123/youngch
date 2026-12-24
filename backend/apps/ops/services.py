"""운영(P11, B12): 상태 점검, 대시보드 집계, 백업·복원 검증."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import tarfile
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, default_storage
from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor
from django.db.models import Count, Q, QuerySet, Sum
from django.utils import timezone
from psycopg import sql

from apps.accounts import permissions
from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.boards.models import Board, BoardPermission, Post, PostRevision
from apps.cms.models import Menu, Page, PageRevision
from apps.media.models import MediaAsset
from apps.seo.services import board_paths, page_paths

from .models import BackupCatalog

logger = logging.getLogger(__name__)

PENDING_LIMIT = 50
#: 복원 검증 때 건수를 대조하는 주요 테이블.
KEY_MODELS = (User, Role, Page, PageRevision, Board, Post, PostRevision, Menu, MediaAsset, AuditLog)


class BackupError(Exception):
    """백업·복원을 진행할 수 없는 상황. 메시지는 운영자에게 그대로 보여 준다."""


# --- 상태 점검 ----------------------------------------------------------------


def check_database() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        logger.exception("DB 점검 실패")
        return False
    return True


def check_storage() -> bool:
    """저장소에 실제로 쓰고 지워 본다."""
    try:
        name = default_storage.save(f".probe-{uuid.uuid4().hex}", ContentFile(b"ok"))
        default_storage.delete(name)
    except Exception:
        logger.exception("저장소 점검 실패")
        return False
    return True


def has_pending_migrations() -> bool:
    executor = MigrationExecutor(connection)
    return bool(executor.migration_plan(executor.loader.graph.leaf_nodes()))


def backup_dict(entry: BackupCatalog | None) -> dict[str, Any] | None:
    if entry is None:
        return None
    return {
        "id": entry.pk,
        "kind": entry.kind,
        "path": entry.path,
        "size": entry.size,
        "sha256": entry.sha256,
        "verify_status": entry.verify_status,
        "verified_at": entry.verified_at,
        "note": entry.note,
        "created_at": entry.created_at,
    }


def ops_status() -> dict[str, Any]:
    media = MediaAsset.objects.filter(deleted_at__isnull=True).aggregate(count=Count("pk"), bytes=Sum("size"))
    last = {
        kind: backup_dict(BackupCatalog.objects.filter(kind=kind).order_by("-created_at", "-id").first())
        for kind in (BackupCatalog.Kind.DATABASE.value, BackupCatalog.Kind.MEDIA.value)
    }
    return {
        "environment": settings.ENVIRONMENT,
        "db_ok": check_database(),
        "storage_ok": check_storage(),
        "pending_migrations": has_pending_migrations(),
        "media": {"count": media["count"], "bytes": media["bytes"] or 0},
        "last_backup": last,
    }


# --- 대시보드 -----------------------------------------------------------------


def _visible_pages(user: User) -> QuerySet[Page]:
    pages = Page.objects.filter(deleted_at__isnull=True)
    ids = permissions.accessible_page_ids(user)
    return pages if ids is None else pages.filter(pk__in=ids)


def _visible_posts(user: User) -> QuerySet[Post]:
    """게시글 열람 범위. board.manage 만으로는 글 초안을 볼 수 없고, own 위임은 본인 글만."""
    posts = Post.objects.filter(deleted_at__isnull=True)
    if any(permissions.has_cap(user, action) for action in ("post.edit", "post.publish")):
        return posts
    grants = BoardPermission.objects.filter(role_id__in=permissions.role_ids(user))
    all_ids = set(grants.filter(scope="all").values_list("board_id", flat=True))
    own_ids = set(grants.filter(scope="own").values_list("board_id", flat=True))
    return posts.filter(Q(board_id__in=all_ids) | Q(board_id__in=own_ids, author_id=user.pk))


def _person(user: User | None) -> dict[str, Any] | None:
    return None if user is None else {"id": user.pk, "name": user.label}


def _pending(user: User) -> list[dict[str, Any]]:
    page_drafts = (
        PageRevision.objects.filter(frozen_at__isnull=True, page__in=_visible_pages(user))
        .select_related("created_by")
        .order_by("-updated_at")[:PENDING_LIMIT]
    )
    post_drafts = (
        PostRevision.objects.filter(frozen_at__isnull=True, post__in=_visible_posts(user))
        .select_related("created_by")
        .order_by("-updated_at")[:PENDING_LIMIT]
    )
    drafts: list[tuple[str, int, PageRevision | PostRevision]] = [("page", r.page_id, r) for r in page_drafts]
    drafts += [("post", r.post_id, r) for r in post_drafts]
    drafts.sort(key=lambda row: row[2].updated_at, reverse=True)
    return [
        {
            "type": kind,
            "id": content_id,
            "title": revision.title,
            "updated_at": revision.updated_at,
            "updated_by": _person(revision.created_by),
        }
        for kind, content_id, revision in drafts[:PENDING_LIMIT]
    ]


def _restricted(user: User) -> list[dict[str, Any]]:
    """전체를 볼 수 있는 사람에게만 제한 대상 목록을 준다."""
    items: list[dict[str, Any]] = []
    if permissions.accessible_page_ids(user) is None:
        pages = list(Page.objects.filter(access=Page.Access.RESTRICTED, deleted_at__isnull=True).order_by("title"))
        paths = page_paths(p.pk for p in pages)
        items += [{"type": "page", "id": p.pk, "title": p.title, "path": paths.get(p.pk)} for p in pages]
    if permissions.accessible_board_ids(user) is None:
        boards = list(Board.objects.filter(access=Board.Access.RESTRICTED).order_by("name"))
        paths = board_paths(b.pk for b in boards)
        items += [{"type": "board", "id": b.pk, "title": b.name, "path": paths.get(b.pk)} for b in boards]
    return items


def dashboard(user: User) -> dict[str, Any]:
    """`recent_activity` 는 AuditLog 객체 목록이며 호출자가 직렬화한다."""
    board_ids = permissions.accessible_board_ids(user)
    media = MediaAsset.objects.filter(deleted_at__isnull=True)
    if not (permissions.has_cap(user, "media.manage") or permissions.has_cap(user, "media.upload")):
        media = media.filter(created_by=user)
    activity = AuditLog.objects.select_related("actor").order_by("-created_at", "-id")
    if not permissions.has_cap(user, "audit.view"):
        activity = activity.filter(actor=user)
    return {
        "counts": {
            "pages": _visible_pages(user).count(),
            "boards": Board.objects.count() if board_ids is None else len(board_ids),
            "posts": _visible_posts(user).count(),
            "media": media.count(),
        },
        "pending": _pending(user),
        "recent_activity": list(activity[:10]),
        "restricted": _restricted(user),
    }


# --- 백업·복원 ----------------------------------------------------------------


def _pg_tool(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise BackupError(
            f"{name} 를 찾을 수 없습니다. PostgreSQL 17 클라이언트 도구를 설치하고 PATH 에 추가해 주세요."
        )
    return found


def _db_settings() -> dict[str, Any]:
    return settings.DATABASES["default"]


def _conn_args() -> list[str]:
    db = _db_settings()
    return ["--no-password", "--host", str(db["HOST"]), "--port", str(db["PORT"]), "--username", str(db["USER"])]


def _run_pg(args: list[str]) -> None:
    """비밀번호는 하위 프로세스의 PGPASSWORD 로만 전달한다(명령행·로그에 남기지 않음)."""
    env = {**os.environ, "PGPASSWORD": str(_db_settings()["PASSWORD"])}
    try:
        subprocess.run(args, check=True, env=env, capture_output=True)  # noqa: S603 - 고정 도구 + 인자 목록
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip()[-500:]
        raise BackupError(f"{Path(args[0]).stem} 실행에 실패했습니다: {detail}") from None


def _pg_connect(dbname: str, **kwargs: Any) -> psycopg.Connection[Any]:
    db = _db_settings()
    return psycopg.connect(
        host=db["HOST"], port=db["PORT"], user=db["USER"], password=db["PASSWORD"], dbname=dbname, **kwargs
    )


def _table_counts(conn: psycopg.Connection[Any], tables: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in tables:
        row = conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()
        assert row is not None
        counts[table] = int(row[0])
    return counts


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _sidecar(path: Path) -> Path:
    return path.with_name(path.name + ".json")


def _entry_file(entry: BackupCatalog) -> Path:
    root = Path(settings.BACKUP_ROOT).resolve()
    path = (root / entry.path).resolve()
    if not path.is_relative_to(root):
        raise BackupError("백업 경로가 백업 폴더 밖을 가리킵니다.")
    return path


def _dump_database(target: Path) -> dict[str, Any]:
    pg_dump = _pg_tool("pg_dump")
    name = str(_db_settings()["NAME"])
    # 건수 기록과 덤프가 같은 시점을 보도록 스냅샷을 공유한다.
    with _pg_connect(name) as conn:
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        row = conn.execute("SELECT pg_export_snapshot()").fetchone()
        assert row is not None
        counts = _table_counts(conn, [model._meta.db_table for model in KEY_MODELS])
        args = [pg_dump, "--format=custom", f"--snapshot={row[0]}", f"--file={target}", *_conn_args()]
        _run_pg([*args, f"--dbname={name}"])
    return {"tables": counts}


def _media_root() -> Path:
    if not isinstance(default_storage, FileSystemStorage):
        raise BackupError(
            "파일 백업·복원 명령은 로컬 파일 저장소만 지원합니다. 저장소의 자체 백업 기능을 사용해 주세요."
        )
    return Path(settings.MEDIA_STORAGE_ROOT)


def _archive_media(target: Path) -> dict[str, Any]:
    root = _media_root()
    count = 0
    with tarfile.open(target, "w:gz") as archive:
        for item in sorted(root.rglob("*")) if root.exists() else []:
            if item.is_file() and not item.is_symlink() and not item.name.startswith(".probe-"):
                archive.add(item, arcname=f"media/{item.relative_to(root).as_posix()}", recursive=False)
                count += 1
    return {"file_count": count}


def create_backup(kind: str, *, user: User | None = None) -> BackupCatalog:
    if kind not in BackupCatalog.Kind.values:
        raise BackupError("백업 종류는 db 또는 media 입니다.")
    is_db = kind == BackupCatalog.Kind.DATABASE
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    suffix = "dump" if is_db else "tar.gz"
    relative = f"{kind}/youngch-{kind}-{stamp}-{uuid.uuid4().hex[:6]}.{suffix}"
    target = Path(settings.BACKUP_ROOT) / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        meta: dict[str, Any] = _dump_database(target) if is_db else _archive_media(target)
        _sidecar(target).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    note = "주요 테이블 건수 기록" if is_db else f"파일 {meta['file_count']}개"
    return BackupCatalog.objects.create(
        kind=kind,
        path=relative,
        size=target.stat().st_size,
        sha256=_sha256(target),
        note=note,
        created_by=user,
    )


@contextmanager
def _temporary_database() -> Iterator[str]:
    name = f"ych_verify_{uuid.uuid4().hex[:12]}"
    current = str(_db_settings()["NAME"])
    with _pg_connect(current, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    try:
        yield name
    finally:
        with _pg_connect(current, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


def _check_file(entry: BackupCatalog) -> tuple[Path, dict[str, Any]]:
    path = _entry_file(entry)
    if not path.is_file():
        raise BackupError("백업 파일이 없습니다.")
    if _sha256(path) != entry.sha256:
        raise BackupError("백업 파일의 sha256 이 기록과 다릅니다.")
    sidecar = _sidecar(path)
    if not sidecar.is_file():
        raise BackupError("백업 검증 정보(JSON) 파일이 없습니다.")
    return path, json.loads(sidecar.read_text(encoding="utf-8"))


def _verify_database(path: Path, expected: dict[str, int]) -> None:
    pg_restore = _pg_tool("pg_restore")
    with _temporary_database() as name:
        _run_pg(
            [
                pg_restore,
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                *_conn_args(),
                f"--dbname={name}",
                str(path),
            ]
        )
        with _pg_connect(name) as conn:
            actual = _table_counts(conn, list(expected))
    if actual != expected:
        diff = {t: (expected[t], actual[t]) for t in expected if expected[t] != actual[t]}
        raise BackupError(f"복원한 건수가 백업 시점과 다릅니다(기대, 실제): {diff}")


def _verify_media(path: Path, expected_count: int) -> None:
    count = 0
    try:
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:
                handle = archive.extractfile(member)
                if handle is not None:
                    while handle.read(1024 * 1024):
                        pass
                    count += 1
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise BackupError(f"파일 묶음을 읽을 수 없습니다: {exc}") from None
    if count != expected_count:
        raise BackupError(f"파일 수가 다릅니다(기대 {expected_count}, 실제 {count}).")


def verify_backup(entry: BackupCatalog) -> str | None:
    """검증 결과를 entry 에 저장한다. 실패 사유를 돌려주고, 통과면 None.

    도구가 없는 것은 백업의 결함이 아니므로 상태를 바꾸지 않고 BackupError 를 낸다.
    """
    if entry.kind == BackupCatalog.Kind.DATABASE:
        _pg_tool("pg_restore")
    reason: str | None = None
    try:
        path, meta = _check_file(entry)
        if entry.kind == BackupCatalog.Kind.DATABASE:
            _verify_database(path, meta["tables"])
        else:
            _verify_media(path, meta["file_count"])
    except (BackupError, psycopg.Error, ValueError, KeyError) as exc:
        reason = str(exc)
    entry.verify_status = BackupCatalog.VerifyStatus.FAILED if reason else BackupCatalog.VerifyStatus.PASSED
    entry.verified_at = timezone.now()
    entry.save(update_fields=["verify_status", "verified_at"])
    return reason


def restore_backup(entry: BackupCatalog) -> str:
    """현재 DB 또는 파일 저장소를 백업 내용으로 덮어쓴다. 확인 절차는 호출자(CLI)의 책임."""
    path, _ = _check_file(entry)
    if entry.kind == BackupCatalog.Kind.DATABASE:
        pg_restore = _pg_tool("pg_restore")
        name = str(_db_settings()["NAME"])
        connections.close_all()
        options = ["--clean", "--if-exists", "--no-owner", "--no-privileges", "--single-transaction", "--exit-on-error"]
        _run_pg([pg_restore, *options, *_conn_args(), f"--dbname={name}", str(path)])
        return f"데이터베이스 '{name}' 를 복원했습니다."

    root = _media_root()
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".restore-") as staging:
        with tarfile.open(path, "r:gz") as archive:
            archive.extractall(staging, filter="data")
        extracted = Path(staging) / "media"
        extracted.mkdir(exist_ok=True)
        previous = ""
        if root.exists():
            old = root.with_name(f"{root.name}.before-restore-{uuid.uuid4().hex[:8]}")
            root.rename(old)
            previous = f" 기존 파일은 {old} 에 보관했습니다."
        extracted.rename(root)
    return f"파일 저장소를 복원했습니다.{previous}"
