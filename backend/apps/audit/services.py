from __future__ import annotations

from typing import Any

from apps.core.middleware import current_request, get_request_id
from apps.core.net import client_ip

from .models import AuditLog

_SENSITIVE_KEYS = {"password", "new_password", "old_password", "token", "secret", "body"}


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("***" if k.lower() in _SENSITIVE_KEYS else _scrub(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(item) for item in value[:50]]
    if isinstance(value, str) and len(value) > 300:
        return value[:300] + "…"
    return value


def record(
    request: Any,
    action: str,
    resource: Any = None,
    *,
    resource_type: str = "",
    resource_id: Any = "",
    label: str = "",
    summary: dict[str, Any] | None = None,
    actor: Any = None,
) -> AuditLog:
    """감사 기록 1건을 남긴다. request 는 DRF Request / HttpRequest / None 모두 허용.

    None(서비스 계층 호출)이면 처리 중인 요청에서 IP 를, actor 를 안 넘겼으면 사용자도 가져온다.
    """
    if request is None:
        request = current_request()
    http_request = getattr(request, "_request", request)
    user = actor if actor is not None else getattr(request, "user", None)
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    if resource is not None:
        resource_type = resource_type or resource._meta.model_name
        resource_id = resource_id or resource.pk
        label = label or str(resource)
    return AuditLog.objects.create(
        actor=user,
        actor_display=(user.label if user is not None else (summary or {}).get("username", "")) or "",
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id or ""),
        resource_label=label[:255],
        summary=_scrub(summary or {}),
        request_id=get_request_id(),
        ip_address=client_ip(http_request),
    )
