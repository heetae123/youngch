"""공개 조회용 queryset. 공개 API·검색·sitemap·블록 hydrate 는 반드시 이 함수들만 쓴다.

여기를 거치지 않고 Post.objects 를 공개 응답에 직접 쓰면 비공개 글이 새어 나간다.
"""

from __future__ import annotations

from django.db.models import QuerySet

from .models import Board, Post


def public_boards() -> QuerySet[Board]:
    return Board.objects.filter(status=Board.Status.ACTIVE, access=Board.Access.PUBLIC)


def public_posts(board: Board | None = None) -> QuerySet[Post]:
    """방문자에게 보여도 되는 게시글. 게시판 공개 조건까지 함께 건다."""
    queryset = Post.objects.filter(
        status=Post.Status.PUBLISHED,
        published_revision__isnull=False,
        deleted_at__isnull=True,
        board__status=Board.Status.ACTIVE,
        board__access=Board.Access.PUBLIC,
    ).select_related("board", "published_revision")
    if board is not None:
        queryset = queryset.filter(board=board)
    return queryset.order_by("-pinned", "-published_at", "-id")
