"""원본 → 적재 계획. dry-run·import·verify 가 같은 계획을 쓴다. 여기서는 DB·저장소에 쓰지 않는다."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.exceptions import ValidationError

from apps.boards.models import Board
from apps.media.validation import split_extension, validate_upload

from .adapters import LegacyBoard, LegacyFileRef, LegacyPost, SourceAdapter, SourceError, SourceManifest
from .transform import TEMP_PATH_MARKER, TransformResult, legacy_path, transform_html

ERROR = "error"
WARNING = "warning"
_ID_LIMIT = 100  # LegacyIdMap.legacy_id 길이


@dataclass(frozen=True)
class Issue:
    entity_type: str
    legacy_id: str
    code: str
    message: str
    severity: str = ERROR
    context: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        row: dict[str, Any] = {
            "severity": self.severity,
            "entity_type": self.entity_type,
            "legacy_id": self.legacy_id,
            "code": self.code,
            "message": self.message,
        }
        if self.context:
            row["context"] = self.context
        return row


@dataclass
class FilePlan:
    key: str
    ref: LegacyFileRef
    status: str  # "ok" 또는 오류 코드
    message: str = ""
    sha256: str = ""
    size: int = 0
    #: 공개 글 중 하나라도 참조하면 True. 아니면 비공개 에셋으로 저장한다.
    public: bool = False

    @property
    def ok(self) -> bool:
        return self.status == "ok"


@dataclass
class PostPlan:
    source: LegacyPost
    board: Board
    title: str
    author_display: str
    body: str
    public: bool
    file_keys: list[str]
    analysis: TransformResult
    checksum: str = ""


@dataclass
class Plan:
    manifest: SourceManifest
    boards: dict[str, LegacyBoard]
    posts: list[LegacyPost]
    #: 원본 게시판 ID → 승인된 대상 게시판
    mapping: dict[str, Board]
    skipped_boards: dict[str, str]
    items: dict[str, PostPlan]
    files: dict[str, FilePlan]
    paths: dict[str, str]  # 원본 경로 → 파일 key
    deleted: set[str]
    excluded: dict[str, str]  # 원본 글 ID → 제외 사유
    issues: list[Issue]


def file_key(ref: LegacyFileRef) -> str:
    key = ref.legacy_id or ref.original_path
    return key if len(key) <= _ID_LIMIT else "key:" + hashlib.sha256(key.encode("utf-8")).hexdigest()


def read_file(adapter: SourceAdapter, ref: LegacyFileRef) -> bytes | None:
    handle = adapter.open_file(ref)
    if handle is None:
        return None
    with handle:
        return handle.read()


def check_file(adapter: SourceAdapter, ref: LegacyFileRef) -> FilePlan:
    key = file_key(ref)
    data = read_file(adapter, ref)
    if data is None:
        return FilePlan(key, ref, "file_missing", "원본에 파일이 없습니다.")
    sha = hashlib.sha256(data).hexdigest()
    result = FilePlan(key, ref, "ok", sha256=sha, size=len(data))
    if (ref.sha256 and ref.sha256.lower() != sha) or (ref.size is not None and ref.size != len(data)):
        result.status, result.message = "file_checksum_mismatch", "원본이 알려 준 해시·크기와 파일 내용이 다릅니다."
        return result
    try:
        validate_upload(SimpleUploadedFile(ref.original_name, data))
    except ValidationError as exc:
        detail: Any = exc.detail
        reason = str(detail["file"][0]) if isinstance(detail, dict) and detail.get("file") else "검증 실패"
        result.status, result.message = "file_rejected", reason
    return result


def load_mapping(path: Path) -> dict[str, dict[str, str]]:
    """{"boards": {"<원본 ID>": {"slug": "..."} | {"skip": "사유"}}}. 파일이 없으면 승인 없음."""
    if not path.is_file():
        return {}
    try:
        boards = json.loads(path.read_text(encoding="utf-8-sig"))["boards"]
        result = {str(k): {str(a): str(b) for a, b in v.items()} for k, v in boards.items()}
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise SourceError("매핑 파일 형식이 올바르지 않습니다.") from None
    for entry in result.values():
        if not (bool(entry.get("slug")) ^ bool(entry.get("skip"))):
            raise SourceError("매핑 항목에는 slug 와 skip(사유) 중 하나만 있어야 합니다.")
    return result


def has_encoding_problem(*values: str) -> bool:
    return any("\ufffd" in value or "\x00" in value for value in values)


def _checksum(plan: PostPlan, files: dict[str, FilePlan]) -> str:
    """정규화한 원본 레코드의 해시. 조회수는 내용 변경이 아니라서 뺀다."""
    post = plan.source
    record = {
        "board": post.board_legacy_id,
        "title": plan.title,
        "body": plan.body,
        "author": plan.author_display,
        "created": post.created_at.isoformat() if post.created_at else None,
        "updated": post.updated_at.isoformat() if post.updated_at else None,
        "public": plan.public,
        "pinned": post.is_pinned,
        "files": [(k, files[k].ref.original_name, files[k].status, files[k].sha256) for k in plan.file_keys],
    }
    return hashlib.sha256(json.dumps(record, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _clean_text(value: str) -> str:
    return value.replace("\x00", "")


def build_plan(adapter: SourceAdapter, mapping_path: Path) -> Plan:
    manifest = adapter.manifest()
    boards = {board.legacy_id: board for board in adapter.iter_boards()}
    posts = list(adapter.iter_posts())
    deleted = adapter.deleted_ids("post")
    issues: list[Issue] = []

    approved = load_mapping(mapping_path)
    targets = {b.slug: b for b in Board.objects.filter(slug__in=[v["slug"] for v in approved.values() if "slug" in v])}
    mapping: dict[str, Board] = {}
    skipped: dict[str, str] = {}
    per_board = Counter(post.board_legacy_id for post in posts)
    for legacy_id in boards:
        entry = approved.get(legacy_id)
        usage = {"posts": per_board[legacy_id]}
        if entry is None:
            message = "승인된 게시판 매핑이 없어 이관하지 않습니다."
            issues.append(Issue("board", legacy_id, "unmapped_board", message, context=usage))
        elif "skip" in entry:
            skipped[legacy_id] = entry["skip"]
        elif entry["slug"] not in targets:
            message = f"매핑한 게시판이 없습니다: {entry['slug']}"
            issues.append(Issue("board", legacy_id, "target_board_missing", message, context=usage))
        else:
            mapping[legacy_id] = targets[entry["slug"]]

    files: dict[str, FilePlan] = {}
    paths: dict[str, str] = {}
    for post in posts:
        for ref in post.attachments:
            key = file_key(ref)
            if key not in files:
                files[key] = check_file(adapter, ref)
            if (path := legacy_path(ref.original_path)) is not None:
                paths.setdefault(path, key)

    counts = Counter(post.legacy_id for post in posts)
    items: dict[str, PostPlan] = {}
    excluded: dict[str, str] = {}

    def exclude(post: LegacyPost, code: str, message: str) -> None:
        excluded[post.legacy_id] = code
        issues.append(Issue("post", post.legacy_id, code, message))

    for post in posts:
        legacy_id = post.legacy_id
        if legacy_id in excluded or legacy_id in deleted:
            continue
        if counts[legacy_id] > 1:
            exclude(
                post, "duplicate_legacy_id", f"같은 원본 ID 가 {counts[legacy_id]}건이라 어느 것도 이관하지 않습니다."
            )
            continue
        if not legacy_id or len(legacy_id) > _ID_LIMIT:
            exclude(post, "invalid_legacy_id", "원본 ID 가 비었거나 너무 깁니다.")
            continue
        if post.board_legacy_id not in boards:
            exclude(post, "unknown_board", "게시판 목록에 없는 게시판의 글입니다.")
            continue
        if post.board_legacy_id not in mapping:
            excluded[legacy_id] = "board_not_migrated"
            continue
        if post.created_at is None:
            exclude(post, "invalid_date", "작성일이 없거나 시간대가 없어 해석할 수 없습니다.")
            continue
        title = _clean_text(post.title).strip()
        if not title:
            exclude(post, "invalid_title", "제목이 비어 있습니다.")
            continue
        author = _clean_text(post.author_name).strip()
        if has_encoding_problem(post.title, post.body_html, post.author_name):
            issues.append(Issue("post", legacy_id, "encoding_problem", "깨진 문자가 있습니다.", WARNING))
        if len(title) > 200:
            issues.append(Issue("post", legacy_id, "title_truncated", "제목을 200자로 잘랐습니다.", WARNING))
        if len(author) > 80:
            issues.append(Issue("post", legacy_id, "author_truncated", "작성자 표시를 80자로 잘랐습니다.", WARNING))

        body = _clean_text(post.body_html)
        analysis = transform_html(
            body,
            known_paths=set(paths),
            resolve=lambda path: "/" if files[paths[path]].ok else None,
            legacy_hosts=manifest.legacy_hosts,
            upload_prefixes=manifest.upload_prefixes,
        )
        keys = [file_key(ref) for ref in post.attachments]
        keys += [paths[path] for path in analysis.referenced_paths]
        keys = list(dict.fromkeys(keys))
        # 비공개 게시판의 글은 글 자체가 공개 표시여도 게시하지 않는다.
        public = post.is_public and boards[post.board_legacy_id].is_public
        for key in keys:
            files[key].public = files[key].public or public
            if not files[key].ok:
                issues.append(Issue("post", legacy_id, files[key].status, files[key].message, context={"file": key}))
        if analysis.unknown_links:
            extension = sorted({split_extension(p.rsplit("/", 1)[-1])[1].lower() for p in analysis.unknown_links})
            context: dict[str, Any] = {"count": len(analysis.unknown_links), "extensions": extension}
            if public:
                context["links"] = analysis.unknown_links
            message = "본문의 원본 파일 링크에 해당하는 파일이 없어 제거합니다."
            issues.append(Issue("post", legacy_id, "broken_link", message, context=context))
        temp = analysis.temp_references or any(TEMP_PATH_MARKER in ref.original_path for ref in post.attachments)
        if temp:
            message = "임시 저장 경로를 참조합니다. 영구 보관 파일인지 확인해 주세요."
            issues.append(Issue("post", legacy_id, "temp_path_reference", message, WARNING))
        post.extra["youtube_video_ids"] = analysis.youtube_ids

        item = PostPlan(
            source=post,
            board=mapping[post.board_legacy_id],
            title=title[:200].strip(),
            author_display=author[:80].strip(),
            body=body,
            public=public,
            file_keys=keys,
            analysis=analysis,
        )
        item.checksum = _checksum(item, files)
        items[legacy_id] = item

    return Plan(manifest, boards, posts, mapping, skipped, items, files, paths, deleted, excluded, issues)


def video_id_of(item: PostPlan) -> str:
    ids = item.analysis.youtube_ids
    return ids[0] if ids and item.board.type == Board.Type.VIDEO else ""


def issue_counts(issues: Iterable[Issue]) -> dict[str, int]:
    counter = Counter(issue.severity for issue in issues)
    return {"errors": counter[ERROR], "warnings": counter[WARNING]}
