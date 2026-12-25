"""여러 사람이 같은 순간에 저장할 때. 요청마다 별도 스레드와 DB 연결을 써서 실제 잠금을 거친다."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from django.db import connections
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.services import count_active_admins

pytestmark = pytest.mark.django_db(transaction=True)

A = "/api/v1/admin"
P = "/api/v1/public"

ClientFor = Callable[..., APIClient]


def at_once(*calls: Callable[[], Any]) -> list[Any]:
    """모든 호출을 같은 순간에 시작한다."""
    barrier = Barrier(len(calls))

    def run(call: Callable[[], Any]) -> Any:
        try:
            barrier.wait(timeout=20)
            return call()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def statuses(responses: list[Any]) -> list[int]:
    return sorted(response.status_code for response in responses)


def test_only_one_of_simultaneous_saves_wins(client_for: ClientFor, editor_publisher: User) -> None:
    client = client_for(editor_publisher)
    page = client.post(f"{A}/pages", {"title": "처음", "slug": "race", "path": "/about/race"}).json()

    def save(number: int) -> Callable[[], Any]:
        mine = client_for(editor_publisher)
        body = {"title": f"저장 {number}", "blocks": [], "lock_version": page["lock_version"]}
        return lambda: mine.put(f"{A}/pages/{page['id']}/draft", body)

    responses = at_once(*[save(n) for n in range(8)])
    assert statuses(responses) == [200] + [409] * 7
    assert {r.json()["error"]["code"] for r in responses if r.status_code == 409} == {"conflict"}
    winner = next(r.json() for r in responses if r.status_code == 200)
    saved = client.get(f"{A}/pages/{page['id']}").json()
    assert saved["editing"]["title"] == winner["editing"]["title"]
    assert saved["lock_version"] == page["lock_version"] + 1


def test_two_admins_cannot_remove_each_other(client_for: ClientFor, make_user: Callable[..., User]) -> None:
    one, two = make_user("one", "sysadmin"), make_user("two", "sysadmin")
    first, second = client_for(one), client_for(two)
    responses = at_once(
        lambda: first.patch(f"{A}/users/{two.pk}", {"is_active": False}),
        lambda: second.patch(f"{A}/users/{one.pk}", {"is_active": False}),
    )
    assert statuses(responses)[0] == 200 and statuses(responses)[1] in (401, 403, 409)
    assert count_active_admins() == 1


def test_simultaneous_menu_moves_cannot_make_a_cycle(client_for: ClientFor, sysadmin: User) -> None:
    client = client_for(sysadmin)
    a, b = (
        client.post(f"{A}/menus", {"label": label, "target_type": "container"}).json()["id"] for label in ("가", "나")
    )
    left, right = client_for(sysadmin), client_for(sysadmin)
    responses = at_once(
        lambda: left.patch(f"{A}/menus/{a}", {"parent_id": b}),
        lambda: right.patch(f"{A}/menus/{b}", {"parent_id": a}),
    )
    assert statuses(responses) == [200, 400]


def test_simultaneous_writes_all_succeed(client_for: ClientFor, editor_publisher: User) -> None:
    """서로 다른 글을 동시에 쓰거나 같은 글을 동시에 읽는 것은 충돌이 아니다."""
    client = client_for(editor_publisher)
    body = {"slug": "race", "name": "동시", "type": "general", "path": "/news/race", "access": "public"}
    board = client.post(f"{A}/boards", body).json()

    def write(number: int) -> Callable[[], Any]:
        mine = client_for(editor_publisher)
        return lambda: mine.post(f"{A}/posts", {"board_id": board["id"], "title": f"글 {number}"})

    assert statuses(at_once(*[write(n) for n in range(10)])) == [201] * 10

    post = client.get(f"{A}/posts", {"board": board["id"]}).json()["results"][0]
    assert client.post(f"{A}/posts/{post['id']}/publish", {"lock_version": post["lock_version"]}).status_code == 200
    url = f"{P}/boards/race/posts/{post['id']}"
    assert statuses(at_once(*[lambda: APIClient().get(url) for _ in range(12)])) == [200] * 12
    assert client.get(f"{A}/posts/{post['id']}").json()["lock_version"] == post["lock_version"] + 1
    assert APIClient().get(url).json()["view_count"] == 13
