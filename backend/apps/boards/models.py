"""공통 게시판 엔진 (P04, B05·B06·B08).

게시판마다 테이블을 만들지 않는다. boards/posts 한 벌에 유형·설정·권한만 달리한다.

공개 조회 불변식: 게시글이 방문자에게 보이려면 아래를 **모두** 만족해야 한다.
  board.status = active AND board.access = public
  AND post.status = published AND post.published_revision 존재 AND post.deleted_at 없음
게시판이 비공개(restricted)면 그 게시글·첨부도 전달되지 않는다.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class Board(TimeStampedModel):
    class Type(models.TextChoices):
        GENERAL = "general", "일반 게시판"
        VIDEO = "video", "영상 게시판"
        DOCUMENT = "document", "문서 게시판"
        GALLERY = "gallery", "갤러리 게시판"
        DEPARTMENT = "department", "부서 게시판"

    class Status(models.TextChoices):
        ACTIVE = "active", "운영"
        HIDDEN = "hidden", "숨김"
        ARCHIVED = "archived", "보관"

    class Access(models.TextChoices):
        PUBLIC = "public", "공개"
        RESTRICTED = "restricted", "제한(정책 승인 전 비공개)"

    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=80)
    type = models.CharField(max_length=12, choices=Type.choices, default=Type.GENERAL)
    description = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    #: 새 게시판의 기본값은 restricted(기본 차단). 공개는 관리자가 명시적으로 전환한다.
    access = models.CharField(max_length=12, choices=Access.choices, default=Access.RESTRICTED)
    #: apps.boards.board_settings 스키마로 검증(page_size, show_author, list_style 등).
    settings = models.JSONField(default=dict, blank=True)
    requirement_id = models.CharField(max_length=10, blank=True)

    class Meta:
        db_table = "boards"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_publicly_visible(self) -> bool:
        return self.status == self.Status.ACTIVE and self.access == self.Access.PUBLIC


class BoardPermission(models.Model):
    class Action(models.TextChoices):
        POST_EDIT = "post.edit", "게시글 초안 작성·수정"
        POST_PUBLISH = "post.publish", "게시글 게시·복원"

    class Scope(models.TextChoices):
        ALL = "all", "게시판 전체"
        OWN = "own", "본인 작성 글만"

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="permissions")
    role = models.ForeignKey("accounts.Role", on_delete=models.CASCADE, related_name="board_permissions")
    action = models.CharField(max_length=20, choices=Action.choices)
    scope = models.CharField(max_length=5, choices=Scope.choices, default=Scope.ALL)

    class Meta:
        db_table = "board_permissions"
        constraints = [models.UniqueConstraint(fields=["board", "role", "action"], name="uniq_board_permission")]


class Post(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "초안"
        PUBLISHED = "published", "게시됨"
        HIDDEN = "hidden", "숨김"

    board = models.ForeignKey(Board, on_delete=models.PROTECT, related_name="posts")
    #: 원 작성자를 식별할 수 없으면(이관 등) NULL 로 두고 author_display 만 보존한다.
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="posts"
    )
    author_display = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    published_revision = models.ForeignKey(
        "PostRevision", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    pinned = models.BooleanField(default=False)
    view_count = models.PositiveIntegerField(default=0)
    lock_version = models.PositiveIntegerField(default=0)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "posts"
        ordering = ["-pinned", "-published_at", "-id"]
        indexes = [models.Index(fields=["board", "status", "-published_at"], name="post_board_list_idx")]
        constraints = [
            models.CheckConstraint(
                condition=~Q(status="published") | Q(published_revision__isnull=False),
                name="post_published_requires_revision",
            )
        ]

    def __str__(self) -> str:
        return f"post {self.pk}"


class PostRevision(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    #: apps.core.sanitize.sanitize_html 을 거친 값만 저장한다.
    body = models.TextField(blank=True)
    #: 검색·요약용 평문.
    body_text = models.TextField(blank=True)
    #: 유형별 구조화 값. video 게시판은 {"sermon": {...}} 초안을 여기에 두고 게시 시 Sermon 으로 확정한다.
    metadata = models.JSONField(default=dict, blank=True)
    change_note = models.CharField(max_length=255, blank=True)
    frozen_at = models.DateTimeField(null=True, blank=True)
    restored_from = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "post_revisions"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["post", "version"], name="uniq_post_revision_version"),
            models.UniqueConstraint(fields=["post"], condition=Q(frozen_at__isnull=True), name="uniq_post_open_draft"),
        ]


class PostAttachment(models.Model):
    """리비전 기준 첨부. 초안에서 바꾼 첨부가 게시 전에 공개 글에 새어 나가지 않는다."""

    class Role(models.TextChoices):
        FILE = "file", "첨부 파일"
        IMAGE = "image", "갤러리 이미지"
        INLINE = "inline", "본문 삽입 이미지(본문에서 자동 추출)"
        COVER = "cover", "대표 이미지"

    revision = models.ForeignKey(PostRevision, on_delete=models.CASCADE, related_name="attachments")
    asset = models.ForeignKey("media.MediaAsset", on_delete=models.PROTECT, related_name="post_refs")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.FILE)
    position = models.PositiveIntegerField(default=0)
    caption = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "post_attachments"
        ordering = ["position", "id"]
        indexes = [models.Index(fields=["asset"], name="post_attachment_asset_idx")]


class Sermon(models.Model):
    """게시된 영상 글의 구조화 메타데이터(R06). 게시 트랜잭션 안에서만 갱신한다."""

    class Provider(models.TextChoices):
        YOUTUBE = "youtube", "YouTube"

    post = models.OneToOneField(Post, on_delete=models.CASCADE, related_name="sermon")
    preached_on = models.DateField(null=True, blank=True, db_index=True)
    preacher = models.CharField(max_length=80, blank=True)
    scripture = models.CharField(max_length=120, blank=True)
    worship_type = models.CharField(max_length=60, blank=True)
    video_provider = models.CharField(max_length=20, choices=Provider.choices, default=Provider.YOUTUBE)
    external_video_id = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "sermons"


class Comment(TimeStampedModel):
    """댓글. 작성·열람 정책(D03) 승인 전이라 모델만 두고 API 는 열지 않는다."""

    class Status(models.TextChoices):
        VISIBLE = "visible", "표시"
        HIDDEN = "hidden", "숨김"
        DELETED = "deleted", "삭제"

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="replies")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    author_display = models.CharField(max_length=80, blank=True)
    body = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.VISIBLE)

    class Meta:
        db_table = "comments"
        ordering = ["created_at", "id"]
