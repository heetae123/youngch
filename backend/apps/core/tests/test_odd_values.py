"""이상한 값을 넣어도 500 이 나지 않는다. 올바른 요청에서 한 항목씩만 바꿔 깊은 곳까지 들어가게 한다."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

A = "/api/v1/admin"
P = "/api/v1/public"

ODD: list[Any] = [
    None, True, -1, 2**70, 1.5, "", "가\x00나", "x" * 5000, "../..", "0001-01-01T00:00:00Z", [], {}, [[]], [{}],
    [{"id": 2**70, "parent_id": 2**70, "sort_order": 2**70}], [{"board_id": 2**70, "action": "post.edit"}],
    [{"page_id": 2**70, "action": "page.edit"}], [{"asset_id": "x", "role": "file"}],
    [{"type": "board_latest", "config": {"board_id": 2**70, "count": 2**70}}],
]  # fmt: skip


@pytest.fixture
def client(client_for: Callable[..., APIClient], sysadmin: User) -> APIClient:
    client = client_for(sysadmin)
    client.raise_request_exception = False
    return client


def requests(client: APIClient) -> Iterator[tuple[str, str, dict[str, Any]]]:
    board = {"slug": "b1", "name": "게시판", "type": "general", "access": "public", "path": "/t/b1", "settings": {}}
    page = {"title": "페이지", "slug": "p1", "access": "public", "path": "/t/p1"}
    board_id = client.post(f"{A}/boards", board).json()["id"]
    page_id = client.post(f"{A}/pages", page).json()["id"]
    menu = {"label": "메뉴", "target_type": "board", "board_id": board_id, "page_id": page_id, "parent_id": None}
    menu_id = client.post(f"{A}/menus", {"label": "상위", "target_type": "container"}).json()["id"]
    post = {"board_id": board_id, "title": "글", "body": "<p>본문</p>", "metadata": {"sermon": {}}, "attachments": []}
    post_id = client.post(f"{A}/posts", {**post, "metadata": {}}).json()["id"]
    user = {"username": "u1", "password": "Fresh-pass-5678!", "display_name": "", "email": "", "role_codes": []}
    user_id = client.post(f"{A}/users", user).json()["id"]
    role = {"code": "r1", "name": "역할", "capabilities": [], "board_permissions": [], "page_permissions": []}
    role_id = client.post(f"{A}/roles", role).json()["id"]
    redirect = {"source_path": "/old", "source_query": "", "target_path": "/t/p1", "status_code": 301, "note": ""}
    seo = {"title": "", "description": "", "og_asset_id": None, "noindex": False}

    yield "post", f"{A}/boards", {**board, "slug": "b2", "path": "/t/b2"}
    yield "patch", f"{A}/boards/{board_id}", {**board, "status": "active"}
    yield "post", f"{A}/pages", {**page, "slug": "p2", "path": "/t/p2"}
    yield "patch", f"{A}/pages/{page_id}", {**page, "lock_version": 1}
    yield "put", f"{A}/pages/{page_id}/draft", {"title": "t", "blocks": [], "change_note": "", "lock_version": 1}
    yield "post", f"{A}/pages/{page_id}/publish", {"lock_version": 1}
    yield "post", f"{A}/menus", menu
    yield "patch", f"{A}/menus/{menu_id}", {**menu, "external_url": "", "visible": True}
    yield "post", f"{A}/menus/reorder", {"items": [{"id": menu_id, "parent_id": None, "sort_order": 0}]}
    yield "post", f"{A}/posts", post
    yield "put", f"{A}/posts/{post_id}/draft", {**post, "change_note": "", "lock_version": 1}
    yield "post", f"{A}/posts/{post_id}/publish", {"lock_version": 1, "published_at": None}
    yield "post", f"{A}/posts/{post_id}/pin", {"lock_version": 1, "pinned": True}
    yield "post", f"{A}/users", {**user, "username": "u2"}
    yield "patch", f"{A}/users/{user_id}", {"display_name": "", "email": "", "is_active": True, "role_codes": []}
    yield "post", f"{A}/roles", {**role, "code": "r2"}
    yield "patch", f"{A}/roles/{role_id}", role
    yield "post", f"{A}/redirects", redirect
    yield "patch", f"{A}/site/home", {"value": {"page_id": page_id}, "revision": 0}
    yield "patch", f"{A}/site/footer", {"value": {"copyright": "", "links": []}, "revision": 0}
    yield "patch", f"{A}/theme", {"tokens": {}, "revision": 0}
    yield "put", f"{A}/seo/page/{page_id}", seo


def test_odd_bodies(client: APIClient) -> None:
    for method, url, body in requests(client):
        plain = getattr(client, method)(url, body)
        assert plain.status_code not in (404, 405), (method, url)  # 주소를 잘못 적으면 아무것도 확인하지 못한다
        for name in body:
            for value in ODD:
                response = getattr(client, method)(url, {**body, name: value})
                assert response.status_code < 500, (method, url, name, value)
        for value in ODD:
            assert getattr(client, method)(url, value).status_code < 500, (method, url, value)


def test_odd_queries(client: APIClient, anon: APIClient) -> None:
    client.post(f"{A}/boards", {"slug": "b1", "name": "b", "type": "general", "access": "public", "path": "/t/b1"})
    queries = {
        f"{A}/posts": ["board", "status", "q", "deleted", "has_draft", "page", "page_size"],
        f"{A}/pages": ["q", "status", "page"],
        f"{A}/media": ["q", "kind", "visibility", "page"],
        f"{A}/audit": ["actor", "action", "resource_id", "date_from", "date_to", "page"],
        f"{A}/users": ["q", "page"],
        f"{A}/redirects": ["q", "page"],
        f"{P}/boards/b1/posts": ["q", "page", "page_size"],
        f"{P}/resolve": ["path"],
        f"{P}/search": ["q", "page"],
    }
    for url, names in queries.items():
        reader = anon if url.startswith(P) else client
        for name in names:
            for value in [str(2**63), "-1", "가\x00", "%", "nan", "0001-01-01", "9999-12-31", "x" * 3000]:
                response = reader.get(url, {name: value})
                assert response.status_code < 500 and response.status_code != 405, (url, name, value)
