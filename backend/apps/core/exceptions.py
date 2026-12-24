"""표준 오류 응답.

모든 API 오류는 다음 형태로 나간다. 내부 경로·스택·SQL 은 노출하지 않는다.

    {"error": {"code": "...", "message": "...", "fields": {...}?, "request_id": "..."}}
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import ProtectedError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .middleware import get_request_id

logger = logging.getLogger(__name__)


class ConflictError(exceptions.APIException):
    """낙관적 잠금 충돌(다른 사람이 먼저 수정) 또는 상태 충돌."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = "다른 변경과 충돌했습니다. 최신 내용을 다시 불러온 뒤 시도해 주세요."

    def __init__(self, detail: str | None = None, code: str | None = None, **extra: Any) -> None:
        super().__init__(detail, code)
        self.extra = extra


class InUseError(ConflictError):
    default_code = "in_use"
    default_detail = "다른 곳에서 사용 중이라 삭제할 수 없습니다."


class DeniedWithReason(exceptions.PermissionDenied):
    """왜 거부됐는지 사용자에게 알려 줄 수 있는 403. 일반 PermissionDenied 는 고정 문구만 내보낸다."""


def _flatten(detail: Any) -> Any:
    if isinstance(detail, dict):
        return {key: _flatten(value) for key, value in detail.items()}
    if isinstance(detail, list):
        return [_flatten(item) for item in detail]
    return str(detail)


def _envelope(code: str, message: str, http_status: int, **extra: Any) -> Response:
    body: dict[str, Any] = {"code": code, "message": message, "request_id": get_request_id()}
    body.update({key: value for key, value in extra.items() if value is not None})
    return Response({"error": body}, status=http_status)


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "error_dict") else {"non_field_errors": exc.messages}
        exc = exceptions.ValidationError(detail)
    if isinstance(exc, ProtectedError):
        exc = InUseError()

    if isinstance(exc, exceptions.ValidationError):
        return _envelope(
            "validation_error",
            "입력값을 확인해 주세요.",
            status.HTTP_400_BAD_REQUEST,
            fields=_flatten(exc.detail),
        )
    if isinstance(exc, ConflictError):
        return _envelope(str(exc.get_codes()), str(exc.detail), exc.status_code, **exc.extra)
    if isinstance(exc, Http404 | exceptions.NotFound):
        return _envelope("not_found", "요청한 대상을 찾을 수 없습니다.", status.HTTP_404_NOT_FOUND)
    if isinstance(exc, exceptions.NotAuthenticated | exceptions.AuthenticationFailed):
        return _envelope("not_authenticated", "로그인이 필요합니다.", status.HTTP_401_UNAUTHORIZED)
    if isinstance(exc, DeniedWithReason):
        return _envelope("permission_denied", str(exc.detail), status.HTTP_403_FORBIDDEN)
    if isinstance(exc, exceptions.PermissionDenied) and exc.get_codes() == "password_change_required":
        return _envelope("password_change_required", str(exc.detail), status.HTTP_403_FORBIDDEN)
    if isinstance(exc, PermissionDenied | exceptions.PermissionDenied):
        return _envelope("permission_denied", "이 작업을 수행할 권한이 없습니다.", status.HTTP_403_FORBIDDEN)
    if isinstance(exc, exceptions.Throttled):
        return _envelope(
            "throttled",
            "요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.",
            status.HTTP_429_TOO_MANY_REQUESTS,
            retry_after=int(wait) if (wait := getattr(exc, "wait", None)) else None,
        )
    if isinstance(exc, exceptions.APIException):
        return _envelope(str(exc.get_codes()), str(exc.detail), exc.status_code)

    response = drf_exception_handler(exc, context)
    if response is not None:
        return response
    logger.exception("처리되지 않은 API 오류")
    return _envelope(
        "server_error",
        "일시적인 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.",
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
