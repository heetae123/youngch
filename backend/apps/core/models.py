from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    """created_at 은 이관 시 원본 작성일을 보존할 수 있도록 auto_now_add 를 쓰지 않는다(R10)."""

    created_at = models.DateTimeField("생성 시각", default=timezone.now, editable=False, db_index=True)
    updated_at = models.DateTimeField("수정 시각", auto_now=True)

    class Meta:
        abstract = True
