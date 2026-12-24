"""공개 주소 판정·sitemap·검색 (계약 1.3, 1.6, 1.8)."""

from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.pagination import StandardPagination
from apps.media.views_public import IgnoreClientContentNegotiation

from .resolve import resolve_path
from .services import SEARCH_MAX_LENGTH, SEARCH_MIN_LENGTH, search_public, sitemap_urls


class _PublicView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list[Any] = []


class ResolveView(_PublicView):
    content_negotiation_class = IgnoreClientContentNegotiation

    @extend_schema(
        parameters=[OpenApiParameter("path", str), OpenApiParameter("query", str)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        return Response(resolve_path(request.query_params.get("path", ""), request.query_params.get("query", "")))


class SitemapView(_PublicView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        return Response({"urls": sitemap_urls()})


class SearchView(_PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_search"

    @extend_schema(parameters=[OpenApiParameter("q", str, required=True)], responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        query = request.query_params.get("q", "").strip()
        if not SEARCH_MIN_LENGTH <= len(query) <= SEARCH_MAX_LENGTH or "\x00" in query:
            raise ValidationError(
                {"q": [f"검색어는 {SEARCH_MIN_LENGTH}자 이상 {SEARCH_MAX_LENGTH}자 이하로 입력해 주세요."]}
            )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(search_public(query), request, view=self)  # type: ignore[arg-type]
        return paginator.get_paginated_response(page)
