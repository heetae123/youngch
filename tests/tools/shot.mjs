// 화면 캡처 도구: 데스크톱(1280)·모바일(390) 스크린샷을 찍어 눈으로 확인한다.
// 사용: node tools/shot.mjs <url> <out.png> [width=1280] [--full] [--login user:pass] [--wait ms] [--click "selector"]...
import { chromium } from "@playwright/test";

const args = process.argv.slice(2);
const [url, out] = args;
if (!url || !out) {
  console.error('usage: node tools/shot.mjs <url> <out.png> [width] [--full] [--login user:pass] [--wait ms] [--click "selector"]');
  process.exit(2);
}
const width = Number(args[2] && !args[2].startsWith("--") ? args[2] : 1280);
const full = args.includes("--full");
const option = (name) => {
  const index = args.indexOf(name);
  return index >= 0 ? args[index + 1] : null;
};
const clicks = args.flatMap((value, index) => (value === "--click" ? [args[index + 1]] : []));
const login = option("--login");
const wait = Number(option("--wait") ?? 600);

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width, height: width < 600 ? 844 : 900 },
  deviceScaleFactor: 1,
  isMobile: width < 600,
  hasTouch: width < 600,
  locale: "ko-KR",
});
const page = await context.newPage();
const problems = [];
page.on("console", (message) => {
  if (message.type() === "error") problems.push(`console: ${message.text()}`);
});
page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));

const origin = new URL(url).origin;
if (login) {
  const [username, ...rest] = login.split(":");
  await page.goto(`${origin}/cms/login`, { waitUntil: "networkidle" });
  await page.getByLabel("아이디").fill(username);
  await page.getByLabel("비밀번호").fill(rest.join(":"));
  await page.getByRole("button", { name: "로그인" }).click();
  await page.waitForURL((target) => !target.pathname.endsWith("/cms/login"), { timeout: 15000 });
}
const response = await page.goto(url, { waitUntil: "networkidle" });
for (const selector of clicks) {
  await page.locator(selector).first().click();
  await page.waitForTimeout(300);
}
await page.waitForTimeout(wait);
await page.screenshot({ path: out, fullPage: full });

// 가로 넘침(모바일 가로 스크롤) 자동 점검
const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
console.log(JSON.stringify({ url, status: response?.status() ?? null, width, overflowPx: overflow, problems }, null, 1));
await browser.close();
