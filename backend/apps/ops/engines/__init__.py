"""DB 종류별 백업 방법. 두 모듈은 같은 함수를 제공하고, 실패하면 BackupError 를 낸다.

- SUFFIX                      백업 파일 확장자
- require_tools()             필요한 외부 도구가 없으면 오류
- dump(target, tables)        현재 DB 를 target 에 저장하고 표별 건수를 돌려준다
- trial_restore(path, tables) 임시 DB 에 복원해 표별 건수를 돌려준다
- restore(path)               현재 DB 를 백업 내용으로 덮어쓴다
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.db import connection


class BackupError(Exception):
    """백업·복원을 진행할 수 없는 상황. 메시지는 운영자에게 그대로 보여 준다."""


def current(path: Path | None = None) -> Any:
    """지금 쓰는 DB 의 백업 모듈. path 를 주면 그 백업이 같은 종류의 DB 에서 만든 것인지도 확인한다."""
    if connection.vendor == "sqlite":
        from . import sqlite as engine
    else:
        from . import postgres as engine  # type: ignore[no-redef]
    if path is not None and path.suffix != engine.SUFFIX:
        raise BackupError(f"지금 DB({connection.display_name})에서 만든 백업이 아닙니다: {path.name}")
    return engine
