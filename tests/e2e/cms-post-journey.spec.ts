import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { expect, test } from "@playwright/test";
import type { Locator, Page } from "@playwright/test";

import { authFile } from "./env";
import { Admin, anonymousHtml, anonymousStatus, boardBySlug, deletePosts, dialog, runId, visitor } from "./helpers";

const RUN = runId();
const VIDEO_ID = "M7lc1UVf-VE";

test.use({ storageState: authFile("manager") });

let manager: Admin;
let tempDir: string;
const uploaded = new Set<string>();

test.beforeAll(async () => {
  manager = await Admin.as("manager");
  tempDir = mkdtempSync(join(tmpdir(), "ych-e2e-"));
});

test.afterAll(async () => {
  for (const asset of await deletePosts(manager, RUN)) uploaded.add(asset);
  for (const asset of uploaded) {
    const reply = await manager.delete(`/media/${asset}`);
    // 소프트 삭제한 글의 리비전이 여전히 참조하므로 409 in_use 가 정상이다. 그 파일은 라이브러리에 남는다.
    expect([204, 404, 409], JSON.stringify(reply.body)).toContain(reply.status);
    console.log(`[정리] 첨부 ${asset}: ${reply.status === 409 ? "409 in_use — 삭제한 글이 참조해 남음" : reply.status}`);
  }
  await manager.dispose();
  rmSync(tempDir, { recursive: true, force: true });
});

function makePdf(name: string): string {
  const objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>", "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>"];
  let body = "%PDF-1.4\n";
  const offsets = objects.map((object, index) => {
    const at = body.length;
    body += `${index + 1} 0 obj\n${object}\nendobj\n`;
    return at;
  });
  const xref = body.length;
  body += `xref\n0 4\n0000000000 65535 f \n${offsets.map((at) => `${String(at).padStart(10, "0")} 00000 n \n`).join("")}`;
  body += `trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  const file = join(tempDir, name);
  writeFileSync(file, body, "latin1");
  return file;
}

const titleBox = (page: Page): Locator => page.getByRole("textbox", { name: "제목", exact: true });

async function publishFromEditor(page: Page): Promise<void> {
  await page.getByRole("button", { name: "게시하기", exact: true }).click();
  await dialog(page, "게시할까요?").getByRole("button", { name: "게시", exact: true }).click();
  await expect(page.getByText("게시했습니다.", { exact: true })).toBeVisible();
}

test("공지: 첨부와 함께 게시 → 고치기 → 게시 → 게시 취소까지 방문자 화면이 따라온다", async ({ page, browser }, testInfo) => {
  const title = `[E2E] 공지 ${RUN}`;
  const changed = `[E2E] 고친 공지 ${RUN}`;
  const fileName = `e2e-${RUN}.pdf`;
  const file = makePdf(fileName);

  await page.goto("/cms/posts");
  let clicks = 0;
  let pickerClicks = 0;
  const click = async (target: Locator) => {
    await target.click();
    clicks += 1;
  };

  await click(page.getByRole("link", { name: "새 글 쓰기" }).first());
  await expect(page.getByRole("heading", { name: "새 글 쓰기" })).toBeVisible();
  // 게시판이 여럿이면 미리 골라 두지 않는다. 고르기 전에는 저장·게시할 수 없다.
  const boardBox = page.getByRole("combobox", { name: "게시판" });
  await expect(boardBox).toHaveValue("");
  await expect(page.getByRole("button", { name: "게시하기", exact: true })).toBeDisabled();
  await boardBox.selectOption({ label: "공지사항" });
  clicks += 1;
  await titleBox(page).fill(title);
  await page.getByRole("textbox", { name: "본문" }).fill(`공지 본문 ${RUN}`);

  // 파일 고르기 창(열기·올리기·고르기)은 단계 예산에서 빼고 따로 센다.
  await page.getByRole("button", { name: "파일 추가" }).click();
  pickerClicks += 1;
  const picker = dialog(page, "첨부 파일 고르기");
  await picker.locator('input[type="file"]').setInputFiles(file);
  await expect(picker.getByText("올렸습니다", { exact: false }).first()).toBeVisible();
  await picker.getByRole("button", { name: "이 파일 고르기" }).click();
  pickerClicks += 1;
  await expect(picker).toBeHidden();
  await expect(page.getByRole("button", { name: `${fileName} 빼기` })).toBeVisible();

  await click(page.getByRole("button", { name: "게시하기", exact: true }));
  await click(dialog(page, "게시할까요?").getByRole("button", { name: "게시", exact: true }));
  await expect(page).toHaveURL(/\/cms\/posts\/\d+$/);
  const id = Number(new URL(page.url()).pathname.split("/").pop());
  testInfo.annotations.push({ type: "클릭 수", description: `게시까지 ${clicks} + 파일 고르기 창 ${pickerClicks}` });
  expect(clicks, "ux-goals: 게시글 → 게시 4클릭 이내").toBeLessThanOrEqual(4);

  const detail = `/news/notice/${id}`;
  const context = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const anon = await visitor();
  let attachment = "";
  try {
    const site = await context.newPage();
    await site.goto("/news/notice");
    await site.getByRole("link", { name: title }).click();
    await expect(site).toHaveURL(new RegExp(`${detail}$`));
    await expect(site.getByRole("heading", { level: 1, name: title })).toBeVisible();
    const link = site.getByRole("link", { name: new RegExp(fileName.replace(".", "\\.")) });
    await expect(link).toBeVisible();
    attachment = (await link.getAttribute("href"))!;
    const download = await anon.get(attachment);
    expect(download.status()).toBe(200);
    expect(download.headers()["content-type"]).toContain("application/pdf");
    expect((await download.body()).subarray(0, 5).toString()).toBe("%PDF-");
    uploaded.add(attachment.split("/files/")[1].split("/")[0]);
  } finally {
    await context.close();
    await anon.dispose();
  }

  await titleBox(page).fill(changed);
  await page.getByRole("button", { name: "초안 저장", exact: true }).click();
  await expect(page.getByText(/초안을 저장했습니다/)).toBeVisible();
  let html = await anonymousHtml(detail);
  expect(html).toContain(title);
  expect(html).not.toContain(changed);
  expect(await anonymousHtml("/news/notice")).not.toContain(changed);

  await publishFromEditor(page);
  html = await anonymousHtml(detail);
  expect(html).toContain(changed);
  expect(html).not.toContain(title);

  await page.getByRole("button", { name: "게시 취소", exact: true }).click();
  await dialog(page, "게시를 취소할까요?").getByRole("button", { name: "게시 취소하기" }).click();
  await expect(page.getByText(/게시를 취소했습니다/)).toBeVisible();
  expect(await anonymousStatus(detail)).toBe(404);
  expect(await anonymousStatus(attachment), "게시 취소한 글의 첨부").toBe(404);
  expect(await anonymousHtml("/news/notice")).not.toContain(changed);
});

test("수정 충돌: 다른 곳에서 먼저 저장하면 안내하고 입력한 글은 남는다", async ({ page }) => {
  const board = await boardBySlug(manager, "notice");
  const post = await manager.ok("POST", "/posts", { board_id: board.id, title: `[E2E] 충돌 ${RUN}`, body: "<p>처음</p>" });
  await page.goto(`/cms/posts/${post.id}`);
  await expect(titleBox(page)).toHaveValue(post.editing.title);

  const mine = `[E2E] 충돌 내가 쓴 제목 ${RUN}`;
  const myBody = `내가 쓴 본문 ${RUN}`;
  await titleBox(page).fill(mine);
  await page.getByRole("textbox", { name: "본문" }).fill(myBody);

  const theirs = `[E2E] 충돌 남이 쓴 제목 ${RUN}`;
  const other = await page.request.put(`/api/v1/admin/posts/${post.id}/draft`, {
    headers: { "X-CSRFToken": (await page.context().cookies()).find((cookie) => cookie.name === "csrftoken")!.value },
    data: { title: theirs, body: "<p>남</p>", attachments: [], lock_version: post.lock_version },
  });
  expect(other.status()).toBe(200);

  await page.getByRole("button", { name: "초안 저장", exact: true }).click();
  const conflict = dialog(page, "수정 충돌");
  await expect(conflict).toBeVisible();
  await expect(conflict.getByText("다른 사람이 먼저 수정했습니다")).toBeVisible();
  await conflict.getByRole("button", { name: "내 내용 유지" }).click();
  await expect(conflict).toBeHidden();
  await expect(titleBox(page)).toHaveValue(mine);
  await expect(page.getByRole("textbox", { name: "본문" })).toContainText(myBody);
  await expect(page.getByRole("button", { name: "초안 저장", exact: true })).toBeDisabled();
  expect((await manager.ok("GET", `/posts/${post.id}`)).editing.title, "서버 내용은 덮어쓰지 않는다").toBe(theirs);
});

test("예배영상: YouTube 전체 주소로 게시하면 방문자 화면에 nocookie 플레이어가 뜬다", async ({ page }) => {
  const title = `[E2E] 설교 ${RUN}`;
  await page.goto("/cms/videos");
  await page.getByRole("link", { name: "새 설교 영상 올리기" }).first().click();
  await expect(page.getByRole("heading", { name: "새 글 쓰기" })).toBeVisible();
  await titleBox(page).fill(title);
  await page.getByRole("textbox", { name: "영상 주소" }).fill(`https://www.youtube.com/watch?v=${VIDEO_ID}`);
  await expect(page.getByText(`확인된 영상 ID: ${VIDEO_ID}`)).toBeVisible();
  await page.getByRole("button", { name: "게시하기", exact: true }).click();
  await dialog(page, "게시할까요?").getByRole("button", { name: "게시", exact: true }).click();
  await expect(page).toHaveURL(/\/cms\/posts\/\d+$/);
  const id = new URL(page.url()).pathname.split("/").pop();

  expect(await anonymousHtml("/worship/sermons")).toContain(title);
  const html = await anonymousHtml(`/worship/sermons/${id}`);
  expect(html).toMatch(new RegExp(`<iframe[^>]+src="https://www\\.youtube-nocookie\\.com/embed/${VIDEO_ID}"`));
});
