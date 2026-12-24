from __future__ import annotations

from typing import Any

from ych_migration import pipeline
from ych_migration.adapters import SourceAdapter
from ych_migration.cli import MigrationCommand


class Command(MigrationCommand):
    help = "콘텐츠·파일을 쓰지 않고 이관 예상 결과를 낸다."

    def execute_pipeline(self, adapter: SourceAdapter, options: dict[str, Any]) -> pipeline.Outcome:
        return pipeline.dry_run(adapter, mapping_path=self.mapping_path(options), report_dir=self.report_dir(options))
