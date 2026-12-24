"""경로·쿼리 정규화. UrlRoute.path / UrlRedirect.source_* 에는 이 함수의 결과만 저장한다."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qsl, urlencode

from django.core.exceptions import ValidationError

#: 신규 route 로 쓸 수 없는 접두사(프런트·API·관리 화면이 사용).
#: /board 는 구형(카야) 주소 공간(/board/6051, /board/list.do)으로 남겨 둔다.
RESERVED_PREFIXES: tuple[str, ...] = (
    "/api", "/cms", "/board", "/django-admin", "/_next", "/static", "/search", "/preview",
    "/sitemap.xml", "/robots.txt", "/favicon.ico",
)  # fmt: skip
_ROUTE_PATTERN = re.compile(r"^/(?:[a-z0-9가-힣][a-z0-9가-힣\-_]*)(?:/[a-z0-9가-힣][a-z0-9가-힣\-_]*)*$")
_MAX_LENGTH = 255


def normalize_path(raw: str) -> str:
    """앞 슬래시 보장, 중복 슬래시 제거, 끝 슬래시 제거(루트 제외), NFC 정규화.

    대소문자는 바꾸지 않는다(구형 주소를 있는 그대로 매칭하기 위해).
    """
    path = unicodedata.normalize("NFC", (raw or "").strip())
    path = path.split("#", 1)[0].split("?", 1)[0]
    if not path.startswith("/"):
        path = "/" + path
    path = re.sub(r"/{2,}", "/", path)
    if len(path) > 1:
        path = path.rstrip("/")
    return path or "/"


def normalize_query(raw: str) -> str:
    """쿼리 문자열을 키·값 기준으로 정렬해 정규화한다. 빈 쿼리는 ''."""
    pairs = parse_qsl((raw or "").lstrip("?"), keep_blank_values=True)
    return urlencode(sorted(pairs))


def validate_route_path(path: str) -> str:
    """신규 route 경로 검증. 정규화된 경로를 돌려준다."""
    normalized = normalize_path(path)
    if normalized == "/":
        raise ValidationError("루트(/) 경로는 홈 화면 전용입니다.")
    if len(normalized) > _MAX_LENGTH:
        raise ValidationError("경로가 너무 깁니다.")
    if ".." in normalized or not _ROUTE_PATTERN.match(normalized):
        raise ValidationError("경로는 /영문소문자·숫자·한글·하이픈 조합만 쓸 수 있습니다. 예: /about/greeting")
    lowered = normalized.lower()
    for prefix in RESERVED_PREFIXES:
        if lowered == prefix or lowered.startswith(prefix + "/"):
            raise ValidationError(f"'{prefix}' 로 시작하는 경로는 시스템이 사용합니다.")
    # 게시글 상세가 '<게시판 경로>/<숫자>' 를 쓰므로 마지막 조각이 숫자뿐인 경로는 금지한다.
    if normalized.rsplit("/", 1)[-1].isdigit():
        raise ValidationError("경로의 마지막 부분이 숫자만으로 이루어질 수 없습니다.")
    return normalized


def is_internal_path(value: str) -> bool:
    return bool(value) and value.startswith("/") and not value.startswith("//") and "\\" not in value
