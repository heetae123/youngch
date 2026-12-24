"""URL 구성.

- /api/v1/public/*  : 비로그인 공개 API. 게시·공개 승인된 데이터만 반환한다.
- /api/v1/admin/*   : 관리 API. 세션 인증 + CSRF + 서버측 권한 검사.
- /django-admin/    : Django 기본 관리 도구(시스템 관리자 보조용).
"""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.accounts.permissions import IsStaffUser

public_patterns = [
    path("", include("apps.cms.urls_public")),
    path("", include("apps.boards.urls_public")),
    path("", include("apps.media.urls_public")),
    path("", include("apps.seo.urls_public")),
]

admin_patterns = [
    path("", include("apps.accounts.urls_admin")),
    path("", include("apps.audit.urls_admin")),
    path("", include("apps.cms.urls_admin")),
    path("", include("apps.boards.urls_admin")),
    path("", include("apps.media.urls_admin")),
    path("", include("apps.seo.urls_admin")),
    path("", include("apps.ops.urls_admin")),
]

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/v1/", include("apps.ops.urls_health")),
    path("api/v1/public/", include((public_patterns, "public"))),
    path("api/v1/admin/", include((admin_patterns, "admin_api"))),
    path(
        "api/v1/schema/",
        SpectacularAPIView.as_view(permission_classes=[IsStaffUser]),
        name="schema",
    ),
    path(
        "api/v1/docs/",
        SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[IsStaffUser]),
        name="docs",
    ),
]
