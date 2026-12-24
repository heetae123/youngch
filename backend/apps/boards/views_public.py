"""공개 게시판 API(계약 1.5).

가시성은 selectors.public_boards / public_posts 로만 판정한다. 없는 것과 비공개는 같은 404.
"""

from __future__ import annotations

from typing import Any

from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import StandardPagination
from apps.seo.services import board_paths, seo_dict

from .board_settings import effective_settings
from .models import Board, Post, Sermon
from .presenters import public_attachments, public_post_body, public_post_summaries
from .selectors import public_boards, public_posts


def _board_path(board: Board) -> str | None:
    return board_paths([board.pk]).get(board.pk)


def _neighbor(post: Post, board_path: str | None, *, newer: bool) -> dict[str, Any] | None:
    """게시일(같으면 id) 순서의 이전(더 오래된)/다음(더 새) 공개 글."""
    op = "gt" if newer else "lt"
    condition = Q(**{f"published_at__{op}": post.published_at}) | Q(
        published_at=post.published_at, **{f"pk__{op}": post.pk}
    )
    ordering = ("published_at", "id") if newer else ("-published_at", "-id")
    found = public_posts(post.board).filter(condition).order_by(*ordering).first()
    if found is None or found.published_revision is None:
        return None
    path = f"{board_path}/{found.pk}" if board_path else None
    return {"id": found.pk, "title": found.published_revision.title, "path": path}


class _PublicView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list[Any] = []


class PublicBoardView(_PublicView):
    permission_classes = [AllowAny]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, slug: str) -> Response:
        board = get_object_or_404(public_boards(), slug=slug)
        path = _board_path(board)
        settings = effective_settings(board)
        return Response(
            {
                "id": board.pk,
                "slug": board.slug,
                "name": board.name,
                "type": board.type,
                "description": board.description,
                "path": path,
                "settings": settings,
                "seo": seo_dict(board, path=path, fallback_title=board.name, fallback_description=board.description),
            }
        )


class PublicPostListView(_PublicView):
    permission_classes = [AllowAny]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, slug: str) -> Response:
        board = get_object_or_404(public_boards(), slug=slug)
        queryset = public_posts(board)
        q = request.query_params.get("q", "").replace("\x00", "").strip()[:100]
        if q:
            queryset = queryset.filter(
                Q(published_revision__title__icontains=q) | Q(published_revision__body_text__icontains=q)
            )
        paginator = StandardPagination()
        paginator.page_size = effective_settings(board)["page_size"]
        page = paginator.paginate_queryset(queryset, request, view=self)
        assert page is not None
        return paginator.get_paginated_response(public_post_summaries(page, board_path=_board_path(board)))


class PublicPostDetailView(_PublicView):
    permission_classes = [AllowAny]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, slug: str, post_id: int) -> Response:
        board = get_object_or_404(public_boards(), slug=slug)
        post = get_object_or_404(public_posts(board), pk=post_id)
        revision = post.published_revision
        assert revision is not None
        Post.objects.filter(pk=post.pk).update(view_count=F("view_count") + 1)
        post.view_count += 1
        path = _board_path(board)
        attachments = public_attachments([revision.pk]).get(revision.pk, [])
        data = public_post_body(
            post, revision, attachments, board_path=path, sermon=Sermon.objects.filter(post=post).first()
        )
        data["prev"] = _neighbor(post, path, newer=False)
        data["next"] = _neighbor(post, path, newer=True)
        data["seo"] = seo_dict(
            post, path=data["path"], fallback_title=revision.title, fallback_description=data["excerpt"]
        )
        return Response(data)
