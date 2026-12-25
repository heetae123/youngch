"""인증·계정·역할 관리 API (계약 2.1·2.2). 도메인 규칙은 services 에 있다."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.db.models import Q, QuerySet
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import APIException, Throttled
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from apps.audit.services import record

from . import permissions, serializers, services
from .models import BOARD_SCOPED_ACTIONS, CAPABILITIES, PAGE_SCOPED_ACTIONS, Role, User


class InvalidCredentials(APIException):
    """계정 존재 여부를 드러내지 않는 단일 실패 응답."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "invalid_credentials"
    default_detail = "아이디 또는 비밀번호가 올바르지 않습니다."


class CsrfRequired(BasePermission):
    """로그인처럼 인증이 없는 요청에도 CSRF 를 강제한다.

    Django 의 csrf_protect 는 실패 시 HTML 403 을 내므로, 표준 오류 형식이 나가도록
    DRF 의 CSRF 검사를 직접 호출한다(실패 시 PermissionDenied).
    """

    def has_permission(self, request: Request, view: APIView) -> bool:
        SessionAuthentication().enforce_csrf(request)
        return True


class LoginUsernameThrottle(SimpleRateThrottle):
    """아이디별 제한. 접속 주소를 바꿔 가며 한 계정의 비밀번호를 시도하는 것을 막는다.

    IP 별 한도와 같으면 한 사람이 틀린 비밀번호만 계속 보내도 계정 주인까지 막히므로 그 몇 배로 둔다.
    """

    scope = "login"
    TIMES_IP_LIMIT = 5

    def parse_rate(self, rate: str | None) -> tuple[int | None, int | None]:
        count, seconds = super().parse_rate(rate)
        return (count * self.TIMES_IP_LIMIT if count else count), seconds

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        data = request.data
        username = data.get("username") if isinstance(data, Mapping) else None
        if not isinstance(username, str) or not username.strip():
            return None
        digest = hashlib.sha256(username.strip().lower().encode("utf-8", "surrogatepass")).hexdigest()
        return f"throttle_login_user_{digest}"


# --- 인증 ---------------------------------------------------------------------


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: {"type": "object", "properties": {"csrfToken": {"type": "string"}}}})
    def get(self, request: Request) -> Response:
        return Response({"csrfToken": get_token(request._request)})


class LoginView(APIView):
    """AllowAny(인증 없음) + CSRF 필수 + 시도 횟수 제한."""

    authentication_classes = []
    permission_classes = [CsrfRequired]
    throttle_classes = [ScopedRateThrottle, LoginUsernameThrottle]
    throttle_scope = "login"

    def check_throttles(self, request: Request) -> None:
        """IP 제한에 걸린 요청은 아이디별 횟수에 넣지 않는다(넣으면 연타만으로 아이디별 한도까지 찬다)."""
        for throttle in self.get_throttles():
            if not throttle.allow_request(request, self):
                raise Throttled(throttle.wait())

    @extend_schema(request=serializers.LoginSerializer, responses=serializers.MeSerializer)
    def post(self, request: Request) -> Response:
        data = serializers.LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        username = data.validated_data["username"]
        user = authenticate(request._request, username=username, password=data.validated_data["password"])
        if not isinstance(user, User) or not permissions.is_staff_user(user):
            record(request, "auth.login_failed", resource_type="user", summary={"username": username})
            raise InvalidCredentials()
        login(request._request, user)
        record(request, "auth.login", user, actor=user)
        return Response(serializers.MeSerializer(user).data)


class LogoutView(APIView):
    permission_classes = [permissions.IsStaffForAccountRecovery]

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request) -> Response:
        record(request, "auth.logout", request.user)
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [permissions.IsStaffForAccountRecovery]

    @extend_schema(responses=serializers.MeSerializer)
    def get(self, request: Request) -> Response:
        return Response(serializers.MeSerializer(request.user).data)


class PasswordView(APIView):
    permission_classes = [permissions.IsStaffForAccountRecovery]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=serializers.PasswordChangeSerializer, responses={204: None})
    def post(self, request: Request) -> Response:
        data = serializers.PasswordChangeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        assert isinstance(request.user, User)
        user = services.change_own_password(user=request.user, **data.validated_data)
        update_session_auth_hash(request._request, user)
        record(request, "auth.password_changed", user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- 계정 ---------------------------------------------------------------------

UserAdminPermission = permissions.require("user.manage")


def _actor(request: Request) -> User:
    assert isinstance(request.user, User)
    return request.user


def _role_codes(user: User) -> list[str]:
    return sorted(Role.objects.filter(user_roles__user=user).values_list("code", flat=True))


class UserListView(GenericAPIView):
    permission_classes = [UserAdminPermission]
    serializer_class = serializers.UserSerializer

    def get_queryset(self) -> QuerySet[User]:
        queryset = User.objects.prefetch_related("roles").order_by("id")
        q = self.request.query_params.get("q", "").replace("\x00", "").strip()
        if q:
            queryset = queryset.filter(Q(username__icontains=q) | Q(display_name__icontains=q) | Q(email__icontains=q))
        return queryset

    def get(self, request: Request) -> Response:
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(serializers.UserSerializer(page, many=True).data)

    @extend_schema(request=serializers.UserCreateSerializer, responses={201: serializers.UserSerializer})
    def post(self, request: Request) -> Response:
        data = serializers.UserCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        # 다른 사람이 정해 준 비밀번호이므로 본인이 처음 로그인할 때 바꾸게 한다.
        user = services.create_user(actor=_actor(request), must_change_password=True, **data.validated_data)
        record(request, "user.create", user, summary={"username": user.username, "role_codes": _role_codes(user)})
        return Response(serializers.UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    permission_classes = [UserAdminPermission]

    @extend_schema(responses=serializers.UserSerializer)
    def get(self, request: Request, pk: int) -> Response:
        return Response(serializers.UserSerializer(get_object_or_404(User, pk=pk)).data)

    @extend_schema(request=serializers.UserUpdateSerializer, responses=serializers.UserSerializer)
    def patch(self, request: Request, pk: int) -> Response:
        user = get_object_or_404(User, pk=pk)
        data = serializers.UserUpdateSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        before = {"is_active": user.is_active, "role_codes": _role_codes(user)}
        updated = services.update_user(actor=_actor(request), user=user, **data.validated_data)
        after = {"is_active": updated.is_active, "role_codes": _role_codes(updated)}
        summary: dict[str, Any] = {"fields": sorted(data.validated_data)}
        summary.update({k: {"from": before[k], "to": after[k]} for k in before if before[k] != after[k]})
        record(request, "user.update", updated, summary=summary)
        return Response(serializers.UserSerializer(updated).data)


class UserSetPasswordView(APIView):
    permission_classes = [UserAdminPermission]

    @extend_schema(request=serializers.SetPasswordSerializer, responses={204: None})
    def post(self, request: Request, pk: int) -> Response:
        user = get_object_or_404(User, pk=pk)
        data = serializers.SetPasswordSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        updated = services.set_user_password(actor=_actor(request), user=user, **data.validated_data)
        record(request, "user.set_password", updated, summary={"must_change_password": True})
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- 역할 ---------------------------------------------------------------------


def _role_summary(role: Role) -> dict[str, Any]:
    data = serializers.RoleSerializer(role).data
    return {k: data[k] for k in ("code", "capabilities", "board_permissions", "page_permissions")}


class RoleListView(GenericAPIView):
    permission_classes = [UserAdminPermission]
    serializer_class = serializers.RoleSerializer
    queryset = Role.objects.order_by("id")

    def get(self, request: Request) -> Response:
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(serializers.RoleSerializer(page, many=True).data)

    @extend_schema(request=serializers.RoleWriteSerializer, responses={201: serializers.RoleSerializer})
    def post(self, request: Request) -> Response:
        data = serializers.RoleWriteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        role = services.create_role(actor=_actor(request), **data.validated_data)
        record(request, "role.create", role, summary=_role_summary(role))
        return Response(serializers.RoleSerializer(role).data, status=status.HTTP_201_CREATED)


class RoleDetailView(APIView):
    permission_classes = [UserAdminPermission]

    @extend_schema(responses=serializers.RoleSerializer)
    def get(self, request: Request, pk: int) -> Response:
        return Response(serializers.RoleSerializer(get_object_or_404(Role, pk=pk)).data)

    @extend_schema(request=serializers.RoleWriteSerializer, responses=serializers.RoleSerializer)
    def patch(self, request: Request, pk: int) -> Response:
        role = get_object_or_404(Role, pk=pk)
        data = serializers.RoleWriteSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        updated = services.update_role(actor=_actor(request), role=role, **data.validated_data)
        record(request, "role.update", updated, summary=_role_summary(updated))
        return Response(serializers.RoleSerializer(updated).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        role = get_object_or_404(Role, pk=pk)
        role_id, label, code = role.pk, str(role), role.code
        services.delete_role(actor=_actor(request), role=role)
        record(request, "role.delete", resource_type="role", resource_id=role_id, label=label, summary={"code": code})
        return Response(status=status.HTTP_204_NO_CONTENT)


class CapabilitiesView(APIView):
    permission_classes = [permissions.IsStaffUser]

    @extend_schema(responses={200: {"type": "object"}})
    def get(self, request: Request) -> Response:
        return Response(
            {
                "capabilities": [{"code": code, "label": label} for code, label in CAPABILITIES.items()],
                "board_actions": [{"code": a, "label": CAPABILITIES[a]} for a in BOARD_SCOPED_ACTIONS],
                "page_actions": [{"code": a, "label": CAPABILITIES[a]} for a in PAGE_SCOPED_ACTIONS],
            }
        )
