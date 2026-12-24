"""배포 점검(`manage.py check --deploy`)."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.checks import CheckMessage, Tags, Warning, register


@register(Tags.security, deploy=True)
def check_trusted_proxy(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    if settings.ENVIRONMENT == "prod" and settings.NUM_PROXIES == 0:
        return [
            Warning(
                "운영 환경인데 NUM_PROXIES 가 0 입니다. 모든 방문자가 프록시 IP 하나로 기록·제한됩니다.",
                hint="X-Forwarded-For 를 덧붙이거나 덮어쓰는 앞단 프록시를 두고 YCH_NUM_PROXIES=1 로 설정하세요.",
                id="core.W001",
            )
        ]
    return []
