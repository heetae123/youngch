"""인증·계정·역할 API 의 입력 검증과 응답 형태 (계약 2.1·2.2)."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.validators import UnicodeUsernameValidator
from rest_framework import serializers

from apps.boards.models import BoardPermission
from apps.cms.models import ResourcePermission

from . import permissions
from .models import CAPABILITIES, Role, User

_MAX_ID = 2**63 - 1
_MAX_PASSWORD = 1024


def _password_field(**kwargs: Any) -> serializers.CharField:
    return serializers.CharField(trim_whitespace=False, max_length=_MAX_PASSWORD, write_only=True, **kwargs)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = _password_field()


class PasswordChangeSerializer(serializers.Serializer):
    old_password = _password_field()
    new_password = _password_field()


class SetPasswordSerializer(serializers.Serializer):
    new_password = _password_field()


class UserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    password = _password_field()
    role_codes = serializers.ListField(child=serializers.SlugField(max_length=60), required=False, default=list)


class UserUpdateSerializer(serializers.Serializer):
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)
    role_codes = serializers.ListField(child=serializers.SlugField(max_length=60), required=False)


class RoleRefSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class UserSerializer(serializers.ModelSerializer):
    """비밀번호·해시는 어떤 경우에도 싣지 않는다."""

    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "display_name",
            "email",
            "is_active",
            "is_superuser",
            "must_change_password",
            "last_login",
            "date_joined",
            "roles",
        ]
        read_only_fields = fields

    def get_roles(self, user: User) -> list[dict[str, str]]:
        return [{"code": r.code, "name": r.name} for r in sorted(user.roles.all(), key=lambda r: r.pk)]


class MeSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    capabilities = serializers.SerializerMethodField()
    board_grants = serializers.SerializerMethodField()
    page_grants = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "display_name",
            "email",
            "is_superuser",
            "must_change_password",
            "roles",
            "capabilities",
            "board_grants",
            "page_grants",
        ]
        read_only_fields = fields

    def get_roles(self, user: User) -> list[dict[str, str]]:
        return [{"code": r.code, "name": r.name} for r in Role.objects.filter(user_roles__user=user).order_by("id")]

    def get_capabilities(self, user: User) -> list[str]:
        return sorted(permissions.global_capabilities(user))

    def get_board_grants(self, user: User) -> list[dict[str, Any]]:
        grants: dict[tuple[int, str], str] = {}
        rows = BoardPermission.objects.filter(role_id__in=permissions.role_ids(user))
        for board_id, action, scope in rows.values_list("board_id", "action", "scope"):
            if grants.get((board_id, action)) != "all":
                grants[(board_id, action)] = scope
        return [{"board_id": b, "action": a, "scope": s} for (b, a), s in sorted(grants.items())]

    def get_page_grants(self, user: User) -> list[dict[str, Any]]:
        rows = ResourcePermission.objects.filter(role_id__in=permissions.role_ids(user), page_id__isnull=False)
        pairs = sorted(set(rows.values_list("page_id", "action")))
        return [{"page_id": p, "action": a} for p, a in pairs]


class _GrantSerializer(serializers.Serializer):
    """역할을 부분 수정(partial)할 때도 권한 항목 하나하나는 빠진 값 없이 적어야 한다.

    DRF 의 partial 은 안쪽 serializer 까지 전해져 필수 검사를 건너뛴다.
    """

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        missing = [name for name, field in self.fields.items() if field.required and name not in attrs]
        if missing:
            raise serializers.ValidationError({name: ["이 필드는 필수 항목입니다."] for name in missing})
        return attrs


class BoardPermissionSerializer(_GrantSerializer):
    board_id = serializers.IntegerField(min_value=1, max_value=_MAX_ID)
    action = serializers.ChoiceField(choices=BoardPermission.Action.choices)
    scope = serializers.ChoiceField(choices=BoardPermission.Scope.choices, default="all")


class PagePermissionSerializer(_GrantSerializer):
    page_id = serializers.IntegerField(min_value=1, max_value=_MAX_ID)
    action = serializers.ChoiceField(choices=ResourcePermission.Action.choices)


class RoleWriteSerializer(serializers.Serializer):
    """POST 는 전체, PATCH 는 partial=True 로 쓴다."""

    code = serializers.SlugField(max_length=60)
    name = serializers.CharField(max_length=80)
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    capabilities = serializers.ListField(
        child=serializers.ChoiceField(choices=list(CAPABILITIES.items())), required=False
    )
    board_permissions = BoardPermissionSerializer(many=True, required=False)
    page_permissions = PagePermissionSerializer(many=True, required=False)


class RoleSerializer(serializers.ModelSerializer):
    board_permissions = serializers.SerializerMethodField()
    page_permissions = serializers.SerializerMethodField()
    user_count = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = [
            "id",
            "code",
            "name",
            "description",
            "capabilities",
            "board_permissions",
            "page_permissions",
            "is_system",
            "user_count",
        ]
        read_only_fields = fields

    def get_board_permissions(self, role: Role) -> list[dict[str, Any]]:
        rows = BoardPermission.objects.filter(role=role).order_by("board_id", "action")
        return [{"board_id": r.board_id, "action": r.action, "scope": r.scope} for r in rows]

    def get_page_permissions(self, role: Role) -> list[dict[str, Any]]:
        rows = ResourcePermission.objects.filter(role=role, page_id__isnull=False).order_by("page_id", "action")
        return [{"page_id": r.page_id, "action": r.action} for r in rows]

    def get_user_count(self, role: Role) -> int:
        return role.user_roles.count()
