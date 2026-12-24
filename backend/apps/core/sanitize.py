"""본문 HTML 정제 (상위기획서 §5: 임의 JS·무제한 HTML 삽입 금지).

저장 시점에 항상 정제한다. 렌더링 쪽은 저장된 값을 신뢰하지 말고 그대로 한 번 더
정제된 값만 내보낸다(레거시 이관 본문도 같은 함수를 거친다).
"""

from __future__ import annotations

from urllib.parse import urlparse

import nh3

ALLOWED_TAGS = {
    "p", "br", "hr", "h2", "h3", "h4", "strong", "b", "em", "i", "u", "s", "blockquote",
    "ul", "ol", "li", "a", "img", "figure", "figcaption",
    "table", "thead", "tbody", "tr", "th", "td", "span", "sub", "sup",
}  # fmt: skip
ALLOWED_ATTRIBUTES = {
    "a": {"href", "title", "target"},
    "img": {"src", "alt", "title", "width", "height"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan", "scope"},
    "p": {"data-align"},
    "h2": {"data-align"},
    "h3": {"data-align"},
    "h4": {"data-align"},
}
ALLOWED_URL_SCHEMES = {"http", "https", "mailto", "tel"}
ALLOWED_ALIGN = {"left", "center", "right"}

#: 본문 이미지로 허용하는 내부 경로 접두사(권한 검사를 거치는 공개 파일 API).
INTERNAL_FILE_PREFIX = "/api/v1/public/files/"


def _attribute_filter(tag: str, attr: str, value: str) -> str | None:
    if tag == "img" and attr == "src":
        if value.startswith(INTERNAL_FILE_PREFIX):
            return value
        parsed = urlparse(value)
        return value if parsed.scheme == "https" and parsed.netloc else None
    if attr == "data-align":
        return value if value in ALLOWED_ALIGN else None
    if tag == "a" and attr == "target":
        return "_blank" if value == "_blank" else None
    return value


def sanitize_html(raw: str | None) -> str:
    if not raw:
        return ""
    return nh3.clean(
        raw,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        attribute_filter=_attribute_filter,
        url_schemes=ALLOWED_URL_SCHEMES,
        link_rel="noopener noreferrer",
        strip_comments=True,
    )


def strip_tags(raw: str | None) -> str:
    """검색 색인·요약용 평문."""
    if not raw:
        return ""
    return " ".join(nh3.clean(raw, tags=set()).split())


def _has_unsafe_chars(value: str) -> bool:
    """제어문자·공백·역슬래시. 브라우저가 '/\\host', '/<tab>/host' 를 다른 사이트로 해석하는 것을 막는다."""
    return any(ch == "\\" or ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def is_safe_link(value: str) -> bool:
    """블록 설정의 링크 값 검증: 사이트 내부 경로 또는 http(s)/mailto/tel 만 허용."""
    if not value or _has_unsafe_chars(value):
        return False
    if value.startswith("/"):
        return not value.startswith("//")
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"}:
        return bool(parsed.netloc)
    return parsed.scheme in {"mailto", "tel"}
