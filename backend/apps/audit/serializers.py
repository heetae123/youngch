"""감사 기록 응답 형태와 조회 조건 (계약 2.3)."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.accounts.models import User

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "created_at",
            "actor",
            "action",
            "resource_type",
            "resource_id",
            "resource_label",
            "summary",
            "request_id",
        ]
        read_only_fields = fields

    def get_actor(self, entry: AuditLog) -> dict[str, Any] | None:
        if entry.actor_id is None or entry.actor is None:
            return None
        return {"id": entry.actor_id, "name": entry.actor_display}


class AuditActorSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="label", read_only=True)

    class Meta:
        model = User
        fields = ["id", "name", "username"]
        read_only_fields = fields


class AuditFilterSerializer(serializers.Serializer):
    action = serializers.CharField(max_length=60, required=False)
    resource_type = serializers.CharField(max_length=40, required=False)
    resource_id = serializers.CharField(max_length=64, required=False)
    actor = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
