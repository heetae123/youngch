from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.audit.services import record
from apps.ops import services
from apps.ops.models import BackupCatalog


class Command(BaseCommand):
    help = "백업이 실제로 복원되는지 검증합니다(DB 는 임시 데이터베이스에 복원)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("backup_id", type=int)

    def handle(self, *args: Any, **options: Any) -> None:
        entry = BackupCatalog.objects.filter(pk=options["backup_id"]).first()
        if entry is None:
            raise CommandError("해당 번호의 백업이 없습니다.")
        try:
            reason = services.verify_backup(entry)
        except services.BackupError as exc:
            raise CommandError(str(exc)) from None
        record(None, "backup.verify", entry, label=entry.path, summary={"status": entry.verify_status})
        if reason:
            raise CommandError(f"복원 검증 실패: {reason}")
        self.stdout.write(f"백업 #{entry.pk} 복원 검증 통과")
