"""SEO·주소 API 스키마."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.legacy.models import LegacyIdMap, MigrationRun

from .models import UrlRedirect, UrlRoute


class SeoMetadataSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    description = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    og_asset_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    noindex = serializers.BooleanField(required=False, default=False)


class RoutePathSerializer(serializers.Serializer):
    path = serializers.CharField(max_length=255)


class RouteActiveSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()


class RouteSerializer(serializers.ModelSerializer):
    target = serializers.SerializerMethodField()

    class Meta:
        model = UrlRoute
        fields = ["id", "path", "target_type", "target", "is_primary", "is_active"]

    def get_target(self, route: UrlRoute) -> dict[str, Any]:
        if route.page is not None:
            return {"id": route.page.pk, "title": route.page.title}
        assert route.board is not None
        return {"id": route.board.pk, "title": route.board.name}


class RedirectInputSerializer(serializers.Serializer):
    source_path = serializers.CharField(max_length=1000)
    source_query = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    # 앞뒤 공백 외의 검증은 services.save_redirect 가 담당한다.
    target_path = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    status_code = serializers.ChoiceField(choices=UrlRedirect.Status.choices, required=False)
    is_active = serializers.BooleanField(required=False)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)


class RedirectSerializer(serializers.ModelSerializer):
    class Meta:
        model = UrlRedirect
        fields = [
            "id", "source_path", "source_query", "target_path", "status_code", "is_active", "note",
            "hit_count", "last_hit_at", "created_at", "updated_at",
        ]  # fmt: skip


class LegacyIdMapSerializer(serializers.ModelSerializer):
    run_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = LegacyIdMap
        fields = [
            "id", "source_system", "entity_type", "legacy_id", "target_type", "target_id",
            "locally_modified", "run_id", "created_at", "updated_at",
        ]  # fmt: skip


class MigrationRunSerializer(serializers.ModelSerializer):
    error_count = serializers.IntegerField(read_only=True)
    warning_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = MigrationRun
        fields = [
            "id", "source_system", "mode", "status", "source_fingerprint", "stats",
            "started_at", "finished_at", "error_count", "warning_count",
        ]  # fmt: skip
