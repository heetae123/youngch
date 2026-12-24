from __future__ import annotations

from typing import Any

from ych_migration import pipeline
from ych_migration.adapters import SourceAdapter
from ych_migration.cli import MigrationCommand


class Command(MigrationCommand):
    help = "레거시 원본 번들의 인벤토리를 만든다(P10)."
    uses_mapping = False

    def execute_pipeline(self, adapter: SourceAdapter, options: dict[str, Any]) -> pipeline.Outcome:
        return pipeline.inspect(adapter, report_dir=self.report_dir(options))
