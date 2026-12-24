import { randomBytes } from "node:crypto";

import { expect, test } from "@playwright/test";

import { authFile, password } from "./env";
import { Admin, boardBySlug, runId } from "./helpers";

const RUN = runId();

test.describe("로그인 화면", () => {
  test("로그인 전에는 로그인 화면으로 보내고, 틀리면 머물고, 맞으면 가려던 화면으로 간다", async ({ page }) => {
    await page.goto("/cms/pages");
    await expect(page).toHaveURL(/\/cms\/login\?next=%2Fcms%2Fpages$/);

    const submit = page.getByRole("button", { name: "로그인" });
    const throttled = page.getByText(/시도가 너무 많습니다/);
    /** 로그인 제출. 공유 횟수 제한(429)에 걸린 제출은 세지 않고 안내된 시간 뒤에 한 번 더 누른다. */
    const submitAndExpect = async (assertion: () => Promise<void>) => {
      const response = page.waitForResponse((item) => item.url().endsWith("/api/v1/admin/auth/login"));
      await submit.click();
      if ((await response).status() === 429) {
        const seconds = Number(/(\d+)초/.exec(await throttled.innerText())?.[1] ?? 60);
        await page.waitForTimeout((seconds + 1) * 1000);
        await submit.click();
      }
      await assertion();
    };
    test.setTimeout(240_000);

    await page.getByLabel("아이디", { exact: true }).fill("manager");
    await page.getByLabel("비밀번호", { exact: true }).fill(randomBytes(12).toString("base64url"));
    await submitAndExpect(async () => {
      await expect(page.getByText("아이디 또는 비밀번호가 올바르지 않습니다.")).toBeVisible();
      await expect(page).toHaveURL(/\/cms\/login\?next=%2Fcms%2Fpages$/);
    });

    await page.getByLabel("비밀번호", { exact: true }).fill(password());
    await submitAndExpect(async () => {
      await expect(page).toHaveURL(/\/cms\/pages$/);
      await expect(page.getByRole("heading", { name: "일반 페이지" })).toBeVisible();
    });
  });
});

test.describe("부서 편집자(youth)", () => {
  test.use({ storageState: authFile("youth") });

  test("관리 권한이 필요한 메뉴는 보이지 않는다", async ({ page }) => {
    await page.goto("/cms");
    const nav = page.getByRole("navigation", { name: "관리 메뉴" });
    for (const name of ["대시보드", "일반 페이지", "게시글", "사진·파일"]) {
      await expect(nav.getByRole("link", { name, exact: true })).toBeVisible();
    }
    for (const name of ["메뉴 관리", "게시판 설정", "사이트 설정", "검색 노출·주소", "계정·권한", "변경 이력", "운영·백업"]) {
      await expect(nav.getByRole("link", { name, exact: true })).toHaveCount(0);
    }
  });

  test("홈페이지 편집·예배 영상은 youth 에게 막혀 있다(안내만 보임)", async ({ page }) => {
    await page.goto("/cms/pages/home");
    await expect(page.getByRole("main").getByText(/권한이 없습니다/)).toBeVisible();
    await page.goto("/cms/videos");
    await expect(page.getByText("담당하는 영상 게시판이 없습니다.")).toBeVisible();
  });

  test("쓸 수 없는 메뉴(홈페이지 편집·예배 영상)는 보여 주지 않는다", async ({ page }) => {
    // 위임 편집자에게는 홈 편집·예배 영상 바로가기를 보여 주지 않는다(ux-goals §1 관리자 D "자기 것만 보임").
    await page.goto("/cms");
    const nav = page.getByRole("navigation", { name: "관리 메뉴" });
    await expect(nav.getByRole("link", { name: "대시보드" })).toBeVisible();
    await expect.soft(nav.getByRole("link", { name: "홈페이지 편집" })).toHaveCount(0, { timeout: 3_000 });
    await expect.soft(nav.getByRole("link", { name: "예배 영상" })).toHaveCount(0, { timeout: 3_000 });
  });

  for (const path of ["/cms/users", "/cms/site", "/cms/boards"]) {
    test(`${path} 를 직접 열면 권한 안내만 보인다`, async ({ page }) => {
      const failures: string[] = [];
      page.on("pageerror", (error) => failures.push(error.message));
      await page.goto(path);
      const main = page.getByRole("main");
      // 화면마다 안내 문구는 조금씩 다르지만 모두 "권한이 없습니다" 와 첫 화면 링크를 보여 준다.
      await expect(main.getByRole("alert").getByText(/권한이 없습니다/).first()).toBeVisible();
      await expect(main.getByRole("alert").getByRole("link")).toBeVisible();
      await expect(main.getByRole("textbox")).toHaveCount(0);
      await expect(main.getByRole("table")).toHaveCount(0);
      await expect(main.getByRole("listitem")).toHaveCount(0);
      expect(failures).toEqual([]);
    });
  }

  test("API 직접 호출도 거부된다: 자기 초안 게시 403, 공지 글 조회 403/404, 게시판 공개 전환 403", async ({ page }) => {
    const manager = await Admin.as("manager");
    const admin = await Admin.as("admin");
    // page.request 는 이 테스트의 youth 세션 쿠키를 그대로 쓴다.
    const youth = new Admin(page.request);
    let own: number | undefined;
    const free = await boardBySlug(admin, "free");
    try {
      expect((await youth.get("/auth/me")).body.username).toBe("youth");
      const board = await boardBySlug(manager, "young-adults-board");
      const created = await youth.post("/posts", { board_id: board.id, title: `[E2E] 청년부 ${RUN}`, body: "<p>초안</p>" });
      expect(created.status, JSON.stringify(created.body)).toBe(201);
      own = created.body.id;
      const publish = await youth.post(`/posts/${own}/publish`, { lock_version: created.body.lock_version });
      expect(publish.status).toBe(403);
      expect((await manager.ok("GET", `/posts/${own}`)).status).toBe("draft");

      const notice = await boardBySlug(manager, "notice");
      const posts = await manager.ok("GET", `/posts?board=${notice.id}`);
      expect([403, 404]).toContain((await youth.get(`/posts/${posts.results[0].id}`)).status);

      expect(free.access).toBe("restricted");
      expect((await youth.patch(`/boards/${free.id}`, { access: "public" })).status).toBe(403);
      expect((await boardBySlug(admin, "free")).access).toBe("restricted");
    } finally {
      if ((await boardBySlug(admin, "free")).access !== "restricted") await admin.patch(`/boards/${free.id}`, { access: "restricted" });
      if (own) await manager.ok("DELETE", `/posts/${own}`);
      await manager.dispose();
      await admin.dispose();
    }
  });
});
