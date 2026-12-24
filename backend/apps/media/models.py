"""미디어·첨부 (P08, B07).

실제 바이트는 저장소(STORAGES['default'])에, DB 에는 논리 에셋만 둔다.
URL 은 저장 경로와 무관한 에셋 id(UUID) 기반이며, 다운로드는 항상 권한 검사를 거친다.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class MediaAsset(TimeStampedModel):
    class Visibility(models.TextChoices):
        PUBLIC = "public", "공개 가능"
        PRIVATE = "private", "비공개"

    class Kind(models.TextChoices):
        IMAGE = "image", "이미지"
        DOCUMENT = "document", "문서"
        OTHER = "other", "기타"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    storage_key = models.CharField(max_length=255, unique=True)
    original_filename = models.CharField(max_length=255)
    mime = models.CharField(max_length=127)
    size = models.BigIntegerField()
    sha256 = models.CharField(max_length=64, db_index=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.OTHER, db_index=True)
    #: public 이어도 "게시된 공개 콘텐츠가 참조할 때"만 방문자에게 전달된다(services.is_publicly_reachable).
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PUBLIC)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    alt_text = models.CharField("대체 텍스트", max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="media_assets"
    )
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "media_assets"
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=models.Q(size__gte=0), name="media_size_nonnegative")]

    def __str__(self) -> str:
        return self.original_filename
