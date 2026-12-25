"""프런트엔드가 사본으로 가진 값이 서버와 같은지 확인한다.

백엔드가 멈춰도 화면이 떠야 하거나, 입력하는 동안 바로 안내해야 해서 둔 사본이다. 한쪽만 고치면 여기서 실패한다.
"""

from __future__ import annotations

import re

import pytest
from django.conf import settings

from apps.cms.site_schema import SITE_SETTINGS, THEME_DEFAULTS
from apps.seo import paths
from apps.seo.services import SEARCH_MAX_LENGTH, SEARCH_MIN_LENGTH

FRONTEND = settings.BASE_DIR.parent / "frontend"


def find(path: str, pattern: str) -> str:
    found = re.search(pattern, (FRONTEND / path).read_text(encoding="utf-8"))
    assert found is not None, f"{path} 에서 {pattern} 을 찾지 못했습니다."
    return found[1]


@pytest.mark.parametrize("name", [name for name in THEME_DEFAULTS if name.startswith("color_")])
def test_default_colors(name: str) -> None:
    variable = name.replace("color_", "--ych-")
    assert find("src/app/globals.css", rf"{variable}:\s*(#[0-9a-f]+);") == THEME_DEFAULTS[name]


def test_default_shape_and_font() -> None:
    radius = THEME_DEFAULTS["radius"]
    assert find("src/app/globals.css", r"--ych-radius:\s*(\w+);") == find(
        "src/lib/site/theme.ts", rf'{radius}: "(\w+)"'
    )
    assert find("src/app/globals.css", r"--ych-font-heading:.*,\s*(\w[\w-]*);") == THEME_DEFAULTS["font_heading"]


def test_site_name() -> None:
    assert find("src/lib/copy.ts", r'siteName: "([^"]+)"') == SITE_SETTINGS["identity"].default["name"]


def test_search_length() -> None:
    assert int(find("src/lib/limits.ts", r"SEARCH_MIN = (\d+)")) == SEARCH_MIN_LENGTH
    assert int(find("src/lib/limits.ts", r"SEARCH_MAX = (\d+)")) == SEARCH_MAX_LENGTH


def test_page_address_rule() -> None:
    source = "src/components/cms/pages/paths.ts"
    assert int(find(source, r"MAX_LENGTH = (\d+)")) == paths._MAX_LENGTH
    rule = re.compile(find(source, r"PATTERN = /(.+)/;").replace("\\/", "/"))
    for path in [
        "/about",
        "/about/new-page",
        "/a_b/가-나",
        "/2026/x",
        "/-a",
        "/a//b",
        "/a b",
        "/A",
        "/a.b",
        "/a/",
        "a",
        "/",
    ]:
        assert bool(rule.match(path)) == bool(paths._ROUTE_PATTERN.match(path)), path


def test_upload_size() -> None:
    assert (
        int(find("next.config.ts", r"YCH_MEDIA_MAX_UPLOAD_MB\) \|\| (\d+)")) * 1024 * 1024
        == settings.MEDIA_MAX_UPLOAD_BYTES
    )
