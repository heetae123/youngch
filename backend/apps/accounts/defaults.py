"""기본 제공 역할 (하위계획서 P02-1). seed·테스트·운영 초기화가 모두 이 정의를 쓴다."""

from __future__ import annotations

from typing import Any

from .models import CAPABILITIES, Role

DEFAULT_ROLES: list[dict[str, Any]] = [
    {
        "code": "sysadmin",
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
    """기본 역할을 만들거나 갱신한다(멱등)."""
    roles: dict[str, Role] = {}
    for spec in DEFAULT_ROLES:
        role, _ = Role.objects.update_or_create(
            code=spec["code"],
            defaults={
                "name": spec["name"],
                "description": spec["description"],
                "capabilities": spec["capabilities"],
                "is_system": True,
            },
        )
        roles[role.code] = role
    return roles
