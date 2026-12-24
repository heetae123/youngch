"""공통 테스트 픽스처.

원칙('green ≠ 작동'): 테스트는 종단 상태(status=published 등)를 손으로 주입하지 말고
가능한 한 실제 API 흐름(생성 → 초안 → 게시)을 통과시킨다. 아래 픽스처는 계정·역할만 준비한다.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.defaults import ensure_default_roles
from apps.accounts.models import Role, User, UserRole

PASSWORD = "Test-pass-1234!"


@pytest.fixture(autouse=True)
def _isolated_storage(settings: Any, tmp_path: Any) -> None:
    """업로드 파일을 테스트마다 임시 디렉터리에 격리하고, throttle 캐시를 비운다."""
    settings.MEDIA_STORAGE_ROOT = tmp_path / "media"
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(tmp_path / "media")},
        },
    }
    settings.BACKUP_ROOT = tmp_path / "backups"
    cache.clear()


@pytest.fixture
def roles(db: Any) -> dict[str, Role]:
    return ensure_default_roles()


@pytest.fixture
def make_user(db: Any, roles: dict[str, Role]) -> Callable[..., User]:
    def _make(username: str, *role_codes: str, superuser: bool = False, staff: bool = True) -> User:
        user = User.objects.create_user(username=username, password=PASSWORD, display_name=username)
        user.is_staff = staff
        user.is_superuser = superuser
        user.save()
        for code in role_codes:
            role = roles.get(code) or Role.objects.get(code=code)
            UserRole.objects.create(user=user, role=role)
        return user

    return _make


@pytest.fixture
def client_for() -> Callable[[User | None], APIClient]:
    """세션 로그인된 APIClient. CSRF 검사는 인증 테스트에서 따로 확인한다."""

    def _client(user: User | None = None) -> APIClient:
        client = APIClient()
        if user is not None:
            client.force_login(user)
        return client

    return _client


@pytest.fixture
def anon() -> APIClient:
    return APIClient()


@pytest.fixture
def sysadmin(make_user: Callable[..., User]) -> User:
    return make_user("sysadmin", "sysadmin")


@pytest.fixture
def manager(make_user: Callable[..., User]) -> User:
    """콘텐츠 관리자: 편집 가능, 게시 불가."""
    return make_user("manager", "content-manager")


@pytest.fixture
def publisher(make_user: Callable[..., User]) -> User:
    return make_user("publisher", "publisher")


@pytest.fixture
def editor_publisher(make_user: Callable[..., User]) -> User:
    """콘텐츠 관리자 + 게시 승인자 겸임(일반적인 소규모 운영 계정)."""
    return make_user("chief", "content-manager", "publisher")


@pytest.fixture
def dept_editor(make_user: Callable[..., User]) -> User:
    """전역 권한이 없는 부서 편집자. 테스트에서 BoardPermission/ResourcePermission 을 붙여 쓴다."""
    return make_user("dept", "dept-editor")
