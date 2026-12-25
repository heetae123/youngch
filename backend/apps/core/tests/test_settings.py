"""환경 변수 처리와 운영 서버 시작 조건. 설정은 import 할 때 정해지므로 별도 프로세스로 확인한다."""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command

from apps.core import checks
from apps.core.management.commands import seed_demo
from config import settings as project

_PRINT = """
import json
from config import settings as s
print(json.dumps({name: getattr(s, name, None) for name in %r}, default=str))
"""


def run(args: list[str], env_file: Path | None = None, **variables: str) -> subprocess.CompletedProcess[str]:
    """개인 설정이 섞이지 않은 환경에서 파이썬을 실행한다."""
    kept = {k: v for k, v in os.environ.items() if not k.startswith(("YCH_", "DJANGO_", "DATABASE_", "BACKEND_"))}
    return subprocess.run(  # noqa: S603 - 인자를 이 파일에서만 정한다
        [sys.executable, *args],
        cwd=settings.BASE_DIR,
        env={**kept, "YCH_ENV_FILE": str(env_file or ""), "PYTHONIOENCODING": "utf-8", **variables},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def load(names: list[str], env_file: Path | None = None, **variables: str) -> dict[str, Any]:
    """config.settings 를 읽어 값을 돌려준다. 시작을 거부하면 RuntimeError."""
    done = run(["-c", _PRINT % names], env_file, **variables)
    if done.returncode:
        raise RuntimeError(done.stderr.strip().splitlines()[-1])
    return json.loads(done.stdout)


def test_dev_defaults_and_blank_values() -> None:
    names = ["ENVIRONMENT", "PUBLIC_SITE_URL", "NUM_PROXIES", "MEDIA_STORAGE_ROOT", "CSRF_TRUSTED_ORIGINS"]
    plain = load(names)
    assert plain["ENVIRONMENT"] == "dev" and plain["CSRF_TRUSTED_ORIGINS"] == [plain["PUBLIC_SITE_URL"]]
    # .env.example 처럼 값을 비워 둔 항목은 적지 않은 것과 같다.
    blank = dict.fromkeys(["YCH_ENV", "YCH_PUBLIC_SITE_URL", "YCH_NUM_PROXIES", "YCH_MEDIA_ROOT", "DATABASE_URL"], "")
    assert load(names, **blank) == plain


@pytest.mark.parametrize(
    ("variables", "message"),
    [
        ({"YCH_ENV": "production"}, "YCH_ENV"),
        ({"YCH_ENV": "prod"}, "DJANGO_SECRET_KEY"),
        ({"YCH_ENV": "prod", "DJANGO_SECRET_KEY": "k"}, "YCH_PUBLIC_SITE_URL"),
        ({"YCH_PUBLIC_SITE_URL": "church.example"}, "https://"),
        ({"YCH_PUBLIC_SITE_URL": "https://church.example/home"}, "https://"),
        ({"DATABASE_URL": "mysql://a@b/c"}, "DATABASE_URL"),
        ({"DATABASE_URL": "sqlite:///var/no-such-folder/site.sqlite3"}, "폴더가 없습니다"),
        ({"BACKEND_INTERNAL_URL": "127.0.0.1:8010"}, "BACKEND_INTERNAL_URL"),
        ({"YCH_LOGIN_THROTTLE": "10"}, "YCH_LOGIN_THROTTLE"),
    ],
)
def test_refuses_to_start_with_wrong_settings(variables: dict[str, str], message: str) -> None:
    with pytest.raises(RuntimeError, match=message):
        load(["ENVIRONMENT"], **variables)


@pytest.mark.parametrize(
    ("read", "values"),
    [
        (lambda: project.env_int("YCH_SAMPLE", 1, minimum=1), ["-1", "0", "3.5", "많이"]),
        (lambda: project.env_bool("YCH_SAMPLE"), ["flase", "2"]),
        (lambda: project.env_rate("YCH_SAMPLE", "10/min"), ["10", "10/분", "0/min", "10/minute"]),
    ],
)
def test_wrong_values_name_the_setting(monkeypatch: pytest.MonkeyPatch, read: Any, values: list[str]) -> None:
    for value in values:
        monkeypatch.setenv("YCH_SAMPLE", value)
        with pytest.raises(RuntimeError, match=f"YCH_SAMPLE .*현재 값: {value}"):
            read()
    monkeypatch.setenv("YCH_SAMPLE", "")
    read()


@pytest.mark.parametrize("password", ["se#cret", "se/cret", "se?cret", "12#cret", "12/cret", "12?cret"])
def test_database_password_must_be_escaped(password: str) -> None:
    """특수 문자를 그대로 적으면 무엇을 고칠지 알려 준다. 비밀번호는 오류 기록에 남기지 않는다."""
    with pytest.raises(RuntimeError, match="%40 처럼 바꿔 적어야") as caught:
        project._database_from_url(f"postgres://ych:{password}@db.example/site")
    assert "cret" not in str(caught.value) and caught.value.__context__ is None


def test_postgres_address() -> None:
    database: dict[str, Any] = project._database_from_url("postgres://ych:p%40ss%23%2F@db.example/site?sslmode=require")
    assert (database["USER"], database["PASSWORD"], database["NAME"]) == ("ych", "p@ss#/", "site")
    assert (database["HOST"], database["PORT"]) == ("db.example", "5432")
    assert database["OPTIONS"] == {"sslmode": "require"}


def test_addresses_match_what_browsers_and_next_send() -> None:
    names = ["PUBLIC_SITE_URL", "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS"]
    loaded = load(names, YCH_PUBLIC_SITE_URL="https://샘플교회.kr", BACKEND_INTERNAL_URL="http://10.0.0.5:8010")
    site = "xn--9d0bj48alxo6mb.kr"  # 브라우저가 "샘플교회.kr" 을 바꿔 보내는 꼴
    assert loaded["PUBLIC_SITE_URL"] == f"https://{site}" and loaded["CSRF_TRUSTED_ORIGINS"] == [f"https://{site}"]
    assert loaded["ALLOWED_HOSTS"] == ["localhost", "127.0.0.1", "10.0.0.5", site]
    assert load(names, YCH_PUBLIC_SITE_URL="https://Church.Example")["PUBLIC_SITE_URL"] == "https://church.example"
    assert "[::1]" in load(names, BACKEND_INTERNAL_URL="http://[::1]:8010")["ALLOWED_HOSTS"]


def test_env_file_is_read_and_real_variables_win(tmp_path: Path) -> None:
    env_file = tmp_path / "settings.txt"
    env_file.write_text(
        "YCH_ENV=staging\nDJANGO_SECRET_KEY=from-file\nYCH_PUBLIC_SITE_URL=https://church.example/\n", encoding="utf-8"
    )
    names = ["SECRET_KEY", "PUBLIC_SITE_URL", "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS", "SESSION_COOKIE_SECURE", "DEBUG"]
    loaded = load(names, env_file, DJANGO_SECRET_KEY="from-environment", DJANGO_DEBUG="true")
    assert loaded["SECRET_KEY"] == "from-environment"
    assert loaded["PUBLIC_SITE_URL"] == "https://church.example"
    assert "church.example" in loaded["ALLOWED_HOSTS"]
    assert loaded["CSRF_TRUSTED_ORIGINS"] == ["https://church.example"]
    assert loaded["SESSION_COOKIE_SECURE"] is True
    assert loaded["DEBUG"] is False  # 개발이 아니면 켜 달라고 해도 켜지지 않는다


def test_deploy_check_shows_only_what_needs_attention() -> None:
    prod = {"YCH_ENV": "prod", "DJANGO_SECRET_KEY": secrets.token_urlsafe(50)}
    prod["YCH_PUBLIC_SITE_URL"] = "https://church.example"
    for proxies, expected in (("1", []), ("0", ["core.W001"])):
        done = run(["manage.py", "check", "--deploy"], **prod, YCH_NUM_PROXIES=proxies)
        assert re.findall(r"\((\w+\.[EW]\d+)\)", done.stderr) == expected, done.stderr


def test_example_file_matches_the_code() -> None:
    """.env.example 을 그대로 복사하면 기본값과 같고, 코드가 읽는 이름이 빠지거나 남지 않는다."""
    root = settings.BASE_DIR.parent
    names = ["ENVIRONMENT", "DEBUG", "PUBLIC_SITE_URL", "BACKEND_INTERNAL_URL", "NUM_PROXIES", "DATABASES"]
    names += ["MEDIA_STORAGE_ROOT", "BACKUP_ROOT", "MEDIA_MAX_UPLOAD_BYTES", "REST_FRAMEWORK", "ALLOWED_HOSTS"]
    assert load(names, root / ".env.example") == load(names)

    sources = [root / "backend/config/settings.py", root / "frontend/next.config.ts"]
    sources += (root / "frontend/src/lib").glob("*.ts")
    reads = r"""(?:env\w*|get|read|address)\(\s*"([A-Z_]+)"|process\.env\.([A-Z_]+)"""
    used = {a or b for path in sources for a, b in re.findall(reads, path.read_text(encoding="utf-8"))}
    used -= {"YCH_ENV_FILE", "YCH_TEST_DB_NAME", "YCH_BUILT_BACKEND_URL"}  # 시험·내부용
    used |= {"PORT", seed_demo.PASSWORD_ENV}  # PORT 는 Next.js 가 직접 읽는다
    example = (root / ".env.example").read_text(encoding="utf-8")
    assert set(re.findall(r"^(?:# )?([A-Z_]+)=", example, re.MULTILINE)) == used


def test_serve_needs_production_settings(settings: Any, monkeypatch: pytest.MonkeyPatch, db: Any) -> None:
    started: list[dict[str, Any]] = []
    monkeypatch.setattr("waitress.serve", lambda app, **options: started.append(options))
    with pytest.raises(CommandError, match="runserver"):
        call_command("serve")

    settings.IS_DEV = settings.DEBUG = False
    settings.ENVIRONMENT = "prod"
    settings.PUBLIC_SITE_URL = "http://church.example"  # https 가 아니면 로그인 쿠키가 저장되지 않는다
    with pytest.raises(CommandError, match="설정을 고친 뒤"):
        call_command("serve")

    settings.PUBLIC_SITE_URL = "https://church.example"
    monkeypatch.setattr("apps.core.management.commands.serve.has_pending_migrations", lambda: True)
    with pytest.raises(CommandError, match="migrate"):
        call_command("serve")
    assert not started

    monkeypatch.setattr("apps.core.management.commands.serve.has_pending_migrations", lambda: False)
    call_command("serve", "--listen", "127.0.0.1:9", "--threads", "3")
    assert started[0]["listen"] == "127.0.0.1:9" and started[0]["threads"] == 3
    # 지우면 방문자 IP 를 알 수 없어 로그인 횟수 제한이 모두에게 한꺼번에 걸린다.
    assert started[0]["clear_untrusted_proxy_headers"] is False


def test_public_address_check(settings: Any) -> None:
    settings.ENVIRONMENT = "prod"
    for wrong in ("http://church.example", "https://localhost"):
        settings.PUBLIC_SITE_URL = wrong
        assert [message.id for message in checks.check_public_site_url(None)] == ["core.E001"], wrong
    settings.PUBLIC_SITE_URL = "https://church.example"
    assert checks.check_public_site_url(None) == []
