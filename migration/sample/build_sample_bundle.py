"""합성 샘플 번들(kaya_like_bundle)을 만든다. 실제 카야 데이터·스키마가 아니다.

실행(backend 에서): uv run python ../migration/sample/build_sample_bundle.py
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parent / "kaya_like_bundle"
#: 비공개 본문이 보고서에 새지 않는지 테스트가 찾는 표식.
PRIVATE_MARKER = "비공개본문표식-7Q2X"


def jpeg(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (48, 32), color).save(buffer, "JPEG", quality=80)
    return buffer.getvalue()


def pdf(label: str) -> bytes:
    return f"%PDF-1.4\n% synthetic sample {label}\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n".encode("ascii")


FILES: dict[str, bytes] = {
    "/uploadfolder/2019/photo-a.jpg": jpeg((40, 90, 160)),
    "/uploadfolder/2019/bulletin.pdf": pdf("bulletin"),
    "/uploadfolder/temp/photo-temp.jpg": jpeg((160, 90, 40)),
    "/uploadfolder/2022/changed.pdf": pdf("changed"),
    "/uploadfolder/2023/tool.exe": b"MZ\x90\x00synthetic-not-a-program",
    "/uploadfolder/members/roster.pdf": pdf("private"),
}


def ref(file_id: str, path: str, *, inline: bool = False, sha: str | None = None) -> dict[str, Any]:
    data = FILES.get(path)
    row: dict[str, Any] = {"id": file_id, "path": path, "name": path.rsplit("/", 1)[-1], "inline": inline}
    if data is not None:
        row["size"] = len(data)
        row["sha256"] = sha or hashlib.sha256(data).hexdigest()
    return row


def post(post_id: str, board: str, title: str, html: str, year: int, **extra: Any) -> dict[str, Any]:
    stamp = f"{year}-03-{int(post_id[-1]) + 10:02d}T10:30:00+09:00"
    return {
        "id": post_id, "board": board, "title": f"[샘플] {title}", "html": html, "writer": "샘플 작성자",
        "created": stamp, "updated": stamp, "public": True, "pinned": False, "views": 0, "files": [], **extra,
    }  # fmt: skip


BOARDS = [
    {"id": "10", "name": "[샘플] 공지", "kind": "notice", "public": True, "group": "1"},
    {"id": "20", "name": "[샘플] 영상", "kind": "video", "public": True, "group": "1"},
    {"id": "30", "name": "[샘플] 회원 전용", "kind": "members", "public": False, "group": "2"},
    {"id": "40", "name": "[샘플] 매핑 미정", "kind": "etc", "public": True, "group": "2"},
]

POSTS = [
    post(
        "1001", "10", "본문 이미지와 첨부",
        '<p>안내 &amp; 사진</p><p><img src="/uploadfolder/2019/photo-a.jpg" alt="예시 사진"></p>'
        '<p><a href="http://legacy.example.invalid/uploadfolder/2019/bulletin.pdf">주보 받기</a></p>',
        2019, pinned=True, views=120,
        files=[ref("f1", "/uploadfolder/2019/photo-a.jpg", inline=True), ref("f2", "/uploadfolder/2019/bulletin.pdf")],
    ),
    post(
        "1002", "10", "스크립트가 섞인 본문",
        '<p onclick="steal()">행사 안내</p><script>alert("x")</script>'
        '<p><img src="https://example.invalid/pixel.png" onerror="alert(1)"></p>',
        2020, views=7,
    ),
    post(
        "1003", "10", "임시 경로 이미지",
        '<p><img src="/uploadfolder/temp/photo-temp.jpg" alt="임시"></p>',
        2021, files=[ref("f3", "/uploadfolder/temp/photo-temp.jpg", inline=True)],
    ),
    post(
        "1004", "10", "파일 누락",
        '<p><a href="/uploadfolder/2022/lost.pdf">자료</a></p>',
        2022, files=[ref("f4", "/uploadfolder/2022/lost.pdf")],
    ),
    post(
        "1005", "10", "해시 불일치", "<p>자료 첨부</p>",
        2022, files=[ref("f5", "/uploadfolder/2022/changed.pdf", sha="0" * 64)],
    ),
    post(
        "1006", "10", "허용되지 않는 형식", "<p>프로그램 첨부</p>",
        2023, files=[ref("f6", "/uploadfolder/2023/tool.exe")],
    ),
    post("1008", "10", "비공개 글", f"<p>{PRIVATE_MARKER} 공개 게시판의 비공개 글</p>", 2023, public=False),
    post(
        "2001", "20", "주일 예배 영상",
        '<p>설교 영상</p><iframe src="https://www.youtube.com/embed/aaaaaaaaaaa"></iframe>',
        2023, views=33,
    ),
    post("2002", "20", "특별 예배 영상", "<p>영상: https://youtu.be/bbbbbbbbbbb</p>", 2024),
    post(
        "3001", "30", "회원 전용 자료", f"<p>{PRIVATE_MARKER} 회원 게시판 글</p>",
        2021, files=[ref("f7", "/uploadfolder/members/roster.pdf")],
    ),
    post("4001", "40", "매핑되지 않은 게시판의 글", "<p>보류</p>", 2024),
    post("1007", "10", "중복 ID 첫째", "<p>첫째</p>", 2024),
    post("1007", "10", "중복 ID 둘째", "<p>둘째</p>", 2025),
]  # fmt: skip

MANIFEST = {
    "format": "sample_json",
    "note": "합성 데이터. 실제 카야 스키마가 아니다.",
    "source_system": "kaya",
    "extracted_at": "2026-01-02T09:00:00+09:00",
    "legacy_hosts": ["legacy.example.invalid"],
    "counts": {"boards": len(BOARDS), "posts": len(POSTS), "files": len(FILES)},
    "deleted": {"post": []},
}

MAPPING = {
    "note": "샘플용 승인 매핑. slug 는 신규 사이트에 미리 있어야 한다.",
    "boards": {"10": {"slug": "sample-notice"}, "20": {"slug": "sample-video"}, "30": {"slug": "sample-members"}},
}


def _exception(entity: str, legacy_id: str, code: str, reason: str) -> dict[str, str]:
    return {"entity_type": entity, "legacy_id": legacy_id, "code": code, "reason": reason,
            "approved_by": "[샘플] 인수 담당자"}  # fmt: skip


EXCEPTIONS = {
    "exceptions": [
        _exception("board", "40", "unmapped_board", "샘플: 대상 게시판 결정 전"),
        _exception("post", "1004", "file_missing", "샘플: 원본 분실"),
        _exception("post", "1005", "file_checksum_mismatch", "샘플: 재추출 대기"),
        _exception("post", "1006", "file_rejected", "샘플: 실행 파일은 옮기지 않음"),
        _exception("post", "1007", "duplicate_legacy_id", "샘플: 원본 확인 대기"),
    ]
}


def build(root: Path = ROOT) -> None:
    for path, data in FILES.items():
        target = root / "files" / path.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for name, value in (
        ("manifest.json", MANIFEST),
        ("boards.json", BOARDS),
        ("posts.json", POSTS),
        ("mapping.json", MAPPING),
        ("exceptions.json", EXCEPTIONS),
    ):
        text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
        (root / name).write_bytes(text.encode("utf-8"))


if __name__ == "__main__":
    build()
    print(f"built: {ROOT}")
