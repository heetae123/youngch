"""미디어 관리 API 입력 스키마."""

from __future__ import annotations

from rest_framework import serializers

from .models import MediaAsset


class MediaUploadSerializer(serializers.Serializer):
    file = serializers.FileField(allow_empty_file=True)  # 빈 파일 거부는 validation 이 담당
    alt_text = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    visibility = serializers.ChoiceField(
        choices=MediaAsset.Visibility.choices, required=False, default=MediaAsset.Visibility.PUBLIC
    )


class MediaUpdateSerializer(serializers.Serializer):
    alt_text = serializers.CharField(max_length=255, required=False, allow_blank=True)
    visibility = serializers.ChoiceField(choices=MediaAsset.Visibility.choices, required=False)
    original_filename = serializers.CharField(max_length=255, required=False)


class MediaListQuerySerializer(serializers.Serializer):
    q = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    kind = serializers.ChoiceField(choices=MediaAsset.Kind.choices, required=False)
    mine = serializers.BooleanField(required=False, default=False)
