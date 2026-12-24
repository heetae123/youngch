"""공개 파일 다운로드 (계약 1.7). 판정은 services.is_publicly_reachable 하나만 거친다."""

from __future__ import annotations

import logging
import uuid
from typing import Any
from urllib.parse import quote

from django.http import FileResponse, Http404, HttpResponseBase
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.negotiation import BaseContentNegotiation
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.views import APIView

from .models import MediaAsset
from .services import is_publicly_reachable, open_asset

logger = logging.getLogger(__name__)

#: 브라우저 안에서 바로 보여도 되는 형식. 그 밖은 전부 내려받기(attachment).
INLINE_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/gif", "image/webp", "application/pdf"})


class IgnoreClientContentNegotiation(BaseContentNegotiation):
    """Accept 헤더·?format= 때문에 406/404 가 나지 않게 한다. 오류 응답은 첫 렌더러(JSON)."""

    def select_parser(self, request: Request, parsers: Any) -> Any:
        return parsers[0]

    def select_renderer(self, request: Request, renderers: Any, format_suffix: str | None = None) -> Any:
        return renderers[0], renderers[0].media_type


def content_disposition(disposition: str, filename: str) -> str:
    """RFC 6266/5987. 안전한 ASCII 이름이 아니면 filename*=UTF-8'' 로 인코딩한다."""
    if filename.isascii() and filename.isprintable() and '"' not in filename and "\\" not in filename:
        return f'{disposition}; filename="{filename}"'
    return f"{disposition}; filename*=UTF-8''{quote(filename, safe='')}"


def file_response(asset: MediaAsset, *, disposition: str, cache_control: str) -> FileResponse:
    try:
        handle = open_asset(asset)
    except FileNotFoundError:
        logger.error("저장 파일 누락: asset=%s", asset.id)
        raise Http404 from None
    response = FileResponse(handle, content_type=asset.mime)
    response["Content-Disposition"] = content_disposition(disposition, asset.original_filename)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = cache_control
    # sandbox 가 있으면 브라우저 내장 PDF 뷰어가 뜨지 않는다. PDF 를 화면에 보일 때만 뺀다.
    inline_pdf = disposition == "inline" and asset.mime == "application/pdf"
    response["Content-Security-Policy"] = "default-src 'none'" if inline_pdf else "default-src 'none'; sandbox"
    return response


class PublicFileView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list[Any] = []
    content_negotiation_class = IgnoreClientContentNegotiation

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request: Request, asset_id: uuid.UUID, filename: str = "") -> HttpResponseBase:
        # filename 조각은 표시용이며 검증에 쓰지 않는다.
        asset = MediaAsset.objects.filter(pk=asset_id).first()
        if asset is None or not is_publicly_reachable(asset):
            raise Http404
        disposition = "inline" if asset.mime in INLINE_MIME_TYPES else "attachment"
        return file_response(asset, disposition=disposition, cache_control="public, max-age=300")
