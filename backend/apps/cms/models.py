"""사이트 설정·메뉴·페이지·블록 (P04, B01~B04).

핵심 불변식
- 메뉴와 콘텐츠의 ID 는 분리한다. 메뉴를 옮기거나 지워도 페이지/게시판은 남는다.
- 초안 수정은 공개 버전을 덮어쓰지 않는다. 공개 화면은 Page.published_revision 만 읽는다.
- 게시된 리비전은 동결(frozen)되어 내용이 바뀌지 않는다. 수정은 항상 새 리비전에서 한다.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class SiteSetting(models.Model):
    """사이트 공통 값. key 별 스키마는 apps.cms.site_schema 에 등록한다."""

    key = models.CharField(max_length=60, unique=True)
    value = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "site_settings"
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key


class ThemeSetting(models.Model):
    """디자인 토큰. 허용된 토큰 이름·값 형식만 저장한다(임의 CSS 금지)."""

    key = models.CharField(max_length=40, unique=True, default="default")
    tokens = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "theme_settings"


class Page(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "초안"
        PUBLISHED = "published", "게시됨"
        HIDDEN = "hidden", "숨김"

    class Access(models.TextChoices):
        PUBLIC = "public", "공개"
        RESTRICTED = "restricted", "제한(정책 승인 전 비공개)"

    #: 내부 식별용 키. 공개 주소는 seo.UrlRoute 가 관리한다.
    slug = models.SlugField(max_length=80, unique=True, allow_unicode=False)
    title = models.CharField(max_length=200)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    access = models.CharField(max_length=12, choices=Access.choices, default=Access.PUBLIC)
    published_revision = models.ForeignKey(
        "PageRevision", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    published_at = models.DateTimeField(null=True, blank=True)
    lock_version = models.PositiveIntegerField(default=0)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        db_table = "pages"
        ordering = ["title"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(status="published") | Q(published_revision__isnull=False),
                name="page_published_requires_revision",
            )
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_publicly_visible(self) -> bool:
        return (
            self.deleted_at is None
            and self.status == self.Status.PUBLISHED
            and self.access == self.Access.PUBLIC
            and self.published_revision_id is not None
        )


class PageRevision(models.Model):
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    change_note = models.CharField(max_length=255, blank=True)
    #: 게시되는 순간 동결된다. NULL 이면 아직 수정 가능한 작업 초안.
    frozen_at = models.DateTimeField(null=True, blank=True)
    restored_from = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "page_revisions"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["page", "version"], name="uniq_page_revision_version"),
            # 페이지당 작업 초안(동결 안 된 리비전)은 하나만.
            models.UniqueConstraint(fields=["page"], condition=Q(frozen_at__isnull=True), name="uniq_page_open_draft"),
        ]

    def __str__(self) -> str:
        return f"{self.page_id} v{self.version}"


class PageBlock(models.Model):
    revision = models.ForeignKey(PageRevision, on_delete=models.CASCADE, related_name="blocks")
    type = models.CharField(max_length=40)
    #: apps.cms.blocks 의 등록 스키마로 검증된 설정만 저장한다.
    config = models.JSONField(default=dict)
    position = models.PositiveIntegerField()
    schema_version = models.PositiveSmallIntegerField(default=1)

    class Meta:
        db_table = "page_blocks"
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["revision", "position"], name="uniq_block_position")]


class PageAssetRef(models.Model):
    """페이지 리비전(블록)이 사용하는 미디어. 사용처 확인·삭제 제한·공개 전달 판정의 근거."""

    revision = models.ForeignKey(PageRevision, on_delete=models.CASCADE, related_name="asset_refs")
    block = models.ForeignKey(PageBlock, null=True, blank=True, on_delete=models.CASCADE, related_name="asset_refs")
    asset = models.ForeignKey("media.MediaAsset", on_delete=models.PROTECT, related_name="page_refs")

    class Meta:
        db_table = "page_asset_refs"
        indexes = [models.Index(fields=["asset"], name="page_asset_ref_asset_idx")]


class Menu(TimeStampedModel):
    class TargetType(models.TextChoices):
        CONTAINER = "container", "컨테이너(하위 메뉴 펼침)"
        PAGE = "page", "페이지"
        BOARD = "board", "게시판"
        EXTERNAL = "external", "외부 링크"

    MAX_DEPTH = 3

    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    label = models.CharField(max_length=60)
    target_type = models.CharField(max_length=12, choices=TargetType.choices, default=TargetType.CONTAINER)
    #: target_type=page 의 대상, 또는 container 의 선택적 랜딩 페이지.
    page = models.ForeignKey(Page, null=True, blank=True, on_delete=models.PROTECT, related_name="menus")
    board = models.ForeignKey("boards.Board", null=True, blank=True, on_delete=models.PROTECT, related_name="menus")
    external_url = models.URLField(max_length=500, blank=True)
    open_in_new_tab = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    visible = models.BooleanField(default=True)
    #: 기획서 P01 요구 ID(F01~F41). 추적용이며 동작에는 영향이 없다.
    requirement_id = models.CharField(max_length=10, blank=True)

    class Meta:
        db_table = "menus"
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(
                name="menu_single_target",
                condition=(
                    Q(target_type="container", board__isnull=True, external_url="")
                    | Q(target_type="page", page__isnull=False, board__isnull=True, external_url="")
                    | Q(target_type="board", board__isnull=False, page__isnull=True, external_url="")
                    | (Q(target_type="external", page__isnull=True, board__isnull=True) & ~Q(external_url=""))
                ),
            ),
            models.CheckConstraint(condition=~Q(parent=models.F("id")), name="menu_not_own_parent"),
        ]

    def __str__(self) -> str:
        return self.label


class ResourcePermission(models.Model):
    """역할 × 리소스(현재는 페이지) × 동작 위임. 민감 리소스 유형은 정책 승인 후 추가한다."""

    class ResourceType(models.TextChoices):
        PAGE = "page", "페이지"

    class Action(models.TextChoices):
        PAGE_EDIT = "page.edit", "초안 작성·수정"
        PAGE_PUBLISH = "page.publish", "게시·복원"

    role = models.ForeignKey("accounts.Role", on_delete=models.CASCADE, related_name="resource_permissions")
    resource_type = models.CharField(max_length=20, choices=ResourceType.choices, default=ResourceType.PAGE)
    page = models.ForeignKey(Page, null=True, blank=True, on_delete=models.CASCADE, related_name="permissions")
    action = models.CharField(max_length=20, choices=Action.choices)

    class Meta:
        db_table = "resource_permissions"
        constraints = [
            models.UniqueConstraint(fields=["role", "resource_type", "page", "action"], name="uniq_resource_perm"),
            models.CheckConstraint(
                condition=~Q(resource_type="page") | Q(page__isnull=False), name="resource_perm_page_required"
            ),
        ]
