"""계정·역할 (P02, B09).

- 일반 교인 회원(D01)은 정책 승인 전이라 만들지 않는다. 현재 계정은 모두 관리 계정(is_staff)이다.
- 권한은 세 층으로 판정한다(apps.accounts.permissions 참조).
  1) Role.capabilities        : 사이트 전역 권한
  2) boards.BoardPermission   : 역할 × 게시판 × 동작 (부서 편집자)
  3) cms.ResourcePermission   : 역할 × 페이지 × 동작
"""

from __future__ import annotations

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import TimeStampedModel

#: 전역 권한 코드 → 관리자 화면 표시명. 코드 추가 시 여기에만 등록한다(SSOT).
CAPABILITIES: dict[str, str] = {
    "site.manage": "사이트 설정·테마 변경",
    "menu.manage": "메뉴 관리",
    "page.edit": "페이지 초안 작성·수정",
    "page.publish": "페이지 게시·게시 취소·복원",
    "board.manage": "게시판 생성·설정",
    "post.edit": "게시글 초안 작성·수정",
    "post.publish": "게시글 게시·게시 취소·복원",
    "media.upload": "파일 업로드",
    "media.manage": "파일 관리(수정·삭제·공개 범위)",
    "seo.manage": "SEO·URL·리디렉션 관리",
    "user.manage": "계정·역할·권한 관리",
    "audit.view": "변경 이력·감사 기록 열람",
    "ops.manage": "운영·백업",
}

#: 게시판 단위로 위임할 수 있는 동작.
BOARD_SCOPED_ACTIONS: tuple[str, ...] = ("post.edit", "post.publish")
#: 페이지 단위로 위임할 수 있는 동작.
PAGE_SCOPED_ACTIONS: tuple[str, ...] = ("page.edit", "page.publish")


def validate_capabilities(value: object) -> None:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValidationError("권한 목록 형식이 올바르지 않습니다.")
    unknown = sorted(set(value) - set(CAPABILITIES))
    if unknown:
        raise ValidationError(f"알 수 없는 권한 코드: {', '.join(unknown)}")


class User(AbstractUser):
    display_name = models.CharField("표시 이름", max_length=80, blank=True)
    must_change_password = models.BooleanField("다음 로그인 시 비밀번호 변경", default=False)

    class Meta(AbstractUser.Meta):
        db_table = "users"
        verbose_name = "계정"
        verbose_name_plural = "계정"

    def __str__(self) -> str:
        return self.display_name or self.username

    @property
    def label(self) -> str:
        return self.display_name or self.username


class Role(TimeStampedModel):
    code = models.SlugField("코드", max_length=60, unique=True)
    name = models.CharField("이름", max_length=80)
    description = models.CharField("설명", max_length=255, blank=True)
    capabilities = models.JSONField("전역 권한", default=list, blank=True, validators=[validate_capabilities])
    is_system = models.BooleanField("기본 제공 역할", default=False)
    users = models.ManyToManyField(User, through="UserRole", through_fields=("role", "user"), related_name="roles")

    class Meta:
        db_table = "roles"
        ordering = ["id"]
        verbose_name = "역할"
        verbose_name_plural = "역할"

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        validate_capabilities(self.capabilities)
        self.capabilities = sorted(set(self.capabilities))


class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles")
    assigned_at = models.DateTimeField(auto_now_add=True)
    assigned_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "user_roles"
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="uniq_user_role")]
