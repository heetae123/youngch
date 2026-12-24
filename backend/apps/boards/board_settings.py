"""게시판 설정(Board.settings) 스키마와 기본값. 계약 2.8.

저장 전에는 validate_settings 로 엄격히 검증하고(모르는 키 거부), 읽을 때는 effective_settings 로
저장값이 비었거나 어긋나도 기본값을 채워 돌려준다.
"""

from __future__ import annotations

from typing import Any

from rest_framework.exceptions import ValidationError

from .models import Board

PAGE_SIZE_MIN = 5
PAGE_SIZE_MAX = 50
LIST_STYLES = ("list", "card", "gallery", "video")
_BOOL_KEYS = ("show_author", "show_view_count")


def default_settings(board_type: str) -> dict[str, Any]:
    list_style = {Board.Type.VIDEO.value: "video", Board.Type.GALLERY.value: "gallery"}.get(board_type, "list")
    return {"page_size": 20, "list_style": list_style, "show_author": True, "show_view_count": True}


def _error_of(key: str, value: Any) -> str | None:
    if key == "page_size":
        # bool 은 int 의 하위 타입이라 따로 거른다.
        if type(value) is not int or not PAGE_SIZE_MIN <= value <= PAGE_SIZE_MAX:
            return f"page_size 는 {PAGE_SIZE_MIN}~{PAGE_SIZE_MAX} 사이의 정수여야 합니다."
    elif key == "list_style":
        if value not in LIST_STYLES:
            return f"list_style 은 {', '.join(LIST_STYLES)} 중 하나여야 합니다."
    elif key in _BOOL_KEYS:
        if not isinstance(value, bool):
            return f"{key} 는 true/false 여야 합니다."
    else:
        return f"알 수 없는 설정 항목입니다: {key}"
    return None


def validate_settings(raw: Any, *, board_type: str, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """raw 를 검증해 기본값(또는 base) 위에 덮어쓴 전체 설정을 돌려준다."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValidationError({"settings": ["설정은 객체 형태여야 합니다."]})
    errors = [message for key, value in raw.items() if (message := _error_of(key, value))]
    if errors:
        raise ValidationError({"settings": errors})
    return {**(base if base is not None else default_settings(board_type)), **raw}


def effective_settings(board: Board) -> dict[str, Any]:
    result = default_settings(board.type)
    stored = board.settings if isinstance(board.settings, dict) else {}
    result.update({key: value for key, value in stored.items() if _error_of(key, value) is None})
    return result
