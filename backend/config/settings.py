"""영흥교회 홈페이지 백엔드 설정.

환경 변수로만 환경(DEV/STAGING/PROD)을 구분한다. 비밀 값은 코드에 두지 않는다.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent

# 이관 도구 패키지(migration/ych_migration)를 import 할 수 있게 한다(하위계획서 P03 저장소 구조).
_MIGRATION_DIR = str(REPO_ROOT / "migration")
if _MIGRATION_DIR not in sys.path:
    sys.path.insert(0, _MIGRATION_DIR)


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"필수 환경 변수 {name} 가 설정되지 않았습니다.")
    return value


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


ENVIRONMENT = env("YCH_ENV", "dev")  # dev | staging | prod
DEBUG = env_bool("DJANGO_DEBUG", ENVIRONMENT == "dev")

if ENVIRONMENT == "dev":
    SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-do-not-use-outside-dev")
else:
    SECRET_KEY = env("DJANGO_SECRET_KEY")

# /django-admin/ 노출 여부. 기본은 DEV 에서만 연다(열어도 superuser 만 들어간다).
ENABLE_DJANGO_ADMIN = env_bool("YCH_ENABLE_DJANGO_ADMIN", ENVIRONMENT == "dev")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost:3010,http://127.0.0.1:3010")

INSTALLED_APPS = [
    "apps.core.admin_config.SuperuserAdminConfig",  # django.contrib.admin (superuser 전용)
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
    "apps.accounts",
    "apps.audit",
    "apps.media",
    "apps.cms",
    "apps.boards",
    "apps.seo",
    "apps.legacy",
    "apps.ops",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.RequestIdMiddleware",
    "apps.core.middleware.CookielessPublicMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.core.middleware.SlidingAdminSessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


def _database_from_url(url: str) -> dict[str, object]:
    parsed = urlparse(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RuntimeError("DATABASE_URL 은 postgres:// 형식만 지원합니다.")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "127.0.0.1",
        "PORT": str(parsed.port or 5432),
        "CONN_MAX_AGE": 60,
        "TEST": {"NAME": os.environ.get("YCH_TEST_DB_NAME", "test_youngch")},
    }


DATABASES = {
    "default": _database_from_url(env("DATABASE_URL", "postgres://youngch:youngch_dev_only@127.0.0.1:54329/youngch"))
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "var" / "static"

# --- 파일 저장소 (P08) -----------------------------------------------------
# 업로드 원본은 웹 서버가 직접 노출하지 않는 경로에 저장하고, 다운로드는 항상
# 권한 검사를 거치는 API(apps.media)로만 제공한다. MEDIA_URL 은 일부러 두지 않는다.
MEDIA_STORAGE_ROOT = Path(env("YCH_MEDIA_ROOT", str(BASE_DIR / "var" / "media")))
STORAGES = {
    "default": {
        "BACKEND": env("YCH_MEDIA_STORAGE_BACKEND", "django.core.files.storage.FileSystemStorage"),
        "OPTIONS": {"location": str(MEDIA_STORAGE_ROOT)},
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MEDIA_MAX_UPLOAD_BYTES = int(env("YCH_MEDIA_MAX_UPLOAD_MB", "50")) * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
BACKUP_ROOT = Path(env("YCH_BACKUP_ROOT", str(BASE_DIR.parent / "backups")))

# --- 세션·보안 (P11) -------------------------------------------------------
SESSION_COOKIE_AGE = 60 * 60 * 8
# 만료 연장은 SlidingAdminSessionMiddleware 가 로그인한 관리 요청에서만 한다.
SESSION_SAVE_EVERY_REQUEST = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False  # 관리자 UI(JS)가 X-CSRFToken 헤더로 읽어 보낸다.
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
if ENVIRONMENT != "dev":
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = int(env("DJANGO_HSTS_SECONDS", "3600"))

# 신뢰하는 앞단 프록시 수. 기본 0(X-Forwarded-For 를 믿지 않음). 배포에서 명시적으로 선언한다.
NUM_PROXIES = int(env("YCH_NUM_PROXIES", "0"))

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    # 기본값은 "관리자 전용". 공개 API 는 뷰에서 명시적으로 AllowAny 를 선언한다.
    "DEFAULT_PERMISSION_CLASSES": ["apps.accounts.permissions.IsStaffUser"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {
        "login": env("YCH_LOGIN_THROTTLE", "10/min"),
        "public_search": "60/min",
    },
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    # 신뢰하는 프록시 단수. 요청 제한(throttle)과 감사 기록의 IP 는 X-Forwarded-For 의 뒤에서 N번째 값을 쓴다.
    # 운영은 X-Forwarded-For 를 덧붙이거나 덮어쓰는 앞단 프록시 뒤에 두고 1 로 설정한다.
    # Next.js(/api 프록시)는 이 헤더를 추가하지 않으므로 단수에 세지 않는다.
    # 0 이면 X-Forwarded-For 를 믿지 않고 접속 주소(REMOTE_ADDR)만 쓴다.
    "NUM_PROXIES": NUM_PROXIES,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "영흥교회 홈페이지 API",
    "DESCRIPTION": "공개 API(/api/v1/public)와 관리 API(/api/v1/admin). 관리 API는 세션 인증 + CSRF.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "apps.core.middleware.RequestIdLogFilter"}},
    "formatters": {"standard": {"format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
            "filters": ["request_id"],
        }
    },
    "root": {"handlers": ["console"], "level": env("YCH_LOG_LEVEL", "INFO")},
}

# 공개 사이트의 대표 주소(canonical·sitemap 생성 기준). 실제 도메인 전환은 P13 승인 후.
PUBLIC_SITE_URL = env("YCH_PUBLIC_SITE_URL", "http://localhost:3010").rstrip("/")
