"""게시판별 설명·설정. 유형·주소·접근 범위는 menu.py 가 기준이다."""

from __future__ import annotations

from typing import Any

from .menu import BOARD_LEAVES

BOARD_SETTINGS: dict[str, dict[str, Any]] = {
    "notice": {"page_size": 10},
    "bulletin": {"list_style": "card"},
    "young-adults-board": {"page_size": 10},
}

BOARD_SLUGS: tuple[str, ...] = tuple(leaf.slug for leaf in BOARD_LEAVES)


def description(name: str) -> str:
    return f"{name} 게시판입니다. (샘플 설명)"
