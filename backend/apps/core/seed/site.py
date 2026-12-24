"""사이트 설정·테마·리디렉션·SEO·구형 주소 매핑 데이터."""

from __future__ import annotations

from typing import Any

SITE_SETTINGS: dict[str, dict[str, Any]] = {
    "identity": {"name": "영흥교회", "tagline": "말씀과 기도로 세워지는 교회 (샘플 문구)"},
    "contact": {
        "address": "주소를 입력해 주세요",
        "phone": "000-0000-0000",
        "fax": "000-0000-0000",
        "email": "info@example.com",
        "office_hours": "00:00 ~ 00:00 (샘플)",
    },
    "footer": {
        "copyright": "© 영흥교회 · 개발용 샘플 데이터",
        "links": [
            {"label": "오시는 길", "href": "/about/location"},
            {"label": "예배안내", "href": "/worship/guide"},
            {"label": "공지사항", "href": "/news/notice"},
        ],
    },
    "seo": {
        "default_title": "영흥교회",
        "title_suffix": " | 영흥교회",
        "default_description": "영흥교회 홈페이지 설명을 입력해 주세요. (샘플)",
    },
}
#: home 설정은 페이지 ID 가 필요해 runner 가 따로 넣는다.
SETTING_KEYS: tuple[str, ...] = (*SITE_SETTINGS, "home")

THEME: dict[str, str] = {
    "color_primary": "#22405f",
    "color_accent": "#96631a",
    "color_bg": "#faf8f3",
    "color_surface": "#ffffff",
    "color_text": "#1c1c1c",
}

REDIRECTS: tuple[dict[str, Any], ...] = (
    {
        "source_path": "/board/list.do",
        "source_query": "iboardgroupseq=2&iboardmanagerseq=38",
        "target_path": "/news/notice",
        "status_code": 301,
        "note": "샘플: 구형 목록 주소",
    },
    {"source_path": "/old-page", "source_query": "", "status_code": 410, "note": "샘플: 삭제된 주소"},
)

LEGACY_SOURCE = "kaya"
LEGACY_POST_ID = "6051"
LEGACY_BOARD_ID = "38"

SEO: dict[str, dict[str, Any]] = {
    "home": {"description": "영흥교회 홈페이지 첫 화면입니다. (샘플 설명)"},
    "greeting": {"description": "영흥교회 인사말 페이지입니다. (샘플 설명)"},
    "worship-guide": {"description": "영흥교회 예배 시간 안내입니다. (샘플 설명)"},
    "location": {"description": "영흥교회 오시는 길 안내입니다. (샘플 설명)"},
    "counseling": {"noindex": True},
}
