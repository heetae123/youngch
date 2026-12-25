"""기본 제공 역할 (하위계획서 P02-1). `manage.py migrate` 가 끝날 때마다 빠진 역할을 만든다(apps.py)."""

from __future__ import annotations

from typing import Any

from .models import CAPABILITIES, Role

SYSADMIN_CODE = "sysadmin"

DEFAULT_ROLES: list[dict[str, Any]] = [
    {
        "code": SYSADMIN_CODE,
        "name": "시스템 관리자",
        "description": "계정·권한·사이트 설정·감사·운영 기능 전체",
        "capabilities": sorted(CAPABILITIES),
    },
    {
        "code": "publisher",
        "name": "게시 승인자",
        "description": "변경 검토·게시·게시 취소·복원",
        "capabilities": ["page.publish", "post.publish", "audit.view"],
    },
    {
        "code": "content-manager",
        "name": "콘텐츠 관리자",
        "description": "메뉴·페이지·게시판·파일·SEO 관리(게시 승인은 별도)",
        "capabilities": [
            "menu.manage",
            "page.edit",
            "board.manage",
            "post.edit",
            "media.upload",
            "media.manage",
            "seo.manage",
        ],
    },
    {
        "code": "dept-editor",
        "name": "부서 편집자",
        "description": "배정된 게시판·페이지만 편집. 전역 권한 없음(게시판/페이지 위임으로만 동작)",
        "capabilities": [],
    },
]


def ensure_default_roles() -> dict[str, Role]:
    """빠진 기본 역할만 만든다. 이미 있는 역할은 관리자가 고친 내용을 그대로 둔다.

    시스템 관리자 역할만은 항상 모든 권한을 갖는다(새 권한이 코드에 추가되면 여기서 채워진다).
    """
    roles: dict[str, Role] = {}
    for spec in DEFAULT_ROLES:
        role, _ = Role.objects.get_or_create(code=spec["code"], defaults={**spec, "is_system": True})
        if role.code == SYSADMIN_CODE and role.capabilities != spec["capabilities"]:
            role.capabilities = spec["capabilities"]
            role.save(update_fields=["capabilities", "updated_at"])
        roles[role.code] = role
    return roles
