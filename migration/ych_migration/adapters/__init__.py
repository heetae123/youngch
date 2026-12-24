"""이름으로 어댑터를 고른다."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .base import LegacyBoard, LegacyFileRef, LegacyPost, SourceAdapter, SourceError, SourceManifest
from .sample_json import SampleJsonAdapter

ADAPTERS: dict[str, Callable[[str | Path], SourceAdapter]] = {"sample_json": SampleJsonAdapter}


def get_adapter(name: str, source_dir: str | Path) -> SourceAdapter:
    try:
        factory = ADAPTERS[name]
    except KeyError:
        raise SourceError(f"알 수 없는 어댑터입니다: {name} (사용 가능: {', '.join(sorted(ADAPTERS))})") from None
    return factory(source_dir)


__all__ = [
    "ADAPTERS",
    "LegacyBoard",
    "LegacyFileRef",
    "LegacyPost",
    "SourceAdapter",
    "SourceError",
    "SourceManifest",
    "get_adapter",
]
