"""관리 게시판·게시글 API(계약 2.8, 2.9). 뷰는 권한 판정 후 services 를 부르는 얇은 층이다.

게시글 by-id 는 post.edit 또는 post.publish(전역·위임, scope=own 이면 본인 글)가 있어야 한다.
board.manage 만으로는 게시글을 읽거나 고칠 수 없다.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any, cast

from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import (
    IsStaffUser,
    accessible_page_ids,
    can_board,
    can_delete_post,
    can_post,
    has_cap,
    require,
)
from apps.core.exceptions import ConflictError
from apps.core.pagination import StandardPagination
from apps.core.sanitize import INTERNAL_FILE_PREFIX
from apps.seo.services import board_paths, seo_dict

from . import services
from .models import Board, Post, PostAttachment, PostRevision
from .presenters import (
    admin_board_dict,
    admin_post_detail,
    admin_post_item,
    board_option,
    public_attachments,
    public_post_body,
    revision_detail,
    revision_item,
)
from .selectors import visible_admin_boards, visible_admin_posts
from .serializers import (
    BoardCreateSerializer,
    BoardUpdateSerializer,
    LockSerializer,
    PinSerializer,
    PostCreateSerializer,
    PostDraftSerializer,
    PostListQuerySerializer,
    PublishSerializer,
)

VIEW_ACTIONS = ("post.edit", "post.publish")
_PUBLIC_FILE_RE = re.compile(re.escape(INTERNAL_FILE_PREFIX) + r"([0-9a-fA-F-]{36})(?:/[^\"'\s<>?#]*)?")


def _user(request: Request) -> User:
    return cast(User, request.user)


def _validated(serializer_class: type[serializers.Serializer], data: Any, *, partial: bool = False) -> dict[str, Any]:
    serializer = serializer_class(data=data, partial=partial)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _required_lock(data: dict[str, Any]) -> int:
    if data.get("lock_version") is None:
        raise ConflictError(
            "lock_version 값이 필요합니다. 최신 내용을 다시 불러와 주세요.", code="lock_version_required"
        )
    return data["lock_version"]


def _get_post(request: Request, pk: int, actions: Sequence[str] = VIEW_ACTIONS) -> Post:
    post = get_object_or_404(Post.objects.select_related("board", "published_revision"), pk=pk)
    if not any(can_post(request.user, action, post) for action in actions):
        raise PermissionDenied()
    return post


def _get_revision(post: Post, rev_id: int) -> PostRevision:
    queryset = PostRevision.objects.select_related("created_by", "restored_from")
    return get_object_or_404(queryset, pk=rev_id, post=post)


def _detail(request: Request, post_id: int, http_status: int = status.HTTP_200_OK) -> Response:
    post = Post.objects.select_related("board", "published_revision").get(pk=post_id)
    path = board_paths([post.board_id]).get(post.board_id)
    return Response(admin_post_detail(post, user=_user(request), board_path=path), status=http_status)


def _board_payload(request: Request, boards: list[Board]) -> list[dict[str, Any]]:
    ids = [board.pk for board in boards]
    paths = board_paths(ids)
    counts = dict(
        Post.objects.filter(board_id__in=ids, deleted_at__isnull=True)
        .values_list("board_id")
        .annotate(total=Count("id"))
        .order_by()
    )
    return [
        admin_board_dict(b, user=_user(request), path=paths.get(b.pk), post_count=counts.get(b.pk, 0)) for b in boards
    ]


class _BoardManageOnWrite(APIView):
    """조회는 관리 계정, 변경은 board.manage."""

    permission_classes: list[type[BasePermission]] = [IsStaffUser]

    def get_permissions(self) -> list[BasePermission]:
        if self.request.method in {"GET", "HEAD", "OPTIONS"}:
            return [IsStaffUser()]
        return [require("board.manage")()]


class BoardListView(_BoardManageOnWrite):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        boards = list(visible_admin_boards(_user(request)).order_by("name", "id"))
        return Response(_board_payload(request, boards))

    @extend_schema(request=BoardCreateSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request) -> Response:
        data = _validated(BoardCreateSerializer, request.data)
        board = services.create_board(actor=_user(request), **data)
        return Response(_board_payload(request, [board])[0], status=status.HTTP_201_CREATED)


class BoardOptionsView(APIView):
    """고르기 목록. 메뉴·역할·페이지 블록에서 게시판을 고르는 사람은 글을 못 고쳐도 이름은 볼 수 있어야 한다."""

    permission_classes = [IsStaffUser]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        user = _user(request)
        picks_boards = (
            has_cap(user, "menu.manage")
            or has_cap(user, "user.manage")
            or accessible_page_ids(user, ("page.edit",)) != set()
        )
        boards = list((Board.objects.all() if picks_boards else visible_admin_boards(user)).order_by("name", "id"))
        paths = board_paths([board.pk for board in boards])
        return Response([board_option(board, path=paths.get(board.pk)) for board in boards])


class BoardDetailView(_BoardManageOnWrite):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, pk: int) -> Response:
        board = get_object_or_404(Board, pk=pk)
        if not visible_admin_boards(_user(request)).filter(pk=pk).exists():
            raise PermissionDenied()
        return Response(_board_payload(request, [board])[0])

    @extend_schema(request=BoardUpdateSerializer, responses=OpenApiTypes.OBJECT)
    def patch(self, request: Request, pk: int) -> Response:
        board = get_object_or_404(Board, pk=pk)
        data = _validated(BoardUpdateSerializer, request.data, partial=True)
        board = services.update_board(board, actor=_user(request), **data)
        return Response(_board_payload(request, [board])[0])

    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        services.delete_board(get_object_or_404(Board, pk=pk), actor=_user(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class PostListView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(parameters=[PostListQuerySerializer], responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        params = _validated(PostListQuerySerializer, request.query_params.dict())
        user = _user(request)
        drafts = PostRevision.objects.filter(post=OuterRef("pk"), frozen_at__isnull=True)
        queryset = visible_admin_posts(user).filter(deleted_at__isnull=not params["deleted"])
        if "board" in params:
            queryset = queryset.filter(board_id=params["board"])
        if "status" in params:
            queryset = queryset.filter(status=params["status"])
        if params["has_draft"] is not None:
            queryset = queryset.filter(Exists(drafts) if params["has_draft"] else ~Exists(drafts))
        if q := params.get("q", "").replace("\x00", ""):
            queryset = queryset.filter(
                Q(published_revision__title__icontains=q)
                | Q(published_revision__body_text__icontains=q)
                | Exists(drafts.filter(Q(title__icontains=q) | Q(body_text__icontains=q)))
            )
        queryset = (
            queryset.select_related("board", "published_revision")
            .prefetch_related(
                Prefetch("revisions", PostRevision.objects.filter(frozen_at__isnull=True), to_attr="open_drafts")
            )
            .order_by("-updated_at", "-id")
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        assert page is not None
        paths = board_paths({post.board_id for post in page})
        items = []
        for post in page:
            open_drafts: list[PostRevision] = getattr(post, "open_drafts", [])
            draft = open_drafts[0] if open_drafts else None
            items.append(admin_post_item(post, user=user, draft=draft, board_path=paths.get(post.board_id)))
        return paginator.get_paginated_response(items)

    @extend_schema(request=PostCreateSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request) -> Response:
        data = _validated(PostCreateSerializer, request.data)
        board_id = data.pop("board_id")
        # 존재 여부보다 권한을 먼저 본다(위임 없는 게시판 id 는 있든 없든 403).
        if not can_board(request.user, "post.edit", board_id):
            raise PermissionDenied()
        board = Board.objects.filter(pk=board_id).first()
        if board is None:
            raise ValidationError({"board_id": ["게시판을 찾을 수 없습니다."]})
        post = services.create_post(board, actor=_user(request), **data)
        return _detail(request, post.pk, status.HTTP_201_CREATED)


class PostDetailView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, pk: int) -> Response:
        return _detail(request, _get_post(request, pk).pk)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        user = _user(request)
        with transaction.atomic():
            # 확인과 삭제 사이에 게시되는 경합을 막기 위해 행을 먼저 잠근다.
            Post.objects.select_for_update().filter(pk=pk).values_list("pk", flat=True).first()
            post = _get_post(request, pk)
            if not can_delete_post(user, post):
                raise PermissionDenied()
            services.soft_delete_post(post, actor=user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PostDraftView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(request=PostDraftSerializer, responses=OpenApiTypes.OBJECT)
    def put(self, request: Request, pk: int) -> Response:
        post = _get_post(request, pk, ["post.edit"])
        data = _validated(PostDraftSerializer, request.data)
        data["lock_version"] = _required_lock(data)
        services.save_post_draft(post, actor=_user(request), **data)
        return _detail(request, post.pk)

    @extend_schema(parameters=[LockSerializer], responses=OpenApiTypes.OBJECT)
    def delete(self, request: Request, pk: int) -> Response:
        post = _get_post(request, pk, ["post.edit"])
        data = _validated(LockSerializer, request.data or request.query_params.dict())
        services.discard_post_draft(post, actor=_user(request), lock_version=data.get("lock_version"))
        return _detail(request, post.pk)


class PostPublishView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(request=PublishSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request, pk: int) -> Response:
        post = _get_post(request, pk, ["post.publish"])
        data = _validated(PublishSerializer, request.data)
        services.publish_post(
            post, actor=_user(request), lock_version=_required_lock(data), published_at=data.get("published_at")
        )
        return _detail(request, post.pk)


class PostUnpublishView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(request=LockSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request, pk: int) -> Response:
        post = _get_post(request, pk, ["post.publish"])
        data = _validated(LockSerializer, request.data)
        services.unpublish_post(post, actor=_user(request), lock_version=_required_lock(data))
        return _detail(request, post.pk)


class PostPinView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(request=PinSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request, pk: int) -> Response:
        post = _get_post(request, pk, ["post.publish"])
        data = _validated(PinSerializer, request.data)
        services.set_post_pinned(post, data["pinned"], actor=_user(request), lock_version=_required_lock(data))
        return _detail(request, post.pk)


class PostUndeleteView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request, pk: int) -> Response:
        post = _get_post(request, pk, ["post.publish"])
        services.undelete_post(post, actor=_user(request))
        return _detail(request, post.pk)


class PostRevisionListView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, pk: int) -> Response:
        post = _get_post(request, pk)
        revisions = post.revisions.select_related("created_by", "restored_from").order_by("-version")
        return Response([revision_item(post, revision) for revision in revisions])


class PostRevisionDetailView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, pk: int, rev_id: int) -> Response:
        post = _get_post(request, pk)
        return Response(revision_detail(post, _get_revision(post, rev_id)))


class PostRestoreView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(request=LockSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request, pk: int, rev_id: int) -> Response:
        post = _get_post(request, pk, ["post.publish"])
        revision = _get_revision(post, rev_id)
        data = _validated(LockSerializer, request.data)
        services.restore_post_revision(post, revision, actor=_user(request), lock_version=_required_lock(data))
        return _detail(request, post.pk)


def _admin_file_url(asset_id: str) -> str:
    return f"/api/v1/admin/media/{asset_id}/download"


def _use_admin_urls(data: dict[str, Any]) -> None:
    """초안 전용 파일은 공개 URL 로는 404 이므로 미리보기에서는 관리 다운로드 주소로 바꾼다."""
    data["body"] = _PUBLIC_FILE_RE.sub(lambda m: _admin_file_url(m.group(1)), data["body"])
    for asset in [data["cover"], *data["images"], *data["files"]]:
        if asset:
            asset["url"] = _admin_file_url(asset["id"])


class PostPreviewView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, pk: int) -> Response:
        post = _get_post(request, pk)
        revision = post.revisions.filter(frozen_at__isnull=True).first() or post.published_revision
        assert revision is not None
        path = board_paths([post.board_id]).get(post.board_id)
        attachments: list[PostAttachment] = public_attachments([revision.pk]).get(revision.pk, [])
        data = public_post_body(post, revision, attachments, board_path=path, sermon=None)
        # 게시 전이라 Sermon 행이 없으므로 초안 metadata(게시 때 확정될 값)를 그대로 보여준다.
        if post.board.type == Board.Type.VIDEO:
            data["sermon"] = revision.metadata.get("sermon")
        data["prev"] = None
        data["next"] = None
        data["seo"] = seo_dict(
            post, path=data["path"], fallback_title=revision.title, fallback_description=data["excerpt"]
        )
        data["seo"]["noindex"] = True
        _use_admin_urls(data)
        response = Response(data)
        response["X-Robots-Tag"] = "noindex"
        response["Cache-Control"] = "no-store"
        return response
