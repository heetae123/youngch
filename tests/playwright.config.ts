import { defineConfig, devices } from "@playwright/test";

import { BASE_URL } from "./e2e/env";

export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  // 테스트가 같은 데이터를 고치므로 한 번에 하나씩 돌린다.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  // dev 서버는 첫 방문 때 컴파일한다.
  timeout: 180_000,
  expect: { timeout: 20_000 },
  reporter: [["list"]],
  outputDir: "./test-results",
  use: {
    baseURL: BASE_URL,
    locale: "ko-KR",
    actionTimeout: 30_000,
    navigationTimeout: 60_000,
    // retries: 0 이라 'on-first-retry' 는 남지 않는다. 처음 실패한 실행의 trace 를 남긴다.
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 }, locale: "ko-KR" },
      grepInvert: /@mobile/,
    },
    {
      name: "mobile",
      use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, locale: "ko-KR" },
      grep: /@mobile/,
    },
  ],
});
