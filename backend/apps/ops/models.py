"""운영 (P11, B12)."""

from __future__ import annotations

from django.conf import settings
from django.db import models


class BackupCatalog(models.Model):
    class Kind(models.TextChoices):
        DATABASE = "db", "DB"
        MEDIA = "media", "파일"

    class VerifyStatus(models.TextChoices):
        PENDING = "pending", "미검증"
        PASSED = "passed", "복원 검증 통과"
        FAILED = "failed", "복원 검증 실패"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    #: BACKUP_ROOT 기준 상대 경로.
    path = models.CharField(max_length=255)
    size = models.BigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    verify_status = models.CharField(max_length=10, choices=VerifyStatus.choices, default=VerifyStatus.PENDING)
    verified_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "backup_catalog"
        ordering = ["-created_at"]
