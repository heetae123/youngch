"""낙관적 잠금(수정 충돌 방지, R08).

클라이언트는 읽을 때 받은 lock_version 을 쓰기 요청에 그대로 돌려보낸다.
서버는 조건부 UPDATE 로 버전을 올리고, 영향 행이 0이면 409 를 낸다.
"""

from __future__ import annotations

from typing import Any

from django.db import models
from django.db.models import F

from .exceptions import ConflictError


def bump_lock_version(instance: models.Model, expected: Any) -> None:
    """expected 가 현재 DB 값과 같을 때만 lock_version 을 +1 한다. 아니면 ConflictError."""
    try:
        expected_int = int(expected)
    except (TypeError, ValueError):
        raise ConflictError(
            "lock_version 값이 필요합니다. 최신 내용을 다시 불러와 주세요.", code="lock_version_required"
        ) from None
    updated = (
        type(instance)
        ._default_manager.filter(pk=instance.pk, lock_version=expected_int)
        .update(lock_version=F("lock_version") + 1)
    )
    if updated != 1:
        current = type(instance)._default_manager.filter(pk=instance.pk).values_list("lock_version", flat=True).first()
        raise ConflictError(current_lock_version=current)
    instance.lock_version = expected_int + 1  # type: ignore[attr-defined]
