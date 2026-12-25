"""첫 관리자 만들기: `manage.py create_admin <아이디> [--name 이름]`."""

from __future__ import annotations

from argparse import ArgumentParser
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.management.base import BaseCommand, CommandError
from rest_framework.exceptions import ValidationError

from apps.accounts.defaults import SYSADMIN_CODE
from apps.accounts.models import User
from apps.accounts.passwords import temporary_password
from apps.accounts.services import create_user
from apps.audit.services import record


class Command(BaseCommand):
    help = "시스템 관리자 계정을 만들고 임시 비밀번호를 한 번 보여 줍니다. 첫 로그인 때 새 비밀번호를 정합니다."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("username", help="로그인할 때 쓰는 아이디")
        parser.add_argument("--name", default="", help="화면에 보일 이름")

    def handle(self, *args: Any, **options: Any) -> None:
        username = options["username"]
        password = temporary_password()
        try:
            User.username_validator(username)
            user = create_user(
                actor=None,
                username=username,
                password=password,
                display_name=options["name"],
                role_codes=[SYSADMIN_CODE],
                must_change_password=True,
            )
        except DjangoValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        except ValidationError as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"": exc.detail}
            raise CommandError(" ".join(str(message) for value in detail.values() for message in value)) from exc
        record(None, "user.create", user, summary={"username": username, "role_codes": [SYSADMIN_CODE]})
        self.stdout.write(f"관리자 계정을 만들었습니다. 로그인: {settings.PUBLIC_SITE_URL}/cms")
        self.stdout.write(f"  아이디         {username}")
        self.stdout.write(f"  임시 비밀번호  {password}   (이번 한 번만 표시합니다)")
