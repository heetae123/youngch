"""경로·쿼리 정규화. UrlRoute.path / UrlRedirect.source_* 에는 이 함수의 결과만 저장한다."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qsl, unquote, urlencode

from django.core.exceptions import ValidationError

#: 페이지·게시판은 아니지만 방문자가 여는, 프런트가 직접 그리는 주소.
FRONTEND_PAGES: tuple[str, ...] = ("/search", "/sitemap.xml")
#: 신규 route 로 쓸 수 없는 접두사(프런트·API·관리 화면이 사용).
#: /board 는 구형(카야) 주소 공간(/board/6051, /board/list.do)으로 남겨 둔다.
RESERVED_PREFIXES: tuple[str, ...] = (
    "/api", "/cms", "/board", "/django-admin", "/_next", "/static", "/preview", "/ych-status",
    "/robots.txt", "/favicon.ico", *FRONTEND_PAGES,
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
    """리디렉션 도착지로 허용하는 사이트 내부 경로인가(외부 URL·//host·역슬래시·제어문자 거부)."""
    if not value or not value.startswith("/") or value.startswith("//"):
        return False
    return not any(ch == "\\" or ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


#: 광고·분석용 추적 파라미터. 리디렉션 매칭·저장 전에 제거한다.
TRACKING_PARAMS: frozenset[str] = frozenset({"fbclid", "gclid", "NaPm"})
TRACKING_PREFIXES: tuple[str, ...] = ("utm_", "n_")


def strip_tracking_params(raw: str) -> str:
    """추적 파라미터를 뺀 정규화 쿼리 문자열."""
    pairs = parse_qsl((raw or "").lstrip("?"), keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if k not in TRACKING_PARAMS and not k.startswith(TRACKING_PREFIXES)]
    return urlencode(sorted(kept))


def has_control_or_space(value: str) -> bool:
    """브라우저가 URL 에서 지워 버리는 탭·개행 등. '/<TAB>/host' 가 '//host' 가 되는 것을 막는다."""
    return any(ch.isspace() or unicodedata.category(ch).startswith("C") for ch in value)


def has_dot_segment(path: str) -> bool:
    return any(unquote(segment) in {".", ".."} for segment in path.split("/"))


def split_target(target: str) -> tuple[str, str]:
    """내부 대상 경로를 (정규화 경로, 쿼리 문자열)로 나눈다. fragment 는 버린다."""
    without_fragment = target.split("#", 1)[0]
    path, _, query = without_fragment.partition("?")
    return normalize_path(path), query


def is_safe_redirect_target(value: str) -> bool:
    """is_internal_path 에 더해 제어문자·공백·점 구간까지 거부한다."""
    if not is_internal_path(value) or has_control_or_space(value):
        return False
    return not has_dot_segment(value.split("?", 1)[0].split("#", 1)[0])
