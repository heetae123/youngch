"""개발용 합성 데이터 생성: `manage.py seed_demo [--password P] [--reset --yes [--reset-users]]`."""

from __future__ import annotations

import os
from argparse import ArgumentParser
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.exceptions import APIException

from apps.accounts.passwords import temporary_password
from apps.boards.models import Board, Post
from apps.cms.models import Menu, Page
from apps.core.seed import assets
from apps.core.seed.boards import BOARD_SLUGS
from apps.core.seed.menu import iter_leaves
from apps.core.seed.pages import PAGE_SLUGS
from apps.core.seed.reset import reset_accounts, reset_content
from apps.core.seed.runner import Seeder, SeedError
from apps.media.models import MediaAsset

PASSWORD_ENV = "YCH_SEED_PASSWORD"  # noqa: S105 - 환경 변수 이름이며 비밀 값이 아니다


class Command(BaseCommand):
    help = "개발용 합성 데이터(메뉴·페이지·게시판·게시글·파일·관리 계정)를 만듭니다. 여러 번 실행해도 안전합니다."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--password", help=f"새 계정 비밀번호(없으면 환경 변수 {PASSWORD_ENV}, 그것도 없으면 무작위)"
        )
        parser.add_argument("--reset", action="store_true", help="seed 콘텐츠를 지우고 다시 만듭니다(dev 전용)")
        parser.add_argument(
            "--reset-users", action="store_true", help="seed 계정·청년부 역할을 다시 만듭니다(dev 전용)"
        )
        parser.add_argument("--yes", action="store_true", help="--reset / --reset-users 를 확인합니다")

    def handle(self, *args: Any, **options: Any) -> None:
        environment = settings.ENVIRONMENT
        if environment == "prod":
            raise CommandError("운영(prod) 환경에서는 샘플 데이터를 만들 수 없습니다.")
        if options["reset"] or options["reset_users"]:
            if environment != "dev":
                raise CommandError("--reset / --reset-users 는 dev 환경에서만 쓸 수 있습니다.")
            if not options["yes"]:
                raise CommandError("삭제 작업입니다. 확인하려면 --yes 를 함께 지정해 주세요.")

        given = options["password"] or os.environ.get(PASSWORD_ENV)
        password = given or temporary_password()
        seeder = Seeder(password=password, with_accounts=environment == "dev")
        try:
            with transaction.atomic():
                if options["reset"]:
                    reset_content()
                if options["reset_users"]:
                    reset_accounts()
                seeder.run()
        except SeedError as exc:
            raise CommandError(str(exc)) from exc
        except APIException as exc:
            raise CommandError(f"샘플 데이터 생성에 실패했습니다(변경 없음): {exc.detail}") from exc

        self._report(seeder)
        if not given and seeder.created["계정"]:
            self.stdout.write(f"새 계정 비밀번호(이번 한 번만 표시): {password}")
        if seeder.existing["계정"]:
            self.stdout.write(
                "이미 있던 계정의 비밀번호는 그대로입니다. 잊었으면 계정을 다시 만드세요: "
                "manage.py seed_demo --reset-users --yes"
            )

    def _report(self, seeder: Seeder) -> None:
        self.stdout.write("항목 | 생성 | 이미 있음")
        for category in dict.fromkeys([*seeder.created, *seeder.existing]):
            self.stdout.write(f"{category} | {seeder.created[category]} | {seeder.existing[category]}")
        rids = [leaf.rid for leaf in iter_leaves()]
        totals = {
            "메뉴(말단)": Menu.objects.filter(requirement_id__in=rids).count(),
            "게시된 페이지": Page.objects.filter(slug__in=PAGE_SLUGS, status=Page.Status.PUBLISHED).count(),
            "게시판": Board.objects.filter(slug__in=BOARD_SLUGS).count(),
            "게시글": Post.objects.filter(board__slug__in=BOARD_SLUGS).count(),
            "파일": MediaAsset.objects.filter(
                original_filename__in=assets.filenames(), deleted_at__isnull=True
            ).count(),
        }
        self.stdout.write("현재 합계: " + ", ".join(f"{name} {count}" for name, count in totals.items()))
        self.stdout.write(f"관리자 로그인: {settings.PUBLIC_SITE_URL}/cms")
