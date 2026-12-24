from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import CommandError, CommandParser
from ych_migration import pipeline
from ych_migration.adapters import SourceAdapter
from ych_migration.cli import MigrationCommand


class Command(MigrationCommand):
    help = "승인된 매핑에 따라 게시글·파일을 이관한다. 재실행해도 중복되지 않는다."

    def add_arguments(self, parser: CommandParser) -> None:
        super().add_arguments(parser)
        parser.add_argument("--confirm", action="store_true", help="실제로 기록한다")
        parser.add_argument("--i-have-approval", action="store_true", help="운영(prod) 실행 승인 확인")

    def execute_pipeline(self, adapter: SourceAdapter, options: dict[str, Any]) -> pipeline.Outcome:
        if not options["confirm"]:
            raise CommandError("--confirm 없이는 이관하지 않습니다. 먼저 legacy_dryrun 결과를 확인하세요.")
        if settings.ENVIRONMENT == "prod" and not options["i_have_approval"]:
            raise CommandError("운영 환경 이관에는 승인 후 --i-have-approval 이 필요합니다.")
        return pipeline.import_(adapter, mapping_path=self.mapping_path(options), report_dir=self.report_dir(options))
