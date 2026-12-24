"""미디어 관리 API (계약 2.10)."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponseBase
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsStaffUser, can_upload_media, has_cap
from apps.audit.services import record
from apps.core.exceptions import InUseError
from apps.core.pagination import StandardPagination

from .models import MediaAsset
from .serializers import MediaListQuerySerializer, MediaUpdateSerializer, MediaUploadSerializer
from .services import (
    admin_asset_dict,
    can_download_asset,
    is_in_use,
    store_upload,
    visible_assets_for,
)
from .validation import sanitize_filename, split_extension
from .views_public import IgnoreClientContentNegotiation, file_response


class CanUploadMedia(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        return can_upload_media(request.user)


def _visible_asset(user: Any, asset_id: uuid.UUID) -> MediaAsset:
    asset = visible_assets_for(user).filter(pk=asset_id).first()
    if asset is None:
        raise Http404
    return asset


def _require_owner_or_manager(user: Any, asset: MediaAsset) -> None:
    if not (has_cap(user, "media.manage") or asset.created_by_id == user.pk):
        raise PermissionDenied


class MediaListView(APIView):
    permission_classes = [IsStaffUser, CanUploadMedia]

    @extend_schema(parameters=[MediaListQuerySerializer], responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        query = MediaListQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        filters = query.validated_data
        queryset = visible_assets_for(request.user).order_by("-created_at", "id")
        if filters["q"]:
            queryset = queryset.filter(
                Q(original_filename__icontains=filters["q"]) | Q(alt_text__icontains=filters["q"])
            )
        if filters.get("kind"):
            queryset = queryset.filter(kind=filters["kind"])
        if filters["mine"]:
            queryset = queryset.filter(created_by=request.user)
        paginator = StandardPagination()
        page: list[MediaAsset] = list(paginator.paginate_queryset(queryset, request, view=self) or [])
        return paginator.get_paginated_response([admin_asset_dict(asset) for asset in page])

    @extend_schema(request={"multipart/form-data": MediaUploadSerializer}, responses={201: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        serializer = MediaUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        asset = store_upload(data["file"], actor=request.user, alt_text=data["alt_text"], visibility=data["visibility"])
        record(
            request,
            "media.upload",
            asset,
            summary={"size": asset.size, "mime": asset.mime, "visibility": asset.visibility},
        )
        return Response(admin_asset_dict(asset), status=status.HTTP_201_CREATED)


class MediaDetailView(APIView):
    # 조회는 '목록에서 볼 수 있는 것' — 볼 수 없으면 404.
    permission_classes = [IsStaffUser]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, asset_id: uuid.UUID) -> Response:
        return Response(admin_asset_dict(_visible_asset(request.user, asset_id), with_usage=True))

    @extend_schema(request=MediaUpdateSerializer, responses={200: OpenApiTypes.OBJECT})
    def patch(self, request: Request, asset_id: uuid.UUID) -> Response:
        asset = _visible_asset(request.user, asset_id)
        _require_owner_or_manager(request.user, asset)
        serializer = MediaUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if not data:
            raise ValidationError({"non_field_errors": ["바꿀 값이 없습니다."]})
        if "original_filename" in data:
            data["original_filename"] = _renamed(asset.original_filename, data["original_filename"])
        for field, value in data.items():
            setattr(asset, field, value)
        asset.save(update_fields=[*data, "updated_at"])
        record(request, "media.update", asset, summary={"changes": data})
        return Response(admin_asset_dict(asset))

    @extend_schema(responses={204: None})
    def delete(self, request: Request, asset_id: uuid.UUID) -> Response:
        asset = _visible_asset(request.user, asset_id)
        _require_owner_or_manager(request.user, asset)
        with transaction.atomic():
            # 행 잠금: 삭제 판정 중에 새 참조(FK)가 끼어들지 못하게 한다.
            MediaAsset.objects.select_for_update().get(pk=asset.pk)
            if is_in_use(asset):
                raise InUseError
            asset.deleted_at = timezone.now()
            asset.save(update_fields=["deleted_at", "updated_at"])
            record(request, "media.delete", asset)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _renamed(current: str, requested: str) -> str:
    """새 이름을 정리하되 원래 확장자는 유지한다(형식 위장 방지)."""
    ext = split_extension(current)[1]
    name = sanitize_filename(requested, ext)
    if ext and split_extension(name)[1].lower() != ext.lower():
        name = sanitize_filename(f"{name}.{ext}")
    return name


class MediaDownloadView(APIView):
    permission_classes = [IsStaffUser]
    content_negotiation_class = IgnoreClientContentNegotiation

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request: Request, asset_id: uuid.UUID) -> HttpResponseBase:
        asset = MediaAsset.objects.filter(pk=asset_id, deleted_at__isnull=True).first()
        if asset is None:
            raise Http404
        if not can_download_asset(request.user, asset):
            raise PermissionDenied
        return file_response(asset, disposition="attachment", cache_control="private, no-store")
