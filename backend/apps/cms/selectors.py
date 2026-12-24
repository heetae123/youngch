"""공개 조회용 queryset (페이지)."""

from __future__ import annotations

from django.db.models import QuerySet

from .models import Page


def public_pages() -> QuerySet[Page]:
    """방문자에게 보여도 되는 페이지: 게시됨 + 공개 + 삭제 안 됨 + 게시 리비전 존재."""
    return Page.objects.filter(
        status=Page.Status.PUBLISHED,
        access=Page.Access.PUBLIC,
        deleted_at__isnull=True,
        published_revision__isnull=False,
    ).select_related("published_revision")
