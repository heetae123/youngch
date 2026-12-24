"""합성 샘플 번들 어댑터(`sample_json`).

**실제 카야 스키마가 아니다.** 파일 구성과 필드 이름은 파이프라인을 시험하려고 지어낸 것이다.
실제 원본을 인수하면(P10-A) 그 형식에 맞는 어댑터를 따로 작성한다.

번들 구성: manifest.json, boards.json, posts.json, files/<원본 경로>.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from .base import LegacyBoard, LegacyFileRef, LegacyPost, SourceAdapter, SourceError, SourceManifest

FORMAT = "sample_json"
#: 원본 데이터가 아니라 이관 승인 문서라서 지문에서 뺀다.
_APPROVAL_FILES = {"mapping.json", "exceptions.json"}


def _datetime(value: Any) -> datetime | None:
    """시간대 없는 값은 받지 않는다(추측 금지)."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.utcoffset() is not None else None


class SampleJsonAdapter(SourceAdapter):
    def __init__(self, source_dir: str | Path) -> None:
        self.root = Path(source_dir).resolve()
        if not self.root.is_dir():
            raise SourceError("원본 폴더를 찾을 수 없습니다.")
        self.files_root = self.root / "files"
        self._manifest = self._load("manifest.json")
        if not isinstance(self._manifest, dict) or self._manifest.get("format") != FORMAT:
            raise SourceError("manifest.json 이 sample_json 형식이 아닙니다.")

    def _load(self, name: str) -> Any:
        try:
            return json.loads((self.root / name).read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            raise SourceError(f"{name} 파일이 없습니다.") from None
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            # 예외 본문에는 원본 내용이 들어갈 수 있어 종류만 남긴다.
            raise SourceError(f"{name} 을 읽을 수 없습니다({type(exc).__name__}).") from None

    def _fingerprint(self) -> str:
        digest = hashlib.sha256()
        for path in sorted(self.root.rglob("*")):
            relative = path.relative_to(self.root).as_posix()
            if path.is_file() and relative not in _APPROVAL_FILES:
                digest.update(relative.encode("utf-8") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
        return digest.hexdigest()

    def manifest(self) -> SourceManifest:
        data = self._manifest
        return SourceManifest(
            source_system=str(data["source_system"]),
            extracted_at=_datetime(data.get("extracted_at")),
            counts={str(k): int(v) for k, v in (data.get("counts") or {}).items()},
            fingerprint=self._fingerprint(),
            legacy_hosts=tuple(str(h).lower() for h in data.get("legacy_hosts") or ()),
        )

    def iter_boards(self) -> Iterator[LegacyBoard]:
        for row in self._load("boards.json"):
            yield LegacyBoard(
                legacy_id=str(row["id"]),
                name=str(row.get("name") or ""),
                kind=str(row.get("kind") or ""),
                # 명시적으로 true 인 것만 공개로 본다.
                is_public=row.get("public") is True,
                group_id=str(row["group"]) if row.get("group") is not None else None,
            )

    def iter_posts(self) -> Iterator[LegacyPost]:
        for row in self._load("posts.json"):
            yield LegacyPost(
                legacy_id=str(row["id"]),
                board_legacy_id=str(row["board"]),
                title=str(row.get("title") or ""),
                body_html=str(row.get("html") or ""),
                author_name=str(row.get("writer") or ""),
                created_at=_datetime(row.get("created")),
                updated_at=_datetime(row.get("updated")),
                is_public=row.get("public") is True,
                is_pinned=row.get("pinned") is True,
                view_count=max(int(row.get("views") or 0), 0),
                attachments=[
                    LegacyFileRef(
                        legacy_id=str(f["id"]) if f.get("id") is not None else None,
                        original_path=str(f["path"]),
                        original_name=str(f.get("name") or str(f["path"]).rsplit("/", 1)[-1]),
                        size=f.get("size"),
                        sha256=f.get("sha256"),
                        inline=f.get("inline") is True,
                    )
                    for f in row.get("files") or []
                ],
            )

    def open_file(self, ref: LegacyFileRef) -> BinaryIO | None:
        path = (self.files_root / ref.original_path.lstrip("/\\")).resolve()
        # 원본 데이터의 경로로 번들 밖 파일을 읽지 않는다.
        if not path.is_relative_to(self.files_root.resolve()) or not path.is_file():
            return None
        return path.open("rb")

    def deleted_ids(self, entity_type: str) -> set[str]:
        return {str(i) for i in (self._manifest.get("deleted") or {}).get(entity_type, [])}
