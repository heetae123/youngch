"""대시보드(계약 2.4)와 운영 API(계약 2.12)."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import IsStaffUser, require
from apps.audit.serializers import AuditLogSerializer

from . import services
from .models import BackupCatalog

_OBJECT = {200: {"type": "object"}}


class HealthView(APIView):
    """프로세스 생존 확인만."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses=_OBJECT)
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


class ReadyView(APIView):
    """DB·저장소 확인. 원인은 로그에만 남긴다."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses=_OBJECT)
    def get(self, request: Request) -> Response:
        if services.check_database() and services.check_storage():
            return Response({"status": "ready"})
        return Response({"status": "unavailable"}, status=503)


class DashboardView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(responses=_OBJECT)
    def get(self, request: Request) -> Response:
        assert isinstance(request.user, User)
        data = services.dashboard(request.user)
        data["recent_activity"] = AuditLogSerializer(data["recent_activity"], many=True).data
        return Response(data)


class OpsStatusView(APIView):
    permission_classes = [require("ops.manage")]

    @extend_schema(responses=_OBJECT)
    def get(self, request: Request) -> Response:
        return Response(services.ops_status())


class BackupListView(GenericAPIView):
    permission_classes = [require("ops.manage")]
    queryset = BackupCatalog.objects.order_by("-created_at", "-id")

    @extend_schema(responses=_OBJECT)
    def get(self, request: Request) -> Response:
        page = self.paginate_queryset(self.get_queryset())
        assert page is not None
        return self.get_paginated_response([services.backup_dict(entry) for entry in page])
