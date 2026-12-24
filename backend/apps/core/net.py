"""클라이언트 IP 판정. 요청 제한(DRF throttle)과 같은 규칙(NUM_PROXIES)을 쓴다."""

from __future__ import annotations

from typing import Any

from django.conf import settings


def client_ip(request: Any) -> str | None:
    """신뢰하는 프록시 단수(settings.NUM_PROXIES)만큼 뒤에서 센 X-Forwarded-For 값.

    NUM_PROXIES 가 0 이거나 헤더가 없으면 REMOTE_ADDR. 클라이언트가 임의로 넣은 앞쪽 값은 쓰지 않는다.
    """
    if request is None:
        return None
    meta = getattr(request, "META", {})
    remote = meta.get("REMOTE_ADDR") or None
    num_proxies = int(getattr(settings, "NUM_PROXIES", 0) or 0)
    forwarded = meta.get("HTTP_X_FORWARDED_FOR", "")
    if num_proxies <= 0 or not forwarded:
        return remote
    addresses = [item.strip() for item in forwarded.split(",") if item.strip()]
    if not addresses:
        return remote
    candidate = addresses[-min(num_proxies, len(addresses))]
    return candidate[:45] or remote
