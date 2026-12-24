"""이관 테스트 픽스처.

backend/conftest.py 는 backend/ 아래에만 적용되므로 저장소 격리를 여기서 다시 한다.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from apps.boards.models import Board
from apps.boards.services import create_board

SAMPLE = Path(__file__).resolve().parents[1] / "sample" / "kaya_like_bundle"


@pytest.fixture(autouse=True)
def _migration_storage(settings: Any, tmp_path: Path) -> None:
    settings.MEDIA_STORAGE_ROOT = tmp_path / "media"
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(tmp_path / "media")},
        },
    }


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(path.relative_to(root).as_posix().encode())
        if path.is_file():
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


@pytest.fixture
def boards(db: Any) -> dict[str, Board]:
    specs = [
        ("sample-notice", "general", "public", "/sample/notice"),
        ("sample-video", "video", "public", "/sample/video"),
        ("sample-members", "general", "restricted", "/sample/members"),
    ]
    return {
        slug: create_board(slug=slug, name=slug, type=kind, access=access, path=path, actor=None)
        for slug, kind, access, path in specs
    }


@pytest.fixture
def bundle(tmp_path: Path) -> Path:
    """수정해도 되는 샘플 사본."""
    target = tmp_path / "bundle"
    shutil.copytree(SAMPLE, target)
    return target


@pytest.fixture
def edit_json(bundle: Path) -> Callable[[str, Callable[[Any], None]], None]:
    def _edit(name: str, change: Callable[[Any], None]) -> None:
        path = bundle / name
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    return _edit
