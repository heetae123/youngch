"""페이지 블록 레지스트리 (API 계약 2.7).

등록된 유형만 저장할 수 있다. 검증 순서: 문자열 안전성 → JSON Schema → 의미 검사(링크·에셋·게시판) → 정규화.
"""

from __future__ import annotations

import html
import re
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError
from rest_framework.exceptions import ValidationError

from apps.boards.models import Board
from apps.core.sanitize import is_safe_link, sanitize_html, strip_tags
from apps.media.models import MediaAsset
from apps.media.services import extract_asset_ids

MAX_BLOCKS = 100
MAX_JSON_DEPTH = 12
COLUMN_CHILD_TYPES: tuple[str, ...] = ("text", "image", "button", "video")
_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")
_UNSAFE_LINK_CHARS = re.compile(r"[\x00-\x20\x7f\\]")


# --- 공용 검사 (site_schema 도 사용) -----------------------------------------


def check_json_strings(value: Any, depth: int = 0) -> None:
    """DB(jsonb)가 받지 못하는 문자(NUL·서로게이트)와 과도한 중첩을 거부한다."""
    if depth > MAX_JSON_DEPTH:
        raise ValidationError(["값의 중첩이 너무 깊습니다."])
    if isinstance(value, str):
        if "\x00" in value or any("\ud800" <= ch <= "\udfff" for ch in value):
            raise ValidationError(["사용할 수 없는 문자가 들어 있습니다."])
    elif isinstance(value, dict):
        for key, child in value.items():
            check_json_strings(key, depth + 1)
            check_json_strings(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            check_json_strings(child, depth + 1)


def is_safe_href(value: str) -> bool:
    """is_safe_link 에 더해, 브라우저가 '//host' 로 해석할 수 있는 역슬래시·공백·제어문자를 거부한다."""
    return not _UNSAFE_LINK_CHARS.search(value) and is_safe_link(value)


#: 공백만으로는 채울 수 없는 글자 항목의 JSON Schema pattern.
NOT_BLANK = r"\S"


def schema_messages(schema: dict[str, Any], value: Any) -> list[str]:
    def describe(error: SchemaError) -> str:
        where = ".".join(str(part) for part in error.absolute_path) or "설정"
        rule = str(error.validator)
        # jsonschema 타입 스텁은 instance·schema 를 좁혀 주지 않으므로 Any 로 다룬다.
        instance: Any = error.instance
        subschema: Any = error.schema
        expected: Any = error.validator_value
        if rule == "additionalProperties":
            extra = sorted(set(instance) - set(subschema.get("properties", {})))
            return f"{where}: 허용되지 않는 항목입니다 ({', '.join(extra)})."
        if rule == "required":
            missing = [name for name in expected if name not in instance]
            return f"{where}: 필수 항목이 없습니다 ({', '.join(missing)})."
        if rule == "pattern" and expected == NOT_BLANK:
            return f"{where}: 비워 둘 수 없습니다."
        if rule == "enum":
            return f"{where}: {', '.join(map(str, expected))} 중 하나여야 합니다."
        if rule in {"maxLength", "maxItems", "maximum"}:
            return f"{where}: 허용 범위를 넘었습니다(최대 {error.validator_value})."
        if rule in {"minLength", "minItems", "minimum"}:
            return f"{where}: 값이 너무 짧거나 작습니다(최소 {error.validator_value})."
        return f"{where}: 값의 형식이 올바르지 않습니다."

    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: list(map(str, e.absolute_path)))
    return [describe(error) for error in errors[:5]]


# --- 스키마 ------------------------------------------------------------------


def _str(max_length: int, *, min_length: int = 0) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "string", "maxLength": max_length}
    if min_length:
        schema["minLength"] = min_length
    return schema


def _obj(properties: dict[str, Any], required: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "properties": properties, "required": list(required)}


def _arr(items: dict[str, Any], max_items: int, *, min_items: int = 0) -> dict[str, Any]:
    return {"type": "array", "items": items, "maxItems": max_items, "minItems": min_items}


def _enum(*values: Any) -> dict[str, Any]:
    return {"enum": list(values)}


def _int(minimum: int, maximum: int) -> dict[str, Any]:
    return {"type": "integer", "minimum": minimum, "maximum": maximum}


_ASSET = {"type": "string", "format": "uuid", "maxLength": 36}
_BOARD = _int(1, 2**31 - 1)
_HREF = _str(500, min_length=1)
_RATIO = _enum("auto", "16:9", "4:3", "1:1")
_ALIGN = _enum("left", "center")
_COLS = _enum(2, 3, 4)
_SIZE = _enum("sm", "md", "lg")


@dataclass(frozen=True)
class BlockType:
    label: str
    description: str
    schema: dict[str, Any]
    default_config: dict[str, Any]


BLOCK_TYPES: dict[str, BlockType] = {
    "hero": BlockType(
        "대표 배너",
        "큰 제목과 배경 이미지를 보여 줍니다. 노출 기간을 정할 수 있습니다.",
        _obj(
            {
                "asset_id": _ASSET,
                "title": _str(200, min_length=1),
                "subtitle": _str(400),
                "link": _obj({"label": _str(60, min_length=1), "href": _HREF}, ("label", "href")),
                "align": _ALIGN,
                "height": _SIZE,
                "overlay": _enum("none", "light", "dark"),
                "starts_at": _str(40),
                "ends_at": _str(40),
            },
            ("title", "align", "height", "overlay"),
        ),
        {"title": "", "align": "center", "height": "md", "overlay": "dark"},
    ),
    "text": BlockType(
        "본문",
        "소제목과 본문 글을 씁니다.",
        _obj({"heading": _str(200), "html": _str(100_000), "align": _ALIGN}, ("html", "align")),
        {"html": "", "align": "left"},
    ),
    "image": BlockType(
        "이미지",
        "이미지 한 장을 보여 줍니다.",
        _obj(
            {
                "asset_id": _ASSET,
                "alt": _str(255),
                "caption": _str(255),
                "ratio": _RATIO,
                "width": _enum("content", "wide", "full"),
            },
            ("asset_id", "ratio", "width"),
        ),
        {"asset_id": None, "ratio": "auto", "width": "content"},
    ),
    "image_list": BlockType(
        "이미지 목록",
        "여러 이미지를 격자로 보여 줍니다.",
        _obj(
            {
                "items": _arr(_obj({"asset_id": _ASSET, "alt": _str(255), "caption": _str(255)}, ("asset_id",)), 24),
                "columns": _COLS,
                "ratio": _RATIO,
            },
            ("items", "columns", "ratio"),
        ),
        {"items": [], "columns": 3, "ratio": "4:3"},
    ),
    "video": BlockType(
        "영상",
        "YouTube 영상을 넣습니다.",
        _obj(
            {"provider": _enum("youtube"), "video_id": _str(11, min_length=11), "title": _str(200)},
            ("provider", "video_id"),
        ),
        {"provider": "youtube", "video_id": ""},
    ),
    "button": BlockType(
        "버튼",
        "바로가기 버튼을 1~4개 둡니다.",
        _obj(
            {
                "items": _arr(
                    _obj(
                        {
                            "label": _str(60, min_length=1),
                            "href": _HREF,
                            "style": _enum("primary", "secondary", "link"),
                        },
                        ("label", "href", "style"),
                    ),
                    4,
                    min_items=1,
                ),
                "align": _ALIGN,
            },
            ("items", "align"),
        ),
        {"items": [{"label": "", "href": "/", "style": "primary"}], "align": "left"},
    ),
    "board_latest": BlockType(
        "게시판 최신글",
        "선택한 게시판의 최신 글을 보여 줍니다(공개 게시판만 표시).",
        _obj(
            {
                "board_id": _BOARD,
                "count": _int(1, 12),
                "style": _enum("list", "card", "gallery"),
                "heading": _str(200),
            },
            ("board_id", "count", "style"),
        ),
        {"board_id": None, "count": 5, "style": "list"},
    ),
    "gallery": BlockType(
        "갤러리",
        "게시판의 사진 또는 직접 고른 이미지를 모아 보여 줍니다.",
        _obj(
            {
                "source": _enum("board", "assets"),
                "board_id": _BOARD,
                "asset_ids": _arr(_ASSET, 48),
                "columns": _COLS,
                "count": _int(1, 48),
            },
            ("source", "columns"),
        ),
        {"source": "assets", "asset_ids": [], "columns": 3},
    ),
    "worship_schedule": BlockType(
        "예배 시간표",
        "예배 이름·시간·장소를 표로 안내합니다.",
        _obj(
            {
                "heading": _str(200),
                "items": _arr(
                    _obj(
                        {"name": _str(100, min_length=1), "time": _str(100), "place": _str(100), "note": _str(255)},
                        ("name", "time", "place"),
                    ),
                    40,
                ),
            },
            ("items",),
        ),
        {"items": []},
    ),
    "people": BlockType(
        "섬기는 사람들",
        "이름·직분·사진을 카드로 소개합니다.",
        _obj(
            {
                "heading": _str(200),
                "items": _arr(
                    _obj(
                        {
                            "name": _str(80, min_length=1),
                            "role": _str(80),
                            "asset_id": _ASSET,
                            "description": _str(500),
                        },
                        ("name", "role"),
                    ),
                    60,
                ),
            },
            ("items",),
        ),
        {"items": []},
    ),
    "history": BlockType(
        "연혁",
        "연도별 발자취를 보여 줍니다.",
        _obj(
            {
                "heading": _str(200),
                "items": _arr(
                    _obj(
                        {"year": _int(1800, 2200), "month": _int(1, 12), "text": _str(500, min_length=1)},
                        ("year", "text"),
                    ),
                    300,
                ),
                "order": _enum("asc", "desc"),
            },
            ("items", "order"),
        ),
        {"items": [], "order": "asc"},
    ),
    "map": BlockType(
        "오시는 길",
        "주소·지도 링크·교통편을 안내합니다.",
        _obj(
            {
                "address": _str(255, min_length=1),
                "map_url": _str(1000),
                "phone": _str(40),
                "transport": _arr(_obj({"label": _str(60), "text": _str(500)}, ("label", "text")), 12),
            },
            ("address",),
        ),
        {"address": "", "transport": []},
    ),
    "columns": BlockType(
        "단 나누기",
        "본문·이미지·버튼·영상을 1~3단으로 배치합니다.",
        _obj(
            {
                "columns": _arr(
                    _obj(
                        {
                            "blocks": _arr(
                                _obj(
                                    {"type": _enum(*COLUMN_CHILD_TYPES), "config": {"type": "object"}},
                                    ("type", "config"),
                                ),
                                10,
                            )
                        },
                        ("blocks",),
                    ),
                    3,
                    min_items=1,
                ),
                "gap": _SIZE,
            },
            ("columns", "gap"),
        ),
        {"columns": [{"blocks": []}, {"blocks": []}], "gap": "md"},
    ),
    "spacer": BlockType("여백", "블록 사이에 여백을 둡니다.", _obj({"size": _SIZE}, ("size",)), {"size": "md"}),
}


# --- 검증·정규화 -------------------------------------------------------------


def _fail(message: str) -> ValidationError:
    return ValidationError([message])


#: 비어 있으면(null·"") 지우는 선택 항목.
_OPTIONAL_KEYS = ("asset_id", "board_id", "starts_at", "ends_at", "link", "map_url", "month", "count")


def _drop_empty(node: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in node.items() if not (key in _OPTIONAL_KEYS and value in (None, ""))}


def _prepare(config: dict[str, Any]) -> dict[str, Any]:
    cleaned = _drop_empty(config)
    if isinstance(cleaned.get("items"), list):
        cleaned["items"] = [_drop_empty(item) if isinstance(item, dict) else item for item in cleaned["items"]]
    return cleaned


def _require_link(href: str) -> None:
    if not is_safe_href(href):
        raise _fail("링크는 사이트 내부 경로(/…) 또는 http(s)·mailto·tel 주소만 쓸 수 있습니다.")


def _integers(node: Any) -> Any:
    """JSON Schema 는 2.0 도 정수로 인정하므로 저장 전에 int 로 바꾼다."""
    if isinstance(node, float) and node.is_integer():
        return int(node)
    if isinstance(node, dict):
        return {key: _integers(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_integers(item) for item in node]
    return node


def _canonical_asset_id(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise _fail("파일 ID 형식이 올바르지 않습니다.") from None


def parse_window(value: str) -> datetime:
    """배너 노출 시각(ISO 8601). 시간대가 없으면 서버 시간대(Asia/Seoul)로 본다."""
    try:
        parsed = parse_datetime(value)
    except ValueError:
        parsed = None
    if parsed is None:
        raise _fail("날짜·시각 형식이 올바르지 않습니다. 예: 2026-12-25T09:00:00+09:00")
    return timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed


def _check_hero(config: dict[str, Any]) -> None:
    if link := config.get("link"):
        _require_link(link["href"])
    window = {key: parse_window(config[key]) for key in ("starts_at", "ends_at") if key in config}
    for key, moment in window.items():
        config[key] = moment.isoformat()
    if len(window) == 2 and window["ends_at"] <= window["starts_at"]:
        raise _fail("노출 종료 시각은 시작 시각보다 뒤여야 합니다.")


def _check_text(config: dict[str, Any]) -> None:
    config["html"] = sanitize_html(config["html"])


def _check_video(config: dict[str, Any]) -> None:
    if not _VIDEO_ID_RE.fullmatch(config["video_id"]):
        raise _fail("YouTube 영상 ID(11자)가 올바르지 않습니다.")


def _check_button(config: dict[str, Any]) -> None:
    for item in config["items"]:
        _require_link(item["href"])


def _check_map(config: dict[str, Any]) -> None:
    url = config.get("map_url")
    if url is None:
        return
    if _UNSAFE_LINK_CHARS.search(url) or urlparse(url).scheme != "https" or not urlparse(url).netloc:
        raise _fail("지도 링크는 https 주소만 쓸 수 있습니다.")


def _check_board(board_id: int) -> None:
    if not Board.objects.filter(pk=board_id).exists():
        raise _fail("존재하지 않는 게시판입니다.")


def _check_board_latest(config: dict[str, Any]) -> None:
    _check_board(config["board_id"])


def _check_gallery(config: dict[str, Any]) -> None:
    if config["source"] == "board":
        if "board_id" not in config:
            raise _fail("갤러리에 연결할 게시판을 선택해 주세요.")
        _check_board(config["board_id"])
        config.pop("asset_ids", None)
    else:
        if not config.get("asset_ids"):
            raise _fail("갤러리에 표시할 이미지를 선택해 주세요.")
        config.pop("board_id", None)


def _check_columns(config: dict[str, Any]) -> None:
    for column in config["columns"]:
        children = []
        for child in column["blocks"]:
            children.append({"type": child["type"], "config": validate_block(child["type"], child["config"])})
        column["blocks"] = children


_CHECKS: dict[str, Callable[[dict[str, Any]], None]] = {
    "hero": _check_hero,
    "text": _check_text,
    "video": _check_video,
    "button": _check_button,
    "map": _check_map,
    "board_latest": _check_board_latest,
    "gallery": _check_gallery,
    "columns": _check_columns,
}


def _normalise_asset_ids(node: Any) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "asset_id":
                node[key] = _canonical_asset_id(value)
            elif key == "asset_ids":
                node[key] = [_canonical_asset_id(item) for item in value]
            else:
                _normalise_asset_ids(value)
    elif isinstance(node, list):
        for item in node:
            _normalise_asset_ids(item)


def validate_block(block_type: Any, config: Any) -> dict[str, Any]:
    """검증 후 정규화한 config 를 돌려준다. 실패하면 rest_framework ValidationError."""
    spec = BLOCK_TYPES.get(block_type) if isinstance(block_type, str) else None
    if spec is None:
        raise _fail("등록되지 않은 블록 유형입니다.")
    if not isinstance(config, dict):
        raise _fail("블록 설정 형식이 올바르지 않습니다.")
    check_json_strings(config)
    prepared = _prepare(config)
    if messages := schema_messages(spec.schema, prepared):
        raise ValidationError(messages)
    result: dict[str, Any] = _integers(prepared)
    _normalise_asset_ids(result)
    if check := _CHECKS.get(block_type):
        check(result)
    asset_ids = extract_asset_ids(result)
    if asset_ids:
        found = MediaAsset.objects.filter(id__in=asset_ids, deleted_at__isnull=True).count()
        if found != len(asset_ids):
            raise _fail("존재하지 않거나 삭제된 파일이 포함되어 있습니다.")
    return result


def resanitize_config(block_type: str, config: dict[str, Any]) -> dict[str, Any]:
    """출력 직전 본문 HTML 을 한 번 더 정제한다(저장값을 신뢰하지 않는다)."""
    if block_type == "text":
        return {**config, "html": sanitize_html(config.get("html", ""))}
    if block_type == "columns":
        return {
            **config,
            "columns": [
                {
                    "blocks": [
                        {"type": child["type"], "config": resanitize_config(child["type"], child["config"])}
                        for child in column.get("blocks", [])
                        if child.get("type") in COLUMN_CHILD_TYPES
                    ]
                }
                for column in config.get("columns", [])
            ],
        }
    return config


# --- 평문 추출 ---------------------------------------------------------------

_TEXT_KEYS = ("heading", "title", "subtitle", "name", "role", "description", "year", "text", "time", "place",
              "note", "address", "label", "caption")  # fmt: skip
_BLOCK_END_RE = re.compile(r"(</(?:p|h2|h3|h4|li|blockquote|tr|td|th|figcaption)>|<br\s*/?>)", re.IGNORECASE)


def _texts(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "html" and isinstance(value, str):
                yield html.unescape(strip_tags(_BLOCK_END_RE.sub(r"\1 ", value)))
            elif isinstance(value, dict | list):
                yield from _texts(value)
            elif key in _TEXT_KEYS:
                yield str(value)
    elif isinstance(node, list):
        for item in node:
            yield from _texts(item)


def block_plain_text(type: str, config: dict[str, Any]) -> str:
    """검색·설명 대체값용 평문."""
    if type not in BLOCK_TYPES:
        return ""
    return " ".join(" ".join(_texts(config)).split())
