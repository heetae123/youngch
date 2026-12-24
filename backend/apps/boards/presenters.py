"""게시글의 공개 표현(PostSummary). 공개 API·블록 hydrate·검색이 같은 형태를 쓴다."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from apps.media.models import MediaAsset
from apps.media.services import asset_public_dict

from .models import Post, PostAttachment, PostRevision, Sermon

EXCERPT_LENGTH = 140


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


def _public_attachments(revision_ids: Iterable[int]) -> dict[int, list[PostAttachment]]:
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
    show_author: bool = True,
    sermon: Sermon | None = None,
) -> dict[str, Any]:
    cover = pick_cover(attachments)
    return {
        "id": post.pk,
        "title": revision.title,
        "path": f"{board_path}/{post.pk}" if board_path else None,
        "author": (post.author_display or None) if show_author else None,
        "published_at": post.published_at.isoformat() if post.published_at else None,
        "pinned": post.pinned,
        "excerpt": revision.body_text[:EXCERPT_LENGTH],
        "cover": asset_public_dict(cover) if cover else None,
        "attachment_count": sum(1 for a in attachments if a.role == PostAttachment.Role.FILE),
        "view_count": post.view_count,
        "sermon": sermon_dict(sermon),
    }


def public_post_summaries(
    posts: Iterable[Post], *, board_path: str | None, show_author: bool = True
) -> list[dict[str, Any]]:
    """public_posts() 로 고른 글 목록을 PostSummary 목록으로 바꾼다(게시 리비전 기준)."""
    post_list = [post for post in posts if post.published_revision_id]
    attachments = _public_attachments(post.published_revision_id for post in post_list)  # type: ignore[misc]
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
                show_author=show_author,
                sermon=sermons.get(post.pk),
            )
        )
    return summaries
