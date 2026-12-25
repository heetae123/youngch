"""서버측 권한 판정 (P02: "UI 숨김이 아닌 API·파일 다운로드 계층에서 검증").

기본 차단: 명시적으로 부여되지 않은 동작은 모두 거부한다.
모든 관리 API 는 IsStaffUser 를 통과한 뒤 아래 함수/클래스로 동작별 권한을 다시 확인한다.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.apps import apps
from rest_framework.permissions import BasePermission

from .models import BOARD_SCOPED_ACTIONS, PAGE_SCOPED_ACTIONS, Role

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView

    from apps.boards.models import Board, Post
    from apps.cms.models import Page

_CACHE_ATTR = "_ych_perm_cache"


def is_staff_user(user: Any) -> bool:
    return bool(user and user.is_authenticated and user.is_active and user.is_staff)


def _cache(user: Any) -> dict[str, Any]:
    cache = getattr(user, _CACHE_ATTR, None)
    if cache is None:
        cache = {}
        setattr(user, _CACHE_ATTR, cache)
    return cache


def clear_permission_cache(user: Any) -> None:
    if hasattr(user, _CACHE_ATTR):
        delattr(user, _CACHE_ATTR)


def role_ids(user: Any) -> list[int]:
    cache = _cache(user)
    if "role_ids" not in cache:
        cache["role_ids"] = list(Role.objects.filter(user_roles__user=user).values_list("id", flat=True))
    return cache["role_ids"]


def global_capabilities(user: Any) -> frozenset[str]:
    """역할에 부여된 전역 권한 집합. 슈퍼유저는 전체."""
    from .models import CAPABILITIES

    if not is_staff_user(user):
        return frozenset()
    if user.is_superuser:
        return frozenset(CAPABILITIES)
    cache = _cache(user)
    if "caps" not in cache:
        caps: set[str] = set()
        for role_caps in Role.objects.filter(user_roles__user=user).values_list("capabilities", flat=True):
            caps.update(role_caps or [])
        cache["caps"] = frozenset(caps & set(CAPABILITIES))
    return cache["caps"]


def has_cap(user: Any, capability: str) -> bool:
    return capability in global_capabilities(user)


def _board_grants(user: Any) -> dict[tuple[int, str], str]:
    """(board_id, action) -> scope('all'|'own'). 'all' 이 'own' 보다 우선."""
    cache = _cache(user)
    if "board_grants" not in cache:
        board_permission = apps.get_model("boards", "BoardPermission")
        grants: dict[tuple[int, str], str] = {}
        rows = board_permission.objects.filter(role_id__in=role_ids(user)).values_list("board_id", "action", "scope")
        for board_id, action, scope in rows:
            key = (board_id, action)
            if grants.get(key) != "all":
                grants[key] = scope
        cache["board_grants"] = grants
    return cache["board_grants"]


def _page_grants(user: Any) -> set[tuple[int, str]]:
    cache = _cache(user)
    if "page_grants" not in cache:
        resource_permission = apps.get_model("cms", "ResourcePermission")
        cache["page_grants"] = set(
            resource_permission.objects.filter(
                role_id__in=role_ids(user), resource_type="page", page_id__isnull=False
            ).values_list("page_id", "action")
        )
    return cache["page_grants"]


def can_board(user: Any, action: str, board: Board | int) -> bool:
    """게시판에 대한 동작 권한(전역 권한 또는 게시판 위임). scope 는 구분하지 않는다."""
    if not is_staff_user(user):
        return False
    if has_cap(user, action):
        return True
    if action not in BOARD_SCOPED_ACTIONS:
        return False
    board_id = board if isinstance(board, int) else board.pk
    return (board_id, action) in _board_grants(user)


def can_post(user: Any, action: str, post: Post) -> bool:
    """게시글에 대한 동작 권한. 위임 scope 가 'own' 이면 본인 작성 글만."""
    if not is_staff_user(user):
        return False
    if has_cap(user, action):
        return True
    if action not in BOARD_SCOPED_ACTIONS:
        return False
    scope = _board_grants(user).get((post.board_id, action))
    if scope == "all":
        return True
    return scope == "own" and post.author_id == user.pk


def can_delete_post(user: Any, post: Post) -> bool:
    """게시 권한이 있거나, 한 번도 게시하지 않은 자기 글."""
    if can_post(user, "post.publish", post):
        return True
    never_published = post.published_at is None and post.published_revision_id is None
    return never_published and post.author_id == user.pk and can_post(user, "post.edit", post)


def can_page(user: Any, action: str, page: Page | int) -> bool:
    if not is_staff_user(user):
        return False
    if has_cap(user, action):
        return True
    if action not in PAGE_SCOPED_ACTIONS:
        return False
    page_id = page if isinstance(page, int) else page.pk
    return (page_id, action) in _page_grants(user)


def accessible_board_ids(user: Any, actions: tuple[str, ...] = BOARD_SCOPED_ACTIONS) -> set[int] | None:
    """관리 화면에서 볼 수 있는 게시판 id. None 은 '전체'."""
    if any(has_cap(user, action) for action in actions) or has_cap(user, "board.manage"):
        return None
    return {board_id for (board_id, action) in _board_grants(user) if action in actions}


def accessible_page_ids(user: Any, actions: tuple[str, ...] = PAGE_SCOPED_ACTIONS) -> set[int] | None:
    if any(has_cap(user, action) for action in actions):
        return None
    return {page_id for (page_id, action) in _page_grants(user) if action in actions}


def can_upload_media(user: Any) -> bool:
    """전역 media.upload 또는 편집 위임을 하나라도 가진 관리 계정."""
    if not is_staff_user(user):
        return False
    if has_cap(user, "media.upload") or has_cap(user, "media.manage"):
        return True
    if any(action == "post.edit" for (_, action) in _board_grants(user)):
        return True
    return any(action == "page.edit" for (_, action) in _page_grants(user))


class IsStaffUser(BasePermission):
    """관리 API 의 최소 조건: 로그인한 활성 관리 계정.

    임시 비밀번호 상태(must_change_password)면 계정 복구용 API 말고는 모두 거부한다.
    """

    allow_pending_password_change = False

    def has_permission(self, request: Request, view: APIView) -> bool:
        if not is_staff_user(request.user):
            return False
        if not self.allow_pending_password_change and getattr(request.user, "must_change_password", False):
            # DRF 가 message·code 를 읽어 PermissionDenied 를 만든다.
            self.message = "비밀번호를 먼저 변경해 주세요."
            self.code = "password_change_required"
            return False
        return True


class IsStaffForAccountRecovery(IsStaffUser):
    """내 정보·로그아웃·비밀번호 변경: 임시 비밀번호 상태에서도 열려 있어야 한다."""

    allow_pending_password_change = True


def require(*capabilities: str) -> type[BasePermission]:
    """전역 권한 중 하나라도 있으면 통과하는 DRF permission 클래스를 만든다."""

    class _HasCapability(IsStaffUser):
        def has_permission(self, request: Request, view: APIView) -> bool:
            if not super().has_permission(request, view):
                return False
            return any(has_cap(request.user, capability) for capability in capabilities)

    _HasCapability.__name__ = "Require_" + "_or_".join(c.replace(".", "_") for c in capabilities)
    return _HasCapability
