"""게시된 콘텐츠를 ORM 으로 직접 만드는 테스트 도우미.

원칙상 게시는 실제 API 를 거쳐야 하지만, 게시 서비스(cms·boards)는 다른 작업 범위가 소유하고
있어 이 파일이 작성될 때는 없었다. 종단 여정(생성→초안→게시→공개)은 이후 추가되는 통합 테스트가 맡는다.
"""

from __future__ import annotations

import io
from typing import Any

from django.utils import timezone
from PIL import Image

from apps.boards.models import Board, Post, PostAttachment, PostRevision
from apps.cms.models import Page, PageAssetRef, PageBlock, PageRevision
from apps.seo.services import set_primary_route


def image_bytes(fmt: str = "PNG", size: tuple[int, int] = (4, 3)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (10, 20, 30)).save(buffer, format=fmt)
    return buffer.getvalue()


def make_page(
    slug: str,
    *,
    title: str = "",
    status: str = "published",
    access: str = "public",
    path: str | None = None,
    html: str = "",
    assets: tuple[Any, ...] = (),
    deleted: bool = False,
) -> Page:
    page = Page.objects.create(slug=slug, title=title or slug, access=access)
    revision = PageRevision.objects.create(page=page, version=1, title=page.title, frozen_at=timezone.now())
    block = PageBlock.objects.create(revision=revision, type="text", config={"html": html}, position=0)
    for asset in assets:
        PageAssetRef.objects.create(revision=revision, block=block, asset=asset)
    if status != "draft":
        page.published_revision = revision
        page.published_at = timezone.now()
    page.status = status
    page.deleted_at = timezone.now() if deleted else None
    page.save()
    if path:
        set_primary_route(page, path)
    return page


def make_board(
    slug: str, *, name: str = "", status: str = "active", access: str = "public", path: str | None = None
) -> Board:
    board = Board.objects.create(slug=slug, name=name or slug, status=status, access=access)
    if path:
        set_primary_route(board, path)
    return board


def make_post(
    board: Board,
    *,
    title: str = "글",
    body_text: str = "",
    status: str = "published",
    assets: tuple[Any, ...] = (),
    pk: int | None = None,
    author: Any = None,
) -> Post:
    post = Post.objects.create(pk=pk, board=board, author=author)
    revision = PostRevision.objects.create(
        post=post, version=1, title=title, body_text=body_text, frozen_at=timezone.now()
    )
    for position, asset in enumerate(assets):
        PostAttachment.objects.create(revision=revision, asset=asset, position=position)
    if status != "draft":
        post.published_revision = revision
        post.published_at = timezone.now()
    post.status = status
    post.save()
    return post
