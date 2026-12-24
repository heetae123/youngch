"""Django 관리 명령이 함께 쓰는 인자·출력."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from .adapters import ADAPTERS, SourceAdapter, SourceError, get_adapter
from .pipeline import Outcome


class MigrationCommand(BaseCommand):
    uses_mapping = True

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--source", required=True, help="원본 번들 폴더(읽기 전용)")
        parser.add_argument("--adapter", default="sample_json", choices=sorted(ADAPTERS))
        parser.add_argument("--report-dir", help="기본값: migration/reports/<run id>/")
        if self.uses_mapping:
            parser.add_argument("--mapping", help="승인된 게시판 매핑. 기본값: <source>/mapping.json")

    def execute_pipeline(self, adapter: SourceAdapter, options: dict[str, Any]) -> Outcome:
        raise NotImplementedError

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            outcome = self.execute_pipeline(get_adapter(options["adapter"], options["source"]), options)
        except SourceError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(f"run {outcome.run.pk} ({outcome.run.mode}) {outcome.run.status}: {outcome.run.stats}")
        self.stdout.write(f"report: {outcome.report_dir}")
        self.after(outcome)

    def after(self, outcome: Outcome) -> None:
        pass

    @staticmethod
    def mapping_path(options: dict[str, Any]) -> Path:
        return Path(options["mapping"] or Path(options["source"]) / "mapping.json")

    @staticmethod
    def report_dir(options: dict[str, Any]) -> Path | None:
        return Path(options["report_dir"]) if options["report_dir"] else None
