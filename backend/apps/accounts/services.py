"""계정·역할 도메인 로직 (계약 2.1·2.2).

`actor` 는 작업 주체다. API 는 항상 로그인 사용자를 넘긴다. `actor=None` 은 seed·CLI 같은
신뢰된 시스템 호출이며 권한 상승 검사를 건너뛴다(그래도 last_admin 은 지킨다).

권한 상승 방지 원칙: 자신이 가진 권한(전역 + 게시판·페이지 위임)의 범위를 넘는
계정·역할은 만들거나 바꾸거나 부여할 수 없다.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.boards.models import Board, BoardPermission
from apps.cms.models import Page, ResourcePermission
from apps.core.db import serialize_writes
from apps.core.exceptions import ConflictError, InUseError

from . import permissions
from .defaults import SYSADMIN_CODE
from .models import CAPABILITIES, Role, User, UserRole

BoardGrant = tuple[int, str, str]  # (board_id, action, scope)
PageGrant = tuple[int, str]  # (page_id, action)


@dataclass(frozen=True)
class Authority:
    """역할(들)이 주는 권한의 총합."""

    capabilities: frozenset[str] = frozenset()
    board_grants: frozenset[BoardGrant] = field(default_factory=frozenset)
    page_grants: frozenset[PageGrant] = field(default_factory=frozenset)


def authority_of_roles(roles: Iterable[Role]) -> Authority:
    """계정의 활성 여부와 무관하게 역할에 담긴 권한을 모은다."""
    role_list = list(roles)
    ids = [role.pk for role in role_list]
    caps = {cap for role in role_list for cap in (role.capabilities or []) if cap in CAPABILITIES}
    boards = BoardPermission.objects.filter(role_id__in=ids).values_list("board_id", "action", "scope")
    pages = ResourcePermission.objects.filter(role_id__in=ids, page_id__isnull=False).values_list("page_id", "action")
    return Authority(
        frozenset(caps),
        frozenset((b, a, s) for b, a, s in boards),
        frozenset((p, a) for p, a in pages if p is not None),
    )


def _covers(actor: User, authority: Authority) -> bool:
    if actor.is_superuser:
        return True
    if not authority.capabilities <= permissions.global_capabilities(actor):
        return False
    own = set(
        BoardPermission.objects.filter(role_id__in=permissions.role_ids(actor)).values_list(
            "board_id", "action", "scope"
        )
    )
    for board_id, action, scope in authority.board_grants:
        if permissions.has_cap(actor, action) or (board_id, action, "all") in own:
            continue
        if scope == "own" and (board_id, action, "own") in own:
            continue
        return False
    return all(permissions.can_page(actor, action, page_id) for page_id, action in authority.page_grants)


def _require_covers(actor: User | None, authority: Authority) -> None:
    if actor is not None and not _covers(actor, authority):
        raise PermissionDenied("자신에게 없는 권한은 다룰 수 없습니다.")


def _begin(actor: User | None) -> User | None:
    """계정·역할 변경을 한 줄로 세우고(동시 요청으로 관리자가 0명이 되는 것을 막는다),
    작업 주체의 권한을 DB 에서 다시 읽는다."""
    serialize_writes("accounts")
    if actor is None:
        return None
    fresh = User.objects.get(pk=actor.pk)
    if not permissions.has_cap(fresh, "user.manage"):
        raise PermissionDenied()
    return fresh


def count_active_admins() -> int:
    """`user.manage` 를 가진 활성 관리 계정 수."""
    admin_roles = [role.pk for role in Role.objects.all() if "user.manage" in (role.capabilities or [])]
    return (
        User.objects.filter(is_active=True, is_staff=True)
        .filter(Q(is_superuser=True) | Q(user_roles__role__in=admin_roles))
        .distinct()
        .count()
    )


def _ensure_admin_remains(before: int) -> None:
    if before > 0 and count_active_admins() == 0:
        raise ConflictError("계정·권한을 관리할 수 있는 계정이 최소 1명은 남아야 합니다.", code="last_admin")


def _locked_target(actor: User | None, user: User) -> User:
    target = User.objects.select_for_update().filter(pk=user.pk).first()
    if target is None:
        raise NotFound()
    if actor is not None:
        if target.is_superuser and not actor.is_superuser:
            raise PermissionDenied("슈퍼유저 계정은 슈퍼유저만 수정할 수 있습니다.")
        _require_covers(actor, authority_of_roles(Role.objects.filter(user_roles__user=target)))
    return target


def _roles_by_code(codes: Sequence[str]) -> list[Role]:
    unique = list(dict.fromkeys(codes))
    roles = list(Role.objects.filter(code__in=unique))
    missing = sorted(set(unique) - {role.code for role in roles})
    if missing:
        raise ValidationError({"role_codes": [f"존재하지 않는 역할입니다: {', '.join(missing)}"]})
    return roles


def check_password_policy(password: str, user: User, field_name: str) -> None:
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({field_name: exc.messages}) from None


# --- 계정 ---------------------------------------------------------------------


@transaction.atomic
def create_user(
    *,
    actor: User | None,
    username: str,
    password: str,
    display_name: str = "",
    email: str = "",
    role_codes: Sequence[str] = (),
    must_change_password: bool = False,
) -> User:
    actor = _begin(actor)
    if User.objects.filter(username__iexact=username).exists():
        raise ValidationError({"username": ["이미 사용 중인 아이디입니다."]})
    roles = _roles_by_code(role_codes)
    _require_covers(actor, authority_of_roles(roles))
    user = User(username=username, display_name=display_name, email=email, is_staff=True, is_active=True)
    user.must_change_password = must_change_password
    check_password_policy(password, user, "password")
    user.set_password(password)
    user.save()
    UserRole.objects.bulk_create([UserRole(user=user, role=role, assigned_by=actor) for role in roles])
    return user


@transaction.atomic
def update_user(
    *,
    actor: User | None,
    user: User,
    display_name: str | None = None,
    email: str | None = None,
    is_active: bool | None = None,
    role_codes: Sequence[str] | None = None,
) -> User:
    actor = _begin(actor)
    target = _locked_target(actor, user)
    admins_before = count_active_admins()
    current = {role.code: role for role in Role.objects.filter(user_roles__user=target)}
    is_self = actor is not None and actor.pk == target.pk

    if is_self and is_active is not None and is_active != target.is_active:
        raise PermissionDenied("자기 계정의 활성 상태는 바꿀 수 없습니다.")
    if role_codes is not None and set(role_codes) != set(current):
        if is_self:
            raise PermissionDenied("자기 계정의 역할은 바꿀 수 없습니다.")
        roles = _roles_by_code(role_codes)
        added = [role for role in roles if role.code not in current]
        _require_covers(actor, authority_of_roles(added))
        UserRole.objects.filter(user=target).exclude(role__in=roles).delete()
        UserRole.objects.bulk_create([UserRole(user=target, role=role, assigned_by=actor) for role in added])

    if display_name is not None:
        target.display_name = display_name
    if email is not None:
        target.email = email
    if is_active is not None:
        target.is_active = is_active
    target.save(update_fields=["display_name", "email", "is_active"])
    _ensure_admin_remains(admins_before)
    permissions.clear_permission_cache(target)
    permissions.clear_permission_cache(user)
    return target


@transaction.atomic
def set_user_password(*, actor: User | None, user: User, new_password: str) -> User:
    """관리자가 다른 계정의 비밀번호를 재설정한다. 대상의 기존 세션은 모두 무효가 된다."""
    actor = _begin(actor)
    if actor is not None and actor.pk == user.pk:
        raise PermissionDenied("자기 비밀번호는 '비밀번호 변경'에서 바꿔 주세요.")
    target = _locked_target(actor, user)
    check_password_policy(new_password, target, "new_password")
    target.set_password(new_password)
    target.must_change_password = True
    target.save(update_fields=["password", "must_change_password"])
    return target


@transaction.atomic
def change_own_password(*, user: User, old_password: str, new_password: str) -> User:
    if not user.check_password(old_password):
        raise ValidationError({"old_password": ["현재 비밀번호가 올바르지 않습니다."]})
    if new_password == old_password:
        raise ValidationError({"new_password": ["지금 쓰는 비밀번호와 다르게 정해 주세요."]})
    check_password_policy(new_password, user, "new_password")
    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password"])
    return user


# --- 역할 ---------------------------------------------------------------------


def _board_rows(items: Sequence[Mapping[str, Any]]) -> list[BoardGrant]:
    rows = [(int(i["board_id"]), str(i["action"]), str(i.get("scope") or "all")) for i in items]
    errors: list[str] = []
    if any(a not in BoardPermission.Action.values or s not in BoardPermission.Scope.values for _, a, s in rows):
        errors.append("게시판 권한의 동작 또는 범위가 올바르지 않습니다.")
    if len({(b, a) for b, a, _ in rows}) != len(rows):
        errors.append("같은 게시판·동작이 중복되었습니다.")
    wanted = {b for b, _, _ in rows}
    if len(wanted) != Board.objects.filter(pk__in=wanted).count():
        errors.append("존재하지 않는 게시판이 있습니다.")
    if errors:
        raise ValidationError({"board_permissions": errors})
    return rows


def _page_rows(items: Sequence[Mapping[str, Any]], existing: frozenset[PageGrant]) -> list[PageGrant]:
    rows = [(int(i["page_id"]), str(i["action"])) for i in items]
    errors: list[str] = []
    if any(a not in ResourcePermission.Action.values for _, a in rows):
        errors.append("페이지 권한의 동작이 올바르지 않습니다.")
    if len(set(rows)) != len(rows):
        errors.append("같은 페이지·동작이 중복되었습니다.")
    # 이미 위임돼 있던 페이지는 삭제(소프트)됐더라도 그대로 저장할 수 있게 한다.
    wanted = {p for p, _ in rows}
    known = {p for p, _ in existing}
    found = set(Page.objects.filter(pk__in=wanted).filter(Q(deleted_at__isnull=True) | Q(pk__in=known)))
    if len(wanted) != len(found):
        errors.append("존재하지 않는 페이지가 있습니다.")
    if errors:
        raise ValidationError({"page_permissions": errors})
    return rows


def _replace_board_grants(role: Role, rows: Sequence[BoardGrant]) -> None:
    BoardPermission.objects.filter(role=role).delete()
    BoardPermission.objects.bulk_create([BoardPermission(role=role, board_id=b, action=a, scope=s) for b, a, s in rows])


def _replace_page_grants(role: Role, rows: Sequence[PageGrant]) -> None:
    ResourcePermission.objects.filter(role=role, resource_type="page").delete()
    ResourcePermission.objects.bulk_create(
        [ResourcePermission(role=role, resource_type="page", page_id=p, action=a) for p, a in rows]
    )


def _clean_capabilities(capabilities: Sequence[str]) -> list[str]:
    unknown = sorted(set(capabilities) - set(CAPABILITIES))
    if unknown:
        raise ValidationError({"capabilities": [f"알 수 없는 권한 코드: {', '.join(unknown)}"]})
    return sorted(set(capabilities))


@transaction.atomic
def create_role(
    *,
    actor: User | None,
    code: str,
    name: str,
    description: str = "",
    capabilities: Sequence[str] = (),
    board_permissions: Sequence[Mapping[str, Any]] = (),
    page_permissions: Sequence[Mapping[str, Any]] = (),
) -> Role:
    actor = _begin(actor)
    if Role.objects.filter(code__iexact=code).exists():
        raise ValidationError({"code": ["이미 사용 중인 역할 코드입니다."]})
    caps = _clean_capabilities(capabilities)
    boards = _board_rows(board_permissions)
    pages = _page_rows(page_permissions, frozenset())
    _require_covers(actor, Authority(frozenset(caps), frozenset(boards), frozenset(pages)))
    role = Role.objects.create(code=code, name=name, description=description, capabilities=caps)
    _replace_board_grants(role, boards)
    _replace_page_grants(role, pages)
    return role


def _locked_role(actor: User | None, role: Role) -> tuple[Role, Authority]:
    locked = Role.objects.select_for_update().filter(pk=role.pk).first()
    if locked is None:
        raise NotFound()
    current = authority_of_roles([locked])
    _require_covers(actor, current)
    return locked, current


@transaction.atomic
def update_role(
    *,
    actor: User | None,
    role: Role,
    code: str | None = None,
    name: str | None = None,
    description: str | None = None,
    capabilities: Sequence[str] | None = None,
    board_permissions: Sequence[Mapping[str, Any]] | None = None,
    page_permissions: Sequence[Mapping[str, Any]] | None = None,
) -> Role:
    """None 인 항목은 그대로 둔다. 권한 목록은 전체 교체."""
    actor = _begin(actor)
    target, current = _locked_role(actor, role)
    admins_before = count_active_admins()

    if code is not None and code != target.code:
        if target.is_system:
            raise PermissionDenied("기본 제공 역할의 코드는 바꿀 수 없습니다.")
        if Role.objects.filter(code__iexact=code).exclude(pk=target.pk).exists():
            raise ValidationError({"code": ["이미 사용 중인 역할 코드입니다."]})
        target.code = code
    caps = None if capabilities is None else _clean_capabilities(capabilities)
    if caps is not None and target.code == SYSADMIN_CODE and set(caps) != set(target.capabilities):
        raise PermissionDenied("시스템 관리자 역할의 권한은 바꿀 수 없습니다.")
    boards = None if board_permissions is None else _board_rows(board_permissions)
    pages = None if page_permissions is None else _page_rows(page_permissions, current.page_grants)
    _require_covers(
        actor,
        Authority(
            current.capabilities if caps is None else frozenset(caps),
            current.board_grants if boards is None else frozenset(boards),
            current.page_grants if pages is None else frozenset(pages),
        ),
    )

    if name is not None:
        target.name = name
    if description is not None:
        target.description = description
    if caps is not None:
        target.capabilities = caps
    target.save()
    if boards is not None:
        _replace_board_grants(target, boards)
    if pages is not None:
        _replace_page_grants(target, pages)
    _ensure_admin_remains(admins_before)
    return target


@transaction.atomic
def delete_role(*, actor: User | None, role: Role) -> None:
    actor = _begin(actor)
    target, _ = _locked_role(actor, role)
    if target.is_system:
        raise ConflictError("기본 제공 역할은 삭제할 수 없습니다.", code="system_role")
    if UserRole.objects.filter(role=target).exists():
        raise InUseError("사용자에게 부여된 역할은 삭제할 수 없습니다.")
    target.delete()
