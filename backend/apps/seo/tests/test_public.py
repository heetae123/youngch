"""sitemap·검색 (계약 1.6, 1.8)."""

from __future__ import annotations

from typing import Any

import pytest

from apps.cms.models import PageBlock, PageRevision, SiteSetting
from apps.seo.models import SeoMetadata, UrlRedirect
from apps.seo.services import set_primary_route

from .factories import make_board, make_page, make_post

pytestmark = pytest.mark.django_db


def test_sitemap(anon: Any) -> None:
    home = make_page("home")
    SiteSetting.objects.create(key="home", value={"page_id": home.pk})
    page = make_page("greeting", path="/old-greeting")
    set_primary_route(page, "/about/greeting")
    make_page("noroute")
    make_page("draft", status="draft", path="/draft")
    make_page("restricted", access="restricted", path="/restricted")
    noindex = make_page("noindex", path="/noindex")
    SeoMetadata.objects.create(page=noindex, noindex=True)
    board = make_board("notice", path="/news/notice")
    make_board("counsel", access="restricted", path="/counsel")
    make_post(make_board("noaddr"))
    post = make_post(board)
    make_post(board, status="draft")
    hidden_post = make_post(board)
    SeoMetadata.objects.create(post=hidden_post, noindex=True)
    UrlRedirect.objects.create(source_path="/legacy", target_path="/about/greeting")

    response = anon.get("/api/v1/public/sitemap")
    assert response.status_code == 200
    urls = response.json()["urls"]
    assert sorted(u["path"] for u in urls) == sorted(
        ["/", "/about/greeting", "/news/notice", f"/news/notice/{post.pk}"]
    )
    assert all(u["lastmod"].endswith("+09:00") for u in urls)


def test_search_only_public_content(anon: Any) -> None:
    make_page("a", title="부활절 안내", path="/a")
    make_page("b", path="/b", html="<p>올해 <strong>부활절</strong> 예배 &amp; 찬양</p><script>x</script>")
    make_page("c", title="부활절 초안", status="draft", path="/c")
    make_page("d", title="부활절 제한", access="restricted", path="/d")
    live = make_page("e", path="/e", html="<p>평범</p>")
    draft = PageRevision.objects.create(page=live, version=2, title="부활절 작업 초안")
    PageBlock.objects.create(revision=draft, type="text", config={"html": "부활절"}, position=0)
    board = make_board("notice", name="공지", path="/news/notice")
    post = make_post(board, title="소식", body_text="부활절 달걀 나눔")
    make_post(board, title="부활절 초안글", status="draft")
    make_post(make_board("x", access="restricted", path="/x"), title="부활절 비공개글")

    body = anon.get("/api/v1/public/search", {"q": "부활절"}).json()
    assert body["count"] == 3
    assert [r["path"] for r in body["results"]] == [f"/news/notice/{post.pk}", "/b", "/a"]  # 최신순
    assert body["results"][0]["board_name"] == "공지"
    assert body["results"][1]["excerpt"] == "올해 부활절 예배 & 찬양"
    assert all("<" not in r["excerpt"] for r in body["results"])
    assert anon.get("/api/v1/public/search", {"q": "strong"}).json()["count"] == 0
    assert anon.get("/api/v1/public/search", {"q": "예배 & 찬양"}).json()["count"] == 1
    paged = anon.get("/api/v1/public/search", {"q": "부활절", "page_size": 2, "page": 2}).json()
    assert (paged["total_pages"], len(paged["results"])) == (2, 1)


@pytest.mark.parametrize("query", ["", "a", " 가 ", "x" * 101, "a\x00b"])
def test_search_rejects_bad_query(anon: Any, query: str) -> None:
    response = anon.get("/api/v1/public/search", {"q": query})
    assert response.status_code == 400
    assert "q" in response.json()["error"]["fields"]


def test_search_is_throttled(anon: Any) -> None:
    codes = [anon.get("/api/v1/public/search", {"q": "검색"}).status_code for _ in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429
