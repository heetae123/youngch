import { expect, test } from "@playwright/test";
import type { Locator, Page } from "@playwright/test";

import { authFile, password } from "./env";
import { Admin, boardBySlug, deletePosts, dialog, runId } from "./helpers";

/** 쓰던 내용이 담당자 모르게 사라지거나, 고르지 않은 값이 저장되지 않는지 확인한다. */
const RUN = runId();

test.use({ storageState: authFile("admin") });

let admin: Admin;

test.beforeAll(async () => {
  admin = await Admin.as("admin");
});

test.afterAll(async () => {
  await deletePosts(admin, RUN);
  await admin.dispose();
});

const titleBox = (page: Page): Locator => page.getByRole("textbox", { name: "제목", exact: true });

async function createPost(title: string): Promise<{ id: number; lock_version: number }> {
  const board = await boardBySlug(admin, "notice");
  return admin.ok("POST", "/posts", { board_id: board.id, title, body: "<p>처음 내용</p>" });
}

/** 브라우저 확인 창에 답한다. 물어본 횟수를 센다. */
function answerConfirms(page: Page): { count: number; accept: boolean } {
  const state = { count: 0, accept: false };
  page.on("dialog", async (box) => {
    state.count += 1;
    await (state.accept ? box.accept() : box.dismiss());
  });
  return state;
}

test("쓰던 글을 두고 뒤로 가면 먼저 묻고, 취소하면 입력이 그대로 남는다", async ({ page }) => {
  const text = `뒤로 가기 확인 ${RUN}`;
  await page.goto("/cms/posts");
  await page.getByRole("link", { name: "새 글 쓰기" }).first().click();
  await titleBox(page).fill(text);

  const asked = answerConfirms(page);
  for (const times of [1, 2]) {
    await page.evaluate(() => window.history.back());
    await expect.poll(() => asked.count).toBe(times);
    await expect(page).toHaveURL(/\/cms\/posts\/new/);
    await expect(titleBox(page)).toHaveValue(text);
  }

  asked.accept = true;
  await page.evaluate(() => window.history.back());
  await expect(page).toHaveURL(/\/cms\/posts$/);
  await expect(page.getByRole("heading", { level: 1, name: "게시글" })).toBeVisible();
});

test("저장한 뒤에는 묻지 않고 뒤로 간다", async ({ page }) => {
  const post = await createPost(`저장 뒤 뒤로 가기 ${RUN}`);
  await page.goto(`/cms/posts?q=${RUN}`);
  await page.getByRole("link", { name: /저장 뒤 뒤로 가기/ }).click();
  await expect(page).toHaveURL(new RegExp(`/cms/posts/${post.id}$`));
  await titleBox(page).fill(`저장 뒤 뒤로 가기 고침 ${RUN}`);
  await page.getByRole("button", { name: "초안 저장" }).click();
  await expect(page.getByText(/^초안을 저장했습니다/)).toBeVisible();

  const asked = answerConfirms(page);
  await page.evaluate(() => window.history.back());
  await expect(page).toHaveURL(new RegExp(`/cms/posts\\?q=${RUN}$`));
  expect(asked.count).toBe(0);
});

test("새 글을 저장하고 이어서 고친 뒤 뒤로 가면 빈 작성 화면이 아니라 목록이 나온다", async ({ page }) => {
  await page.goto(`/cms/posts?q=${RUN}`);
  await page.getByRole("link", { name: "새 글 쓰기" }).first().click();
  // 목록에도 "게시판" 고르기가 있다. 작성 화면이 뜨기 전에 고르면 목록의 필터를 바꾸게 된다.
  await expect(page.getByRole("heading", { name: "새 글 쓰기" })).toBeVisible();
  await page.getByRole("combobox", { name: "게시판" }).selectOption({ label: "공지사항" });
  await titleBox(page).fill(`새 글 뒤로 가기 ${RUN}`);
  await page.getByRole("button", { name: "초안 저장" }).click();
  await expect(page).toHaveURL(/\/cms\/posts\/\d+$/);

  const text = `새 글 뒤로 가기 고침 ${RUN}`;
  await titleBox(page).fill(text);
  const saved = page.waitForResponse((response) => response.url().endsWith("/draft") && response.ok());
  await page.getByRole("button", { name: "초안 저장" }).click();
  await saved;
  await expect(page.getByRole("button", { name: "초안 저장" })).toBeDisabled();

  const asked = answerConfirms(page);
  await page.evaluate(() => window.history.back());
  await expect(page).toHaveURL(new RegExp(`/cms/posts\\?q=${RUN}$`));
  await expect(page.getByRole("link", { name: text })).toBeVisible();
  expect(asked.count).toBe(0);
});

test("한 번 고친 글을 다시 열어 고쳐도 뒤로 갈 때 묻는다", async ({ page }) => {
  const post = await createPost(`다시 연 글 ${RUN}`);
  const editor = new RegExp(`/cms/posts/${post.id}$`);
  // 오갈 때 링크만 쓴다. 뒤로 가기를 섞으면 방문 기록을 다시 살펴 이 문제가 드러나지 않는다.
  const open = () => page.getByRole("main").getByRole("link", { name: /다시 연 글/ }).first().click();
  await page.goto("/cms/posts");
  await open();
  await titleBox(page).fill(`다시 연 글 고침 ${RUN}`);
  await page.getByRole("button", { name: "초안 저장" }).click();
  await expect(page.getByText(/^초안을 저장했습니다/)).toBeVisible();
  await page.getByRole("link", { name: "게시글 목록" }).click();
  await expect(page).not.toHaveURL(editor);

  await open();
  await expect(page).toHaveURL(editor);
  const text = `다시 연 글 두 번째 ${RUN}`;
  await titleBox(page).fill(text);
  const asked = answerConfirms(page);
  await page.evaluate(() => window.history.back());
  await expect.poll(() => asked.count).toBe(1);
  await expect(page).toHaveURL(editor);
  await expect(titleBox(page)).toHaveValue(text);

  asked.accept = true;
  await page.evaluate(() => window.history.back());
  await expect(page).toHaveURL(/\/cms\/posts\?board=\d+$/);
});

test("홈페이지 편집을 떠났다가 다시 열어 고쳐도 뒤로 갈 때 묻는다", async ({ page }) => {
  const title = page.getByRole("textbox", { name: /제목/ }).first();
  const asked = answerConfirms(page);
  asked.accept = true;
  await page.goto("/cms");
  for (const round of [1, 2]) {
    await page.getByRole("link", { name: "홈페이지 편집" }).first().click();
    await page.getByRole("button", { name: "모두 펼치기" }).click();
    await title.fill(`떠났다가 다시 ${round}`);
    if (round === 1) await page.getByRole("link", { name: "대시보드" }).first().click();
  }
  expect(asked.count).toBe(1);

  asked.accept = false;
  await page.evaluate(() => window.history.back());
  await expect.poll(() => asked.count).toBe(2);
  await expect(page).toHaveURL(/\/cms\/pages\/home$/);
  await expect(title).toHaveValue("떠났다가 다시 2");
});

test("고치던 화면을 새로 고친 뒤에는 뒤로 가기 한 번으로 나간다", async ({ page }) => {
  const post = await createPost(`새로 고침 ${RUN}`);
  await page.goto(`/cms/posts?q=${RUN}`);
  await page.getByRole("main").getByRole("link", { name: /새로 고침/ }).click();
  await titleBox(page).fill(`새로 고침 고침 ${RUN}`);
  answerConfirms(page).accept = true;
  await page.reload();
  await expect(page).toHaveURL(new RegExp(`/cms/posts/${post.id}$`));
  await expect(titleBox(page)).toHaveValue(`새로 고침 ${RUN}`);
  await page.evaluate(() => window.history.back());
  await expect(page).toHaveURL(new RegExp(`/cms/posts\\?q=${RUN}$`));
});

test("설정 창에서 글자를 끌어 선택하거나 바깥을 눌러도 입력이 사라지지 않는다", async ({ page }) => {
  const text = `끌어서 선택 ${RUN}`;
  await page.goto("/cms/boards");
  await page.getByRole("button", { name: "새 게시판" }).first().click();
  const name = dialog(page, "새 게시판").getByRole("textbox", { name: "게시판 이름" });
  await name.fill(text);

  const asked = answerConfirms(page);
  const area = (await name.boundingBox())!;
  const middle = area.y + area.height / 2;
  await page.mouse.move(area.x + 60, middle);
  await page.mouse.down();
  await page.mouse.move(5, middle, { steps: 5 });
  await page.mouse.up();
  await expect(name).toHaveValue(text);
  expect(asked.count).toBe(0);

  await page.mouse.click(5, 5);
  await expect.poll(() => asked.count).toBe(1);
  await expect(name).toHaveValue(text);
  await page.keyboard.press("Escape");
  await expect.poll(() => asked.count).toBe(2);
  await expect(name).toHaveValue(text);

  asked.accept = true;
  await page.mouse.click(5, 5);
  await expect(name).toBeHidden();
});

test("로그인이 끊겨도 그 자리에서 다시 로그인하고 쓰던 글을 저장한다", async ({ page, context }) => {
  const text = `로그인이 끊긴 뒤 저장 ${RUN}`;
  const post = await createPost(`로그인 끊김 ${RUN}`);
  await page.goto(`/cms/posts/${post.id}`);
  await titleBox(page).fill(text);
  await context.clearCookies({ name: "sessionid" });
  await page.getByRole("button", { name: "초안 저장" }).click();

  const again = dialog(page, "다시 로그인해 주세요");
  await expect(again).toBeVisible();
  await again.getByLabel("비밀번호").fill(password());
  await again.getByRole("button", { name: "로그인" }).click();
  await expect(again).toBeHidden();
  await expect(titleBox(page)).toHaveValue(text);

  await page.getByRole("button", { name: "초안 저장" }).click();
  await expect(page.getByText(/^초안을 저장했습니다/)).toBeVisible();
  expect((await admin.ok("GET", `/posts/${post.id}`)).editing.title).toBe(text);
});

test("게시 창에서 고른 날짜는 취소하면 남지 않는다", async ({ page }) => {
  const post = await createPost(`게시 날짜 취소 ${RUN}`);
  await page.goto(`/cms/posts/${post.id}`);
  const box = dialog(page, "게시할까요?");
  await page.getByRole("button", { name: "게시하기", exact: true }).click();
  await box.getByText("게시 날짜 지정(선택)").click();
  await box.getByLabel("게시 날짜", { exact: true }).fill("2020-01-02");
  await box.getByRole("button", { name: "취소" }).click();

  await page.getByRole("button", { name: "게시하기", exact: true }).click();
  await box.getByRole("button", { name: "게시", exact: true }).click();
  await expect(page.getByText("게시했습니다.", { exact: true })).toBeVisible();
  expect((await admin.ok("GET", `/posts/${post.id}`)).published_at).not.toContain("2020");
});

test("마지막 쪽에 하나 남은 글을 처리해도 목록이 오류 화면이 되지 않는다", async ({ page }) => {
  const mark = `쪽나눔${RUN}`;
  for (let number = 1; number <= 21; number += 1) {
    const post = await createPost(`${mark} ${number}`);
    await admin.ok("POST", `/posts/${post.id}/publish`, { lock_version: post.lock_version });
  }
  await page.goto(`/cms/posts?q=${mark}&status=published&page=2`);
  await page.getByRole("button", { name: /게시 취소$/ }).click();
  await dialog(page, "게시를 취소할까요?").getByRole("button", { name: "게시 취소하기" }).click();
  await expect(page.getByText("모두 20건", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: /게시 취소$/ })).toHaveCount(20);
});
