"""SEO·URL (P09, B10).

- UrlRoute    : 신규 사이트의 주소 → 페이지/게시판. 대상마다 대표(primary) 주소는 하나.
                주소를 바꾸면 옛 주소는 지우지 않고 비대표 route 로 남겨 대표 주소로 영구 리디렉션한다.
- UrlRedirect : 구형(카야) 주소 등 "경로+쿼리" 단위의 명시적 매핑. 추측 매핑을 만들지 않는다.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class UrlRoute(TimeStampedModel):
    class TargetType(models.TextChoices):
        PAGE = "page", "페이지"
        BOARD = "board", "게시판"

    #: apps.seo.paths.normalize_path 로 정규화된 값. 예: /about/greeting
    path = models.CharField(max_length=255, unique=True)
    target_type = models.CharField(max_length=10, choices=TargetType.choices)
    page = models.ForeignKey("cms.Page", null=True, blank=True, on_delete=models.CASCADE, related_name="routes")
    board = models.ForeignKey("boards.Board", null=True, blank=True, on_delete=models.CASCADE, related_name="routes")
    is_primary = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "url_routes"
        ordering = ["path"]
        constraints = [
            models.CheckConstraint(
                name="route_single_target",
                condition=(
                    Q(target_type="page", page__isnull=False, board__isnull=True)
                    | Q(target_type="board", board__isnull=False, page__isnull=True)
                ),
            ),
            models.UniqueConstraint(fields=["page"], condition=Q(is_primary=True), name="uniq_primary_route_page"),
            models.UniqueConstraint(fields=["board"], condition=Q(is_primary=True), name="uniq_primary_route_board"),
        ]

    def __str__(self) -> str:
        return self.path


class UrlRedirect(TimeStampedModel):
    class Status(models.IntegerChoices):
        MOVED_PERMANENTLY = 301, "301 영구 이동"
        PERMANENT_REDIRECT = 308, "308 영구 리디렉션"
        GONE = 410, "410 삭제됨"

    source_path = models.CharField(max_length=255)
    #: 정규화된 쿼리 문자열(키 정렬). 쿼리 없는 주소는 빈 문자열.
    source_query = models.CharField(max_length=500, blank=True, default="")
    #: 사이트 내부 경로. status=410 이면 비운다.
    target_path = models.CharField(max_length=500, blank=True, default="")
    status_code = models.PositiveSmallIntegerField(choices=Status.choices, default=Status.MOVED_PERMANENTLY)
    is_active = models.BooleanField(default=True)
    note = models.CharField(max_length=255, blank=True)
    hit_count = models.PositiveIntegerField(default=0)
    last_hit_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "url_redirects"
        ordering = ["source_path", "source_query"]
        constraints = [
            models.UniqueConstraint(fields=["source_path", "source_query"], name="uniq_redirect_source"),
            models.CheckConstraint(
                name="redirect_target_matches_status",
                condition=(Q(status_code=410, target_path="") | (~Q(status_code=410) & ~Q(target_path=""))),
            ),
        ]

    def __str__(self) -> str:
        suffix = f"?{self.source_query}" if self.source_query else ""
        return f"{self.source_path}{suffix} -> {self.target_path or self.status_code}"


class SeoMetadata(TimeStampedModel):
    """콘텐츠별 SEO 값. 비어 있으면 콘텐츠 제목·사이트 기본값으로 대체한다."""

    page = models.OneToOneField("cms.Page", null=True, blank=True, on_delete=models.CASCADE, related_name="seo")
    board = models.OneToOneField("boards.Board", null=True, blank=True, on_delete=models.CASCADE, related_name="seo")
    post = models.OneToOneField("boards.Post", null=True, blank=True, on_delete=models.CASCADE, related_name="seo")
    title = models.CharField(max_length=120, blank=True)
    description = models.CharField(max_length=300, blank=True)
    og_asset = models.ForeignKey(
        "media.MediaAsset", null=True, blank=True, on_delete=models.PROTECT, related_name="seo_refs"
    )
    noindex = models.BooleanField(default=False)

    class Meta:
        db_table = "seo_metadata"
        constraints = [
            models.CheckConstraint(
                name="seo_single_target",
                condition=(
                    Q(page__isnull=False, board__isnull=True, post__isnull=True)
                    | Q(page__isnull=True, board__isnull=False, post__isnull=True)
                    | Q(page__isnull=True, board__isnull=True, post__isnull=False)
                ),
            )
        ]
