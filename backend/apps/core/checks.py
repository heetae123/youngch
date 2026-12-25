"""배포 점검(`manage.py check --deploy`). `manage.py serve` 도 시작하기 전에 같은 점검을 한다."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.core.checks import CheckMessage, Error, Tags, Warning, register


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


@register(Tags.security, deploy=True)
def check_public_site_url(app_configs: Any, **kwargs: Any) -> list[CheckMessage]:
    """운영 주소가 https 가 아니면 로그인 쿠키(Secure)가 저장되지 않아 아무도 로그인할 수 없다."""
    site = urlparse(settings.PUBLIC_SITE_URL)
    if settings.ENVIRONMENT == "prod" and (site.scheme != "https" or site.hostname in {"localhost", "127.0.0.1"}):
        return [
            Error(
                f"운영 환경의 YCH_PUBLIC_SITE_URL 이 실제 https 주소가 아닙니다: {settings.PUBLIC_SITE_URL}",
                hint="방문자가 여는 주소를 https:// 부터 적으세요.",
                id="core.E001",
            )
        ]
    return []
