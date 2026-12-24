"""블록 검증·정제·게시판 hydrate."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.utils import timezone

from apps.boards.models import Board, Post, PostRevision
from apps.cms.blocks import BLOCK_TYPES, block_plain_text, validate_block
from apps.seo.services import set_primary_route

from .helpers import ADMIN, PUBLIC, asset, create, publish_new, save, text

pytestmark = pytest.mark.django_db


@pytest.fixture
def boss(client_for: Any, editor_publisher: Any) -> Any:
    return client_for(editor_publisher)


def _button(href: str) -> dict[str, Any]:
    return {"type": "button", "config": {"items": [{"label": "a", "href": href, "style": "link"}], "align": "left"}}


def test_invalid_blocks_are_rejected(boss: Any) -> None:
    page_id = create(boss, "bad")["id"]
    deleted = asset(9, deleted_at=timezone.now())
    nested = {"type": "columns", "config": {"gap": "md", "columns": [{"blocks": []}]}}
    bad: list[Any] = [
        {"type": "script", "config": {}},
        {"type": "text", "config": {"html": "", "align": "left", "onclick": "x"}},
        _button("javascript:alert(1)"),
        _button("//evil.example"),
        _button("/\\evil.example"),
        _button("/\t/evil.example"),
        {"type": "image", "config": {"asset_id": str(uuid.uuid4()), "ratio": "auto", "width": "full"}},
        {"type": "image", "config": {"asset_id": str(deleted.id), "ratio": "auto", "width": "full"}},
        {"type": "video", "config": {"provider": "youtube", "video_id": "abcdefghij\n"}},
        {"type": "map", "config": {"address": "a", "map_url": "http://x.example"}},
        {"type": "board_latest", "config": {"board_id": 999, "count": 3, "style": "list"}},
        {"type": "columns", "config": {"gap": "md", "columns": [{"blocks": [nested]}]}},
        {"type": "columns", "config": {"gap": "md", "columns": [{"blocks": [_button("javascript:1")]}]}},
        {"type": "text", "config": {"html": "a\u0000b", "align": "left"}},
        {"type": "spacer"},
        "junk",
    ]
    for block in bad:
        response = save(boss, page_id, [text("ok"), block])
        assert response.status_code == 400, block
        assert list(response.json()["error"]["fields"]["blocks"]) == ["1"], block


def test_text_is_sanitized_including_columns(boss: Any) -> None:
    page_id = create(boss, "xss")["id"]
    dirty = '<p onclick="x()">안녕<script>alert(1)</script><a href="javascript:1">l</a></p>'
    columns = {"type": "columns", "config": {"gap": "sm", "columns": [{"blocks": [text(dirty)]}]}}
    response = save(boss, page_id, [text(dirty), columns])
    assert response.status_code == 200, response.json()
    stored = str(response.json()["editing"]["blocks"])
    assert "script" not in stored and "onclick" not in stored and "안녕" in stored


def test_registry_and_plain_text(boss: Any) -> None:
    listed = boss.get(f"{ADMIN}/block-types").json()
    assert len(listed) == len(BLOCK_TYPES) == 14
    assert all(item["schema"]["additionalProperties"] is False for item in listed)
    assert block_plain_text("text", {"heading": "제목", "html": "<p>가</p><p>나 &amp; 다</p>"}) == "제목 가 나 & 다"
    assert validate_block("spacer", {"size": "sm"}) == {"size": "sm"}


def _board(slug: str, access: str) -> Board:
    # 게시판·게시글 API 는 boards 앱 담당이라 ORM 으로 직접 만든다(hydrate 확인용에 한함).
    board = Board.objects.create(slug=slug, name=slug, access=access)
    set_primary_route(board, f"/b/{slug}")
    post = Post.objects.create(board=board)
    revision = PostRevision.objects.create(post=post, version=1, title=f"{slug}-글", frozen_at=timezone.now())
    post.published_revision, post.status, post.published_at = revision, "published", timezone.now()
    post.save()
    draft = Post.objects.create(board=board)
    PostRevision.objects.create(post=draft, version=1, title=f"{slug}-초안")
    return board


def test_board_blocks_never_expose_restricted_posts(boss: Any, anon: Any) -> None:
    open_board, closed = _board("open", "public"), _board("closed", "restricted")
    blocks = []
    for board in (open_board, closed):
        blocks.append({"type": "board_latest", "config": {"board_id": board.pk, "count": 5, "style": "list"}})
        blocks.append({"type": "gallery", "config": {"source": "board", "board_id": board.pk, "columns": 3}})
    page_id = publish_new(boss, "boards", blocks)
    for data in (anon.get(f"{PUBLIC}/pages/boards").json(), boss.get(f"{ADMIN}/pages/{page_id}/preview").json()):
        results = [b["data"] for b in data["blocks"]]
        for shown in results[:2]:
            assert [p["title"] for p in shown["posts"]] == ["open-글"]
            assert shown["board"] == {"slug": "open", "name": "open", "path": "/b/open"}
        for hidden in results[2:]:
            assert hidden["posts"] == [] and hidden["board"] is None
