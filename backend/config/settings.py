"""영흥교회 홈페이지 백엔드 설정.

환경 변수로만 환경(DEV/STAGING/PROD)을 구분한다. 비밀 값은 코드에 두지 않는다.
저장소 최상위의 .env 파일이 있으면 함께 읽는다(프런트와 같은 파일). 이미 설정된 환경 변수가 우선한다.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent

# 이관 도구 패키지(migration/ych_migration)를 import 할 수 있게 한다(하위계획서 P03 저장소 구조).
_MIGRATION_DIR = str(REPO_ROOT / "migration")
if _MIGRATION_DIR not in sys.path:
    sys.path.insert(0, _MIGRATION_DIR)


# 테스트는 개인 .env 에 영향받지 않도록 YCH_ENV_FILE 을 빈 값으로 둔다(config/settings_test.py).
if _env_file := os.environ.get("YCH_ENV_FILE", str(REPO_ROOT / ".env")):
    load_dotenv(_env_file)


def env(name: str, default: str | None = None) -> str:
    """값이 비어 있으면 설정하지 않은 것으로 본다. 기본값이 없는데 비어 있으면 시작하지 않는다."""
    value = os.environ.get(name, "").strip() or default
    if value is None:
        raise RuntimeError(f"필수 환경 변수 {name} 가 설정되지 않았습니다. (.env.example 참고)")
    return value


def env_bool(name: str, default: bool = False) -> bool:
    value = env(name, str(default)).lower()
    if value not in {"1", "true", "yes", "on", "0", "false", "no", "off"}:
        raise RuntimeError(f"{name} 은 true 또는 false 로 적어야 합니다. 현재 값: {value}")
    return value in {"1", "true", "yes", "on"}


def env_int(name: str, default: int, minimum: int = 0) -> int:
    value = env(name, str(default))
    if not re.fullmatch(r"[0-9]+", value) or int(value) < minimum:
        raise RuntimeError(f"{name} 은 {minimum} 이상의 정수여야 합니다. 현재 값: {value}")
    return int(value)


def env_rate(name: str, default: str) -> str:
    """횟수 제한. 잘못 적힌 채로 켜지면 로그인이나 검색을 할 때마다 오류가 난다."""
    value = env(name, default)
    if not re.fullmatch(r"[1-9][0-9]*/(sec|min|hour|day)", value):
        raise RuntimeError(f"{name} 은 10/min 처럼 적어야 합니다(sec·min·hour·day). 현재 값: {value}")
    return value


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


ENVIRONMENT = env("YCH_ENV", "dev")
if ENVIRONMENT not in {"dev", "staging", "prod"}:
    # 오타(production 등)를 그냥 두면 운영 보호 장치가 모두 꺼진 채로 돈다.
    raise RuntimeError(f"YCH_ENV 는 dev, staging, prod 중 하나여야 합니다. 현재 값: {ENVIRONMENT}")
IS_DEV = ENVIRONMENT == "dev"
# 오류 상세 화면에는 설정과 코드가 보인다. 개발이 아니면 켤 수 없다.
DEBUG = IS_DEV and env_bool("DJANGO_DEBUG", True)

# 개발용 기본값은 dev 에서만 쓴다. 그 밖의 환경에서 빠뜨리면 시작하지 않는다.
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-do-not-use-outside-dev" if IS_DEV else None)
#: 방문자가 여는 주소(canonical·sitemap 의 기준). 프런트도 같은 변수를 읽는다.
PUBLIC_SITE_URL = env("YCH_PUBLIC_SITE_URL", "http://localhost:3000" if IS_DEV else None).rstrip("/")
_site = urlparse(PUBLIC_SITE_URL)
if _site.scheme not in {"http", "https"} or not _site.hostname or _site.path:
    raise RuntimeError(f"YCH_PUBLIC_SITE_URL 은 https://도메인 형식이어야 합니다. 현재 값: {PUBLIC_SITE_URL}")
# 브라우저는 도메인을 소문자로, 한글은 xn--… 꼴로 바꿔 보낸다. 같은 꼴로 맞춰야 로그인 요청의 출처 검사를 통과한다.
_site = _site._replace(netloc=_site.netloc.lower().encode("idna").decode())
PUBLIC_SITE_URL = _site.geturl()

#: 프런트가 백엔드를 부르는 주소. manage.py serve 는 이 주소에서 요청을 받는다.
BACKEND_INTERNAL_URL = env("BACKEND_INTERNAL_URL", "http://127.0.0.1:8010").rstrip("/")
_backend = urlparse(BACKEND_INTERNAL_URL)
if _backend.scheme not in {"http", "https"} or not _backend.hostname:
    raise RuntimeError(f"BACKEND_INTERNAL_URL 은 http://주소:포트 형식이어야 합니다. 현재 값: {BACKEND_INTERNAL_URL}")

# /django-admin/ 노출 여부. 기본은 DEV 에서만 연다(열어도 superuser 만 들어간다).
ENABLE_DJANGO_ADMIN = env_bool("YCH_ENABLE_DJANGO_ADMIN", IS_DEV)

# 요청은 Next.js 를 거쳐 들어오므로 보통은 아래 두 값을 따로 정할 필요가 없다. 도메인이 여럿일 때만 적는다.
_backend_host = f"[{_backend.hostname}]" if ":" in _backend.hostname else _backend.hostname
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", f"localhost,127.0.0.1,{_backend_host},{_site.hostname}")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", PUBLIC_SITE_URL)
if IS_DEV:
    # 개발 서버는 3000 이 쓰이고 있으면 다른 포트로 뜬다. Next 가 알려 주는 원래 주소와 비교해 어느 포트든 받는다.
    USE_X_FORWARDED_HOST = True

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


# 실행 중에 생기는 파일(DB, 업로드)의 기본 위치. Git 에 넣지 않는다.
DATA_DIR = BASE_DIR / "var"
DATA_DIR.mkdir(exist_ok=True)
TEST_DB_NAME = env("YCH_TEST_DB_NAME", "test_youngch")


def _database_from_url(url: str) -> dict[str, object]:
    """sqlite:///경로(상대 경로는 backend/ 기준) 또는 postgres://계정:비밀번호@호스트:포트/이름"""
    parsed = urlparse(url)
    if parsed.scheme == "sqlite":
        path = BASE_DIR / unquote(url.removeprefix("sqlite:///"))
        if not path.parent.is_dir():
            # 폴더를 대신 만들지 않는다. 오타나 연결되지 않은 디스크 자리에 빈 DB 가 생긴다.
            raise RuntimeError(f"DATABASE_URL 의 폴더가 없습니다. 폴더를 만들거나 경로를 고치세요: {path.parent}")
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(path),
            "OPTIONS": {
                # 다른 쓰기가 끝나기를 기다리는 시간(초).
                "timeout": 20,
                # 트랜잭션을 시작할 때 쓰기 잠금을 잡는다. "읽고 나서 쓰기" 사이에 다른 쓰기가 끼어들지 못하므로
                # 수정 충돌 검사와 apps.core.db.serialize_writes 가 이 설정에 기댄다. 바꾸지 말 것.
                "transaction_mode": "IMMEDIATE",
                # 쓰는 동안에도 방문자가 읽을 수 있게 한다.
                "init_command": "PRAGMA journal_mode=WAL",
            },
            # 테스트도 메모리 DB 가 아니라 파일 DB 로 돌려 운영과 같은 잠금 방식을 쓴다.
            "TEST": {"NAME": str(path.with_name(f"{TEST_DB_NAME}.sqlite3"))},
        }
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RuntimeError("DATABASE_URL 은 sqlite:///경로 또는 postgres://… 형식이어야 합니다.")
    name = parsed.path.lstrip("/")
    try:
        port = parsed.port or 5432
    except ValueError:
        port = 0
    if not port or not name or parsed.fragment or re.search("[/@]", name):
        # 비밀번호가 들어 있는 값이므로 그대로 보여 주지 않는다.
        raise RuntimeError(
            "DATABASE_URL 을 읽을 수 없습니다. postgres://계정:비밀번호@호스트:포트/이름 형식인지 확인하세요. "
            "비밀번호의 특수 문자는 %40 처럼 바꿔 적어야 합니다(@ → %40, # → %23, / → %2F, ? → %3F, % → %25)."
        )
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(name),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "127.0.0.1",
        "PORT": str(port),
        "CONN_MAX_AGE": 60,
        "OPTIONS": dict(parse_qsl(parsed.query)),  # 예: ?sslmode=require
        "TEST": {"NAME": TEST_DB_NAME},
    }


DATABASES = {"default": _database_from_url(env("DATABASE_URL", "sqlite:///var/youngch.sqlite3"))}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
PASSWORD_MIN_LENGTH = 10
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": PASSWORD_MIN_LENGTH},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = DATA_DIR / "static"

# --- 파일 저장소 (P08) -----------------------------------------------------
# 업로드 원본은 웹 서버가 직접 노출하지 않는 경로에 저장하고, 다운로드는 항상
# 권한 검사를 거치는 API(apps.media)로만 제공한다. MEDIA_URL 은 일부러 두지 않는다.
# 상대 경로는 실행한 위치가 아니라 backend/ 를 기준으로 본다.
MEDIA_STORAGE_ROOT = BASE_DIR / env("YCH_MEDIA_ROOT", str(DATA_DIR / "media"))
STORAGES = {
    "default": {
        "BACKEND": env("YCH_MEDIA_STORAGE_BACKEND", "django.core.files.storage.FileSystemStorage"),
        "OPTIONS": {"location": str(MEDIA_STORAGE_ROOT)},
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MEDIA_MAX_UPLOAD_BYTES = env_int("YCH_MEDIA_MAX_UPLOAD_MB", 50, minimum=1) * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
BACKUP_ROOT = BASE_DIR / env("YCH_BACKUP_ROOT", str(REPO_ROOT / "backups"))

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
if not IS_DEV:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = env_int("DJANGO_HSTS_SECONDS", 3600)

# 배포 점검(manage.py check --deploy)에서 감추는 항목. 그래야 정말 봐야 할 경고가 묻히지 않는다.
SILENCED_SYSTEM_CHECKS = [
    "security.W005",  # HSTS 를 하위 도메인까지 넓히면 교회의 다른 사이트에도 영향을 준다.
    "security.W021",
    "security.W008",  # http 를 https 로 넘기는 일은 앞단 프록시가 한다.
    "drf_spectacular.W001",  # OpenAPI 문서의 빈 응답 형식. 기준 문서는 docs/03-api-contract.md 다.
    "drf_spectacular.W002",
]

# 신뢰하는 앞단 프록시 수. 기본 0(X-Forwarded-For 를 믿지 않음). 배포에서 명시적으로 선언한다.
NUM_PROXIES = env_int("YCH_NUM_PROXIES", 0)

# 로그인·검색 횟수를 세는 데만 쓴다. 서버는 프로세스 하나에 스레드 여러 개로 돌므로(manage.py serve) 메모리로 충분하다.
# 프로세스를 여러 개 띄우면 횟수가 프로세스마다 따로 세어지므로 공유 캐시로 바꿔야 한다.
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
        "login": env_rate("YCH_LOGIN_THROTTLE", "10/min"),
        "public_search": env_rate("YCH_SEARCH_THROTTLE", "60/min"),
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
