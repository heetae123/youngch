"""관리 API 요청 본문 검증(형식만). 업무 규칙은 services 에 있다."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

_MAX_ID = 2**31 - 1


class PageCreateSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=200)
    slug = serializers.CharField(max_length=80)
    access = serializers.ChoiceField(choices=["public", "restricted"], required=False)
    path = serializers.CharField(max_length=255, required=False, allow_blank=True, allow_null=True)


class PagePatchSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=200, required=False)
    slug = serializers.CharField(max_length=80, required=False)
    access = serializers.ChoiceField(choices=["public", "restricted"], required=False)


class PageDraftSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=200)
    blocks = serializers.ListField(child=serializers.JSONField(), allow_empty=True, max_length=100)
    change_note = serializers.CharField(max_length=255, required=False, allow_blank=True)


class MenuSerializer(serializers.Serializer[Any]):
    parent_id = serializers.IntegerField(min_value=1, max_value=_MAX_ID, required=False, allow_null=True)
    label = serializers.CharField(max_length=60)  # type: ignore[assignment]  # Field.label 과 이름만 겹친다
    target_type = serializers.ChoiceField(choices=["container", "page", "board", "external"], required=False)
    page_id = serializers.IntegerField(min_value=1, max_value=_MAX_ID, required=False, allow_null=True)
    board_id = serializers.IntegerField(min_value=1, max_value=_MAX_ID, required=False, allow_null=True)
    external_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    open_in_new_tab = serializers.BooleanField(required=False)
    visible = serializers.BooleanField(required=False)
    requirement_id = serializers.CharField(max_length=10, required=False, allow_blank=True)


class MenuOrderItemSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField(min_value=1, max_value=_MAX_ID)
    parent_id = serializers.IntegerField(min_value=1, max_value=_MAX_ID, allow_null=True)
    sort_order = serializers.IntegerField(min_value=0, max_value=100_000)


class MenuReorderSerializer(serializers.Serializer[Any]):
    items = serializers.ListField(child=MenuOrderItemSerializer(), allow_empty=False, max_length=500)


class SiteSettingPatchSerializer(serializers.Serializer[Any]):
    value = serializers.DictField()
    revision = serializers.IntegerField(min_value=0, max_value=_MAX_ID)


class ThemePatchSerializer(serializers.Serializer[Any]):
    tokens = serializers.DictField()
    revision = serializers.IntegerField(min_value=0, max_value=_MAX_ID)
