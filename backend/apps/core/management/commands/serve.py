"""운영용 서버: `manage.py serve [--listen 주소:포트] [--threads N]`.

프로세스 하나가 여러 요청을 스레드로 처리한다. 로그인·검색 횟수를 메모리에서 세므로 여러 개를 띄우지 않는다.
"""

from __future__ import annotations

from argparse import ArgumentParser
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.core import checks
from django.core.management.base import BaseCommand, CommandError

from apps.ops.services import has_pending_migrations
from config.wsgi import application


class Command(BaseCommand):
    help = "운영용 서버를 띄웁니다. 설정이 잘못되었거나 DB 가 최신이 아니면 시작하지 않습니다."

    def add_arguments(self, parser: ArgumentParser) -> None:
        # 프런트가 부르는 주소와 같은 값을 써서 두 곳이 어긋나지 않게 한다.
        address = urlparse(settings.BACKEND_INTERNAL_URL).netloc
        parser.add_argument("--listen", default=address, help="받을 주소와 포트(기본: %(default)s)")
        parser.add_argument("--threads", type=int, default=8, help="동시에 처리할 요청 수(기본: %(default)s)")

    def handle(self, *args: Any, **options: Any) -> None:
        if settings.IS_DEV:
            raise CommandError(
                "YCH_ENV 가 dev 입니다. 운영은 .env 에 YCH_ENV=prod 를 적고 다시 실행하세요. "
                "개발은 runserver 를 쓰세요."
            )
        problems = checks.run_checks(include_deployment_checks=True)
        for message in problems:
            if str(message.id).startswith("core.") or message.level >= checks.ERROR:
                self.stderr.write(f"{message.msg} {message.hint or ''}".strip())
        if any(message.level >= checks.ERROR for message in problems):
            raise CommandError("설정을 고친 뒤 다시 실행하세요.")
        if has_pending_migrations():
            raise CommandError("DB 가 최신이 아닙니다. 먼저 manage.py migrate 를 실행하세요.")

        from waitress import serve

        self.stdout.write(f"http://{options['listen']} 에서 실행합니다. 끝내려면 Ctrl+C")
        serve(
            application,
            listen=options["listen"],
            threads=options["threads"],
            # 기본값이면 X-Forwarded-* 헤더를 지운다. 어디까지 믿을지는 Django 설정(YCH_NUM_PROXIES 등)이 정한다.
            clear_untrusted_proxy_headers=False,
            max_request_body_size=settings.MEDIA_MAX_UPLOAD_BYTES + 5 * 1024 * 1024,
            ident=None,
        )
