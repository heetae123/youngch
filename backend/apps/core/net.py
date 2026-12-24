"""클라이언트 IP 판정. 요청 제한(DRF throttle)과 같은 규칙(NUM_PROXIES)을 쓴다."""

from __future__ import annotations

import ipaddress
from typing import Any

from django.conf import settings


def _valid_ip(value: Any) -> str | None:
    """inet 컬럼에 넣을 수 있는 IP 문자열만 통과시킨다(zone id 는 PostgreSQL 이 받지 않는다)."""
    if not isinstance(value, str) or "%" in value:
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def client_ip(request: Any) -> str | None:
    """신뢰하는 프록시 단수(settings.NUM_PROXIES)만큼 뒤에서 센 X-Forwarded-For 값.

    DRF SimpleRateThrottle.get_ident 와 같은 항목을 고른다. NUM_PROXIES 가 0 이거나 헤더가 없거나
    값이 IP 가 아니면 REMOTE_ADDR. 클라이언트가 임의로 넣은 앞쪽 값은 쓰지 않는다.
    """
    if request is None:
        return None
    meta = getattr(request, "META", {})
    remote = _valid_ip(meta.get("REMOTE_ADDR"))
    num_proxies = int(getattr(settings, "NUM_PROXIES", 0) or 0)
    forwarded = meta.get("HTTP_X_FORWARDED_FOR", "")
    if num_proxies <= 0 or not forwarded:
        return remote
    addresses = forwarded.split(",")
    return _valid_ip(addresses[-min(num_proxies, len(addresses))]) or remote
