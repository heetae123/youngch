"""사이트 설정 key 레지스트리와 테마 토큰 (API 계약 1.1·2.5).

여기에 등록한 key·필드만 저장하고 공개한다.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from rest_framework.exceptions import NotFound, ValidationError

from apps.media.models import MediaAsset

from .blocks import NOT_BLANK, check_json_strings, is_safe_href, schema_messages
from .models import Page


def _str(max_length: int) -> dict[str, Any]:
    return {"type": "string", "maxLength": max_length}


def _obj(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties) if required is None else required,
    }


_NULLABLE_ASSET = {"type": ["string", "null"], "maxLength": 36}


@dataclass(frozen=True)
class SettingSpec:
    schema: dict[str, Any]
    default: dict[str, Any]


def _strings(**lengths: int) -> SettingSpec:
    return SettingSpec(_obj({k: _str(v) for k, v in lengths.items()}), dict.fromkeys(lengths, ""))


SITE_SETTINGS: dict[str, SettingSpec] = {
    "identity": SettingSpec(
        # 이름이 비면 머리말의 홈 링크와 문서 제목이 빈칸이 된다.
        _obj({"name": {**_str(80), "pattern": NOT_BLANK}, "tagline": _str(200), "logo_asset_id": _NULLABLE_ASSET}),
        {"name": "영흥교회", "tagline": "", "logo_asset_id": None},
    ),
    "contact": _strings(address=255, phone=40, fax=40, email=120, office_hours=200),
    "footer": SettingSpec(
        _obj(
            {
                "copyright": _str(200),
                "links": {
                    "type": "array",
                    "maxItems": 12,
                    "items": _obj({"label": _str(60), "href": _str(500)}),
                },
            }
        ),
        {"copyright": "", "links": []},
    ),
    "social": _strings(youtube=500, instagram=500, blog=500),
    "seo": SettingSpec(
        _obj(
            {
                "default_title": _str(120),
                "title_suffix": _str(60),
                "default_description": _str(300),
                "og_asset_id": _NULLABLE_ASSET,
            }
        ),
        {"default_title": "영흥교회", "title_suffix": " | 영흥교회", "default_description": "", "og_asset_id": None},
    ),
    "verification": _strings(naver=200, google=200),
    "home": SettingSpec(
        _obj({"page_id": {"type": ["integer", "null"], "minimum": 1, "maximum": 2**31 - 1}}),
        {"page_id": None},
    ),
}


def get_spec(key: str) -> SettingSpec:
    spec = SITE_SETTINGS.get(key)
    if spec is None:
        raise NotFound()
    return spec


def normalise_value(key: str, stored: dict[str, Any] | None) -> dict[str, Any]:
    """저장값 + 기본값. 등록되지 않은 필드는 버린다."""
    spec = get_spec(key)
    return {name: (stored or {}).get(name, default) for name, default in spec.default.items()}


def public_image(asset_id: Any) -> MediaAsset | None:
    """공개할 수 있는 이미지 에셋이면 돌려준다."""
    if not asset_id:
        return None
    try:
        parsed = uuid.UUID(str(asset_id))
    except ValueError:
        return None
    return MediaAsset.objects.filter(
        pk=parsed,
        deleted_at__isnull=True,
        kind=MediaAsset.Kind.IMAGE,
        visibility=MediaAsset.Visibility.PUBLIC,
    ).first()


def validate_value(key: str, value: Any) -> dict[str, Any]:
    spec = get_spec(key)
    if not isinstance(value, dict):
        raise ValidationError({"value": ["객체 형식이어야 합니다."]})
    check_json_strings(value)
    value = dict(value)
    for name in ("logo_asset_id", "og_asset_id"):
        if value.get(name) == "":
            value[name] = None
    if messages := schema_messages(spec.schema, value):
        raise ValidationError({"value": messages})

    for name in ("logo_asset_id", "og_asset_id"):
        if value.get(name):
            asset = public_image(value[name])
            if asset is None:
                raise ValidationError({name: ["공개 가능한 이미지 파일만 지정할 수 있습니다."]})
            value[name] = str(asset.id)
    if key == "footer":
        for link in value["links"]:
            if not is_safe_href(link["href"]):
                raise ValidationError({"links": ["사용할 수 없는 링크입니다."]})
    if key == "social":
        for name, url in value.items():
            if url and not (is_safe_href(url) and urlparse(url).scheme in {"http", "https"}):
                raise ValidationError({name: ["http(s) 주소를 입력해 주세요."]})
    if key == "home" and value["page_id"] is not None:
        value["page_id"] = int(value["page_id"])
        # 삭제와 동시에 홈으로 지정되지 않도록 페이지 행을 잠근다(호출부는 트랜잭션 안).
        if not Page.objects.select_for_update().filter(pk=value["page_id"], deleted_at__isnull=True).exists():
            raise ValidationError({"page_id": ["존재하지 않는 페이지입니다."]})
    return value


# --- 테마 --------------------------------------------------------------------

_COLOR = {"type": "string", "pattern": r"^#[0-9a-fA-F]{6}\Z"}

THEME_SCHEMA: dict[str, Any] = _obj(
    {
        "color_primary": _COLOR,
        "color_accent": _COLOR,
        "color_bg": _COLOR,
        "color_surface": _COLOR,
        "color_text": _COLOR,
        "font_heading": {"enum": ["serif", "sans"]},
        "radius": {"enum": ["none", "sm", "md", "lg"]},
    },
    required=[],
)

#: 처음 디자인의 정본. 백엔드가 멈췄을 때만 쓰는 frontend/src/app/globals.css 의 값도 같아야 한다
#: (apps/core/tests/test_frontend_copies.py 가 확인한다).
THEME_DEFAULTS: dict[str, str] = {
    "color_primary": "#22405f",
    "color_accent": "#96631a",
    "color_bg": "#faf8f3",
    "color_surface": "#ffffff",
    "color_text": "#1c2430",
    "font_heading": "serif",
    "radius": "md",
}


def validate_theme(tokens: Any) -> dict[str, str]:
    if not isinstance(tokens, dict):
        raise ValidationError({"tokens": ["객체 형식이어야 합니다."]})
    check_json_strings(tokens)
    if messages := schema_messages(THEME_SCHEMA, tokens):
        raise ValidationError({"tokens": messages})
    return dict(tokens)


def theme_tokens(stored: dict[str, Any] | None) -> dict[str, str]:
    """기본값 위에 저장값을 얹되, 현재 규칙에 맞는 토큰만 남긴다."""
    result = dict(THEME_DEFAULTS)
    for name, value in (stored or {}).items():
        if name in result and not schema_messages(THEME_SCHEMA, {name: value}):
            result[name] = value
    return result
