/**
 * A01·A02·A03·A05: 새 부서 페이지를 만들어 메뉴에 걸고, 고치고, 이전 버전으로 되돌린다.
 * manager 계정을 쓴다 — menu.manage + page.edit + page.publish 를 모두 가진다(/auth/me 로 확인).
 */
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

import { authFile } from "./env";
import { Admin, anonymousHtml, anonymousStatus, dialog, runId, visitor } from "./helpers";

const RUN = runId();
const TITLE = `[E2E] 새 부서 ${RUN}`;
const PATH = `/about/e2e-${RUN}`;
const OLD_TEXT = `처음 본문 ${RUN}`;
const NEW_TEXT = `고친 본문 ${RUN}`;
const PARENT = "교회소개";

test.use({ storageState: authFile("manager") });
test.describe.configure({ mode: "serial" });

let pageId: number;
let assetFile: string;
let assetId: string;

test.beforeAll(async () => {
  const manager = await Admin.as("manager");
  const me = await manager.ok("GET", "/auth/me");
  expect(me.capabilities).toEqual(expect.arrayContaining(["menu.manage", "page.edit", "page.publish"]));
  const images = await manager.ok("GET", "/media?kind=image&page_size=100");
  const sample = images.results.find((asset: any) => asset.in_use && !asset.filename.startsWith("e2e"));
  expect(sample, "시드 샘플 이미지").toBeTruthy();
  assetFile = sample.filename;
  assetId = sample.id;
  await manager.dispose();
});

test.afterAll(async () => {
  await cleanUp();
});

/** UI 정리가 중간에 실패해도 방문자 화면이 시드 상태로 돌아가게 API 로 다시 훑는다. */
async function cleanUp(): Promise<void> {
  const manager = await Admin.as("manager");
  try {
    const tree = await manager.ok("GET", "/menus");
    const flat = (nodes: any[]): any[] => nodes.flatMap((node) => [node, ...flat(node.children)]);
    for (const node of flat(tree.items).filter((item) => item.label.includes(RUN))) await manager.ok("DELETE", `/menus/${node.id}`);
    const pages = await manager.ok("GET", `/pages?q=${RUN}`);
    for (const row of pages.results) {
      const detail = await manager.ok("GET", `/pages/${row.id}`);
      if (detail.status === "published") await manager.ok("POST", `/pages/${row.id}/unpublish`, { lock_version: detail.lock_version });
      await manager.ok("DELETE", `/pages/${row.id}`);
    }
  } finally {
    await manager.dispose();
  }
}

async function openEditor(page: Page): Promise<void> {
  await page.goto(`/cms/pages/${pageId}`);
  await expect(page.getByRole("heading", { name: "페이지 편집" })).toBeVisible();
}

async function publish(page: Page): Promise<void> {
  await page.getByRole("button", { name: "게시하기", exact: true }).click();
  await dialog(page, "게시하기").getByRole("button", { name: "게시하기" }).click();
  await expect(page.getByText("게시했습니다. 방문자 화면에 반영되었습니다.")).toBeVisible();
}

test("A02·A03: 글·사진 블록 초안은 방문자에게 안 보이고, 모바일 미리보기 뒤 게시하면 보인다", async ({ page }) => {
  await page.goto("/cms/pages");
  await page.getByRole("button", { name: "새 페이지" }).click();
  const create = dialog(page, "새 페이지");
  await create.getByRole("textbox", { name: "제목", exact: true }).fill(TITLE);
  await create.getByRole("textbox", { name: "주소", exact: true }).fill(PATH);
  await create.getByRole("button", { name: "만들기" }).click();
  await expect(page).toHaveURL(/\/cms\/pages\/\d+/);
  pageId = Number(new URL(page.url()).pathname.split("/").pop());
  await expect(page.getByRole("heading", { name: "페이지 편집" })).toBeVisible();

  const manager = await Admin.as("manager");
  const types: { type: string; label: string }[] = await manager.ok("GET", "/block-types");
  await manager.dispose();
  const addBlock = async (type: string) => {
    const label = types.find((item) => item.type === type)!.label;
    await page.getByRole("button", { name: "블록 추가" }).last().click();
    const palette = dialog(page, "어떤 블록을 넣을까요?");
    await palette.getByRole("button").filter({ has: page.getByText(label, { exact: true }) }).click();
    await expect(palette).toBeHidden();
  };

  await addBlock("text");
  const editor = page.getByRole("textbox", { name: "본문" });
  await editor.click();
  await page.keyboard.type(OLD_TEXT);
  await expect(editor).toContainText(OLD_TEXT);

  await addBlock("image");
  await page.getByRole("button", { name: "사진 고르기" }).click();
  const picker = dialog(page, "사진 고르기");
  await picker.getByRole("button", { name: new RegExp(assetFile.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) }).first().click();
  await picker.getByRole("button", { name: "이 사진 고르기" }).click();
  await expect(picker).toBeHidden();
  await expect(page.getByText(assetFile).first()).toBeVisible();

  await page.getByRole("button", { name: "초안 저장", exact: true }).click();
  await expect(page.getByText(/초안을 저장했습니다/)).toBeVisible();
  expect(await anonymousStatus(PATH), "A03: 초안만 있는 페이지").toBe(404);

  const preview = page.getByRole("complementary", { name: "미리보기" });
  await preview.getByRole("button", { name: "모바일" }).click();
  const frameElement = preview.locator('iframe[title="모바일 미리보기"]');
  await expect(frameElement).toBeVisible();
  const frame = preview.frameLocator('iframe[title="모바일 미리보기"]');
  await expect(frame.getByText(OLD_TEXT)).toBeVisible({ timeout: 40_000 });
  await expect(frame.locator(`img[src*="${assetId}"]`)).toBeAttached();
  expect(await frameElement.evaluate((node: HTMLElement) => node.offsetWidth)).toBe(390);
  expect(await frame.locator("html").evaluate(() => window.innerWidth)).toBe(390);
  expect(await anonymousStatus(PATH), "미리보기는 공개하지 않는다").toBe(404);

  await publish(page);
  const published = await anonymousHtml(PATH);
  expect(published).toContain(OLD_TEXT);
  expect(published).toContain(assetId);
});

test("A01: 메뉴에 연결하고 순서를 바꾸면 방문자 메뉴에서 찾아갈 수 있다", async ({ page, browser }) => {
  const manager = await Admin.as("manager");
  const tree = await manager.ok("GET", "/menus");
  const parent = tree.items.find((node: any) => node.label === PARENT);
  const sibling: string = parent.children.at(-1).label;
  await manager.dispose();
  const label = `[E2E] 부서 ${RUN}`;

  await page.goto("/cms/menus");
  await page.getByRole("button", { name: "새 메뉴 추가" }).click();
  const form = dialog(page, "새 메뉴 추가");
  await form.getByRole("textbox", { name: "메뉴 이름" }).fill(label);
  await form.getByRole("combobox", { name: "누르면 어디로 갈까요?" }).selectOption("page");
  await form.getByRole("combobox", { name: "연결할 페이지" }).selectOption(String(pageId));
  await form.getByRole("combobox", { name: "어느 묶음 아래에 둘까요?" }).selectOption(String(parent.id));
  await form.getByRole("button", { name: "추가하기" }).click();
  await expect(page.getByText("메뉴를 추가했습니다.")).toBeVisible();
  await page.getByRole("button", { name: `${label} 위로`, exact: true }).click();
  await expect(page.getByText("메뉴 순서를 바꿨습니다.")).toBeVisible();

  const anonymous = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  try {
    const site = await anonymous.newPage();
    await site.goto("/");
    const nav = site.getByRole("navigation", { name: "주 메뉴" });
    const top = nav.getByRole("button", { name: PARENT });
    const link = nav.getByRole("link", { name: label });
    await expect(async () => {
      await top.click();
      await expect(link).toBeVisible({ timeout: 1_000 });
    }).toPass({ timeout: 30_000 });
    const names = await nav.getByRole("link").allInnerTexts();
    const mine = names.findIndex((name) => name.includes(label));
    const other = names.findIndex((name) => name.startsWith(sibling));
    expect(other, `'${sibling}' 메뉴`).toBeGreaterThanOrEqual(0);
    expect(mine, "위로 옮긴 순서가 방문자 메뉴에 반영").toBeLessThan(other);
    await link.click();
    await expect(site).toHaveURL(new RegExp(`${PATH}$`));
    await expect(site.getByRole("heading", { level: 1, name: TITLE })).toBeVisible();
    await expect(site.getByText(OLD_TEXT)).toBeVisible();
  } finally {
    await anonymous.close();
  }
});

test("A03·A05: 고친 초안은 게시 전까지 안 보이고, 버전 1 복원으로 되돌린다", async ({ page }) => {
  await openEditor(page);
  await page.getByRole("button", { name: "모두 펼치기" }).click();
  const editor = page.getByRole("textbox", { name: "본문" });
  await editor.click();
  await page.keyboard.press("Control+A");
  await page.keyboard.type(NEW_TEXT);
  await expect(editor).toHaveText(NEW_TEXT);
  await page.getByRole("button", { name: "초안 저장", exact: true }).click();
  await expect(page.getByText(/초안을 저장했습니다/)).toBeVisible();

  let html = await anonymousHtml(PATH);
  expect(html).toContain(OLD_TEXT);
  expect(html).not.toContain(NEW_TEXT);

  await publish(page);
  html = await anonymousHtml(PATH);
  expect(html).toContain(NEW_TEXT);
  expect(html).not.toContain(OLD_TEXT);

  await page.getByRole("button", { name: "변경 기록" }).click();
  const history = dialog(page, "변경 기록");
  await history.getByRole("listitem").filter({ has: page.getByText("버전 1", { exact: true }) }).getByRole("button", { name: "이 버전으로 복원" }).click();
  await dialog(page, /버전 1.*복원/).getByRole("button", { name: "이 버전으로 복원" }).click();
  await expect(page.getByText("버전 1의 내용으로 복원해 게시했습니다.")).toBeVisible();

  html = await anonymousHtml(PATH);
  expect(html).toContain(OLD_TEXT);
  expect(html).not.toContain(NEW_TEXT);
});

test("정리: 메뉴 삭제 → 게시 취소 → 페이지 삭제 후 같은 주소를 다시 쓸 수 있다", async ({ page }) => {
  const label = `[E2E] 부서 ${RUN}`;
  await page.goto("/cms/menus");
  await page.getByRole("button", { name: `${label} 지우기` }).click();
  await dialog(page, "메뉴를 지울까요?").getByRole("button", { name: "지우기" }).click();
  await expect(page.getByText(`‘${label}’ 메뉴를 지웠습니다.`)).toBeVisible();
  expect(await anonymousHtml("/")).not.toContain(RUN);

  await openEditor(page);
  await page.getByRole("button", { name: "게시 취소", exact: true }).click();
  await dialog(page, "게시 취소").getByRole("button", { name: "게시 취소하기" }).click();
  await expect(page.getByText("게시를 취소했습니다. 방문자에게는 보이지 않습니다.")).toBeVisible();
  expect(await anonymousStatus(PATH)).toBe(404);

  const manager = await Admin.as("manager");
  const anon = await visitor();
  try {
    const slug = (await manager.ok("GET", `/pages/${pageId}`)).slug;
    await page.getByRole("button", { name: "설정", exact: true }).click();
    await page.getByRole("button", { name: "이 페이지 삭제" }).click();
    await dialog(page, "페이지 삭제").getByRole("button", { name: "삭제", exact: true }).click();
    await expect(page.getByText("페이지를 삭제했습니다.")).toBeVisible();
    await expect(page).toHaveURL(/\/cms\/pages$/);
    expect((await anon.get(PATH)).status()).toBe(404);
    const again = await manager.post("/pages", { title: TITLE, slug, path: PATH });
    expect(again.status, `같은 주소·slug 로 다시 만들기: ${JSON.stringify(again.body)}`).toBe(201);
    await manager.ok("DELETE", `/pages/${again.body.id}`);
    expect((await anon.get(PATH)).status()).toBe(404);
  } finally {
    await manager.dispose();
    await anon.dispose();
  }
});
