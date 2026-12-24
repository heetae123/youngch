from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import CommandError, CommandParser
from ych_migration import pipeline
from ych_migration.adapters import SourceAdapter
from ych_migration.cli import MigrationCommand


class Command(MigrationCommand):
    help = "원본과 대상을 대사 검증한다. 미해결 오류가 있으면 실패 코드로 끝난다."

    def add_arguments(self, parser: CommandParser) -> None:
        super().add_arguments(parser)
        parser.add_argument("--exceptions", help="승인된 예외. 기본값: <source>/exceptions.json")

    def execute_pipeline(self, adapter: SourceAdapter, options: dict[str, Any]) -> pipeline.Outcome:
        return pipeline.verify(
            adapter,
            mapping_path=self.mapping_path(options),
            exceptions_path=Path(options["exceptions"] or Path(options["source"]) / "exceptions.json"),
            report_dir=self.report_dir(options),
        )

    def after(self, outcome: pipeline.Outcome) -> None:
        if outcome.error_count:
            raise CommandError(f"미해결 오류 {outcome.error_count}건. reconciliation 보고서를 확인하세요.")
