"""대사 검증(P10-D). 원본 계획과 대상 DB·저장소를 비교한다. 콘텐츠를 바꾸지 않는다."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from django.core.files.storage import default_storage

from apps.boards.models import Board, PostAttachment, PostRevision
from apps.boards.selectors import public_boards, public_posts
from apps.legacy.models import LegacyIdMap
from apps.media.models import MediaAsset
from apps.media.services import is_publicly_reachable
from apps.seo.resolve import LEGACY_SOURCE, resolve_path
from apps.seo.services import primary_path

from .adapters import SourceAdapter, SourceError
from .pipeline import DELETED, Outcome, is_locally_modified, rows_of, target_post
from .planning import ERROR, WARNING, Issue, Plan, PostPlan, build_plan, video_id_of

#: 승인으로도 넘길 수 없는 항목.
NOT_EXEMPTABLE = {"private_exposed", "private_file_reachable"}


def load_exceptions(path: Path) -> list[dict[str, str]]:
    """{"exceptions": [{"entity_type","legacy_id","code"?,"reason","approved_by"}]}"""
    if not path.is_file():
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8-sig"))["exceptions"]
        result = [{str(k): str(v) for k, v in row.items()} for row in rows]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise SourceError("예외 파일 형식이 올바르지 않습니다.") from None
    for row in result:
        if not all(row.get(k, "").strip() for k in ("entity_type", "legacy_id", "reason", "approved_by")):
            raise SourceError("예외에는 entity_type, legacy_id, reason, approved_by 가 모두 필요합니다.")
    return result


def _matching(issue: Issue, exceptions: list[dict[str, str]]) -> dict[str, str] | None:
    if issue.code in NOT_EXEMPTABLE:
        return None
    for row in exceptions:
        same = row["entity_type"] == issue.entity_type and row["legacy_id"] == issue.legacy_id
        if same and row.get("code", issue.code) == issue.code:
            return row
    return None


def _stored_digest(asset: MediaAsset) -> tuple[str, int] | None:
    if not default_storage.exists(asset.storage_key):
        return None
    digest, size = hashlib.sha256(), 0
    with default_storage.open(asset.storage_key, "rb") as handle:
        for chunk in handle.chunks():
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


class _Checker:
    def __init__(self, plan: Plan, outcome: Outcome) -> None:
        self.plan = plan
        self.outcome = outcome
        source = plan.manifest.source_system
        self.post_rows = rows_of(source, "post")
        self.asset_rows = rows_of(source, "asset")
        self.board_rows = rows_of(source, "board")
        self.checked: Counter[str] = Counter()

    def fail(self, entity: str, legacy_id: str, code: str, message: str, severity: str = ERROR, **ctx: Any) -> None:
        self.outcome.issues.append(Issue(entity, legacy_id, code, message, severity, ctx))

    def post(self, legacy_id: str, item: PostPlan) -> None:
        row = self.post_rows.get(legacy_id)
        post = target_post(row) if row else None
        if row is None or post is None or post.deleted_at is not None:
            self.fail("post", legacy_id, "missing_target", "승인 대상 글이 신규 사이트에 없습니다.")
            return
        self.checked["posts"] += 1
        self.access_and_url(legacy_id, item.public, post)
        if is_locally_modified(row, post):
            self.fail(
                "post", legacy_id, "locally_modified", "신규 사이트에서 고친 글이라 필드 비교를 생략합니다.", WARNING
            )
            return
        revision = post.published_revision
        if not item.public or revision is None:
            revision = PostRevision.objects.filter(post=post, frozen_at__isnull=True).first() or revision
        if revision is None:
            self.fail("post", legacy_id, "field_mismatch", "글 내용(리비전)이 없습니다.", field="revision")
            return
        source = item.source
        sermon = (revision.metadata.get("sermon") or {}).get("external_video_id", "")
        checks = {
            "title": revision.title == item.title,
            "board": post.board_id == item.board.pk,
            "author_display": post.author_display == item.author_display,
            "created_at": post.created_at == source.created_at,
            "published_at": not item.public or post.published_at == source.created_at,
            "pinned": post.pinned == source.is_pinned,
            "public_state": (post.status == "published") == item.public,
            "video_id": sermon == video_id_of(item),
        }
        for name, passed in checks.items():
            if not passed:
                self.fail("post", legacy_id, "field_mismatch", f"원본과 값이 다릅니다: {name}", field=name)
        if post.view_count < source.view_count:
            self.fail("post", legacy_id, "view_count_lower", "조회수가 원본보다 작습니다.", WARNING)
        attached = set(PostAttachment.objects.filter(revision=revision).values_list("asset_id", flat=True))
        for key in item.file_keys:
            if not self.plan.files[key].ok:
                continue
            asset_row = self.asset_rows.get(key)
            if asset_row is None or asset_row.target_id not in {str(a) for a in attached}:
                self.fail("post", legacy_id, "attachment_missing", "파일이 글에 연결되어 있지 않습니다.", file=key)

    def access_and_url(self, legacy_id: str, public: bool, post: Any) -> None:
        if not public and public_posts().filter(pk=post.pk).exists():
            self.fail("post", legacy_id, "private_exposed", "비공개 원본 글이 공개되어 있습니다.")
        if self.plan.manifest.source_system != LEGACY_SOURCE or not legacy_id.isdigit():
            self.fail("post", legacy_id, "url_not_checked", "구형 주소 연결 대상이 아닙니다.", WARNING)
            return
        result = resolve_path(f"/board/{legacy_id}", record_hit=False)
        base = primary_path(post.board)
        self.checked["urls"] += 1
        if public and post.board.is_publicly_visible:
            if base is None:
                self.fail("post", legacy_id, "board_without_path", "대상 게시판에 대표 주소가 없습니다.")
            elif result != {"kind": "redirect", "location": f"{base}/{post.pk}", "status": 301}:
                self.fail("post", legacy_id, "url_mismatch", "구형 주소가 대응 글로 301 연결되지 않습니다.")
        elif result["kind"] != "not_found":
            self.fail("post", legacy_id, "url_mismatch", "공개 대상이 아닌데 구형 주소가 응답합니다.")

    def files(self) -> None:
        for key, file in self.plan.files.items():
            used = [i for i in self.plan.items.values() if key in i.file_keys]
            if not used or not file.ok:
                continue
            row = self.asset_rows.get(key)
            asset = MediaAsset.objects.filter(pk=row.target_id, deleted_at__isnull=True).first() if row else None
            if asset is None:
                self.fail("asset", key, "file_not_imported", "파일이 적재되지 않았습니다.")
                continue
            self.checked["files"] += 1
            stored = _stored_digest(asset)
            if stored is None:
                self.fail("asset", key, "stored_file_missing", "저장소에 파일이 없습니다.")
            elif stored != (file.sha256, file.size) or (asset.sha256, asset.size) != (file.sha256, file.size):
                self.fail("asset", key, "stored_file_corrupted", "저장된 파일의 해시·크기가 원본과 다릅니다.")
            if not file.public and is_publicly_reachable(asset):
                self.fail("asset", key, "private_file_reachable", "비공개 글의 파일을 공개 주소로 받을 수 있습니다.")

    def boards(self) -> None:
        for legacy_id, board in self.plan.mapping.items():
            row = self.board_rows.get(legacy_id)
            if row is None or row.target_id != str(board.pk):
                self.fail("board", legacy_id, "board_map_missing", "게시판 ID 매핑이 없거나 다릅니다.")
                continue
            if self.plan.manifest.source_system != LEGACY_SOURCE or not legacy_id.isdigit():
                continue
            if public_boards().filter(pk=board.pk).exists() and (base := primary_path(board)):
                result = resolve_path("/board/list.do", f"iboardmanagerseq={legacy_id}", record_hit=False)
                self.checked["urls"] += 1
                if result != {"kind": "redirect", "location": base, "status": 301}:
                    self.fail("board", legacy_id, "url_mismatch", "구형 목록 주소가 연결되지 않습니다.")

    def deletions(self) -> None:
        for legacy_id in sorted(self.plan.deleted):
            row = self.post_rows.get(legacy_id)
            post = target_post(row) if row else None
            if post is not None and post.deleted_at is None:
                self.fail("post", legacy_id, "deletion_not_applied", "원본에서 삭제한 글이 남아 있습니다.")

    def orphans(self) -> None:
        """매핑이 가리키는 대상이 없거나 두 원본 ID 가 한 대상을 가리키는지."""
        for entity, rows in (("post", self.post_rows), ("asset", self.asset_rows), ("board", self.board_rows)):
            for legacy_id, row in rows.items():
                if not _target_exists(entity, row):
                    self.fail(entity, legacy_id, "orphan_map", "ID 매핑이 없는 대상을 가리킵니다.")
            if entity == "board":
                continue  # 여러 원본 게시판을 하나로 합치는 것은 허용한다.
            targets = Counter(row.target_id for row in rows.values())
            for legacy_id, row in rows.items():
                if targets[row.target_id] > 1:
                    self.fail(entity, legacy_id, "duplicate_target", "두 원본 ID 가 같은 대상을 가리킵니다.")

    def board_table(self) -> list[dict[str, Any]]:
        table = []
        for legacy_id in self.plan.boards:
            own = [p for p in self.plan.posts if p.board_legacy_id == legacy_id]
            items = [i for i in self.plan.items.values() if i.source.board_legacy_id == legacy_id]
            imported: Counter[str] = Counter()
            for item in items:
                row = self.post_rows.get(item.source.legacy_id)
                post = target_post(row) if row and row.checksum != DELETED else None
                if post is not None and post.deleted_at is None:
                    imported["public" if post.status == "published" else "private"] += 1
            target = self.plan.mapping.get(legacy_id)
            table.append(
                {
                    "legacy_id": legacy_id,
                    "target": target.slug if isinstance(target, Board) else "-",
                    "source_records": len(own),
                    "approved_public": sum(1 for i in items if i.public),
                    "approved_private": sum(1 for i in items if not i.public),
                    "imported_public": imported["public"],
                    "imported_private": imported["private"],
                    "excluded": len(own) - len(items),
                }
            )
        return table


def _target_exists(entity: str, row: LegacyIdMap) -> bool:
    if entity == "post":
        return target_post(row) is not None
    if entity == "board":
        return row.target_id.isdigit() and Board.objects.filter(pk=int(row.target_id)).exists()
    try:
        return MediaAsset.objects.filter(pk=row.target_id).exists()
    except ValueError:
        return False


def reconcile(adapter: SourceAdapter, mapping_path: Path, exceptions_path: Path, outcome: Outcome) -> None:
    exceptions = load_exceptions(exceptions_path)
    plan = build_plan(adapter, mapping_path)
    outcome.issues += plan.issues
    checker = _Checker(plan, outcome)
    for legacy_id, item in plan.items.items():
        checker.post(legacy_id, item)
    checker.files()
    checker.boards()
    checker.deletions()
    checker.orphans()

    remaining: list[Issue] = []
    approved: list[dict[str, str]] = []
    for issue in outcome.issues:
        exception = _matching(issue, exceptions)
        if exception is None:
            remaining.append(issue)
        else:
            approved.append(
                {
                    "entity_type": issue.entity_type,
                    "legacy_id": issue.legacy_id,
                    "code": issue.code,
                    "reason": exception["reason"],
                    "approved_by": exception["approved_by"],
                }
            )
    outcome.issues = remaining
    outcome.data = {
        "stats": {"checked": dict(checker.checked), "approved_exceptions": len(approved)},
        "boards": checker.board_table(),
        "skipped_boards": plan.skipped_boards,
        "approved_exceptions": approved,
        "rerun_check": "legacy_dryrun 을 다시 실행해 create/update/delete 가 모두 0 인지 확인하세요.",
    }
