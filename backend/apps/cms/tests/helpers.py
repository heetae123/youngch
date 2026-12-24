"""API 로만 페이지를 만들고 게시하는 테스트 도우미."""

from __future__ import annotations

from typing import Any

from rest_framework.test import APIClient

from apps.media.models import MediaAsset

ADMIN = "/api/v1/admin"
PUBLIC = "/api/v1/public"


def text(html: str) -> dict[str, Any]:
    return {"type": "text", "config": {"html": html, "align": "left"}}


def create(client: APIClient, slug: str, **extra: Any) -> dict[str, Any]:
    body = {"title": f"제목-{slug}", "slug": slug, "path": f"/t/{slug}", **extra}
    response = client.post(f"{ADMIN}/pages", body)
    assert response.status_code == 201, response.json()
    return response.json()


def detail(client: APIClient, page_id: int) -> dict[str, Any]:
    response = client.get(f"{ADMIN}/pages/{page_id}")
    assert response.status_code == 200, response.json()
    return response.json()


def save(client: APIClient, page_id: int, blocks: list[Any], title: str = "제목", lock: int | None = None) -> Any:
    lock = detail(client, page_id)["lock_version"] if lock is None else lock
    body = {"title": title, "blocks": blocks, "lock_version": lock}
    return client.put(f"{ADMIN}/pages/{page_id}/draft", body)


def act(client: APIClient, page_id: int, action: str, lock: int | None = None) -> Any:
    lock = detail(client, page_id)["lock_version"] if lock is None else lock
    return client.post(f"{ADMIN}/pages/{page_id}/{action}", {"lock_version": lock})


def publish_new(client: APIClient, slug: str, blocks: list[Any] | None = None, **extra: Any) -> int:
    page_id = create(client, slug, **extra)["id"]
    saved = save(client, page_id, blocks or [text(f"<p>{slug}</p>")])
    assert saved.status_code == 200, saved.json()
    assert act(client, page_id, "publish").status_code == 200
    return page_id


def asset(n: int = 1, **extra: Any) -> MediaAsset:
    # 업로드 API 는 media 앱 담당이라 행을 직접 만든다.
    fields: dict[str, Any] = {
        "storage_key": f"t/{n}.jpg",
        "original_filename": f"{n}.jpg",
        "mime": "image/jpeg",
        "size": 10,
        "sha256": "0" * 64,
        "kind": "image",
        **extra,
    }
    return MediaAsset.objects.create(**fields)
