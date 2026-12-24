"""감사 기록 (R07, B11). 수정·삭제 API 를 두지 않는 append-only 테이블."""

from __future__ import annotations

from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs"
    )
    actor_display = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=60, db_index=True)  # 예: page.publish, auth.login_failed
    resource_type = models.CharField(max_length=40, db_index=True, blank=True)
    resource_id = models.CharField(max_length=64, blank=True)
    resource_label = models.CharField(max_length=255, blank=True)
    #: 변경 요약. 비밀번호·본문 전문·개인 민감정보는 넣지 않는다.
    summary = models.JSONField(default=dict, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["resource_type", "resource_id"], name="audit_resource_idx")]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.actor_display} {self.action}"
