"""감사 기록 조회 API. 읽기 전용(append-only)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from django.db.models import Exists, OuterRef, QuerySet
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.generics import GenericAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import require

from .models import AuditLog
from .serializers import AuditActorSerializer, AuditFilterSerializer, AuditLogSerializer


def _start_of_day(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


class AuditListView(GenericAPIView):
    permission_classes = [require("audit.view")]
    serializer_class = AuditLogSerializer

    def get_queryset(self) -> QuerySet[AuditLog]:
        params = {key: value for key, value in self.request.query_params.items() if value != ""}
        filters = AuditFilterSerializer(data=params)
        filters.is_valid(raise_exception=True)
        data = filters.validated_data
        queryset = AuditLog.objects.select_related("actor").order_by("-created_at", "-id")
        for name in ("action", "resource_type", "resource_id"):
            if name in data:
                queryset = queryset.filter(**{name: data[name]})
        if "actor" in data:
            queryset = queryset.filter(actor_id=data["actor"])
        # 날짜 조건은 서버 시간대(Asia/Seoul) 기준이며 양 끝을 포함한다. 달력의 첫날·끝날은 조건이 없는 것과 같다.
        if "date_from" in data and data["date_from"] > date.min:
            queryset = queryset.filter(created_at__gte=_start_of_day(data["date_from"]))
        if "date_to" in data and data["date_to"] < date.max:
            queryset = queryset.filter(created_at__lt=_start_of_day(data["date_to"] + timedelta(days=1)))
        return queryset

    @extend_schema(parameters=[AuditFilterSerializer])
    def get(self, request: Request) -> Response:
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(AuditLogSerializer(page, many=True).data)


class AuditActorListView(APIView):
    """변경 이력에 한 번이라도 나온 계정(필터의 선택 목록)."""

    permission_classes = [require("audit.view")]

    @extend_schema(responses=AuditActorSerializer(many=True))
    def get(self, request: Request) -> Response:
        actors = User.objects.filter(Exists(AuditLog.objects.filter(actor=OuterRef("pk"))))
        return Response(AuditActorSerializer(sorted(actors, key=lambda user: (user.label, user.pk)), many=True).data)
