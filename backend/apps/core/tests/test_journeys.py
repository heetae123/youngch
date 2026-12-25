"""사용자 여정 통합 테스트. 게시 상태를 ORM 으로 주입하지 않고 HTTP API 만으로 만든다.

예외: 구형 ID 매핑(LegacyIdMap)은 만드는 API 가 없어 ORM 으로 넣는다.
"""

from __future__ import annotations

import io
from collections.abc import Callable
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.legacy.models import LegacyIdMap
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

A = "/api/v1/admin"
P = "/api/v1/public"

ClientFor = Callable[..., APIClient]


@pytest.fixture
def chief(client_for: ClientFor, editor_publisher: User) -> APIClient:
    return client_for(editor_publisher)


@pytest.fixture
def root(client_for: ClientFor, sysadmin: User) -> APIClient:
    return client_for(sysadmin)


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, (response.status_code, response.content[:500])
    return response.json() if response.content and response["Content-Type"].startswith("application/json") else None


def image_bytes(fmt: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 6), (10, 20, 30)).save(buffer, format=fmt)
    return buffer.getvalue()


def upload(client: APIClient, name: str) -> dict[str, Any]:
    fmt, mime = ("PDF", "application/pdf") if name.endswith(".pdf") else ("PNG", "image/png")
    file = SimpleUploadedFile(name, image_bytes(fmt), content_type=mime)
    return ok(client.post(f"{A}/media", {"file": file}, format="multipart"), 201)


def make_board(client: APIClient, slug: str, access: str = "public") -> dict[str, Any]:
    body = {"slug": slug, "name": slug, "type": "general", "path": f"/news/{slug}", "access": access}
    return ok(client.post(f"{A}/boards", body), 201)


def lock(client: APIClient, kind: str, pk: int) -> int:
    return ok(client.get(f"{A}/{kind}/{pk}"))["lock_version"]


def act(client: APIClient, kind: str, pk: int, action: str) -> Any:
    return client.post(f"{A}/{kind}/{pk}/{action}", {"lock_version": lock(client, kind, pk)})


def new_post(client: APIClient, board: dict[str, Any], title: str, **extra: Any) -> int:
    return ok(client.post(f"{A}/posts", {"board_id": board["id"], "title": title, **extra}), 201)["id"]


def sitemap_paths(client: APIClient) -> set[str]:
    return {item["path"] for item in ok(client.get(f"{P}/sitemap"))["urls"]}


def search_paths(client: APIClient, q: str) -> set[str]:
    return {item["path"] for item in ok(client.get(f"{P}/search", {"q": q}))["results"]}


def resolve(client: APIClient, path: str) -> dict[str, Any]:
    return ok(client.get(f"{P}/resolve", {"path": path}))


def file_status(client: APIClient, *assets: dict[str, Any]) -> list[int]:
    return [client.get(asset["url"]).status_code for asset in assets]


def test_post_with_attachments_from_draft_to_replacement(chief: APIClient, anon: APIClient) -> None:
    board = make_board(chief, "notice")
    cover, document = upload(chief, "cover.png"), upload(chief, "guide.pdf")
    post_id = new_post(
        chief,
        board,
        "첫 공지",
        body="<p>본문</p>",
        attachments=[{"asset_id": cover["id"], "role": "cover"}, {"asset_id": document["id"], "role": "file"}],
    )
    url = f"{P}/boards/notice/posts/{post_id}"
    assert anon.get(url).status_code == 404
    assert file_status(anon, cover, document) == [404, 404]

    ok(act(chief, "posts", post_id, "publish"))
    listed = ok(anon.get(f"{P}/boards/notice/posts"))["results"]
    assert [(p["id"], p["cover"]["id"]) for p in listed] == [(post_id, cover["id"])]
    assert [f["id"] for f in ok(anon.get(url))["files"]] == [document["id"]]
    downloaded = anon.get(document["url"])
    assert (downloaded.status_code, downloaded["Content-Type"]) == (200, "application/pdf")
    assert b"".join(downloaded.streaming_content).startswith(b"%PDF")
    assert anon.get(cover["url"])["Content-Type"] == "image/png"

    replacement = upload(chief, "guide-v2.pdf")
    draft = {
        "title": "고친 공지",
        "body": "<p>새 본문</p>",
        "attachments": [{"asset_id": replacement["id"], "role": "file"}],
        "lock_version": lock(chief, "posts", post_id),
    }
    ok(chief.put(f"{A}/posts/{post_id}/draft", draft))
    assert ok(anon.get(url))["title"] == "첫 공지"
    assert file_status(anon, cover, document, replacement) == [200, 200, 404]

    ok(act(chief, "posts", post_id, "publish"))
    assert ok(anon.get(url))["title"] == "고친 공지"
    assert file_status(anon, cover, document, replacement) == [404, 404, 200]


def test_page_publish_and_unpublish_across_public_surfaces(chief: APIClient, anon: APIClient) -> None:
    open_board = make_board(chief, "news")
    closed_board = make_board(chief, "inner", access="restricted")
    ok(act(chief, "posts", new_post(chief, open_board, "공개 소식"), "publish"))
    ok(act(chief, "posts", new_post(chief, closed_board, "내부 소식"), "publish"))
    photo = upload(chief, "hall.png")

    page = ok(chief.post(f"{A}/pages", {"title": "안내", "slug": "guide", "path": "/about/guide"}), 201)
    blocks = [
        {"type": "text", "config": {"html": "<p>예배당안내문구</p>", "align": "left"}},
        {"type": "image", "config": {"asset_id": photo["id"], "ratio": "auto", "width": "content"}},
        {"type": "board_latest", "config": {"board_id": open_board["id"], "count": 5, "style": "list"}},
        {"type": "board_latest", "config": {"board_id": closed_board["id"], "count": 5, "style": "list"}},
    ]
    draft = {"title": "안내", "blocks": blocks, "lock_version": page["lock_version"]}
    ok(chief.put(f"{A}/pages/{page['id']}/draft", draft))
    public_url = f"{P}/pages/guide"
    assert anon.get(public_url).status_code == 404
    assert file_status(anon, photo) == [404]
    assert resolve(anon, "/about/guide")["kind"] == "not_found"

    ok(act(chief, "pages", page["id"], "publish"))
    text, image, latest, hidden = ok(anon.get(public_url))["blocks"]
    assert "예배당안내문구" in text["config"]["html"]
    assert image["data"]["assets"][photo["id"]]["url"] == photo["url"]
    assert [p["title"] for p in latest["data"]["posts"]] == ["공개 소식"]
    assert not hidden["data"].get("posts")
    assert "내부 소식" not in anon.get(public_url).content.decode()
    assert file_status(anon, photo) == [200]
    assert resolve(anon, "/about/guide")["kind"] == "page"
    assert "/about/guide" in sitemap_paths(anon)
    assert search_paths(anon, "예배당안내문구") == {"/about/guide"}

    ok(act(chief, "pages", page["id"], "unpublish"))
    assert anon.get(public_url).status_code == 404
    assert file_status(anon, photo) == [404]
    assert resolve(anon, "/about/guide")["kind"] == "not_found"
    assert "/about/guide" not in sitemap_paths(anon)
    assert search_paths(anon, "예배당안내문구") == set()


def test_route_change_and_legacy_address(chief: APIClient, anon: APIClient) -> None:
    page = ok(chief.post(f"{A}/pages", {"title": "연혁", "slug": "history", "path": "/about/history"}), 201)
    draft = {"title": "연혁", "blocks": [], "lock_version": page["lock_version"]}
    ok(chief.put(f"{A}/pages/{page['id']}/draft", draft))
    ok(act(chief, "pages", page["id"], "publish"))
    ok(chief.put(f"{A}/routes/target/page/{page['id']}", {"path": "/church/history"}))
    assert resolve(anon, "/about/history") == {"kind": "redirect", "location": "/church/history", "status": 301}
    assert resolve(anon, "/church/history")["kind"] == "page"

    board = make_board(chief, "notice")
    post_id = new_post(chief, board, "옮겨온 글")
    ok(act(chief, "posts", post_id, "publish"))
    LegacyIdMap.objects.create(
        source_system="kaya", entity_type="post", legacy_id="4321", target_type="post", target_id=str(post_id)
    )
    canonical = f"/news/notice/{post_id}"
    assert resolve(anon, "/board/4321") == {"kind": "redirect", "location": canonical, "status": 301}
    assert resolve(anon, canonical)["kind"] == "post"


def test_restricted_board_visibility_flip(chief: APIClient, root: APIClient, anon: APIClient) -> None:
    board = make_board(chief, "members", access="restricted")
    handout = upload(chief, "handout.pdf")
    post_id = new_post(chief, board, "교우소식특별", attachments=[{"asset_id": handout["id"], "role": "file"}])
    ok(act(chief, "posts", post_id, "publish"))
    path = f"/news/members/{post_id}"

    def assert_hidden() -> None:
        assert anon.get(f"{P}/boards/members/posts/{post_id}").status_code == 404
        assert anon.get(f"{P}/boards/members/posts").status_code == 404
        assert search_paths(anon, "교우소식특별") == set()
        assert not {path, "/news/members"} & sitemap_paths(anon)
        assert file_status(anon, handout) == [404]

    assert_hidden()
    ok(root.patch(f"{A}/boards/{board['id']}", {"access": "public"}))
    assert ok(anon.get(f"{P}/boards/members/posts/{post_id}"))["title"] == "교우소식특별"
    assert [p["id"] for p in ok(anon.get(f"{P}/boards/members/posts"))["results"]] == [post_id]
    assert search_paths(anon, "교우소식특별") == {path}
    assert {path, "/news/members"} <= sitemap_paths(anon)
    assert file_status(anon, handout) == [200]
    ok(root.patch(f"{A}/boards/{board['id']}", {"access": "restricted"}))
    assert_hidden()


def test_delegated_editor_abuse_cases(chief: APIClient, root: APIClient) -> None:
    board = make_board(chief, "youth")
    others_post = new_post(chief, board, "남의 글")
    others_file = upload(chief, "others.png")

    role = {
        "code": "youth-own",
        "name": "청년부 작성",
        "capabilities": [],
        "board_permissions": [{"board_id": board["id"], "action": "post.edit", "scope": "own"}],
    }
    ok(root.post(f"{A}/roles", role), 201)
    account = {"username": "youth", "password": PASSWORD, "display_name": "청년", "role_codes": ["youth-own"]}
    user_id = ok(root.post(f"{A}/users", account), 201)["id"]
    editor = APIClient()
    ok(editor.post(f"{A}/auth/login", {"username": "youth", "password": PASSWORD}))
    # 남이 정해 준 비밀번호로는 아무것도 할 수 없다. 먼저 바꾼다.
    assert editor.get(f"{A}/posts").status_code == 403
    ok(editor.post(f"{A}/auth/password", {"old_password": PASSWORD, "new_password": f"{PASSWORD}-mine"}), 204)

    mine = new_post(editor, board, "내 글")
    # 역할 분리: 작성자는 자기 글을 게시할 수 없다.
    assert act(editor, "posts", mine, "publish").status_code == 403
    # 남의 글
    stolen = {"title": "바꿔치기", "body": "", "lock_version": 0}
    assert editor.put(f"{A}/posts/{others_post}/draft", stolen).status_code == 403
    # 볼 수 없는 남의 파일
    smuggle = {
        "title": "내 글",
        "body": "",
        "attachments": [{"asset_id": others_file["id"], "role": "file"}],
        "lock_version": lock(editor, "posts", mine),
    }
    ok(editor.put(f"{A}/posts/{mine}/draft", smuggle), 400)
    # 낡은 lock_version 으로 게시 재전송
    stale = lock(chief, "posts", mine)
    ok(chief.post(f"{A}/posts/{mine}/publish", {"lock_version": stale}))
    assert chief.post(f"{A}/posts/{mine}/publish", {"lock_version": stale}).status_code == 409

    # 시간축: 역할 회수·비활성화는 다음 요청부터 적용된다.
    ok(root.patch(f"{A}/users/{user_id}", {"role_codes": []}))
    assert editor.get(f"{A}/posts/{mine}").status_code == 403
    ok(root.patch(f"{A}/users/{user_id}", {"is_active": False}))
    assert editor.get(f"{A}/auth/me").status_code in (401, 403)
    assert editor.get(f"{A}/boards").status_code in (401, 403)


def test_restricted_page_notice_shows_published_title_only(chief: APIClient, anon: APIClient) -> None:
    """제한 페이지의 "준비 중" 안내에는 게시된 제목만 나간다. 게시 뒤 바꾼 관리용 이름·초안 제목은 새지 않는다."""
    body = {"title": "요람", "slug": "directory", "path": "/about/directory", "access": "restricted"}
    page = ok(chief.post(f"{A}/pages", body), 201)
    draft = {"title": "온라인요람", "blocks": [], "lock_version": page["lock_version"]}
    ok(chief.put(f"{A}/pages/{page['id']}/draft", draft))
    assert resolve(anon, "/about/directory")["kind"] == "not_found"

    ok(act(chief, "pages", page["id"], "publish"))
    assert resolve(anon, "/about/directory") == {"kind": "restricted", "title": "온라인요람"}

    # 게시 뒤 새 초안의 제목(아직 게시 안 함)은 방문자 안내에 나타나지 않는다.
    draft = {"title": "내부 메모: 명단 검수 전", "blocks": [], "lock_version": lock(chief, "pages", page["id"])}
    ok(chief.put(f"{A}/pages/{page['id']}/draft", draft))
    assert resolve(anon, "/about/directory") == {"kind": "restricted", "title": "온라인요람"}
    assert anon.get(f"{P}/pages/directory").status_code == 404
