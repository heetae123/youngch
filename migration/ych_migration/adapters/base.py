"""원본 형식과 무관한 중립 레코드와 어댑터 인터페이스.

어댑터는 원본을 **읽기만** 한다. 원본 번들에 어떤 것도 쓰지 않는다(P10-C).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, BinaryIO


class SourceError(Exception):
    """원본 번들을 읽을 수 없는 치명적 오류. 메시지에 본문·개인정보를 넣지 않는다."""


@dataclass(frozen=True)
class LegacyFileRef:
    original_path: str
    original_name: str
    legacy_id: str | None = None
    size: int | None = None
    sha256: str | None = None
    #: 본문에만 삽입된 파일(첨부 목록에는 보이지 않는 것).
    inline: bool = False


@dataclass(frozen=True)
class LegacyBoard:
    legacy_id: str
    name: str
    kind: str
    is_public: bool
    group_id: str | None = None


@dataclass
class LegacyPost:
    legacy_id: str
    board_legacy_id: str
    title: str
    body_html: str
    author_name: str
    #: 시간대가 있는 값. 원본에 없거나 해석할 수 없으면 None(이관 대상에서 제외하고 오류 기록).
    created_at: datetime | None
    updated_at: datetime | None = None
    is_public: bool = False
    is_pinned: bool = False
    view_count: int = 0
    attachments: list[LegacyFileRef] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SourceManifest:
    source_system: str
    extracted_at: datetime | None
    counts: dict[str, int]
    fingerprint: str
    #: 본문의 절대 URL 중 원본 사이트로 볼 호스트.
    legacy_hosts: tuple[str, ...] = ()
    #: 원본 업로드 경로 접두사. 여기에 해당하는데 파일이 없으면 깨진 링크다.
    upload_prefixes: tuple[str, ...] = ("/uploadfolder/",)


class SourceAdapter(ABC):
    @abstractmethod
    def manifest(self) -> SourceManifest: ...

    @abstractmethod
    def iter_boards(self) -> Iterator[LegacyBoard]: ...

    @abstractmethod
    def iter_posts(self) -> Iterator[LegacyPost]: ...

    @abstractmethod
    def open_file(self, ref: LegacyFileRef) -> BinaryIO | None:
        """파일이 원본에 없으면 None."""

    def deleted_ids(self, entity_type: str) -> set[str]:
        """이전 스냅샷 이후 원본에서 삭제됐다고 알려 준 ID."""
        return set()
