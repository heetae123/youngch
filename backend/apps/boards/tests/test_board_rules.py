"""게시판 설정이 실제로 지켜지는지, 고르기 목록이 누구에게 무엇을 보이는지."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from django.db import IntegrityError
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.boards.models import Board, BoardPermission
from apps.cms.models import Page, ResourcePermission

from .test_boards_api import ADMIN, PUBLIC, act, detail_url, listed, make_board, make_post, publish

pytestmark = pytest.mark.django_db

ClientFor = Callable[..., APIClient]


@pytest.fixture
def chief(client_for: ClientFor, editor_publisher: User) -> APIClient:
    return client_for(editor_publisher)


def test_hidden_view_count_is_not_sent(chief: APIClient, anon: APIClient) -> None:
    board = make_board(chief, settings={"show_view_count": False})
    post = make_post(chief, board)
    publish(chief, post["id"])
    block = {"type": "board_latest", "config": {"board_id": board["id"], "count": 5, "style": "list"}}
    page = chief.post(f"{ADMIN}/pages", {"title": "p", "slug": "p", "path": "/about/p"}).json()
    draft = {"title": "p", "blocks": [block], "lock_version": page["lock_version"]}
    saved = chief.put(f"{ADMIN}/pages/{page['id']}/draft", draft).json()
    lock = {"lock_version": saved["lock_version"]}
    assert chief.post(f"{ADMIN}/pages/{page['id']}/publish", lock).status_code == 200

    def counts() -> list[Any]:
        blocks = anon.get(f"{PUBLIC}/pages/p").json()["blocks"]
        return [
            listed(anon)[0]["view_count"],
            anon.get(detail_url("notice", post["id"])).json()["view_count"],
            blocks[0]["data"]["posts"][0]["view_count"],
        ]

    assert counts() == [None, None, None]
    assert chief.patch(f"{ADMIN}/boards/{board['id']}", {"settings": {"show_view_count": True}}).status_code == 200
    # 숨긴 동안에도 세고 있었다: 앞에서 1회, 이번에 글을 열어 2회.
    assert counts() == [1, 2, 1]


def test_type_is_fixed_once_posts_exist(chief: APIClient) -> None:
    board = make_board(chief)
    url = f"{ADMIN}/boards/{board['id']}"
    assert chief.patch(url, {"type": "video"}).json()["type"] == "video"
    post = make_post(chief, board)
    assert chief.delete(f"{ADMIN}/posts/{post['id']}").status_code == 204  # 삭제한 글도 되살릴 수 있다
    refused = chief.patch(url, {"type": "general", "name": "새 이름"})
    assert refused.status_code == 400 and "type" in refused.json()["error"]["fields"]
    assert chief.get(url).json()["name"] == "notice"
    assert chief.patch(url, {"type": "video", "name": "새 이름"}).status_code == 200


def test_same_slug_saved_at_the_same_moment(chief: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def collide(self: Board, *args: Any, **kwargs: Any) -> None:
        raise IntegrityError

    monkeypatch.setattr(Board, "save", collide)
    response = chief.post(f"{ADMIN}/boards", {"slug": "a", "name": "a", "type": "general"})
    assert response.status_code == 400 and "slug" in response.json()["error"]["fields"]


def test_can_delete_matches_what_delete_allows(
    chief: APIClient, client_for: ClientFor, manager: User, dept_editor: User
) -> None:
    board = make_board(chief)
    BoardPermission.objects.create(role=Role.objects.get(code="dept-editor"), board_id=board["id"], action="post.edit")
    writer, other = client_for(manager), client_for(dept_editor)
    mine, published = make_post(writer, board), make_post(writer, board)
    publish(chief, published["id"])
    act(chief, published["id"], "unpublish")

    def flag(client: APIClient, post_id: int) -> bool:
        return client.get(f"{ADMIN}/posts/{post_id}").json()["can_delete"]

    expected = [(other, mine, False), (writer, published, False), (writer, mine, True), (chief, published, True)]
    for client, post, allowed in expected:
        assert flag(client, post["id"]) is allowed
        assert client.delete(f"{ADMIN}/posts/{post['id']}").status_code == (204 if allowed else 403)
    assert flag(chief, published["id"]) is False  # 이미 삭제한 글


def test_board_options_visibility(
    chief: APIClient, client_for: ClientFor, make_user: Callable[..., User], dept_editor: User
) -> None:
    public, hidden = make_board(chief), make_board(chief, "staff", access="restricted")
    url = f"{ADMIN}/boards/options"
    assert client_for(None).get(url).status_code == 401
    assert client_for(make_user("visitor", staff=False)).get(url).status_code == 403

    delegated = client_for(dept_editor)
    assert delegated.get(url).json() == []
    role = Role.objects.get(code="dept-editor")
    BoardPermission.objects.create(role=role, board_id=public["id"], action="post.edit")
    options = client_for(dept_editor).get(url).json()
    assert [option["id"] for option in options] == [public["id"]]
    assert set(options[0]) == {"id", "slug", "name", "type", "status", "access", "path"}

    # 맡은 페이지에 "최근 글" 블록을 넣으려면 게시판을 고를 수 있어야 한다.
    page = Page.objects.create(title="p", slug="p")
    ResourcePermission.objects.create(role=role, resource_type="page", page=page, action="page.edit")
    assert {option["id"] for option in client_for(dept_editor).get(url).json()} == {public["id"], hidden["id"]}


def test_huge_board_number_is_an_input_error(chief: APIClient) -> None:
    for number in (2**63, 2**70):
        assert chief.get(f"{ADMIN}/posts?board={number}").status_code == 400
        assert chief.post(f"{ADMIN}/posts", {"board_id": number, "title": "t"}).status_code == 400
