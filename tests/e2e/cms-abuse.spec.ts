/** 금지된 일이 실제로 막히는지 관리 API 로 확인한다. 임시 계정은 지울 수 없어(계정 삭제 없음) 다시 쓰고 비활성으로 남긴다. */
import { randomBytes } from "node:crypto";

import { expect, request, test } from "@playwright/test";

import { Admin, anonymousStatus, apiLogin, API_URL, BASE_URL, boardBySlug, runId } from "./helpers";

const RUN = runId();
const strongPassword = (): string => `${randomBytes(18).toString("base64url")}!aA7`;
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");

let admin: Admin;
const temporary: number[] = [];

test.beforeAll(async () => {
  admin = await Admin.as("admin");
});

test.afterAll(async () => {
  for (const id of temporary) await admin.ok("PATCH", `/users/${id}`, { is_active: false });
  await admin.dispose();
});

async function findUser(username: string): Promise<any> {
  const list = await admin.ok("GET", `/users?q=${username}`);
  return (list.results ?? list).find((user: any) => user.username === username);
}

/**
 * 임시 계정을 만들거나(이전 실행의 것은 다시 켠다) 임시 비밀번호를 건 뒤 API 로 한 번 로그인한다.
 * 비밀번호는 메모리에만 둔다.
 */
async function throwaway(username: string, roles: string[]): Promise<{ id: number; session: Admin; temporaryPassword: string }> {
  let user = await findUser(username);
  if (!user) {
    user = await admin.ok("POST", "/users", { username, display_name: `[E2E] ${username}`, password: strongPassword(), role_codes: roles });
  } else {
    await admin.ok("PATCH", `/users/${user.id}`, { is_active: true, role_codes: roles });
  }
  temporary.push(user.id);
  const temporaryPassword = strongPassword();
  await admin.ok("POST", `/users/${user.id}/set-password`, { new_password: temporaryPassword });
  const context = await request.newContext({ baseURL: BASE_URL });
  await apiLogin(context, username, temporaryPassword);
  return { id: user.id, session: new Admin(context), temporaryPassword };
}

test("manager 는 계정을 보거나 만들 수 없다", async () => {
  const manager = await Admin.as("manager");
  try {
    expect((await manager.get("/users")).status).toBe(403);
    const username = `e2e-forbidden-${RUN}`;
    const created = await manager.post("/users", { username, password: strongPassword(), role_codes: [] });
    if (created.status === 201) temporary.push(created.body.id);
    expect(created.status).toBe(403);
    expect(await findUser(username)).toBeUndefined();
  } finally {
    await manager.dispose();
  }
});

test("admin 은 자기 시스템 관리자 역할을 떼거나 자신을 비활성화할 수 없다", async () => {
  const me = await admin.ok("GET", "/auth/me");
  expect(me.roles.map((role: any) => role.code)).toContain("sysadmin");
  expect([403, 409]).toContain((await admin.patch(`/users/${me.id}`, { role_codes: [] })).status);
  expect([403, 409]).toContain((await admin.patch(`/users/${me.id}`, { is_active: false })).status);
  const after = await admin.ok("GET", `/users/${me.id}`);
  expect(after.is_active).toBe(true);
  expect(after.roles.map((role: any) => role.code)).toContain("sysadmin");
});

test("임시 비밀번호 상태에서는 auth/* 와 공통값 밖의 모든 관리 API 가 403, 비활성화하면 기존 세션도 끊긴다", async () => {
  test.setTimeout(300_000);
  // 시스템 관리자 역할을 줘서, 403 이 '권한 없음'이 아니라 비밀번호 변경 요구 때문임을 확인한다.
  const { id, session, temporaryPassword } = await throwaway("e2e-pwchange", ["sysadmin"]);
  try {
    // OpenAPI 정본은 백엔드에 직접 요청한다(프런트 rewrite 는 끝 슬래시를 떼어 낸다). 쿠키는 도메인이 달라 직접 싣는다.
    const { cookies } = await admin.context.storageState();
    const cookie = cookies.map((item) => `${item.name}=${item.value}`).join("; ");
    const schemaReply = await admin.context.get(`${API_URL}/api/v1/schema/?format=json`, { headers: { Cookie: cookie } });
    expect(schemaReply.status()).toBe(200);
    const schema = await schemaReply.json();
    const endpoints: [string, string][] = [];
    for (const [path, operations] of Object.entries<Record<string, unknown>>(schema.paths)) {
      if (!path.startsWith("/api/v1/admin/") || path.startsWith("/api/v1/admin/auth/")) continue;
      // 비밀번호 변경 화면이 쓰는 공통값(최소 길이 등). 아래에서 내용을 따로 확인한다.
      if (path.replace(/\/$/, "") === "/api/v1/admin/config") continue;
      // 존재하지 않는 대상으로 바꿔, 만약 검사가 뚫려 있어도 데이터가 바뀌지 않게 한다.
      const concrete = path
        .replace("/api/v1/admin", "")
        .replace("{asset_id}", "00000000-0000-0000-0000-000000000000")
        .replace("{key}", "e2e-none")
        .replace("{kind}", "page")
        .replace(/\{[^}]+\}/g, "999999999");
      for (const method of Object.keys(operations)) endpoints.push([method.toUpperCase(), concrete]);
    }
    expect(endpoints.length).toBeGreaterThan(40);
    const open: string[] = [];
    for (const [method, path] of endpoints) {
      const reply = await session.call(method, path, method === "GET" || method === "DELETE" ? {} : { data: {} });
      if (reply.status !== 403 || reply.body?.error?.code !== "password_change_required") open.push(`${method} ${path} → ${reply.status} ${reply.body?.error?.code ?? ""}`);
    }
    expect(open, `${endpoints.length}개 중 막히지 않은 것`).toEqual([]);
    expect((await session.get("/auth/me")).status).toBe(200);
    const shared = await session.ok("GET", "/config");
    expect(Object.keys(shared).sort()).toEqual(["menu_max_depth", "password_min_length", "reserved_prefixes", "site_name", "upload"]);

    const next = strongPassword();
    expect((await session.post("/auth/password", { old_password: temporaryPassword, new_password: next })).status).toBe(204);
    expect((await session.get("/users")).status, "비밀번호를 바꾸면 열린다").toBe(200);

    await admin.ok("PATCH", `/users/${id}`, { is_active: false });
    expect([401, 403]).toContain((await session.get("/users")).status);
    expect([401, 403]).toContain((await session.get("/auth/me")).status);
  } finally {
    await session.dispose();
  }
});

test("게시 권한 없는 SEO 담당자는 og 이미지를 바꿔 파일을 공개할 수 없다", async () => {
  // 시드 manager 는 게시 권한도 있으므로, content-manager 역할만 가진 임시 계정을 쓴다(seo.manage O, *.publish X).
  const { session, temporaryPassword } = await throwaway("e2e-seo-nopublish", ["content-manager"]);
  let assetId: string | undefined;
  let pageId: number | undefined;
  let before: any;
  try {
    expect((await session.post("/auth/password", { old_password: temporaryPassword, new_password: strongPassword() })).status).toBe(204);
    const me = await session.ok("GET", "/auth/me");
    expect(me.capabilities).toContain("seo.manage");
    expect(me.capabilities).not.toContain("page.publish");

    const pages = await admin.ok("GET", "/pages?q=" + encodeURIComponent("인사말"));
    pageId = pages.results.find((page: any) => page.path === "/about/greeting").id;
    before = await admin.ok("GET", `/seo/page/${pageId}`);

    const upload = await session.call("POST", "/media", { multipart: { file: { name: `e2e-og-${RUN}.png`, mimeType: "image/png", buffer: PNG } } });
    expect(upload.status, JSON.stringify(upload.body)).toBe(201);
    assetId = upload.body.id;
    const url: string = upload.body.url;
    expect(await anonymousStatus(url)).toBe(404);

    const unchanged = { title: before.title ?? "", description: before.description ?? "", noindex: before.noindex ?? false, og_asset_id: before.og_asset_id ?? null };
    // 양성 대조: 같은 계정이 이미지를 그대로 두는 수정은 할 수 있다.
    expect((await session.put(`/seo/page/${pageId}`, unchanged)).status).toBe(200);
    const attack = await session.put(`/seo/page/${pageId}`, { ...unchanged, og_asset_id: assetId });
    expect(attack.status, JSON.stringify(attack.body)).toBe(403);
    expect(await anonymousStatus(url)).toBe(404);
    expect((await admin.ok("GET", `/seo/page/${pageId}`)).og_asset_id ?? null).toBe(unchanged.og_asset_id);
  } finally {
    await session.dispose();
    if (pageId && assetId) {
      const now = await admin.ok("GET", `/seo/page/${pageId}`);
      if (now.og_asset_id === assetId) await admin.put(`/seo/page/${pageId}`, before);
    }
    if (assetId) await admin.ok("DELETE", `/media/${assetId}`);
  }
});

test("리디렉션은 바깥 주소와 자기 자신으로 만들 수 없다", async () => {
  const cases = [
    { source_path: `/e2e-out-${RUN}`, target_path: "https://evil.example.com/x" },
    { source_path: `/e2e-proto-${RUN}`, target_path: "//evil.example.com/x" },
    { source_path: `/e2e-loop-${RUN}`, target_path: `/e2e-loop-${RUN}` },
  ];
  for (const data of cases) {
    const reply = await admin.post("/redirects", { ...data, status_code: 301, is_active: true });
    if (reply.status === 201) await admin.ok("DELETE", `/redirects/${reply.body.id}`);
    expect(reply.status, `${data.source_path} → ${data.target_path}`).toBe(400);
    expect(await anonymousStatus(data.source_path)).toBe(404);
  }
});

test("지난 lock_version 으로 다시 게시하면 409", async () => {
  const manager = await Admin.as("manager");
  let id: number | undefined;
  try {
    const board = await boardBySlug(manager, "notice");
    const post = await manager.ok("POST", "/posts", { board_id: board.id, title: `[E2E] 재전송 ${RUN}`, body: "<p>처음</p>" });
    id = post.id;
    const saved = await manager.ok("PUT", `/posts/${id}/draft`, { title: `[E2E] 재전송 새 제목 ${RUN}`, body: "<p>새</p>", attachments: [], lock_version: post.lock_version });
    const stale = await manager.post(`/posts/${id}/publish`, { lock_version: post.lock_version });
    expect(stale.status).toBe(409);
    expect(await anonymousStatus(`/news/notice/${id}`)).toBe(404);

    await manager.ok("POST", `/posts/${id}/publish`, { lock_version: saved.lock_version });
    const replay = await manager.post(`/posts/${id}/publish`, { lock_version: saved.lock_version });
    expect(replay.status, "같은 게시 요청 재전송").toBe(409);
  } finally {
    if (id) await manager.ok("DELETE", `/posts/${id}`);
    await manager.dispose();
  }
});
