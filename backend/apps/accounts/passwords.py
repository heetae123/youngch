"""사람에게 한 번 알려 주는 임시 비밀번호."""

from __future__ import annotations

import secrets
import string

# 옮겨 적을 때 헷갈리는 글자(0·O, 1·l·I)는 뺀다.
_ALPHABET = "".join(sorted(set(string.ascii_letters + string.digits) - set("0O1lI")))


def temporary_password() -> str:
    """네 글자씩 끊은 16자. 예: abcd-EF23-gh45-JKmn"""
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(4))
