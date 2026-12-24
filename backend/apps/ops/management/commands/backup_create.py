from __future__ import annotations

from typing import Any

import psycopg
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.audit.services import record
from apps.ops import services


class Command(BaseCommand):
    help = "DB·파일 백업을 만들고 목록에 기록합니다."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--kind", choices=["db", "media", "all"], default="all")

    def handle(self, *args: Any, **options: Any) -> None:
        kinds = ["db", "media"] if options["kind"] == "all" else [options["kind"]]
        for kind in kinds:
            try:
                entry = services.create_backup(kind)
            except (services.BackupError, OSError, psycopg.Error) as exc:
                raise CommandError(f"{kind} 백업 실패: {exc}") from None
            record(None, "backup.create", entry, label=entry.path, summary={"kind": kind, "size": entry.size})
            self.stdout.write(f"백업 #{entry.pk} [{kind}] {entry.path} ({entry.size} bytes, sha256={entry.sha256})")
