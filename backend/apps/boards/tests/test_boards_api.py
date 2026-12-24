"""게시판 엔진 API 여정·음성 케이스. 게시 상태는 항상 실제 API 흐름으로 만든다."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.boards.models import BoardPermission, Post, PostRevision, Sermon
from apps.boards.youtube import extract_video_id
from apps.cms.models import Menu
from apps.media.models import MediaAsset
from apps.media.services import is_publicly_reachable

pytestmark = pytest.mark.django_db

ADMIN = "/api/v1/admin"
PUBLIC = "/api/v1/public"
VID = "dQw4w9WgXcQ"


@pytest.fixture
def chief(client_for: Callable[..., APIClient], editor_publisher: User) -> APIClient:
    return client_for(editor_publisher)


def make_board(client: APIClient, slug: str = "notice", **extra: Any) -> dict[str, Any]:
    payload = {"slug": slug, "name": slug, "type": "general", "path": f"/news/{slug}", "access": "public", **extra}
    response = client.post(f"{ADMIN}/boards", payload)
    assert response.status_code == 201, response.json()
    return response.json()


def make_post(client: APIClient, board: dict[str, Any], title: str = "제목", **extra: Any) -> dict[str, Any]:
    response = client.post(f"{ADMIN}/posts", {"board_id": board["id"], "title": title, **extra})
    assert response.status_code == 201, response.json()
    return response.json()


def act(client: APIClient, post_id: int, action: str, **extra: Any) -> Any:
    """현재 lock_version 을 붙여 게시/게시취소/고정 등을 호출한다."""
    lock = Post.objects.get(pk=post_id).lock_version
    return client.post(f"{ADMIN}/posts/{post_id}/{action}", {"lock_version": lock, **extra})


def publish(client: APIClient, post_id: int, **extra: Any) -> dict[str, Any]:
    response = act(client, post_id, "publish", **extra)
    assert response.status_code == 200, response.json()
    return response.json()


def put_draft(client: APIClient, post_id: int, **data: Any) -> Any:
    lock = Post.objects.get(pk=post_id).lock_version
    return client.put(f"{ADMIN}/posts/{post_id}/draft", {"lock_version": lock, "title": "제목", "body": "", **data})


def asset(user: User, name: str = "a.jpg", kind: str = "image", **extra: Any) -> MediaAsset:
    return MediaAsset.objects.create(
        storage_key=f"t/{user.pk}/{name}",
        original_filename=name,
        mime="image/jpeg",
        size=10,
        sha256="0" * 64,
        kind=kind,
        created_by=user,
        **extra,
    )


def detail_url(slug: str, post_id: int) -> str:
    return f"{PUBLIC}/boards/{slug}/posts/{post_id}"


def listed(anon: APIClient, slug: str = "notice", query: str = "") -> list[dict[str, Any]]:
    response = anon.get(f"{PUBLIC}/boards/{slug}/posts{query}")
    assert response.status_code == 200, response.content
    return response.json()["results"]


def test_full_journey(chief: APIClient, anon: APIClient, editor_publisher: User) -> None:
    created = chief.post(
        f"{ADMIN}/boards", {"slug": "notice", "name": "공지", "type": "general", "path": "/news/notice"}
    )
    board = created.json()
    assert created.status_code == 201
    assert board["access"] == "restricted"
    assert anon.get(f"{PUBLIC}/boards/notice").status_code == 404

    assert chief.patch(f"{ADMIN}/boards/{board['id']}", {"access": "public"}).status_code == 200
    log = AuditLog.objects.get(action="board.access_changed")
    assert (log.summary["before"], log.summary["after"]) == ("restricted", "public")
    assert anon.get(f"{PUBLIC}/boards/notice").json()["settings"]["page_size"] == 20

    old_file, new_file = asset(editor_publisher, "old.pdf", "document"), asset(editor_publisher, "new.pdf", "document")
    post = make_post(chief, board, "첫 글", body="<p>본문1</p>", attachments=[{"asset_id": str(old_file.id)}])
    pid = post["id"]
    assert listed(anon) == []
    assert anon.get(detail_url("notice", pid)).status_code == 404
    assert not is_publicly_reachable(old_file)

    publish(chief, pid)
    seen = anon.get(detail_url("notice", pid)).json()
    assert seen["title"] == "첫 글"
    assert seen["path"] == f"/news/notice/{pid}"
    assert [f["filename"] for f in seen["files"]] == ["old.pdf"]
    assert seen["published_at"].endswith("+09:00")
    assert not {"lock_version", "status", "metadata", "editing", "author_id"} & set(seen)
    assert listed(anon)[0]["attachment_count"] == 1
    assert is_publicly_reachable(old_file)

    response = put_draft(chief, pid, title="둘째 판", body="<p>본문2</p>", attachments=[{"asset_id": str(new_file.id)}])
    assert response.status_code == 200, response.json()
    seen = anon.get(detail_url("notice", pid)).json()
    assert (seen["title"], seen["body"]) == ("첫 글", "<p>본문1</p>")
    assert [f["filename"] for f in seen["files"]] == ["old.pdf"]
    assert not is_publicly_reachable(new_file)

    publish(chief, pid)
    seen = anon.get(detail_url("notice", pid)).json()
    assert (seen["title"], [f["filename"] for f in seen["files"]]) == ("둘째 판", ["new.pdf"])
    first_published_at = seen["published_at"]

    # 열려 있는 초안이 있어도 복원이 되고, 그 초안은 그대로 남는다.
    assert put_draft(chief, pid, title="작성 중").status_code == 200
    v1 = PostRevision.objects.get(post_id=pid, version=1)
    before = (v1.title, v1.body, v1.frozen_at, v1.updated_at)
    restored = act(chief, pid, f"revisions/{v1.pk}/restore")
    assert restored.status_code == 200, restored.json()
    assert restored.json()["editing"]["title"] == "작성 중"
    assert restored.json()["editing"]["is_draft"] is True
    v1.refresh_from_db()
    assert (v1.title, v1.body, v1.frozen_at, v1.updated_at) == before
    seen = anon.get(detail_url("notice", pid)).json()
    assert (seen["title"], [f["filename"] for f in seen["files"]]) == ("첫 글", ["old.pdf"])
    assert seen["published_at"] == first_published_at
    revisions = chief.get(f"{ADMIN}/posts/{pid}/revisions").json()
    assert revisions[0]["restored_from_version"] == 1
    assert revisions[0]["is_published"] is True

    assert act(chief, pid, "unpublish").status_code == 200
    assert anon.get(detail_url("notice", pid)).status_code == 404
    assert listed(anon) == []
    publish(chief, pid)  # 남아 있던 초안 게시
    assert anon.get(detail_url("notice", pid)).json()["title"] == "작성 중"

    assert chief.delete(f"{ADMIN}/posts/{pid}").status_code == 204
    assert anon.get(detail_url("notice", pid)).status_code == 404
    assert listed(anon) == []
    assert act(chief, pid, "publish").json()["error"]["code"] == "post_deleted"
    assert [p["id"] for p in chief.get(f"{ADMIN}/posts?deleted=true").json()["results"]] == [pid]
    undeleted = chief.post(f"{ADMIN}/posts/{pid}/undelete")
    assert undeleted.json()["status"] == "hidden"
    assert anon.get(detail_url("notice", pid)).status_code == 404

    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"board.create", "post.create", "post.draft_saved", "post.publish", "post.unpublish"} <= actions
    assert {"post.restore", "post.delete", "post.undelete"} <= actions
    assert "본문1" not in str(list(AuditLog.objects.values_list("summary", flat=True)))


@pytest.mark.parametrize("change", [{"access": "restricted"}, {"status": "hidden"}, {"status": "archived"}])
def test_board_state_change_hides_published_posts(chief: APIClient, anon: APIClient, change: dict[str, str]) -> None:
    board = make_board(chief)
    pid = make_post(chief, board)["id"]
    publish(chief, pid)
    assert anon.get(detail_url("notice", pid)).status_code == 200
    assert anon.get(detail_url("notice", 10**30)).status_code == 404
    assert chief.patch(f"{ADMIN}/boards/{board['id']}", change).status_code == 200
    for url in (f"{PUBLIC}/boards/notice", f"{PUBLIC}/boards/notice/posts", detail_url("notice", pid)):
        response = anon.get(url)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"


def test_post_of_other_board_is_not_reachable_via_public_slug(chief: APIClient, anon: APIClient) -> None:
    make_board(chief, "open")
    hidden = make_board(chief, "secret", access="restricted")
    pid = make_post(chief, hidden)["id"]
    publish(chief, pid)
    assert anon.get(detail_url("open", pid)).status_code == 404
    assert anon.get(detail_url("secret", pid)).status_code == 404


def test_publish_requires_capability_and_lock(
    client_for: Callable[..., APIClient], chief: APIClient, manager: User
) -> None:
    board = make_board(chief)
    editor = client_for(manager)
    pid = make_post(editor, board)["id"]
    assert act(editor, pid, "publish").status_code == 403
    assert act(editor, pid, "pin", pinned=True).status_code == 403
    assert act(editor, pid, "unpublish").status_code == 403
    assert editor.post(f"{ADMIN}/posts/{pid}/undelete").status_code == 403

    assert chief.post(f"{ADMIN}/posts/{pid}/publish", {}).json()["error"]["code"] == "lock_version_required"
    lock = Post.objects.get(pk=pid).lock_version
    assert chief.post(f"{ADMIN}/posts/{pid}/publish", {"lock_version": lock}).status_code == 200
    replay = chief.post(f"{ADMIN}/posts/{pid}/publish", {"lock_version": lock})
    assert replay.status_code == 409
    assert replay.json()["error"]["current_lock_version"] == lock + 1
    assert act(chief, pid, "publish").json()["error"]["code"] == "nothing_to_publish"
    stale = chief.put(f"{ADMIN}/posts/{pid}/draft", {"lock_version": 0, "title": "x", "body": ""})
    assert stale.status_code == 409
    assert PostRevision.objects.filter(post_id=pid).count() == 1
    # 게시된 적 있는 글은 편집 권한만으로 지울 수 없다.
    assert editor.delete(f"{ADMIN}/posts/{pid}").status_code == 403


def test_discard_draft(chief: APIClient) -> None:
    pid = make_post(chief, make_board(chief))["id"]
    url = f"{ADMIN}/posts/{pid}/draft"
    assert chief.delete(url).json()["error"]["code"] == "no_published_revision"
    publish(chief, pid)
    assert put_draft(chief, pid, title="버릴 초안").status_code == 200
    response = chief.delete(url)
    assert response.status_code == 200
    assert response.json()["has_unpublished_changes"] is False
    assert response.json()["editing"]["title"] == "제목"


def test_delete_own_unpublished_draft_with_edit_only(
    client_for: Callable[..., APIClient], chief: APIClient, manager: User
) -> None:
    board = make_board(chief)
    others = make_post(chief, board)["id"]
    editor = client_for(manager)
    mine = make_post(editor, board)["id"]
    assert editor.delete(f"{ADMIN}/posts/{others}").status_code == 403
    assert editor.delete(f"{ADMIN}/posts/{mine}").status_code == 204


def test_dept_editor_scope_own(
    client_for: Callable[..., APIClient],
    chief: APIClient,
    dept_editor: User,
    editor_publisher: User,
    roles: dict[str, Role],
) -> None:
    board_a, board_b = make_board(chief, "a"), make_board(chief, "b")
    BoardPermission.objects.create(board_id=board_a["id"], role=roles["dept-editor"], action="post.edit", scope="own")
    foreign_a = make_post(chief, board_a, "남의 글")["id"]
    foreign_b = make_post(chief, board_b, "B 글")["id"]
    dept = client_for(dept_editor)

    mine = make_post(dept, board_a, "내 글")["id"]
    assert put_draft(dept, mine, title="내 글 수정").status_code == 200
    assert [p["id"] for p in dept.get(f"{ADMIN}/posts").json()["results"]] == [mine]
    assert dept.get(f"{ADMIN}/posts?board={board_b['id']}").json()["results"] == []
    assert dept.get(f"{ADMIN}/posts?q=남의").json()["results"] == []
    assert [b["slug"] for b in dept.get(f"{ADMIN}/boards").json()] == ["a"]
    assert dept.get(f"{ADMIN}/boards/{board_b['id']}").status_code == 403
    assert dept.post(f"{ADMIN}/posts", {"board_id": board_b["id"], "title": "x"}).status_code == 403
    assert act(dept, mine, "publish").status_code == 403

    for pid in (foreign_a, foreign_b):
        rev = PostRevision.objects.get(post_id=pid).pk
        base = f"{ADMIN}/posts/{pid}"
        for url in (base, f"{base}/preview", f"{base}/revisions", f"{base}/revisions/{rev}"):
            assert dept.get(url).status_code == 403, url
        assert put_draft(dept, pid).status_code == 403
        assert dept.delete(f"{base}/draft").status_code == 403
        assert dept.delete(base).status_code == 403
        assert act(dept, pid, f"revisions/{rev}/restore").status_code == 403
    # 남의 리비전 id 를 내 글 경로에 끼워 넣어도 읽을 수 없다.
    other_rev = PostRevision.objects.get(post_id=foreign_a).pk
    assert dept.get(f"{ADMIN}/posts/{mine}/revisions/{other_rev}").status_code == 404

    theirs = asset(editor_publisher, "theirs.jpg")
    own = asset(dept_editor, "own.jpg")
    for payload in (
        {"attachments": [{"asset_id": str(theirs.id)}]},
        {"body": f'<img src="/api/v1/public/files/{theirs.id}/theirs.jpg">'},
    ):
        assert put_draft(dept, mine, **payload).status_code == 400, payload
    assert put_draft(dept, mine, attachments=[{"asset_id": str(own.id), "role": "image"}]).status_code == 200
    # 게시 승인자가 붙인 파일이 있는 내 글은 그대로 다시 저장할 수 있다.
    both = [{"asset_id": str(own.id), "role": "image"}, {"asset_id": str(theirs.id), "role": "file"}]
    assert put_draft(chief, mine, attachments=both).status_code == 200
    assert put_draft(dept, mine, attachments=both).status_code == 200


def test_board_manage_alone_cannot_read_posts(
    client_for: Callable[..., APIClient], make_user: Callable[..., User], chief: APIClient
) -> None:
    board = make_board(chief)
    pid = make_post(chief, board)["id"]
    Role.objects.create(code="board-admin", name="게시판 설정", capabilities=["board.manage"])
    client = client_for(make_user("ba", "board-admin"))
    assert [b["id"] for b in client.get(f"{ADMIN}/boards").json()] == [board["id"]]
    assert client.get(f"{ADMIN}/posts").json()["results"] == []
    assert client.get(f"{ADMIN}/posts/{pid}").status_code == 403
    assert client.get(f"{ADMIN}/posts/{pid}/preview").status_code == 403
    assert client.post(f"{ADMIN}/posts", {"board_id": board["id"], "title": "x"}).status_code == 403


def test_non_manager_cannot_configure_boards(
    client_for: Callable[..., APIClient], publisher: User, chief: APIClient
) -> None:
    board = make_board(chief)
    client = client_for(publisher)
    assert client.post(f"{ADMIN}/boards", {"slug": "x", "name": "x", "type": "general"}).status_code == 403
    assert client.patch(f"{ADMIN}/boards/{board['id']}", {"access": "restricted"}).status_code == 403
    assert client.delete(f"{ADMIN}/boards/{board['id']}").status_code == 403


ADMIN_ENDPOINTS = [
    ("get", "boards"),
    ("post", "boards"),
    ("get", "boards/1"),
    ("patch", "boards/1"),
    ("delete", "boards/1"),
    ("get", "posts"),
    ("post", "posts"),
    ("get", "posts/1"),
    ("delete", "posts/1"),
    ("put", "posts/1/draft"),
    ("delete", "posts/1/draft"),
    ("post", "posts/1/publish"),
    ("post", "posts/1/unpublish"),
    ("post", "posts/1/pin"),
    ("post", "posts/1/undelete"),
    ("get", "posts/1/revisions"),
    ("get", "posts/1/revisions/1"),
    ("post", "posts/1/revisions/1/restore"),
    ("get", "posts/1/preview"),
]


@pytest.mark.parametrize(("method", "path"), ADMIN_ENDPOINTS)
def test_anonymous_and_non_staff_are_rejected(
    anon: APIClient,
    client_for: Callable[..., APIClient],
    make_user: Callable[..., User],
    method: str,
    path: str,
) -> None:
    member = client_for(make_user("member", "sysadmin", staff=False))
    assert getattr(anon, method)(f"{ADMIN}/{path}").status_code == 401
    assert getattr(member, method)(f"{ADMIN}/{path}").status_code == 403


def test_pinning_pagination_search_prev_next(chief: APIClient, anon: APIClient) -> None:
    board = make_board(chief, settings={"page_size": 5})
    ids = []
    for day in range(1, 8):
        pid = make_post(chief, board, f"글{day}", body=f"<p>내용{day} A &amp; B</p>")["id"]
        publish(chief, pid, published_at=f"2026-01-0{day}T09:00:00+09:00")
        ids.append(pid)
    assert act(chief, ids[0], "pin", pinned=True).status_code == 200
    page = anon.get(f"{PUBLIC}/boards/notice/posts").json()
    assert (page["count"], page["page_size"], page["total_pages"]) == (7, 5, 2)
    assert [p["id"] for p in page["results"]] == [ids[0], *ids[::-1][:4]]
    assert page["results"][1]["excerpt"] == "내용7 A & B"

    assert put_draft(chief, ids[1], title="비밀초안제목", body="<p>비밀초안본문</p>").status_code == 200
    make_post(chief, board, "미게시 비밀초안")
    assert listed(anon, query="?q=비밀초안") == []
    assert [p["id"] for p in listed(anon, query="?q=내용3")] == [ids[2]]
    assert [p["id"] for p in listed(anon, query="?q=글4")] == [ids[3]]

    assert act(chief, ids[2], "unpublish").status_code == 200
    assert chief.delete(f"{ADMIN}/posts/{ids[4]}").status_code == 204
    middle = anon.get(detail_url("notice", ids[3])).json()
    assert (middle["prev"]["id"], middle["next"]["id"]) == (ids[1], ids[5])
    assert middle["prev"]["title"] == "글2"
    assert anon.get(detail_url("notice", ids[0])).json()["prev"] is None
    assert anon.get(detail_url("notice", ids[3])).json()["view_count"] == 2


def test_show_author_false(chief: APIClient, anon: APIClient) -> None:
    board = make_board(chief, settings={"show_author": False})
    pid = make_post(chief, board)["id"]
    publish(chief, pid)
    assert listed(anon)[0]["author"] is None
    assert anon.get(detail_url("notice", pid)).json()["author"] is None
    assert chief.patch(f"{ADMIN}/boards/{board['id']}", {"settings": {"show_author": True}}).status_code == 200
    assert anon.get(detail_url("notice", pid)).json()["author"] == "chief"


@pytest.mark.parametrize(
    "bad", [{"page_size": 4}, {"page_size": 51}, {"page_size": True}, {"bogus": 1}, {"list_style": "x"}]
)
def test_settings_schema_rejects(chief: APIClient, bad: dict[str, Any]) -> None:
    response = chief.post(f"{ADMIN}/boards", {"slug": "s", "name": "s", "type": "general", "settings": bad})
    assert response.status_code == 400
    assert "settings" in response.json()["error"]["fields"]


def test_video_board_sermon(chief: APIClient, anon: APIClient) -> None:
    board = make_board(chief, "sermon", type="video")
    bad = {"sermon": {"video_url": "https://evil.com/watch?v=" + VID}}
    assert chief.post(f"{ADMIN}/posts", {"board_id": board["id"], "title": "x", "metadata": bad}).status_code == 400
    assert (
        chief.post(f"{ADMIN}/posts", {"board_id": board["id"], "title": "x", "metadata": {"other": 1}}).status_code
        == 400
    )
    meta = {"sermon": {"preached_on": "2026-12-20", "preacher": "담임", "video_url": f"https://youtu.be/{VID}"}}
    pid = make_post(chief, board, "설교", metadata=meta)["id"]
    assert not Sermon.objects.exists()
    preview = chief.get(f"{ADMIN}/posts/{pid}/preview").json()
    assert preview["sermon"]["external_video_id"] == VID
    assert preview["sermon"]["preached_on"] == "2026-12-20"
    assert not Sermon.objects.exists()
    publish(chief, pid)
    seen = anon.get(detail_url("sermon", pid)).json()["sermon"]
    assert (seen["external_video_id"], seen["preached_on"]) == (VID, "2026-12-20")

    changed = {"sermon": {"preacher": "부목사", "external_video_id": VID}}
    assert put_draft(chief, pid, metadata=changed).status_code == 200
    assert Sermon.objects.get().preacher == "담임"
    publish(chief, pid)
    assert Sermon.objects.get().preacher == "부목사"
    v1 = PostRevision.objects.get(post_id=pid, version=1).pk
    assert act(chief, pid, f"revisions/{v1}/restore").status_code == 200
    assert Sermon.objects.get().preacher == "담임"

    general = make_board(chief, "plain")
    response = chief.post(f"{ADMIN}/posts", {"board_id": general["id"], "title": "x", "metadata": meta})
    assert response.status_code == 400


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VID}&t=3",
        f"https://m.youtube.com/watch?v={VID}",
        f"https://youtube.com/embed/{VID}",
        f"https://www.youtube.com/live/{VID}?si=1",
        f"https://youtube.com/shorts/{VID}",
        f"http://youtu.be/{VID}",
    ],
)
def test_youtube_accepts(url: str) -> None:
    assert extract_video_id(url) == VID


@pytest.mark.parametrize(
    "url",
    [
        f"https://youtube.com.evil.com/watch?v={VID}",
        f"https://evil.com/youtu.be/{VID}",
        f"javascript://youtube.com/watch?v={VID}",
        "https://youtu.be/short",
        f"https://youtu.be/{VID}x",
        "https://youtube.com/watch",
        f"https://youtube.com:abc/watch?v={VID}",
        VID,
    ],
)
def test_youtube_rejects(url: str) -> None:
    assert extract_video_id(url) is None


def test_body_sanitized_inline_registered_and_preview(
    chief: APIClient, anon: APIClient, editor_publisher: User
) -> None:
    board = make_board(chief)
    img = asset(editor_publisher, "in.jpg")
    body = f'<p onclick="x()">안녕</p><script>alert(1)</script><img src="/api/v1/public/files/{img.id}/in.jpg">'
    # 클라이언트가 보낸 inline 행은 무시하고 본문에서 다시 만든다.
    post = make_post(chief, board, body=body)
    pid = post["id"]
    assert "script" not in post["editing"]["body"]
    assert "onclick" not in post["editing"]["body"]
    assert [a["role"] for a in post["editing"]["attachments"]] == ["inline"]

    preview = chief.get(f"{ADMIN}/posts/{pid}/preview")
    assert preview["X-Robots-Tag"] == "noindex"
    assert f"/api/v1/admin/media/{img.id}/download" in preview.json()["body"]
    assert anon.get(detail_url("notice", pid)).status_code == 404

    publish(chief, pid)
    assert is_publicly_reachable(img)
    seen = anon.get(detail_url("notice", pid)).json()
    assert set(preview.json()) == set(seen)
    assert seen["images"] == []

    stale = [{"asset_id": str(img.id), "role": "inline"}]
    response = put_draft(chief, pid, body="<p>없음</p>", attachments=stale)
    assert response.json()["editing"]["attachments"] == []
    publish(chief, pid)
    assert not is_publicly_reachable(img)


def test_private_and_deleted_assets_are_not_listed(chief: APIClient, anon: APIClient, editor_publisher: User) -> None:
    board = make_board(chief)
    private = asset(editor_publisher, "p.pdf", "document", visibility="private")
    pid = make_post(chief, board, attachments=[{"asset_id": str(private.id)}])["id"]
    publish(chief, pid)
    seen = anon.get(detail_url("notice", pid)).json()
    assert seen["files"] == []
    assert seen["attachment_count"] == 0


def test_board_delete_rules(chief: APIClient) -> None:
    empty = make_board(chief, "empty")
    assert chief.delete(f"{ADMIN}/boards/{empty['id']}").status_code == 204
    used = make_board(chief, "used")
    pid = make_post(chief, used)["id"]
    assert chief.delete(f"{ADMIN}/posts/{pid}").status_code == 204
    response = chief.delete(f"{ADMIN}/boards/{used['id']}")
    assert (response.status_code, response.json()["error"]["code"]) == (409, "in_use")
    linked = make_board(chief, "linked")
    Menu.objects.create(label="m", target_type="board", board_id=linked["id"])
    assert chief.delete(f"{ADMIN}/boards/{linked['id']}").status_code == 409
