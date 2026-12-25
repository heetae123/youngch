"""관리 API 입력 검증. 도메인 규칙(설정 스키마·첨부·sermon)은 services 가 다시 확인한다."""

from __future__ import annotations

from rest_framework import serializers

from .models import Board, Post

_MAX_ID = 2**63 - 1


class BoardCreateSerializer(serializers.Serializer):
    slug = serializers.SlugField(max_length=80)
    name = serializers.CharField(max_length=80)
    type = serializers.ChoiceField(choices=Board.Type.choices)
    description = serializers.CharField(max_length=255, allow_blank=True, required=False)
    access = serializers.ChoiceField(choices=Board.Access.choices, required=False)
    settings = serializers.DictField(required=False)
    path = serializers.CharField(max_length=255, allow_blank=True, required=False)
    requirement_id = serializers.CharField(max_length=10, allow_blank=True, required=False)


class BoardUpdateSerializer(BoardCreateSerializer):
    """PATCH 용(partial=True 로 쓴다)."""

    status = serializers.ChoiceField(choices=Board.Status.choices, required=False)


class AttachmentSerializer(serializers.Serializer):
    asset_id = serializers.UUIDField()
    role = serializers.ChoiceField(choices=["file", "image", "cover", "inline"], default="file")
    caption = serializers.CharField(max_length=255, allow_blank=True, required=False)


class PostContentSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    body = serializers.CharField(allow_blank=True, required=False, default="", trim_whitespace=False)
    metadata = serializers.DictField(required=False)
    attachments = AttachmentSerializer(many=True, required=False)


class PostCreateSerializer(PostContentSerializer):
    board_id = serializers.IntegerField(min_value=1, max_value=_MAX_ID)
    author_display = serializers.CharField(max_length=80, allow_blank=True, required=False)


class PostDraftSerializer(PostContentSerializer):
    change_note = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")
    lock_version = serializers.IntegerField(min_value=0, required=False)


class LockSerializer(serializers.Serializer):
    lock_version = serializers.IntegerField(min_value=0, required=False)


class PublishSerializer(LockSerializer):
    published_at = serializers.DateTimeField(required=False, allow_null=True)


class PinSerializer(LockSerializer):
    pinned = serializers.BooleanField()


class PostListQuerySerializer(serializers.Serializer):
    board = serializers.IntegerField(min_value=1, max_value=_MAX_ID, required=False)
    status = serializers.ChoiceField(choices=Post.Status.choices, required=False)
    q = serializers.CharField(max_length=100, required=False, allow_blank=True)
    has_draft = serializers.BooleanField(required=False, allow_null=True, default=None)
    deleted = serializers.BooleanField(required=False, default=False)
