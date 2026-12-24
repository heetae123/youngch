"""조회용 queryset.

공개 API·검색·sitemap·블록 hydrate 는 반드시 public_boards / public_posts 만 쓴다.
여기를 거치지 않고 Post.objects 를 공개 응답에 직접 쓰면 비공개 글이 새어 나간다.

관리 화면 범위(visible_admin_posts)는 게시글 권한만 본다. board.manage 는 게시판 설정 권한이지
게시글(초안 포함) 열람 권한이 아니다.
"""

from __future__ import annotations

from django.db.models import Q, QuerySet

from apps.accounts.models import User
from apps.accounts.permissions import has_cap, role_ids

from .models import Board, BoardPermission, Post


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


def _has_global_post_cap(user: User) -> bool:
    return has_cap(user, "post.edit") or has_cap(user, "post.publish")


def visible_admin_boards(user: User) -> QuerySet[Board]:
    """관리 화면에서 게시판(설정 정보)을 볼 수 있는 범위."""
    if _has_global_post_cap(user) or has_cap(user, "board.manage"):
        return Board.objects.all()
    granted = BoardPermission.objects.filter(role_id__in=role_ids(user)).values("board_id")
    return Board.objects.filter(pk__in=granted)


def visible_admin_posts(user: User) -> QuerySet[Post]:
    """볼 수 있는 게시글(삭제 포함). can_post(edit|publish) 와 같은 판정을 queryset 으로 옮긴 것."""
    queryset = Post.objects.all()
    if _has_global_post_cap(user):
        return queryset
    all_boards: set[int] = set()
    own_boards: set[int] = set()
    grants = BoardPermission.objects.filter(role_id__in=role_ids(user)).values_list("board_id", "scope")
    for board_id, scope in grants:
        (all_boards if scope == BoardPermission.Scope.ALL else own_boards).add(board_id)
    return queryset.filter(Q(board_id__in=all_boards) | Q(board_id__in=own_boards, author_id=user.pk))
