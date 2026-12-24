"""P10 이관 파이프라인. 실제 서비스·공개 API 를 통과시켜 확인한다."""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.boards import services as boards_service
from apps.boards.models import Board, Post, PostRevision, Sermon
from apps.boards.selectors import public_posts
from apps.legacy.models import LegacyIdMap, MigrationError, MigrationRun
from apps.media.models import MediaAsset
from apps.media.services import public_url
from apps.seo.resolve import resolve_path
from ych_migration import pipeline
from ych_migration.adapters import LegacyFileRef, get_adapter

from .conftest import SAMPLE, tree_hash

pytestmark = pytest.mark.django_db

PRIVATE_MARKER = "비공개본문표식-7Q2X"
IMPORTED = {"1001", "1002", "1003", "1004", "1005", "1006", "1008", "2001", "2002", "3001"}


def run_import(source: Path, reports: Path, name: str = "import") -> pipeline.Outcome:
    return pipeline.import_(
        get_adapter("sample_json", source), mapping_path=source / "mapping.json", report_dir=reports / name
    )


def run_verify(source: Path, reports: Path, name: str = "verify") -> pipeline.Outcome:
    return pipeline.verify(
        get_adapter("sample_json", source),
        mapping_path=source / "mapping.json",
        exceptions_path=source / "exceptions.json",
        report_dir=reports / name,
    )


def post_of(legacy_id: str) -> Post:
    row = LegacyIdMap.objects.get(source_system="kaya", entity_type="post", legacy_id=legacy_id)
    return Post.objects.get(pk=int(row.target_id))


def asset_of(file_id: str) -> MediaAsset:
    row = LegacyIdMap.objects.get(source_system="kaya", entity_type="asset", legacy_id=file_id)
    return MediaAsset.objects.get(pk=row.target_id)


def stored_files() -> list[str]:
    root = Path(default_storage.location)
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def snapshot() -> tuple[Any, ...]:
    models = (Post, PostRevision, MediaAsset, LegacyIdMap, AuditLog)
    return (*(m.objects.count() for m in models), stored_files())


def codes(outcome: pipeline.Outcome, severity: str = "error") -> set[tuple[str, str]]:
    return {(i.legacy_id, i.code) for i in outcome.issues if i.severity == severity}


def body_of(post: Post) -> str:
    revision = post.published_revision or post.revisions.first()
    assert revision is not None
    return revision.body


def test_inspect_inventory(tmp_path: Path) -> None:
    outcome = pipeline.inspect(get_adapter("sample_json", SAMPLE), report_dir=tmp_path / "r")
    data = json.loads((tmp_path / "r" / "inventory.json").read_text(encoding="utf-8"))
    assert data["summary"]["posts"] == 13
    assert data["summary"]["boards"] == 4
    assert data["summary"]["attachments"] == 7
    assert data["summary"]["missing_files"] == 1
    assert data["summary"]["attachment_bytes"] == sum(p.stat().st_size for p in (SAMPLE / "files").rglob("*.*"))
    assert data["duplicate_ids"] == ["1007"]
    assert data["date_range"]["from"].startswith("2019-") and data["date_range"]["to"].startswith("2025-")
    members = next(row for row in data["boards"] if row["legacy_id"] == "30")
    assert (members["public"], members["private"]) == (0, 1)
    assert (tmp_path / "r" / "inventory.md").is_file()
    assert outcome.run.mode == "inspect" and outcome.run.status == "succeeded"


def test_dry_run_writes_nothing(boards: dict[str, Board], tmp_path: Path) -> None:
    before = snapshot()
    outcome = pipeline.dry_run(
        get_adapter("sample_json", SAMPLE), mapping_path=SAMPLE / "mapping.json", report_dir=tmp_path / "r"
    )
    assert snapshot() == before
    assert outcome.run.stats["posts"] == {"create": 10, "update": 0, "skip": 0, "conflict": 0, "delete": 0}
    assert outcome.run.stats["files_to_store"] == 4
    assert ("40", "unmapped_board") in codes(outcome)
    assert MigrationError.objects.filter(run=outcome.run, code="unmapped_board").count() == 1


def test_import_preserves_fields_and_privacy(boards: dict[str, Board], tmp_path: Path) -> None:
    before = tree_hash(SAMPLE)
    outcome = run_import(SAMPLE, tmp_path)
    assert outcome.run.status == "succeeded"
    assert outcome.run.stats["posts"]["create"] == 10 and outcome.run.stats["posts"]["failed"] == 0
    assert set(LegacyIdMap.objects.filter(entity_type="post").values_list("legacy_id", flat=True)) == IMPORTED
    assert Post.objects.count() == 10

    first = post_of("1001")
    created = datetime.fromisoformat("2019-03-11T10:30:00+09:00")
    assert first.created_at == created and first.published_at == created
    assert (first.author, first.author_display, first.view_count, first.pinned) == (None, "샘플 작성자", 120, True)
    assert first.status == "published"

    for legacy_id in ("1008", "3001"):
        private = post_of(legacy_id)
        assert private.status == "draft" and private.published_revision is None
        assert not public_posts().filter(pk=private.pk).exists()
        assert resolve_path(f"/board/{legacy_id}", record_hit=False) == {"kind": "not_found"}
    secret = asset_of("f7")
    assert secret.visibility == "private"
    assert APIClient().get(public_url(secret)).status_code == 404
    boards["sample-members"].refresh_from_db()
    assert boards["sample-members"].access == "restricted"

    assert resolve_path("/board/1001", record_hit=False) == {
        "kind": "redirect", "location": f"/sample/notice/{first.pk}", "status": 301,
    }  # fmt: skip

    # 본문 링크 변환 + 실제 공개 다운로드
    image, document = asset_of("f1"), asset_of("f2")
    body = body_of(first)
    assert public_url(image) in body and public_url(document) in body and "/uploadfolder/" not in body
    response = APIClient().get(public_url(image))
    assert response.status_code == 200
    assert b"".join(response.streaming_content) == (SAMPLE / "files/uploadfolder/2019/photo-a.jpg").read_bytes()  # type: ignore[attr-defined]

    scripted = body_of(post_of("1002"))
    assert "행사 안내" in scripted
    assert not any(bad in scripted for bad in ("<script", "alert", "onclick", "onerror"))

    sermon = Sermon.objects.get(post=post_of("2001"))
    assert sermon.external_video_id == "aaaaaaaaaaa"
    assert Sermon.objects.get(post=post_of("2002")).external_video_id == "bbbbbbbbbbb"

    errors = codes(outcome)
    assert {("40", "unmapped_board"), ("1004", "file_missing"), ("1005", "file_checksum_mismatch"),
            ("1006", "file_rejected"), ("1007", "duplicate_legacy_id")} == errors  # fmt: skip
    assert ("1003", "temp_path_reference") in codes(outcome, "warning")
    assert not LegacyIdMap.objects.filter(entity_type="asset", legacy_id__in=["f4", "f5", "f6"]).exists()
    assert MediaAsset.objects.count() == 4
    for legacy_id in ("1004", "1005", "1006"):
        assert not post_of(legacy_id).published_revision.attachments.exists()  # type: ignore[union-attr]
    assert "/uploadfolder/" not in body_of(post_of("1004"))

    originals = tmp_path / "import" / "originals"
    assert "onclick" in (originals / "1002.html").read_text(encoding="utf-8")
    assert not (originals / "3001.html").exists()
    assert tree_hash(SAMPLE) == before


def test_reimport_is_idempotent(boards: dict[str, Board], tmp_path: Path) -> None:
    run_import(SAMPLE, tmp_path)
    before = snapshot()
    again = run_import(SAMPLE, tmp_path, "again")
    assert snapshot() == before
    assert again.run.stats["posts"] == {"create": 0, "update": 0, "skip": 10, "conflict": 0, "delete": 0, "failed": 0}
    assert again.run.stats["files"] == {"create": 0, "reuse": 0, "failed": 0}
    # 파일 오류는 건너뛴 글에 대해서도 매번 보고한다.
    assert ("1004", "file_missing") in codes(again)


def _change_title(rows: list[dict[str, Any]]) -> None:
    next(r for r in rows if r["id"] == "1002")["title"] = "[샘플] 바뀐 제목"


def test_changed_record_updates_only_that_post(
    boards: dict[str, Board], bundle: Path, tmp_path: Path, edit_json: Callable[..., None]
) -> None:
    run_import(bundle, tmp_path)
    revisions, assets = PostRevision.objects.count(), MediaAsset.objects.count()
    edit_json("posts.json", _change_title)
    outcome = run_import(bundle, tmp_path, "second")
    assert outcome.run.stats["posts"]["update"] == 1 and outcome.run.stats["posts"]["skip"] == 9
    assert post_of("1002").published_revision.title == "[샘플] 바뀐 제목"  # type: ignore[union-attr]
    assert (PostRevision.objects.count(), MediaAsset.objects.count()) == (revisions + 1, assets)
    assert run_verify(bundle, tmp_path).error_count == 0


@pytest.mark.parametrize("use_helper", [True, False])
def test_local_edit_is_not_overwritten(
    boards: dict[str, Board], bundle: Path, tmp_path: Path, edit_json: Callable[..., None],
    make_editor: Callable[[], Any], use_helper: bool,
) -> None:  # fmt: skip
    run_import(bundle, tmp_path)
    post = post_of("1002")
    # 표시 함수를 부른 경우와, 부르지 않았지만 사람의 감사 기록이 있는 경우 모두 보호한다.
    boards_service.save_post_draft(
        post, title="신규 사이트에서 고침", body="<p>새 내용</p>", actor=None if use_helper else make_editor()
    )
    if use_helper:
        assert pipeline.mark_locally_modified(post) == 1
    boards_service.publish_post(post, actor=None)
    edit_json("posts.json", _change_title)
    outcome = run_import(bundle, tmp_path, "second")
    assert outcome.run.stats["posts"]["conflict"] == 1 and outcome.run.stats["posts"]["update"] == 0
    assert ("1002", "conflict_local_edit") in codes(outcome, "warning")
    post.refresh_from_db()
    assert post.published_revision.title == "신규 사이트에서 고침"  # type: ignore[union-attr]


@pytest.fixture
def make_editor(django_user_model: Any) -> Callable[[], Any]:
    return lambda: django_user_model.objects.create_user(username="editor", display_name="편집자")


def test_source_deletion_unpublishes(
    boards: dict[str, Board], bundle: Path, tmp_path: Path, edit_json: Callable[..., None]
) -> None:
    run_import(bundle, tmp_path)
    pk = post_of("1001").pk
    edit_json("manifest.json", lambda m: m["deleted"].update(post=["1001"]))
    outcome = run_import(bundle, tmp_path, "second")
    assert outcome.run.stats["posts"]["delete"] == 1
    post = Post.objects.get(pk=pk)
    assert post.deleted_at is not None and post.status == "hidden"
    assert not public_posts().filter(pk=pk).exists()
    assert resolve_path("/board/1001", record_hit=False) == {"kind": "not_found"}
    assert APIClient().get(public_url(asset_of("f1"))).status_code == 404
    assert run_import(bundle, tmp_path, "third").run.stats["posts"]["delete"] == 0
    assert run_verify(bundle, tmp_path).error_count == 0


def test_verify_passes_with_approved_exceptions(boards: dict[str, Board], tmp_path: Path) -> None:
    run_import(SAMPLE, tmp_path)
    outcome = run_verify(SAMPLE, tmp_path)
    assert outcome.error_count == 0, codes(outcome)
    data = json.loads((tmp_path / "verify" / "reconciliation.json").read_text(encoding="utf-8"))
    assert data["summary"]["approved_exceptions"] == 5
    assert data["summary"]["checked"]["posts"] == 10 and data["summary"]["checked"]["files"] == 4
    notice = next(r for r in data["boards"] if r["legacy_id"] == "10")
    assert (notice["imported_public"], notice["imported_private"], notice["excluded"]) == (6, 1, 2)

    without = pipeline.verify(
        get_adapter("sample_json", SAMPLE), mapping_path=SAMPLE / "mapping.json",
        exceptions_path=tmp_path / "none.json", report_dir=tmp_path / "no-exceptions",
    )  # fmt: skip
    assert without.error_count == 5


def test_verify_detects_deleted_target(boards: dict[str, Board], tmp_path: Path) -> None:
    run_import(SAMPLE, tmp_path)
    boards_service.soft_delete_post(post_of("1002"), actor=None)
    assert ("1002", "missing_target") in codes(run_verify(SAMPLE, tmp_path))


def test_verify_detects_corrupted_file_and_exposed_post(boards: dict[str, Board], tmp_path: Path) -> None:
    run_import(SAMPLE, tmp_path)
    Path(default_storage.path(asset_of("f2").storage_key)).write_bytes(b"%PDF-broken")
    boards_service.publish_post(post_of("1008"), actor=None)
    errors = codes(run_verify(SAMPLE, tmp_path))
    assert ("f2", "stored_file_corrupted") in errors
    assert ("1008", "private_exposed") in errors


def test_reports_contain_no_private_body(boards: dict[str, Board], tmp_path: Path) -> None:
    adapter = get_adapter("sample_json", SAMPLE)
    pipeline.inspect(adapter, report_dir=tmp_path / "out" / "inspect")
    pipeline.dry_run(adapter, mapping_path=SAMPLE / "mapping.json", report_dir=tmp_path / "out" / "dry")
    run_import(SAMPLE, tmp_path / "out")
    run_verify(SAMPLE, tmp_path / "out")
    files = [p for p in (tmp_path / "out").rglob("*") if p.is_file()]
    assert files
    assert not [p for p in files if PRIVATE_MARKER in p.read_text(encoding="utf-8")]
    assert not MigrationError.objects.filter(message__contains=PRIVATE_MARKER).exists()


def test_failing_post_rolls_back_alone(boards: dict[str, Board], tmp_path: Path, monkeypatch: Any) -> None:
    real = boards_service.publish_post

    def flaky(post: Post, **kwargs: Any) -> Post:
        if post.revisions.filter(title="[샘플] 스크립트가 섞인 본문").exists():
            raise RuntimeError(PRIVATE_MARKER)
        return real(post, **kwargs)

    monkeypatch.setattr(boards_service, "publish_post", flaky)
    outcome = run_import(SAMPLE, tmp_path)
    assert outcome.run.status == "succeeded" and outcome.run.stats["posts"]["failed"] == 1
    assert Post.objects.count() == 9
    error = MigrationError.objects.get(run=outcome.run, code="post_import_failed")
    assert error.legacy_id == "1002" and PRIVATE_MARKER not in error.message


def test_adapter_does_not_read_outside_bundle(bundle: Path) -> None:
    adapter = get_adapter("sample_json", bundle)
    assert adapter.open_file(LegacyFileRef(original_path="/../manifest.json", original_name="m.json")) is None


def test_commands(boards: dict[str, Board], tmp_path: Path, settings: Any) -> None:
    source = str(SAMPLE)
    with pytest.raises(CommandError, match="--confirm"):
        call_command("legacy_import", source=source, report_dir=str(tmp_path / "a"), stdout=io.StringIO())
    settings.ENVIRONMENT = "prod"
    with pytest.raises(CommandError, match="--i-have-approval"):
        call_command("legacy_import", "--confirm", source=source, stdout=io.StringIO())
    assert not MigrationRun.objects.exists() and not Post.objects.exists()
    settings.ENVIRONMENT = "dev"
    for name in ("legacy_inspect", "legacy_dryrun"):
        call_command(name, source=source, report_dir=str(tmp_path / name), stdout=io.StringIO())
    with pytest.raises(CommandError, match="미해결 오류"):
        call_command("legacy_verify", source=source, report_dir=str(tmp_path / "v0"), stdout=io.StringIO())
    call_command("legacy_import", "--confirm", source=source, report_dir=str(tmp_path / "i"), stdout=io.StringIO())
    call_command("legacy_verify", source=source, report_dir=str(tmp_path / "v1"), stdout=io.StringIO())
    with pytest.raises(CommandError, match="원본 폴더 밖"):
        call_command("legacy_inspect", source=source, report_dir=str(SAMPLE / "out"), stdout=io.StringIO())
    assert not (SAMPLE / "out").exists()
