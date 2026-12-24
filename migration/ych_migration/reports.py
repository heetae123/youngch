"""보고서(JSON + Markdown)와 원본 HTML 보존 파일.

보고서에는 원본 ID·코드·건수만 싣는다. 본문·작성자·파일 이름은 넣지 않는다(P10-C).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

_UNSAFE = re.compile(r"[^0-9A-Za-z_-]")


def _cell(value: Any) -> str:
    if isinstance(value, dict | list):
        value = json.dumps(value, ensure_ascii=False)
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _markdown(title: str, data: dict[str, Any]) -> str:
    lines = [f"# {title}", ""]
    for key, value in data.items():
        lines += [f"## {key}", ""]
        if isinstance(value, list) and value and isinstance(value[0], dict):
            columns = list(dict.fromkeys(column for row in value for column in row))
            lines.append("| " + " | ".join(columns) + " |")
            lines.append("|" + "---|" * len(columns))
            lines += ["| " + " | ".join(_cell(row.get(c, "")) for c in columns) + " |" for row in value]
        elif isinstance(value, dict):
            lines += [f"- {name}: {_cell(item)}" for name, item in value.items()] or ["- (없음)"]
        elif isinstance(value, list):
            lines += [f"- {_cell(item)}" for item in value] or ["- (없음)"]
        else:
            lines.append(_cell(value))
        lines.append("")
    return "\n".join(lines)


def write_report(report_dir: Path, name: str, title: str, data: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2, default=str)
    (report_dir / f"{name}.json").write_text(text, encoding="utf-8")
    (report_dir / f"{name}.md").write_text(_markdown(title, data), encoding="utf-8")


def safe_stem(legacy_id: str) -> str:
    """원본 ID 를 파일 이름으로. 경로 문자가 섞여 있으면 해시를 덧붙여 충돌을 막는다."""
    cleaned = _UNSAFE.sub("_", legacy_id)[:60]
    if cleaned == legacy_id and cleaned:
        return cleaned
    return f"{cleaned}-{hashlib.sha256(legacy_id.encode('utf-8')).hexdigest()[:8]}"


def write_originals(report_dir: Path, posts: list[tuple[str, str, bool]]) -> None:
    """posts: (legacy_id, 원본 HTML, 공개 여부).

    공개 글만 HTML 을 그대로 보존한다. 비공개 글의 본문은 보고서 폴더에 복제하지 않고
    해시만 남긴다(원본은 읽기 전용 번들에 그대로 있다).
    """
    folder = report_dir / "originals"
    folder.mkdir(parents=True, exist_ok=True)
    index = []
    for legacy_id, body, is_public in posts:
        row: dict[str, Any] = {"legacy_id": legacy_id, "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()}
        if is_public:
            row["file"] = f"{safe_stem(legacy_id)}.html"
            (folder / row["file"]).write_bytes(body.encode("utf-8"))
        index.append(row)
    (folder / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
