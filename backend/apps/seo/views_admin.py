"""SEO·주소·리디렉션 관리 API (계약 2.11)."""

from __future__ import annotations

from typing import Any, cast

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, QuerySet
from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import require
from apps.audit.services import record
from apps.boards.models import Board, Post
from apps.cms.models import Page
from apps.core.exceptions import ConflictError
from apps.core.pagination import StandardPagination
from apps.legacy.models import LegacyIdMap, MigrationRun

from .checks import run_seo_check
from .models import UrlRedirect, UrlRoute
from .serializers import (
    LegacyIdMapSerializer,
    MigrationRunSerializer,
    RedirectInputSerializer,
    RedirectSerializer,
    RouteActiveSerializer,
    RoutePathSerializer,
    RouteSerializer,
    SeoMetadataSerializer,
)
from .services import (
    delete_route,
    get_seo_metadata,
    save_redirect,
    save_seo_metadata,
    set_primary_route,
    set_route_active,
)

SeoManage = require("seo.manage")


def _target(kind: str, pk: int) -> Page | Board | Post:
    queryset: QuerySet[Any]
    if kind == "page":
        queryset = Page.objects.filter(deleted_at__isnull=True)
    elif kind == "board":
        queryset = Board.objects.all()
    elif kind == "post":
        queryset = Post.objects.filter(deleted_at__isnull=True)
    else:
        raise Http404
    target = queryset.filter(pk=pk).first()
    if target is None:
        raise Http404
    return target


def _paginated(view: APIView, request: Request, queryset: QuerySet[Any], serializer: type[Any]) -> Response:
    paginator = StandardPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer(page, many=True).data)


def _search_term(request: Request) -> str:
    return request.query_params.get("q", "").replace("\x00", "").strip()[:100]


class _SeoAdminView(APIView):
    permission_classes = [SeoManage]


class SeoMetadataView(_SeoAdminView):
    @extend_schema(responses={200: SeoMetadataSerializer})
    def get(self, request: Request, kind: str, pk: int) -> Response:
        return Response(get_seo_metadata(_target(kind, pk)))

    @extend_schema(request=SeoMetadataSerializer, responses={200: SeoMetadataSerializer})
    def put(self, request: Request, kind: str, pk: int) -> Response:
        target = _target(kind, pk)
        serializer = SeoMetadataSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            saved = save_seo_metadata(target, serializer.validated_data, actor=cast(User, request.user))
            record(request, "seo.update", target, summary=saved)
        return Response(saved)


class RouteListView(_SeoAdminView):
    @extend_schema(responses={200: RouteSerializer(many=True)})
    def get(self, request: Request) -> Response:
        queryset = UrlRoute.objects.select_related("page", "board").order_by("path")
        if term := _search_term(request):
            queryset = queryset.filter(path__icontains=term)
        target_type = request.query_params.get("target_type", "")
        if target_type:
            if target_type not in UrlRoute.TargetType.values:
                raise ValidationError({"target_type": ["page 또는 board 만 가능합니다."]})
            queryset = queryset.filter(target_type=target_type)
        return _paginated(self, request, queryset, RouteSerializer)


class RouteTargetView(_SeoAdminView):
    @extend_schema(request=RoutePathSerializer, responses={200: RouteSerializer})
    def put(self, request: Request, kind: str, pk: int) -> Response:
        target = _target(kind, pk)
        if isinstance(target, Post):
            raise Http404
        serializer = RoutePathSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                route = set_primary_route(target, serializer.validated_data["path"])
                record(request, "route.set_primary", route, summary={"path": route.path, "target": f"{kind}:{pk}"})
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "error_dict") else {"path": exc.messages}
            raise ValidationError(detail) from None
        except IntegrityError:
            raise ConflictError("다른 변경과 충돌했습니다. 다시 시도해 주세요.") from None
        return Response(RouteSerializer(route).data)


def _route(pk: int) -> UrlRoute:
    route = UrlRoute.objects.select_related("page", "board").filter(pk=pk).first()
    if route is None:
        raise Http404
    return route


class RouteDetailView(_SeoAdminView):
    @extend_schema(request=RouteActiveSerializer, responses={200: RouteSerializer})
    def patch(self, request: Request, pk: int) -> Response:
        route = _route(pk)
        serializer = RouteActiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            set_route_active(route, serializer.validated_data["is_active"])
            record(request, "route.update", route, summary={"is_active": route.is_active})
        return Response(RouteSerializer(route).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        route = _route(pk)
        with transaction.atomic():
            record(request, "route.delete", route, summary={"path": route.path})
            delete_route(route)  # 대표 주소면 409 — 감사 기록도 함께 롤백된다.
        return Response(status=status.HTTP_204_NO_CONTENT)


def _save_redirect(request: Request, instance: UrlRedirect | None) -> UrlRedirect:
    serializer = RedirectInputSerializer(data=request.data, partial=instance is not None)
    serializer.is_valid(raise_exception=True)
    action = "redirect.update" if instance else "redirect.create"
    with transaction.atomic():
        entry = save_redirect(serializer.validated_data, actor=request.user, instance=instance)
        record(request, action, entry, summary=dict(RedirectSerializer(entry).data))
    return entry


def _redirect_entry(pk: int) -> UrlRedirect:
    entry = UrlRedirect.objects.filter(pk=pk).first()
    if entry is None:
        raise Http404
    return entry


class RedirectListView(_SeoAdminView):
    @extend_schema(responses={200: RedirectSerializer(many=True)})
    def get(self, request: Request) -> Response:
        queryset = UrlRedirect.objects.order_by("source_path", "source_query")
        if term := _search_term(request):
            queryset = queryset.filter(
                Q(source_path__icontains=term) | Q(source_query__icontains=term) | Q(target_path__icontains=term)
            )
        return _paginated(self, request, queryset, RedirectSerializer)

    @extend_schema(request=RedirectInputSerializer, responses={201: RedirectSerializer})
    def post(self, request: Request) -> Response:
        entry = _save_redirect(request, None)
        return Response(RedirectSerializer(entry).data, status=status.HTTP_201_CREATED)


class RedirectDetailView(_SeoAdminView):
    @extend_schema(responses={200: RedirectSerializer})
    def get(self, request: Request, pk: int) -> Response:
        return Response(RedirectSerializer(_redirect_entry(pk)).data)

    @extend_schema(request=RedirectInputSerializer, responses={200: RedirectSerializer})
    def patch(self, request: Request, pk: int) -> Response:
        entry = _save_redirect(request, _redirect_entry(pk))
        return Response(RedirectSerializer(entry).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        entry = _redirect_entry(pk)
        with transaction.atomic():
            record(request, "redirect.delete", entry)
            entry.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SeoCheckView(_SeoAdminView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        return Response(run_seo_check())


class LegacyMapListView(_SeoAdminView):
    @extend_schema(responses={200: LegacyIdMapSerializer(many=True)})
    def get(self, request: Request) -> Response:
        queryset = LegacyIdMap.objects.order_by("source_system", "entity_type", "legacy_id")
        if entity_type := request.query_params.get("entity_type", "").replace("\x00", ""):
            queryset = queryset.filter(entity_type=entity_type)
        if term := _search_term(request):
            queryset = queryset.filter(Q(legacy_id__icontains=term) | Q(target_id__icontains=term))
        return _paginated(self, request, queryset, LegacyIdMapSerializer)


class MigrationRunListView(APIView):
    permission_classes = [require("ops.manage")]

    @extend_schema(responses={200: MigrationRunSerializer(many=True)})
    def get(self, request: Request) -> Response:
        queryset = MigrationRun.objects.annotate(
            error_count=Count("errors", filter=Q(errors__severity="error")),
            warning_count=Count("errors", filter=Q(errors__severity="warning")),
        ).order_by("-started_at", "-id")
        return _paginated(self, request, queryset, MigrationRunSerializer)
