"""요청 추적 ID. 모든 응답에 X-Request-ID 를 싣고 로그·감사 기록에 남긴다."""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Callable
from contextvars import ContextVar

from django.http import HttpRequest, HttpResponse

_request_id: ContextVar[str] = ContextVar("request_id", default="-")
_current_request: ContextVar[HttpRequest | None] = ContextVar("current_request", default=None)
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

ADMIN_API_PREFIX = "/api/v1/admin/"
#: 방문자용(캐시 가능) 응답. 세션·CSRF 쿠키가 절대 실리면 안 된다.
COOKIELESS_PREFIXES = ("/api/v1/public/", "/api/v1/health", "/api/v1/ready")
SESSION_REFRESH_KEY = "_refreshed_at"
SESSION_REFRESH_SECONDS = 5 * 60


def get_request_id() -> str:
    return _request_id.get()


def current_request() -> HttpRequest | None:
    """처리 중인 요청. 요청 밖(관리 명령·seed)에서는 None."""
    return _current_request.get()


class RequestIdMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        token = _request_id.set(request_id)
        request.request_id = request_id  # type: ignore[attr-defined]
        request_token = _current_request.set(request)
        try:
            response = self.get_response(request)
        finally:
            _current_request.reset(request_token)
            _request_id.reset(token)
        response["X-Request-ID"] = request_id
        return response


class CookielessPublicMiddleware:
    """공개 응답에서 Set-Cookie 를 없앤다. SessionMiddleware 보다 바깥(앞)에 둔다."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if request.path_info.startswith(COOKIELESS_PREFIXES):
            response.cookies.clear()
        return response


class SlidingAdminSessionMiddleware:
    """로그인한 관리 API 요청에서만 세션 만료를 연장한다(최대 5분에 한 번 저장).

    AuthenticationMiddleware 뒤에 둔다. 익명 요청은 세션을 만들거나 저장하지 않는다.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path_info.startswith(ADMIN_API_PREFIX) and request.user.is_authenticated:
            now = int(time.time())
            last = request.session.get(SESSION_REFRESH_KEY)
            if not isinstance(last, int) or now - last >= SESSION_REFRESH_SECONDS:
                request.session[SESSION_REFRESH_KEY] = now
        return self.get_response(request)


class RequestIdLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True
