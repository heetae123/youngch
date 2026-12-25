"""게시판·게시글 상태 변경(P04, B05·B06·B08).

뷰·seed·이관 도구가 같은 함수를 쓴다. **권한 판정은 호출자(뷰)의 책임**이고,
여기서는 데이터 불변식(리비전 동결, 낙관적 잠금, 첨부 사용 가능 여부, 감사 기록)을 지킨다.
actor=None 은 시스템 호출(seed/ETL)이다.
"""

from __future__ import annotations

import html
import re
import uuid
from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import F, Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.accounts.permissions import has_cap
from apps.audit import services as audit
from apps.cms.blocks import check_json_strings
from apps.core.concurrency import bump_lock_version
from apps.core.exceptions import ConflictError, DeniedWithReason, InUseError
from apps.core.sanitize import sanitize_html, strip_tags
from apps.media.models import MediaAsset
from apps.media.services import extract_asset_ids, visible_assets_for
from apps.seo.services import set_primary_route

from .board_settings import validate_settings
from .models import Board, Post, PostAttachment, PostRevision, Sermon
from .youtube import extract_video_id, is_video_id

MAX_ATTACHMENTS = 100
_BLOCK_END_RE = re.compile(r"(</(?:p|li|h2|h3|h4|tr|td|th|blockquote|figcaption)>|<br\s*/?>)")
_SERMON_TEXT_LIMITS = {"preacher": 80, "scripture": 120, "worship_type": 60}
_SERMON_KEYS = {*_SERMON_TEXT_LIMITS, "preached_on", "video_provider", "external_video_id", "video_url"}
_BOARD_FIELDS = ("slug", "name", "type", "description", "status", "access", "requirement_id")


def _invalid(field: str, message: str) -> ValidationError:
    return ValidationError({field: [message]})


def _check_json(value: Any, field: str) -> None:
    """NUL·서로게이트·과도한 중첩은 DB 에서 500 이 되므로 입력 오류로 돌려준다."""
    try:
        check_json_strings(value)
    except ValidationError as exc:
        raise ValidationError({field: exc.detail}) from None


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise _invalid(field, "올바른 문자열이 아닙니다.")
    _check_json(value, field)
    cleaned = value.strip()
    if required and not cleaned:
        raise _invalid(field, "이 필드는 필수 항목입니다.")
    if len(cleaned) > limit:
        raise _invalid(field, f"{limit}자 이하로 입력해 주세요.")
    return cleaned


# --- 게시판 ----------------------------------------------------------------


def _require_publisher(actor: User | None) -> None:
    """게시판을 여는 것은 그 안의 글을 한꺼번에 게시하는 것과 같다. actor=None 은 시스템 호출."""
    if actor is not None and not has_cap(actor, "post.publish"):
        raise DeniedWithReason("게시판을 공개로 바꾸려면 게시 권한이 필요합니다.")


def _set_board_path(board: Board, path: str) -> None:
    from django.core.exceptions import ValidationError as DjangoValidationError

    try:
        set_primary_route(board, path)
    except DjangoValidationError as exc:
        raise ValidationError({"path": [str(m) for m in exc.messages]}) from exc


def _save_board(board: Board) -> None:
    board.full_clean()
    try:
        with transaction.atomic():
            board.save()
    except IntegrityError:  # 같은 slug 를 동시에 저장한 경우
        raise ValidationError({"slug": ["이미 사용 중인 slug 입니다."]}) from None


@transaction.atomic
def create_board(
    *,
    slug: str,
    name: str,
    type: str,
    actor: User | None,
    description: str = "",
    access: str = "restricted",
    settings: dict[str, Any] | None = None,
    path: str | None = None,
    requirement_id: str = "",
) -> Board:
    if access == Board.Access.PUBLIC:
        _require_publisher(actor)
    _check_json(settings, "settings")
    board = Board(
        slug=slug,
        name=name,
        type=type,
        description=description,
        access=access,
        requirement_id=requirement_id,
        settings=validate_settings(settings, board_type=type),
    )
    _save_board(board)
    if path:
        _set_board_path(board, path)
    audit.record(
        None,
        "board.create",
        board,
        summary={"slug": board.slug, "type": board.type, "access": board.access, "path": path or None},
        actor=actor,
    )
    return board


@transaction.atomic
def update_board(board: Board, *, actor: User | None, **changes: Any) -> Board:
    unknown = sorted(set(changes) - {*_BOARD_FIELDS, "settings", "path"})
    if unknown:
        raise _invalid("non_field_errors", f"변경할 수 없는 항목입니다: {', '.join(unknown)}")
    locked = Board.objects.select_for_update().get(pk=board.pk)
    before_access = locked.access
    opens_access = changes.get("access") == Board.Access.PUBLIC and before_access != Board.Access.PUBLIC
    activates = changes.get("status") == Board.Status.ACTIVE and locked.status != Board.Status.ACTIVE
    if opens_access or activates:
        _require_publisher(actor)
    _check_json(changes.get("settings"), "settings")
    if changes.get("type", locked.type) != locked.type and Post.objects.filter(board=locked).exists():
        # 설교 정보·목록 모양이 종류를 따라가므로, 글이 있는데 바꾸면 이미 쓴 내용이 화면에서 사라진다.
        raise _invalid("type", "글이 있는 게시판의 종류는 바꿀 수 없습니다.")
    changed: list[str] = []
    for field in _BOARD_FIELDS:
        if field in changes and getattr(locked, field) != changes[field]:
            setattr(locked, field, changes[field])
            changed.append(field)
    if "settings" in changes:
        merged = validate_settings(changes["settings"], board_type=locked.type, base=locked.settings or None)
        if merged != locked.settings:
            locked.settings = merged
            changed.append("settings")
    _save_board(locked)
    if changes.get("path"):
        _set_board_path(locked, changes["path"])
        changed.append("path")
    # 한 동작에 감사 기록은 1건. 접근 범위가 바뀌면 그 사실이 드러나는 동작명을 쓴다.
    summary: dict[str, Any] = {"changed": changed}
    action = "board.update"
    if locked.access != before_access:
        action = "board.access_changed"
        summary.update({"before": before_access, "after": locked.access})
    audit.record(None, action, locked, summary=summary, actor=actor)
    board.refresh_from_db()
    return board


@transaction.atomic
def delete_board(board: Board, *, actor: User | None) -> None:
    locked = Board.objects.select_for_update().get(pk=board.pk)
    if Post.objects.filter(board=locked).exists():
        raise InUseError("게시글(삭제된 글 포함)이 있는 게시판은 삭제할 수 없습니다.")
    if locked.menus.exists():
        raise InUseError("메뉴가 연결된 게시판은 삭제할 수 없습니다.")
    audit.record(None, "board.delete", locked, summary={"slug": locked.slug}, actor=actor)
    locked.delete()


# --- 게시글 내부 도우미 ------------------------------------------------------


def _clean_body(body: Any) -> tuple[str, str]:
    if not isinstance(body, str):
        raise _invalid("body", "올바른 문자열이 아닙니다.")
    _check_json(body, "body")
    cleaned = sanitize_html(body)
    plain = " ".join(html.unescape(strip_tags(_BLOCK_END_RE.sub(r"\1 ", cleaned))).split())
    return cleaned, plain


def _clean_sermon(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise _invalid("metadata", "sermon 은 객체 형태여야 합니다.")
    unknown = sorted(str(key) for key in set(raw) - _SERMON_KEYS)
    if unknown:
        raise _invalid("metadata", f"알 수 없는 sermon 항목입니다: {', '.join(unknown)}")
    result: dict[str, Any] = {
        key: _text(raw.get(key) or "", "metadata", limit) for key, limit in _SERMON_TEXT_LIMITS.items()
    }
    preached_on = raw.get("preached_on") or None
    if preached_on is not None:
        try:
            preached_on = date.fromisoformat(preached_on).isoformat()
        except (TypeError, ValueError):
            raise _invalid("metadata", "preached_on 은 YYYY-MM-DD 형식이어야 합니다.") from None
    result["preached_on"] = preached_on
    if (raw.get("video_provider") or "youtube") != "youtube":
        raise _invalid("metadata", "video_provider 는 youtube 만 지원합니다.")
    result["video_provider"] = "youtube"
    url = raw.get("video_url")
    video_id = raw.get("external_video_id") or ""
    if url:
        extracted = extract_video_id(url) if isinstance(url, str) else None
        if extracted is None:
            raise _invalid("metadata", "YouTube 영상 주소를 확인해 주세요.")
        video_id = extracted
    elif video_id and not (isinstance(video_id, str) and is_video_id(video_id)):
        raise _invalid("metadata", "YouTube 영상 ID 형식이 올바르지 않습니다.")
    result["external_video_id"] = video_id
    return result


def _clean_metadata(board: Board, metadata: Any) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        raise _invalid("metadata", "metadata 는 객체 형태여야 합니다.")
    _check_json(metadata, "metadata")
    unknown = sorted(str(key) for key in set(metadata) - {"sermon"})
    if unknown:
        raise _invalid("metadata", f"알 수 없는 항목입니다: {', '.join(unknown)}")
    if metadata.get("sermon") is None:
        return {}
    if board.type != Board.Type.VIDEO:
        raise _invalid("metadata", "sermon 정보는 영상 게시판에서만 쓸 수 있습니다.")
    return {"sermon": _clean_sermon(metadata["sermon"])}


def _parse_attachments(attachments: list[dict[str, Any]]) -> list[tuple[uuid.UUID, str, str]]:
    """(asset_id, role, caption) 목록. inline 역할은 본문에서 다시 만들기 때문에 버린다."""
    rows: list[tuple[uuid.UUID, str, str]] = []
    seen: set[tuple[uuid.UUID, str]] = set()
    _check_json(attachments, "attachments")
    for item in attachments:
        if not isinstance(item, dict):
            raise _invalid("attachments", "첨부 항목 형식이 올바르지 않습니다.")
        role = item.get("role") or PostAttachment.Role.FILE.value
        if role == PostAttachment.Role.INLINE:
            continue
        if role not in PostAttachment.Role.values:
            raise _invalid("attachments", "첨부 역할이 올바르지 않습니다.")
        try:
            asset_id = uuid.UUID(str(item.get("asset_id")))
        except ValueError:
            raise _invalid("attachments", "asset_id 형식이 올바르지 않습니다.") from None
        if (asset_id, role) in seen:
            raise _invalid("attachments", "같은 파일이 같은 역할로 두 번 첨부되었습니다.")
        seen.add((asset_id, role))
        rows.append((asset_id, role, _text(item.get("caption") or "", "attachments", 255)))
    return rows


def _check_assets(ids: set[uuid.UUID], actor: User | None, grandfathered: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    """쓸 수 있는 에셋인지 확인하고 {id: kind} 를 돌려준다.

    grandfathered: 지금 편집 중인 리비전에 이미 붙어 있는 에셋. 다른 사람이 붙인 파일이 있는 글을
    다시 저장할 수 있어야 하므로 '볼 수 있는가' 검사는 건너뛴다(존재·미삭제는 확인).
    """
    alive = dict(MediaAsset.objects.filter(id__in=ids, deleted_at__isnull=True).values_list("id", "kind"))
    allowed = set(alive)
    if actor is not None:
        visible = set(visible_assets_for(actor).filter(id__in=ids).values_list("id", flat=True))
        allowed &= visible | grandfathered
    if ids - allowed:
        raise _invalid("attachments", "첨부할 수 없는 파일이 있습니다(없거나, 삭제되었거나, 사용 권한이 없습니다).")
    return alive


def _build_attachments(
    body: str,
    attachments: list[dict[str, Any]] | None,
    *,
    base: Iterable[PostAttachment],
    actor: User | None,
) -> list[PostAttachment]:
    """저장할 첨부 행(리비전 미지정). attachments=None 이면 기존(base) 비-inline 첨부를 유지한다."""
    base_rows = list(base)
    base_ids = {row.asset_id for row in base_rows}
    if attachments is None:
        rows = [(r.asset_id, r.role, r.caption) for r in base_rows if r.role != PostAttachment.Role.INLINE]
    else:
        rows = _parse_attachments(attachments)
    inline_ids = sorted(extract_asset_ids(body), key=str)
    rows += [(asset_id, PostAttachment.Role.INLINE.value, "") for asset_id in inline_ids]
    if len(rows) > MAX_ATTACHMENTS:
        raise _invalid("attachments", f"첨부는 {MAX_ATTACHMENTS}개까지 가능합니다.")
    kinds = _check_assets({asset_id for asset_id, _, _ in rows}, actor, base_ids)
    for asset_id, role, _ in rows:
        if role in (PostAttachment.Role.IMAGE, PostAttachment.Role.COVER) and kinds[asset_id] != MediaAsset.Kind.IMAGE:
            raise _invalid("attachments", "갤러리·대표 이미지에는 이미지 파일만 쓸 수 있습니다.")
    return [
        PostAttachment(asset_id=asset_id, role=role, caption=caption, position=position)
        for position, (asset_id, role, caption) in enumerate(rows)
    ]


def _write_attachments(revision: PostRevision, rows: list[PostAttachment]) -> None:
    for row in rows:
        row.revision = revision
    PostAttachment.objects.bulk_create(rows)


def _open_draft(post: Post) -> PostRevision | None:
    return PostRevision.objects.filter(post=post, frozen_at__isnull=True).first()


def _next_version(post: Post) -> int:
    return (PostRevision.objects.filter(post=post).aggregate(value=Max("version"))["value"] or 0) + 1


def _lock_post(post: Post, *, allow_deleted: bool = False) -> Post:
    """게시글 행을 잠근다. 트랜잭션 안에서만 호출한다."""
    locked = Post.objects.select_for_update(of=("self",)).select_related("board").get(pk=post.pk)
    if locked.deleted_at is not None and not allow_deleted:
        raise ConflictError("삭제된 게시글입니다. 먼저 복구해 주세요.", code="post_deleted")
    return locked


def _bump(post: Post, lock_version: int | None) -> None:
    if lock_version is not None:
        bump_lock_version(post, lock_version)
    else:
        Post.objects.filter(pk=post.pk).update(lock_version=F("lock_version") + 1)
        post.refresh_from_db(fields=["lock_version"])


def _record(action: str, post: Post, actor: User | None, *, title: str = "", **summary: Any) -> None:
    if not title:
        title = PostRevision.objects.filter(post=post).values_list("title", flat=True).first() or ""
    audit.record(None, action, post, label=title, summary={"board_id": post.board_id, **summary}, actor=actor)


def _sync_sermon(post: Post, revision: PostRevision) -> None:
    """게시 리비전의 metadata 로 Sermon 행을 맞춘다(게시 트랜잭션 안에서만)."""
    data = revision.metadata.get("sermon") if post.board.type == Board.Type.VIDEO else None
    if not data:
        Sermon.objects.filter(post=post).delete()
        return
    preached_on = data.get("preached_on")
    Sermon.objects.update_or_create(
        post=post,
        defaults={
            "preached_on": date.fromisoformat(preached_on) if preached_on else None,
            "preacher": data.get("preacher", ""),
            "scripture": data.get("scripture", ""),
            "worship_type": data.get("worship_type", ""),
            "video_provider": data.get("video_provider", Sermon.Provider.YOUTUBE),
            "external_video_id": data.get("external_video_id", ""),
        },
    )


def _make_live(post: Post, revision: PostRevision, published_at: datetime | None) -> None:
    post.published_revision = revision
    post.status = Post.Status.PUBLISHED
    if published_at is not None:
        post.published_at = published_at
    elif post.published_at is None:
        post.published_at = timezone.now()
    post.save(update_fields=["published_revision", "status", "published_at", "updated_at"])
    _sync_sermon(post, revision)


# --- 게시글 ----------------------------------------------------------------


@transaction.atomic
def create_post(
    board: Board,
    *,
    title: str,
    actor: User | None,
    body: str = "",
    metadata: dict[str, Any] | None = None,
    attachments: list[dict[str, Any]] | None = None,
    author_display: str = "",
) -> Post:
    title = _text(title, "title", 200, required=True)
    if not author_display and actor is not None:
        author_display = actor.label[:80]
    author_display = _text(author_display, "author_display", 80)
    cleaned, plain = _clean_body(body)
    meta = _clean_metadata(board, metadata or {})
    rows = _build_attachments(cleaned, attachments or [], base=[], actor=actor)
    post = Post.objects.create(board=board, author=actor, author_display=author_display)
    revision = PostRevision.objects.create(
        post=post, version=1, title=title, body=cleaned, body_text=plain, metadata=meta, created_by=actor
    )
    _write_attachments(revision, rows)
    _record("post.create", post, actor, title=title, version=1)
    return post


@transaction.atomic
def save_post_draft(
    post: Post,
    *,
    title: str,
    body: str,
    actor: User | None,
    metadata: dict[str, Any] | None = None,
    attachments: list[dict[str, Any]] | None = None,
    change_note: str = "",
    lock_version: int | None = None,
) -> PostRevision:
    """작업 초안을 저장한다. metadata·attachments 가 None 이면 직전 내용을 유지한다."""
    locked = _lock_post(post)
    _bump(locked, lock_version)
    title = _text(title, "title", 200, required=True)
    change_note = _text(change_note, "change_note", 255)
    cleaned, plain = _clean_body(body)
    draft = _open_draft(locked)
    base = draft or locked.published_revision
    if metadata is not None:
        meta = _clean_metadata(locked.board, metadata)
    else:
        meta = dict(base.metadata) if base and locked.board.type == Board.Type.VIDEO else {}
    rows = _build_attachments(cleaned, attachments, base=base.attachments.all() if base else [], actor=actor)
    if draft is None:
        draft = PostRevision(post=locked, version=_next_version(locked))
    else:
        draft.attachments.all().delete()
    draft.title = title
    draft.body = cleaned
    draft.body_text = plain
    draft.metadata = meta
    draft.change_note = change_note
    # 열려 있는 초안의 created_by 는 '마지막 편집자'로 쓴다(PostDetail.editing.updated_by).
    draft.created_by = actor
    draft.save()
    _write_attachments(draft, rows)
    locked.save(update_fields=["updated_at"])
    _record("post.draft_saved", locked, actor, title=title, version=draft.version, change_note=change_note)
    post.refresh_from_db()
    return draft


@transaction.atomic
def discard_post_draft(post: Post, *, actor: User | None, lock_version: int | None = None) -> None:
    locked = _lock_post(post)
    _bump(locked, lock_version)
    if locked.published_revision_id is None:
        raise ConflictError("게시된 적이 없는 글의 초안은 폐기할 수 없습니다.", code="no_published_revision")
    draft = _open_draft(locked)
    if draft is None:
        raise ConflictError("폐기할 작업 초안이 없습니다.", code="no_draft")
    version = draft.version
    draft.delete()
    locked.save(update_fields=["updated_at"])
    _record("post.draft_discarded", locked, actor, version=version)
    post.refresh_from_db()


@transaction.atomic
def publish_post(
    post: Post, *, actor: User | None, lock_version: int | None = None, published_at: datetime | None = None
) -> Post:
    locked = _lock_post(post)
    _bump(locked, lock_version)
    draft = _open_draft(locked)
    if draft is not None:
        draft.frozen_at = timezone.now()
        draft.save(update_fields=["frozen_at", "updated_at"])
        revision = draft
    elif locked.status == Post.Status.HIDDEN and locked.published_revision is not None:
        revision = locked.published_revision
    else:
        raise ConflictError("게시할 변경 사항이 없습니다.", code="nothing_to_publish")
    _make_live(locked, revision, published_at)
    _record("post.publish", locked, actor, title=revision.title, version=revision.version)
    post.refresh_from_db()
    return post


@transaction.atomic
def unpublish_post(post: Post, *, actor: User | None, lock_version: int | None = None) -> Post:
    locked = _lock_post(post)
    _bump(locked, lock_version)
    if locked.status != Post.Status.PUBLISHED:
        raise ConflictError("게시 중인 글이 아닙니다.", code="not_published")
    locked.status = Post.Status.HIDDEN
    locked.save(update_fields=["status", "updated_at"])
    _record("post.unpublish", locked, actor)
    post.refresh_from_db()
    return post


@transaction.atomic
def set_post_pinned(post: Post, pinned: bool, *, actor: User | None, lock_version: int | None = None) -> Post:
    locked = _lock_post(post)
    _bump(locked, lock_version)
    locked.pinned = pinned
    locked.save(update_fields=["pinned", "updated_at"])
    _record("post.pin", locked, actor, pinned=pinned)
    post.refresh_from_db()
    return post


@transaction.atomic
def restore_post_revision(
    post: Post, revision: PostRevision, *, actor: User | None, lock_version: int | None = None
) -> Post:
    """과거(동결) 리비전을 복사한 새 동결 리비전을 만들어 게시한다. 열려 있는 초안은 그대로 둔다."""
    locked = _lock_post(post)
    _bump(locked, lock_version)
    source = PostRevision.objects.filter(pk=revision.pk, post=locked).first()
    if source is None:
        raise _invalid("revision", "이 게시글의 리비전이 아닙니다.")
    if source.frozen_at is None:
        raise ConflictError("작업 초안은 복원 대상이 아닙니다.", code="revision_not_frozen")
    copy = PostRevision.objects.create(
        post=locked,
        version=_next_version(locked),
        title=source.title,
        body=source.body,
        body_text=source.body_text,
        metadata=source.metadata,
        change_note=f"v{source.version} 복원",
        frozen_at=timezone.now(),
        restored_from=source,
        created_by=actor,
    )
    _write_attachments(
        copy,
        [
            PostAttachment(asset_id=a.asset_id, role=a.role, caption=a.caption, position=a.position)
            for a in source.attachments.all()
        ],
    )
    _make_live(locked, copy, None)
    _record("post.restore", locked, actor, title=copy.title, version=copy.version, from_version=source.version)
    post.refresh_from_db()
    return post


@transaction.atomic
def soft_delete_post(post: Post, *, actor: User | None) -> None:
    locked = _lock_post(post)
    _bump(locked, None)
    locked.deleted_at = timezone.now()
    locked.save(update_fields=["deleted_at", "updated_at"])
    _record("post.delete", locked, actor)
    post.refresh_from_db()


@transaction.atomic
def undelete_post(post: Post, *, actor: User | None) -> Post:
    locked = _lock_post(post, allow_deleted=True)
    if locked.deleted_at is None:
        raise ConflictError("삭제된 게시글이 아닙니다.", code="not_deleted")
    _bump(locked, None)
    locked.deleted_at = None
    locked.status = Post.Status.HIDDEN
    locked.save(update_fields=["deleted_at", "status", "updated_at"])
    _record("post.undelete", locked, actor)
    post.refresh_from_db()
    return post
