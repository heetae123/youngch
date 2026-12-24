from __future__ import annotations

from typing import Any

import psycopg
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.audit.services import record
from apps.ops import services
from apps.ops.models import BackupCatalog


class Command(BaseCommand):
    help = "백업 내용으로 현재 DB 또는 파일 저장소를 덮어씁니다."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("backup_id", type=int)
        parser.add_argument("--confirm", action="store_true", help="덮어쓰기에 동의합니다.")
        parser.add_argument("--i-understand-this-overwrites-prod", action="store_true", dest="allow_prod")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["confirm"]:
            raise CommandError("현재 데이터를 덮어씁니다. 진행하려면 --confirm 을 붙여 주세요.")
        if settings.ENVIRONMENT == "prod" and not options["allow_prod"]:
            raise CommandError("운영 환경입니다. --i-understand-this-overwrites-prod 없이는 복원하지 않습니다.")
        entry = BackupCatalog.objects.filter(pk=options["backup_id"]).first()
        if entry is None:
            raise CommandError("해당 번호의 백업이 없습니다.")
        entry_id, path, kind = entry.pk, entry.path, entry.kind
        try:
            message = services.restore_backup(entry)
        except (services.BackupError, OSError, psycopg.Error) as exc:
            raise CommandError(f"복원 실패: {exc}") from None
        record(
            None,
            "backup.restore",
            resource_type="backupcatalog",
            resource_id=entry_id,
            label=path,
            summary={"kind": kind},
        )
        self.stdout.write(message)
