"""게시글의 표현. PostSummary 는 공개 API·블록 hydrate·검색이 같은 형태를 쓴다."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.permissions import can_board, can_delete_post, can_post, has_cap
from apps.core.sanitize import sanitize_html
from apps.media.models import MediaAsset
from apps.media.services import admin_asset_dict, asset_public_dict
from apps.seo.services import post_path

from .board_settings import effective_settings
from .models import Board, Post, PostAttachment, PostRevision, Sermon

EXCERPT_LENGTH = 140


def _time(value: datetime | None) -> str | None:
    return timezone.localtime(value).isoformat() if value else None


def _person(user: User | None) -> dict[str, Any] | None:
    return {"id": user.pk, "name": user.label} if user else None


def sermon_dict(sermon: Sermon | None) -> dict[str, Any] | None:
    if sermon is None:
        return None
    return {
        "preached_on": sermon.preached_on.isoformat() if sermon.preached_on else None,
        "preacher": sermon.preacher,
        "scripture": sermon.scripture,
        "worship_type": sermon.worship_type,
        "video_provider": sermon.video_provider,
        "external_video_id": sermon.external_video_id,
    }


def public_attachments(revision_ids: Iterable[int]) -> dict[int, list[PostAttachment]]:
    """방문자에게 보여도 되는(공개·미삭제 에셋) 첨부를 리비전별로 묶는다."""
    grouped: dict[int, list[PostAttachment]] = {}
    rows = (
        PostAttachment.objects.filter(
            revision_id__in=list(revision_ids),
            asset__deleted_at__isnull=True,
            asset__visibility=MediaAsset.Visibility.PUBLIC,
        )
        .select_related("asset")
        .order_by("position", "id")
    )
    for row in rows:
        grouped.setdefault(row.revision_id, []).append(row)
    return grouped


def pick_cover(attachments: list[PostAttachment]) -> MediaAsset | None:
    """대표 이미지: cover 역할 → 첫 image 역할 → 없음."""
    for role in (PostAttachment.Role.COVER, PostAttachment.Role.IMAGE):
        for attachment in attachments:
            if attachment.role == role and attachment.asset.kind == MediaAsset.Kind.IMAGE:
                return attachment.asset
    return None


def post_summary(
    post: Post,
    revision: PostRevision,
    attachments: list[PostAttachment],
    *,
    board_path: str | None,
    sermon: Sermon | None = None,
) -> dict[str, Any]:
    """게시판 설정에서 숨긴 항목(작성자·조회수)은 여기서 None 으로 비운다."""
    settings = effective_settings(post.board)
    cover = pick_cover(attachments)
    return {
        "id": post.pk,
        "title": revision.title,
        "path": f"{board_path}/{post.pk}" if board_path else None,
        "author": (post.author_display or None) if settings["show_author"] else None,
        "published_at": _time(post.published_at),
        "pinned": post.pinned,
        "excerpt": revision.body_text[:EXCERPT_LENGTH],
        "cover": asset_public_dict(cover) if cover else None,
        "attachment_count": sum(1 for a in attachments if a.role == PostAttachment.Role.FILE),
        "view_count": post.view_count if settings["show_view_count"] else None,
        "sermon": sermon_dict(sermon),
    }


def public_post_summaries(posts: Iterable[Post], *, board_path: str | None) -> list[dict[str, Any]]:
    """public_posts() 로 고른 글 목록을 PostSummary 목록으로 바꾼다(게시 리비전 기준)."""
    post_list = [post for post in posts if post.published_revision_id]
    attachments = public_attachments(post.published_revision_id for post in post_list)  # type: ignore[misc]
    sermons = {s.post_id: s for s in Sermon.objects.filter(post_id__in=[p.pk for p in post_list])}
    summaries = []
    for post in post_list:
        revision = post.published_revision
        assert revision is not None
        summaries.append(
            post_summary(
                post,
                revision,
                attachments.get(revision.pk, []),
                board_path=board_path,
                sermon=sermons.get(post.pk),
            )
        )
    return summaries


def attachment_assets(attachments: list[PostAttachment], role: str) -> list[dict[str, Any]]:
    return [asset_public_dict(a.asset, caption=a.caption or None) for a in attachments if a.role == role]


def public_post_body(
    post: Post,
    revision: PostRevision,
    attachments: list[PostAttachment],
    *,
    board_path: str | None,
    sermon: Sermon | None,
) -> dict[str, Any]:
    """공개 글 상세에서 prev/next/seo 를 뺀 부분. 미리보기도 같은 형태를 쓴다."""
    board = post.board
    data = post_summary(
        post,
        revision,
        attachments,
        board_path=board_path,
        sermon=sermon,
    )
    data.update(
        {
            "body": sanitize_html(revision.body),
            "images": attachment_assets(attachments, PostAttachment.Role.IMAGE),
            "files": attachment_assets(attachments, PostAttachment.Role.FILE),
            "board": {"slug": board.slug, "name": board.name, "path": board_path, "type": board.type},
        }
    )
    return data


# --- 관리 화면 --------------------------------------------------------------


def admin_board_dict(board: Board, *, user: User, path: str | None, post_count: int) -> dict[str, Any]:
    return {
        "id": board.pk,
        "slug": board.slug,
        "name": board.name,
        "type": board.type,
        "description": board.description,
        "status": board.status,
        "access": board.access,
        "settings": effective_settings(board),
        "path": path,
        "post_count": post_count,
        "can_edit_posts": can_board(user, "post.edit", board),
        "can_publish_posts": can_board(user, "post.publish", board),
        # 게시판을 공개·활성으로 바꿀 수 있는가(board.manage + 전역 post.publish).
        "can_change_access": has_cap(user, "board.manage") and has_cap(user, "post.publish"),
        "requirement_id": board.requirement_id,
    }


def board_option(board: Board, *, path: str | None) -> dict[str, Any]:
    """고르기 목록용. 이름과 주소만 담고 설정·글 수는 담지 않는다."""
    return {
        "id": board.pk,
        "slug": board.slug,
        "name": board.name,
        "type": board.type,
        "status": board.status,
        "access": board.access,
        "path": path,
    }


def admin_post_item(post: Post, *, user: User, draft: PostRevision | None, board_path: str | None) -> dict[str, Any]:
    revision = draft or post.published_revision
    return {
        "id": post.pk,
        "board": {"id": post.board_id, "slug": post.board.slug, "name": post.board.name},
        "title": revision.title if revision else "",
        "status": post.status,
        "pinned": post.pinned,
        "author_display": post.author_display,
        "published_at": _time(post.published_at),
        "updated_at": _time(post.updated_at),
        "deleted_at": _time(post.deleted_at),
        "lock_version": post.lock_version,
        "view_count": post.view_count,
        "path": post_path(post, board_path or ""),
        "has_unpublished_changes": draft is not None,
        "can_edit": can_post(user, "post.edit", post),
        "can_publish": can_post(user, "post.publish", post),
    }


def _admin_attachments(revision: PostRevision) -> list[dict[str, Any]]:
    rows = revision.attachments.select_related("asset", "asset__created_by").order_by("position", "id")
    return [
        {"asset": admin_asset_dict(a.asset), "role": a.role, "caption": a.caption, "position": a.position} for a in rows
    ]


def revision_item(post: Post, revision: PostRevision) -> dict[str, Any]:
    return {
        "id": revision.pk,
        "version": revision.version,
        "title": revision.title,
        "change_note": revision.change_note,
        "created_by": _person(revision.created_by),
        "created_at": _time(revision.created_at),
        "frozen_at": _time(revision.frozen_at),
        "is_published": post.published_revision_id == revision.pk,
        "restored_from_version": revision.restored_from.version if revision.restored_from else None,
    }


def revision_detail(post: Post, revision: PostRevision) -> dict[str, Any]:
    return {
        **revision_item(post, revision),
        "body": revision.body,
        "metadata": revision.metadata,
        "attachments": _admin_attachments(revision),
    }


def admin_post_detail(post: Post, *, user: User, board_path: str | None) -> dict[str, Any]:
    draft = post.revisions.filter(frozen_at__isnull=True).select_related("created_by").first()
    editing = draft or post.published_revision
    published = post.published_revision
    board = post.board
    return {
        "id": post.pk,
        "board": {"id": board.pk, "slug": board.slug, "name": board.name, "type": board.type, "path": board_path},
        "status": post.status,
        "pinned": post.pinned,
        "author_display": post.author_display,
        "published_at": _time(post.published_at),
        "updated_at": _time(post.updated_at),
        "deleted_at": _time(post.deleted_at),
        "lock_version": post.lock_version,
        "path": post_path(post, board_path or ""),
        "has_unpublished_changes": draft is not None,
        "can_edit": can_post(user, "post.edit", post),
        "can_publish": can_post(user, "post.publish", post),
        "can_delete": post.deleted_at is None and can_delete_post(user, post),
        "editing": {
            "revision_id": editing.pk,
            "version": editing.version,
            "is_draft": draft is not None,
            "title": editing.title,
            "body": editing.body,
            "metadata": editing.metadata,
            "attachments": _admin_attachments(editing),
            "change_note": editing.change_note,
            "updated_at": _time(editing.updated_at),
            "updated_by": _person(editing.created_by),
        }
        if editing
        else None,
        "published": {
            "revision_id": published.pk,
            "version": published.version,
            "published_at": _time(post.published_at),
        }
        if published
        else None,
        "sermon": sermon_dict(Sermon.objects.filter(post=post).first()),
    }
