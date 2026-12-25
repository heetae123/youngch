import { expect, test } from "@playwright/test";
import type { APIRequestContext, Page } from "@playwright/test";

import { Admin, API_URL, boardBySlug, visitor } from "./helpers";

// backend/apps/core/seed/posts.py 의 NOTICE_* 상수와 같아야 한다.
const DRAFT_TITLE = "[샘플] 작성 중인 공지 (초안)";
const PENDING_TITLE = "[샘플] 수정 중인 제목 (게시 전)";
const PENDING_PUBLISHED_TITLE = "[샘플] 차량 운행 안내";

interface Menu {
  label: string;
  href: string | null;
  restricted: boolean;
  children: Menu[];
}

const leaves = (nodes: Menu[]): Menu[] => nodes.flatMap((node) => (node.children.length ? leaves(node.children) : [node]));

let anon: APIRequestContext;
test.beforeAll(async () => {
  anon = await visitor();
});
test.afterAll(async () => {
  await anon.dispose();
});

async function status(path: string): Promise<number> {
  return (await anon.get(path, { maxRedirects: 0 })).status();
}

async function html(path: string): Promise<string> {
  const response = await anon.get(path);
  expect(response.status(), path).toBe(200);
  return response.text();
}

test.describe("주소와 HTTP 상태", () => {
  test("홈·본문 페이지는 200 이고 본문이 서버 렌더링 HTML 에 들어 있다", async () => {
    expect(await status("/")).toBe(200);
    const data = await (await anon.get(`${API_URL}/api/v1/public/pages/greeting`)).json();
    const markup: string = data.blocks.find((block: any) => block.type === "text").config.html;
    const sentence = /<p>([^<&]{10,})<\/p>/.exec(markup)?.[1];
    expect(sentence, "인사말 텍스트 블록의 문장").toBeTruthy();
    expect(await status("/about/greeting")).toBe(200);
    expect(await html("/about/greeting")).toContain(sentence!);
  });

  test("제한 메뉴는 403, 삭제 주소는 410, 없는 주소는 404", async () => {
    expect(await status("/about/directory")).toBe(403);
    expect(await status("/news/free")).toBe(403);
    expect(await status("/old-page")).toBe(410);
    expect(await status("/no/such/page")).toBe(404);
  });

  test("구형 주소는 한 번의 301 로 새 주소에 간다", async () => {
    const shared = await anon.get("/board/6051", { maxRedirects: 0 });
    expect(shared.status()).toBe(301);
    const location = shared.headers()["location"];
    expect(location).toMatch(/\/news\/notice\/\d+$/);
    expect(await status(new URL(location, "http://x").pathname)).toBe(200);

    const list = await anon.get("/board/list.do?iboardgroupseq=2&iboardmanagerseq=38", { maxRedirects: 0 });
    expect(list.status()).toBe(301);
    expect(new URL(list.headers()["location"], "http://x").pathname).toBe("/news/notice");
  });

  test("sitemap 은 공개 주소만 담고 robots.txt 는 /cms 를 막는다", async () => {
    const paths = [...(await html("/sitemap.xml")).matchAll(/<loc>([^<]+)<\/loc>/g)].map((match) => new URL(match[1]).pathname);
    expect(paths).toContain("/about/greeting");
    expect(paths).not.toContain("/about/directory");
    expect(paths.filter((path) => path === "/news/free" || path.startsWith("/news/free/"))).toEqual([]);

    const robots = await html("/robots.txt");
    const rules = [...robots.matchAll(/^Disallow:\s*(\S+)/gim)].map((match) => match[1]);
    // 개발 환경은 "/" 전체 차단, 색인 허용 환경은 "/cms" 를 따로 적는다. 둘 다 /cms 를 막는다.
    expect(rules.some((rule) => "/cms".startsWith(rule)), robots).toBe(true);
  });

  test("메뉴의 말단 41개: 공개는 200, 제한은 403", async () => {
    const menus = await (await anon.get(`${API_URL}/api/v1/public/menus`)).json();
    const all = leaves(menus.items);
    expect(all).toHaveLength(41);
    const wrong: string[] = [];
    for (const leaf of all) {
      expect(leaf.href, `${leaf.label} 의 href`).toMatch(/^\/(?!\/)/);
      const actual = await status(leaf.href!);
      const expected = leaf.restricted ? 403 : 200;
      if (actual !== expected) wrong.push(`${leaf.label} ${leaf.href}: ${actual} (기대 ${expected})`);
    }
    expect(wrong).toEqual([]);
    expect(all.filter((leaf) => leaf.restricted).length).toBeGreaterThan(0);
  });
});

test.describe("방문자 화면이 설정·주소를 그대로 따른다", () => {
  test("없는 쪽 번호로 들어와도 게시판 목록이 보인다", async ({ page }) => {
    const response = await page.goto("/news/notice?page=999");
    expect(response?.status()).toBe(200);
    await expect(page).toHaveURL(/\/news\/notice$/);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("main").getByRole("listitem").first()).toBeVisible();
  });

  test("검색 결과의 없는 쪽으로 들어오면 검색어를 지킨 채 첫 쪽을 보여 준다", async ({ page }) => {
    const word = "예배 시간";
    const board = page.getByRole("main");
    await page.goto(`/news/notice?${new URLSearchParams({ q: word, page: "99" })}`);
    await expect(page).toHaveURL((url) => url.searchParams.get("q") === word && !url.searchParams.has("page"));
    await expect(board.getByRole("searchbox")).toHaveValue(word);
    await expect(board.getByRole("link", { name: /예배 시간/ }).first()).toBeVisible();
  });

  test("안내 화면은 직접 열 수 없고 주소로 문구를 넣을 수 없다", async () => {
    for (const path of ["/ych-status/restricted?title=%EC%9E%84%EC%9D%98%EB%AC%B8%EA%B5%AC", "/ych-status/gone", "/ych-status/not-found"]) {
      const response = await anon.get(path, { maxRedirects: 0 });
      expect(response.status(), path).toBe(404);
      expect(await response.text(), path).not.toContain("임의문구");
    }
  });

  test("펼친 메뉴는 누른 메뉴 바로 아래, 화면 안에 나온다", async ({ page }) => {
    for (const width of [1024, 1440]) {
      await page.setViewportSize({ width, height: 760 });
      await page.goto("/");
      const buttons = page.getByRole("navigation", { name: "주 메뉴" }).locator("button[data-menu]");
      await expect(buttons.first()).toBeVisible();
      for (const button of await buttons.all()) {
        await button.click();
        await expect(button).toHaveAttribute("aria-expanded", "true");
        const trigger = (await button.boundingBox())!;
        // 펼친 칸이 아니라 안의 항목을 잰다. 칸만 넓고 항목이 멀리 몰려 있으면 안 된다.
        const items = await page.locator(`#${await button.getAttribute("aria-controls")} a`).evaluateAll((links) => {
          const boxes = links.map((link) => link.getBoundingClientRect());
          return { left: Math.min(...boxes.map((box) => box.left)), right: Math.max(...boxes.map((box) => box.right)) };
        });
        const where = `${width}px ${await button.innerText()}`;
        expect(items.left, where).toBeGreaterThanOrEqual(0);
        expect(items.right, where).toBeLessThanOrEqual(width);
        expect(items.left, where).toBeLessThanOrEqual(trigger.x + trigger.width);
        expect(items.right, where).toBeGreaterThanOrEqual(trigger.x);
        await page.keyboard.press("Escape");
        await expect(button).toHaveAttribute("aria-expanded", "false");
      }
    }
  });

  test("옆 메뉴에서 지금 화면 표시는 마우스가 올라간 항목과 구별된다", async ({ page }) => {
    await page.goto("/about/location");
    const side = page.getByRole("complementary").getByRole("navigation");
    const current = side.locator("a[aria-current=page]");
    await expect(current).toHaveCount(1);
    const other = side.locator("a:not([aria-current])").first();
    await other.hover();
    const background = (link: typeof current) => link.evaluate((el) => getComputedStyle(el).backgroundColor);
    expect(await background(other)).not.toBe(await background(current));
  });

  test("게시글을 읽는 동안에도 머리말에 현재 대메뉴가 표시된다", async ({ page }) => {
    const data = await (await anon.get(`${API_URL}/api/v1/public/boards/notice/posts?page_size=1`)).json();
    const menus = await (await anon.get(`${API_URL}/api/v1/public/menus`)).json();
    const top = menus.items.find((item: Menu) => leaves([item]).some((leaf) => leaf.href === "/news/notice"));
    await page.goto(data.results[0].path);
    const current = page.getByRole("navigation", { name: "주 메뉴" }).locator("button[aria-current=true]");
    await expect(current).toHaveCount(1);
    await expect(current).toHaveText(top.label);
  });

  test("조회수를 숨긴 게시판은 목록과 글 화면 모두에서 조회수를 보여 주지 않는다", async () => {
    const admin = await Admin.as("admin");
    try {
      const board = await boardBySlug(admin, "notice");
      const { settings } = await admin.ok("GET", `/boards/${board.id}`);
      const post = (await (await anon.get(`${API_URL}/api/v1/public/boards/notice/posts?page_size=1`)).json()).results[0];
      expect(await html(post.path)).toMatch(/조회 (<!-- -->)?\d/);
      await admin.ok("PATCH", `/boards/${board.id}`, { settings: { ...settings, show_view_count: false } });
      try {
        for (const path of [post.path, "/news/notice"]) expect(await html(path), path).not.toMatch(/조회 (<!-- -->)?\d/);
      } finally {
        await admin.ok("PATCH", `/boards/${board.id}`, { settings });
      }
    } finally {
      await admin.dispose();
    }
  });
});

test.describe("초안·제한 콘텐츠 비노출", () => {
  test("초안 제목은 목록·홈·검색 어디에도 나오지 않는다", async () => {
    // 양성 대조: 초안이 실제로 존재해야 '안 보인다'가 의미 있다.
    const manager = await Admin.as("manager");
    try {
      for (const title of [DRAFT_TITLE, PENDING_TITLE]) {
        const found = await manager.ok("GET", `/posts?q=${encodeURIComponent(title)}`);
        expect(found.count, `시드 초안 '${title}'`).toBeGreaterThan(0);
      }
    } finally {
      await manager.dispose();
    }

    const pages = ["/news/notice", "/news/notice?page=2", "/", "/search?q=" + encodeURIComponent("작성"), "/search?q=" + encodeURIComponent("수정")];
    let listing = "";
    for (const path of pages) {
      const body = await html(path);
      expect(body, path).not.toContain(DRAFT_TITLE);
      expect(body, path).not.toContain(PENDING_TITLE);
      if (path.startsWith("/news/notice")) listing += body;
    }
    // 게시 중인 옛 제목은 그대로 보인다.
    expect(listing).toContain(PENDING_PUBLISHED_TITLE);
  });

  test("검색 결과에 제한 게시판의 글이 없다", async ({ page }) => {
    await page.goto("/search?q=" + encodeURIComponent("샘플"));
    await expect(page.getByText(/검색 결과/)).toBeVisible();
    await expect(page.getByRole("main").getByRole("listitem").first()).toBeVisible();
    await expect(page.getByText("[샘플] 자유게시판 글")).toHaveCount(0);

    const results: { path: string; title: string }[] = [];
    for (let number = 1, total = 1; number <= total; number += 1) {
      const data = await (await anon.get(`${API_URL}/api/v1/public/search?q=${encodeURIComponent("샘플")}&page=${number}`)).json();
      total = data.total_pages;
      results.push(...data.results);
    }
    expect(results.length).toBeGreaterThan(0);
    expect(results.filter((row) => row.path.startsWith("/news/free") || row.title.includes("자유게시판 글"))).toEqual([]);
    const direct = await (await anon.get(`${API_URL}/api/v1/public/search?q=${encodeURIComponent("자유게시판 글")}`)).json();
    expect(direct.results).toEqual([]);
  });
});

test.describe("모바일 390px", { tag: "@mobile" }, () => {
  test("서랍 메뉴에서 3탭 안에 말단에 도착한다", async ({ page }) => {
    await page.goto("/");
    const opener = page.getByRole("button", { name: "메뉴", exact: true });
    const drawer = page.getByRole("dialog", { name: "전체 메뉴" });
    const top = drawer.getByRole("button", { name: "교회소개" });
    // dev 서버에서는 hydration 전에 탭하면 무시된다. 서랍이 열릴 때까지 다시 시도하되, 성공한 탭만 센다.
    await expect(async () => {
      await opener.tap();
      await expect(drawer).toBeVisible({ timeout: 1_000 });
    }).toPass({ timeout: 30_000 });
    let taps = 1;
    await top.tap();
    taps += 1;
    await drawer.getByRole("link", { name: "기관", exact: true }).tap();
    taps += 1;
    await expect(page).toHaveURL(/\/about\/departments\/organizations$/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("기관");
    expect(taps).toBeLessThanOrEqual(3);
  });

  test("홈·게시판 목록·게시글에 가로 스크롤이 없다", async ({ page }) => {
    const data = await (await anon.get(`${API_URL}/api/v1/public/boards/notice/posts?page_size=100`)).json();
    const longTitle = data.results.find((post: any) => post.title.includes("아주 긴 제목"));
    const longBody = data.results.find((post: any) => post.title === "[샘플] 교회 시설 이용 안내");
    expect(longTitle && longBody, "긴 제목·긴 본문 샘플 글").toBeTruthy();
    for (const path of ["/", "/news/notice", longTitle.path, longBody.path]) {
      await page.goto(path);
      await expectNoOverflow(page, path);
    }
  });
});

async function expectNoOverflow(page: Page, path: string): Promise<void> {
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeAttached();
  await page.waitForLoadState("load");
  const size = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
  expect(size.client).toBeLessThanOrEqual(390);
  expect(size.scroll, path).toBeLessThanOrEqual(size.client);
}
