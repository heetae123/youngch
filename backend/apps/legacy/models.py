"""이관 기록 (P10, B13).

실제 카야 원본 형식은 아직 모른다. 여기에는 형식과 무관한 "실행 기록 / 원본 ID 매핑 / 오류"만 둔다.
로그·오류 context 에 비밀번호·상담 내용·개인 식별 정보를 남기지 않는다.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models


class MigrationRun(models.Model):
    class Mode(models.TextChoices):
        INSPECT = "inspect", "원본 조사"
        DRY_RUN = "dry_run", "모의 실행"
        IMPORT = "import", "이관"
        VERIFY = "verify", "대사 검증"

    class Status(models.TextChoices):
        RUNNING = "running", "실행 중"
        SUCCEEDED = "succeeded", "성공"
        FAILED = "failed", "실패"

    source_system = models.CharField(max_length=40)
    mode = models.CharField(max_length=10, choices=Mode.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    #: 원본 번들의 해시(어떤 스냅샷으로 돌렸는지 식별).
    source_fingerprint = models.CharField(max_length=64, blank=True)
    stats = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "migration_runs"
        ordering = ["-started_at", "-id"]


class MigrationError(models.Model):
    class Severity(models.TextChoices):
        WARNING = "warning", "경고"
        ERROR = "error", "오류"

    run = models.ForeignKey(MigrationRun, on_delete=models.CASCADE, related_name="errors")
    entity_type = models.CharField(max_length=30)
    legacy_id = models.CharField(max_length=100, blank=True)
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.ERROR)
    code = models.CharField(max_length=60)
    message = models.CharField(max_length=500)
    context = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "migration_errors"
        ordering = ["id"]


class LegacyIdMap(models.Model):
    """원본 시스템의 ID → 신규 콘텐츠 ID. 재실행 멱등성과 구형 URL 연결의 근거."""

    source_system = models.CharField(max_length=40)
    entity_type = models.CharField(max_length=30)  # board | post | page | asset | menu
    legacy_id = models.CharField(max_length=100)
    target_type = models.CharField(max_length=30)
    target_id = models.CharField(max_length=64)
    #: 마지막으로 반영한 원본 레코드의 체크섬(변경분 감지).
    checksum = models.CharField(max_length=64, blank=True)
    #: 이관 후 관리자가 신규 사이트에서 고친 경우 재실행이 덮어쓰지 않도록 표시한다.
    locally_modified = models.BooleanField(default=False)
    run = models.ForeignKey(MigrationRun, null=True, blank=True, on_delete=models.SET_NULL, related_name="id_maps")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "legacy_id_map"
        constraints = [
            models.UniqueConstraint(fields=["source_system", "entity_type", "legacy_id"], name="uniq_legacy_key")
        ]
        indexes = [models.Index(fields=["target_type", "target_id"], name="legacy_target_idx")]
