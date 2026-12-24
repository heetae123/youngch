"""이관 파이프라인: inspect · dry_run · import_ · verify.

의존 순서는 게시판 매핑 → 파일 → 게시글. 재실행은 (source_system, entity_type, legacy_id) 기준
upsert 이며 신규 사이트에서 고친 글은 덮어쓰지 않는다(P10-C).
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.models import AuditLog
from apps.boards import services as boards_service
from apps.boards.models import Post
from apps.legacy.models import LegacyIdMap, MigrationError, MigrationRun
from apps.media.models import MediaAsset
from apps.media.services import public_url, store_upload

from . import reports
from .adapters import SourceAdapter, SourceError
from .planning import (
    ERROR,
    WARNING,
    Issue,
    Plan,
    PostPlan,
    build_plan,
    check_file,
    file_key,
    has_encoding_problem,
    issue_counts,
    read_file,
    video_id_of,
)
from .transform import transform_html

logger = logging.getLogger(__name__)

#: 원본 삭제를 반영한 글의 LegacyIdMap.checksum 값.
DELETED = "deleted"


@dataclass
class Outcome:
    run: MigrationRun
    report_dir: Path
    data: dict[str, Any] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return issue_counts(self.issues)["errors"]


# --- 공통 -------------------------------------------------------------------


def default_report_root() -> Path:
    return Path(__file__).resolve().parents[1] / "reports"


@contextmanager
def _run(adapter: SourceAdapter, mode: MigrationRun.Mode, report_dir: Path | None) -> Iterator[Outcome]:
    manifest = adapter.manifest()
    root = getattr(adapter, "root", None)
    if report_dir is not None and root is not None and Path(report_dir).resolve().is_relative_to(root):
        raise SourceError("보고서 폴더는 원본 폴더 밖이어야 합니다.")
    run = MigrationRun.objects.create(
        source_system=manifest.source_system, mode=mode, source_fingerprint=manifest.fingerprint
    )
    outcome = Outcome(run, Path(report_dir) if report_dir else default_report_root() / str(run.pk))
    status = MigrationRun.Status.FAILED
    try:
        yield outcome
        status = MigrationRun.Status.SUCCEEDED
    except Exception as exc:
        outcome.data["fatal"] = type(exc).__name__
        raise
    finally:
        MigrationError.objects.bulk_create(
            MigrationError(
                run=run,
                entity_type=i.entity_type[:30],
                legacy_id=i.legacy_id[:100],
                severity=i.severity,
                code=i.code[:60],
                message=i.message[:500],
                context=i.context,
            )
            for i in outcome.issues
        )
        run.status = status
        run.finished_at = timezone.now()
        run.stats = {**outcome.data.get("stats", {}), **issue_counts(outcome.issues)}
        if "fatal" in outcome.data:
            run.stats["fatal"] = outcome.data["fatal"]
        run.save(update_fields=["status", "finished_at", "stats"])


def _write(outcome: Outcome, name: str, title: str) -> None:
    head = {
        "run": {"id": outcome.run.pk, "mode": outcome.run.mode, "source_system": outcome.run.source_system,
                "source_fingerprint": outcome.run.source_fingerprint},
        "summary": {**outcome.data.get("stats", {}), **issue_counts(outcome.issues)},
    }  # fmt: skip
    body = {k: v for k, v in outcome.data.items() if k != "stats"}
    reports.write_report(
        outcome.report_dir, name, title, {**head, **body, "issues": [i.as_dict() for i in outcome.issues]}
    )


def rows_of(source_system: str, entity_type: str) -> dict[str, LegacyIdMap]:
    return {
        row.legacy_id: row for row in LegacyIdMap.objects.filter(source_system=source_system, entity_type=entity_type)
    }


def target_post(row: LegacyIdMap) -> Post | None:
    if not row.target_id.isdigit():
        return None
    return Post.objects.select_related("board", "published_revision").filter(pk=int(row.target_id)).first()


def mark_locally_modified(post: Post) -> int:
    """신규 사이트에서 이관 글을 고쳤을 때 CMS 가 부른다. 재실행이 그 글을 덮어쓰지 않는다."""
    return LegacyIdMap.objects.filter(entity_type="post", target_type="post", target_id=str(post.pk)).update(
        locally_modified=True
    )


def is_locally_modified(row: LegacyIdMap, post: Post) -> bool:
    """표시가 없어도 사람이 바꾼 감사 기록이 있으면 보호한다(시스템 호출은 actor 표시가 비어 있다)."""
    if row.locally_modified:
        return True
    edits = AuditLog.objects.filter(resource_type="post", resource_id=str(post.pk))
    return edits.filter(Q(actor__isnull=False) | ~Q(actor_display="")).exists()


# --- inspect ----------------------------------------------------------------


def inspect(adapter: SourceAdapter, *, report_dir: Path | None = None) -> Outcome:
    """원본 조사. 대상 DB 는 보지 않는다."""
    with _run(adapter, MigrationRun.Mode.INSPECT, report_dir) as outcome:
        manifest = adapter.manifest()
        boards = {b.legacy_id: b for b in adapter.iter_boards()}
        posts = list(adapter.iter_posts())
        counts = Counter(p.legacy_id for p in posts)
        duplicates = sorted(i for i, n in counts.items() if n > 1)
        files = {}
        missing = []
        for post in posts:
            for ref in post.attachments:
                key = file_key(ref)
                if key not in files:
                    files[key] = check_file(adapter, ref)
                if files[key].status == "file_missing":
                    missing.append({"post": post.legacy_id, "file": key})
        encoding = sorted({p.legacy_id for p in posts if has_encoding_problem(p.title, p.body_html, p.author_name)})
        dates = sorted(p.created_at for p in posts if p.created_at)
        board_rows = []
        for legacy_id in sorted({*boards, *(p.board_legacy_id for p in posts)}):
            own = [p for p in posts if p.board_legacy_id == legacy_id]
            board = boards.get(legacy_id)
            public = sum(1 for p in own if p.is_public and board is not None and board.is_public)
            board_rows.append(
                {
                    "legacy_id": legacy_id,
                    "kind": board.kind if board else "?",
                    "public_board": bool(board and board.is_public),
                    "posts": len(own),
                    "public": public,
                    "private": len(own) - public,
                }
            )
        outcome.issues += [Issue("post", i, "duplicate_legacy_id", "중복된 원본 ID") for i in duplicates]
        outcome.issues += [
            Issue("post", m["post"], "file_missing", "원본에 파일이 없습니다.", context=m) for m in missing
        ]
        outcome.issues += [Issue("post", i, "encoding_problem", "깨진 문자가 있습니다.", WARNING) for i in encoding]
        outcome.data = {
            "stats": {
                "boards": len(boards),
                "posts": len(posts),
                "attachments": len(files),
                "attachment_bytes": sum(f.size for f in files.values()),
                "missing_files": len(missing),
                "duplicate_ids": len(duplicates),
                "encoding_problems": len(encoding),
            },
            "declared_counts": manifest.counts,
            "date_range": {"from": dates[0].isoformat(), "to": dates[-1].isoformat()} if dates else {},
            "boards": board_rows,
            "missing_files": missing,
            "duplicate_ids": duplicates,
            "encoding_problems": encoding,
        }
        _write(outcome, "inventory", "원본 인벤토리")
    return outcome


# --- 판정 (dry-run 과 import 공용) -------------------------------------------


def _decide(item: PostPlan, row: LegacyIdMap | None) -> tuple[str, Post | None, Issue | None]:
    legacy_id = item.source.legacy_id
    if row is None:
        return "create", None, None
    post = target_post(row)
    if post is None:
        return "create", None, Issue("post", legacy_id, "target_missing", "대상 글이 없어 다시 만듭니다.", WARNING)
    if row.checksum == item.checksum:
        return "skip", post, None
    if is_locally_modified(row, post) or (post.deleted_at is not None and row.checksum != DELETED):
        message = "신규 사이트에서 고친 글이라 원본 변경을 덮어쓰지 않았습니다."
        return "conflict", post, Issue("post", legacy_id, "conflict_local_edit", message, WARNING)
    if post.board_id != item.board.pk:
        message = "게시판 매핑이 바뀌었습니다. 글은 옮기지 않았으니 직접 확인해 주세요."
        return "conflict", post, Issue("post", legacy_id, "board_mapping_changed", message)
    return "update", post, None


def _decide_deletions(plan: Plan, rows: dict[str, LegacyIdMap]) -> tuple[list[tuple[LegacyIdMap, Post]], list[Issue]]:
    todo: list[tuple[LegacyIdMap, Post]] = []
    issues: list[Issue] = []
    for legacy_id in sorted(plan.deleted):
        row = rows.get(legacy_id)
        post = target_post(row) if row else None
        if row is None or post is None or post.deleted_at is not None:
            continue
        if is_locally_modified(row, post):
            message = "원본에서 삭제됐지만 신규 사이트에서 고친 글이라 그대로 두었습니다."
            issues.append(Issue("post", legacy_id, "conflict_local_edit", message, WARNING))
        else:
            todo.append((row, post))
    return todo, issues


def _asset_of(row: LegacyIdMap | None) -> MediaAsset | None:
    if row is None:
        return None
    return MediaAsset.objects.filter(pk=row.target_id, deleted_at__isnull=True).first()


def _reusable(row: LegacyIdMap | None, sha256: str) -> MediaAsset | None:
    asset = _asset_of(row)
    if asset is None or asset.sha256 != sha256 or not default_storage.exists(asset.storage_key):
        return None
    return asset


# --- dry-run ----------------------------------------------------------------


def dry_run(adapter: SourceAdapter, *, mapping_path: Path, report_dir: Path | None = None) -> Outcome:
    """쓰기 없이 변환·검증만 한다. 콘텐츠·파일은 만들지 않는다."""
    with _run(adapter, MigrationRun.Mode.DRY_RUN, report_dir) as outcome:
        plan = build_plan(adapter, Path(mapping_path))
        outcome.issues += plan.issues
        source = plan.manifest.source_system
        post_rows, asset_rows = rows_of(source, "post"), rows_of(source, "asset")
        counts: Counter[str] = Counter(create=0, update=0, skip=0, conflict=0, delete=0)
        needed: set[str] = set()
        actions = []
        for legacy_id, item in plan.items.items():
            action, _, issue = _decide(item, post_rows.get(legacy_id))
            counts[action] += 1
            actions.append({"legacy_id": legacy_id, "action": action})
            if issue:
                outcome.issues.append(issue)
            if action in {"create", "update"}:
                needed.update(k for k in item.file_keys if plan.files[k].ok)
        deletions, delete_issues = _decide_deletions(plan, post_rows)
        outcome.issues += delete_issues
        counts["delete"] = len(deletions)
        new_files = sum(1 for k in needed if _reusable(asset_rows.get(k), plan.files[k].sha256) is None)
        outcome.data = {
            "stats": {
                "posts": dict(counts),
                "files_to_store": new_files,
                "excluded_posts": len(plan.excluded),
            },
            "posts": actions,
            "excluded": [{"legacy_id": k, "reason": v} for k, v in plan.excluded.items()],
            "skipped_boards": plan.skipped_boards,
            "missing_files": [{"file": k, "status": f.status} for k, f in plan.files.items() if not f.ok],
        }
        reports.write_originals(outcome.report_dir, [(i, p.body, p.public) for i, p in plan.items.items()])
        _write(outcome, "dry_run", "모의 실행 결과")
    return outcome


# --- import -----------------------------------------------------------------


def _describe(exc: Exception) -> str:
    """기록용 오류 설명. DB 오류 메시지는 행 내용을 담을 수 있어 종류만 남긴다."""
    if isinstance(exc, ValidationError):
        return f"ValidationError: {exc.detail}"
    return type(exc).__name__


def _upsert_map(
    run: MigrationRun, entity_type: str, legacy_id: str, target_type: str, target_id: Any, checksum: str
) -> None:
    LegacyIdMap.objects.update_or_create(
        source_system=run.source_system,
        entity_type=entity_type,
        legacy_id=legacy_id,
        defaults={"target_type": target_type, "target_id": str(target_id), "checksum": checksum, "run": run},
    )


def _import_files(
    adapter: SourceAdapter, plan: Plan, needed: set[str], outcome: Outcome
) -> tuple[dict[str, MediaAsset], Counter[str]]:
    rows = rows_of(plan.manifest.source_system, "asset")
    assets: dict[str, MediaAsset] = {}
    counts: Counter[str] = Counter(create=0, reuse=0, failed=0)
    for key, file in plan.files.items():
        asset = _asset_of(rows.get(key))
        # 비공개로 좁히는 것은 항상, 공개로 넓히는 것은 이번에 반영하는 글의 파일만.
        if asset is not None:
            visibility = "public" if file.public else "private"
            if asset.visibility != visibility and (visibility == "private" or key in needed):
                MediaAsset.objects.filter(pk=asset.pk).update(visibility=visibility)
        if key not in needed:
            continue
        reusable = _reusable(rows.get(key), file.sha256)
        if reusable is not None:
            reusable.refresh_from_db()
            assets[key] = reusable
            counts["reuse"] += 1
            continue
        try:
            data = read_file(adapter, file.ref)
            if data is None:
                raise FileNotFoundError
            with transaction.atomic():
                asset = store_upload(
                    SimpleUploadedFile(file.ref.original_name, data),
                    actor=None,
                    visibility="public" if file.public else "private",
                )
                _upsert_map(outcome.run, "asset", key, "asset", asset.pk, file.sha256)
            assets[key] = asset
            counts["create"] += 1
        except Exception as exc:
            logger.error("파일 적재 실패: legacy_id=%s error=%s", key, type(exc).__name__)
            outcome.issues.append(Issue("asset", key, "file_store_failed", _describe(exc)))
            counts["failed"] += 1
    return assets, counts


def _apply_post(plan: Plan, item: PostPlan, post: Post | None, assets: dict[str, MediaAsset], outcome: Outcome) -> None:
    """게시글 하나를 만들거나 갱신한다. 호출자가 트랜잭션을 연다."""
    source = item.source
    result = transform_html(
        item.body,
        known_paths=set(plan.paths),
        resolve=lambda path: public_url(assets[plan.paths[path]]) if plan.paths[path] in assets else None,
        legacy_hosts=plan.manifest.legacy_hosts,
        upload_prefixes=plan.manifest.upload_prefixes,
    )
    inline = {plan.paths[p] for p in result.referenced_paths}
    listed = {file_key(ref) for ref in source.attachments if not ref.inline}
    attachments: list[dict[str, Any]] = []
    seen: set[str] = set()
    for key in item.file_keys:
        asset = assets.get(key)
        # 본문에 삽입된 파일은 서비스가 inline 첨부를 만든다. 첨부 목록에 있거나 본문에 없으면 file 로 건다.
        if asset is None or str(asset.pk) in seen or (key in inline and key not in listed):
            continue
        seen.add(str(asset.pk))
        attachments.append({"asset_id": str(asset.pk), "role": "file"})
    video_id = video_id_of(item)
    metadata = {"sermon": {"external_video_id": video_id}} if video_id else {}

    if post is None:
        post = boards_service.create_post(
            item.board,
            title=item.title,
            actor=None,  # 원 작성자 계정은 만들지 않는다. 표시 이름만 보존.
            body=result.html,
            metadata=metadata,
            attachments=attachments,
            author_display=item.author_display,
        )
    else:
        if post.deleted_at is not None:
            post = boards_service.undelete_post(post, actor=None)
        if not item.public and post.status == Post.Status.PUBLISHED:
            boards_service.unpublish_post(post, actor=None)
        boards_service.save_post_draft(
            post, title=item.title, body=result.html, actor=None, metadata=metadata, attachments=attachments
        )
    if post.pinned != source.is_pinned:
        boards_service.set_post_pinned(post, source.is_pinned, actor=None)
    if item.public:
        boards_service.publish_post(post, actor=None, published_at=source.created_at)
    # 서비스는 현재 시각을 쓰므로 원본 날짜·작성 표시·조회수는 뒤에 직접 맞춘다.
    Post.objects.filter(pk=post.pk).update(
        author_display=item.author_display,
        created_at=source.created_at,
        updated_at=source.updated_at or source.created_at,
        view_count=max(post.view_count, source.view_count),
    )
    # 파일 적재에 실패한 글은 체크섬을 비워 다음 실행이 다시 시도하게 한다.
    complete = all(k in assets for k in item.file_keys if plan.files[k].ok)
    _upsert_map(outcome.run, "post", source.legacy_id, "post", post.pk, item.checksum if complete else "")


def import_(adapter: SourceAdapter, *, mapping_path: Path, report_dir: Path | None = None) -> Outcome:
    with _run(adapter, MigrationRun.Mode.IMPORT, report_dir) as outcome:
        plan = build_plan(adapter, Path(mapping_path))
        outcome.issues += plan.issues
        reports.write_originals(outcome.report_dir, [(i, p.body, p.public) for i, p in plan.items.items()])

        for legacy_id, board in plan.mapping.items():
            _upsert_map(outcome.run, "board", legacy_id, "board", board.pk, "")

        post_rows = rows_of(plan.manifest.source_system, "post")
        decisions: dict[str, tuple[str, Post | None]] = {}
        counts: Counter[str] = Counter(create=0, update=0, skip=0, conflict=0, delete=0, failed=0)
        needed: set[str] = set()
        for legacy_id, item in plan.items.items():
            action, post, issue = _decide(item, post_rows.get(legacy_id))
            decisions[legacy_id] = (action, post)
            if issue:
                outcome.issues.append(issue)
            if action in {"create", "update"}:
                needed.update(k for k in item.file_keys if plan.files[k].ok)

        assets, file_counts = _import_files(adapter, plan, needed, outcome)

        for legacy_id, item in plan.items.items():
            action, post = decisions[legacy_id]
            if action in {"create", "update"}:
                try:
                    with transaction.atomic():
                        _apply_post(plan, item, post, assets, outcome)
                except Exception as exc:
                    logger.error("게시글 이관 실패: legacy_id=%s error=%s", legacy_id, type(exc).__name__)
                    outcome.issues.append(Issue("post", legacy_id, "post_import_failed", _describe(exc)))
                    counts["failed"] += 1
                    continue
            elif (
                action == "skip"
                and post is not None
                and post.view_count < item.source.view_count
                and not is_locally_modified(post_rows[legacy_id], post)
            ):
                Post.objects.filter(pk=post.pk).update(view_count=item.source.view_count)
            counts[action] += 1

        deletions, delete_issues = _decide_deletions(plan, post_rows)
        outcome.issues += delete_issues
        for row, post in deletions:
            try:
                with transaction.atomic():
                    if post.status == Post.Status.PUBLISHED:
                        boards_service.unpublish_post(post, actor=None)
                    boards_service.soft_delete_post(post, actor=None)
                    _upsert_map(outcome.run, "post", row.legacy_id, "post", post.pk, DELETED)
                counts["delete"] += 1
            except Exception as exc:
                logger.error("삭제 반영 실패: legacy_id=%s error=%s", row.legacy_id, type(exc).__name__)
                outcome.issues.append(Issue("post", row.legacy_id, "delete_failed", _describe(exc), ERROR))
                counts["failed"] += 1

        outcome.data = {
            "stats": {"posts": dict(counts), "files": dict(file_counts), "excluded_posts": len(plan.excluded)},
            "excluded": [{"legacy_id": k, "reason": v} for k, v in plan.excluded.items()],
            "skipped_boards": plan.skipped_boards,
            "broken_links": [
                {"legacy_id": i, "count": len(p.analysis.broken_links),
                 "links": p.analysis.broken_links if p.public else "(비공개 글)"}
                for i, p in plan.items.items()
                if p.analysis.broken_links
            ],
        }  # fmt: skip
        _write(outcome, "import", "이관 실행 결과")
    return outcome


# --- verify -----------------------------------------------------------------


def verify(
    adapter: SourceAdapter, *, mapping_path: Path, exceptions_path: Path, report_dir: Path | None = None
) -> Outcome:
    from .verify import reconcile

    with _run(adapter, MigrationRun.Mode.VERIFY, report_dir) as outcome:
        reconcile(adapter, Path(mapping_path), Path(exceptions_path), outcome)
        _write(outcome, "reconciliation", "대사 검증 결과")
    return outcome
