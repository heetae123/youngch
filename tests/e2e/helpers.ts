import { expect, request } from "@playwright/test";
import type { APIRequestContext, APIResponse, Locator, Page } from "@playwright/test";

import { API_URL, authFile, BASE_URL, type Role } from "./env";

/** 실행마다 다른 값. 만드는 데이터의 제목·주소에 붙인다. */
export const runId = (): string => `${Date.now()}`;

/** 쿠키 없는 방문자. 테스트가 끝나면 dispose 한다. */
export const visitor = (): Promise<APIRequestContext> => request.newContext({ baseURL: BASE_URL });

export interface Reply<T = any> {
  status: number;
  body: T;
}

/** 관리 화면이 쓰는 것과 같은 API(/api/v1/admin, 세션 쿠키 + X-CSRFToken). */
export class Admin {
  constructor(readonly context: APIRequestContext) {}

  static async as(role: Role): Promise<Admin> {
    return new Admin(await request.newContext({ baseURL: BASE_URL, storageState: authFile(role) }));
  }

  private async csrf(): Promise<Record<string, string>> {
    const { cookies } = await this.context.storageState();
    const token = cookies.find((cookie) => cookie.name === "csrftoken")?.value;
    return token ? { "X-CSRFToken": token } : {};
  }

  private async reply<T>(response: APIResponse): Promise<Reply<T>> {
    const text = await response.text();
    let body: unknown = text;
    try {
      body = text ? JSON.parse(text) : null;
    } catch {
      /* JSON 이 아니면 원문 */
    }
    return { status: response.status(), body: body as T };
  }

  url(path: string): string {
    return `${BASE_URL}/api/v1/admin${path}`;
  }

  async call<T = any>(method: string, path: string, options: { data?: unknown; multipart?: Record<string, any> } = {}): Promise<Reply<T>> {
    const response = await this.context.fetch(this.url(path), { method, headers: await this.csrf(), ...options });
    return this.reply<T>(response);
  }

  get<T = any>(path: string): Promise<Reply<T>> {
    return this.call<T>("GET", path);
  }
  post<T = any>(path: string, data: unknown = {}): Promise<Reply<T>> {
    return this.call<T>("POST", path, { data });
  }
  put<T = any>(path: string, data: unknown): Promise<Reply<T>> {
    return this.call<T>("PUT", path, { data });
  }
  patch<T = any>(path: string, data: unknown): Promise<Reply<T>> {
    return this.call<T>("PATCH", path, { data });
  }
  delete<T = any>(path: string): Promise<Reply<T>> {
    return this.call<T>("DELETE", path);
  }

  /** 성공해야 하는 호출(준비·정리). 실패하면 바로 알린다. */
  async ok<T = any>(method: string, path: string, data?: unknown): Promise<T> {
    const reply = await this.call<T>(method, path, data === undefined ? {} : { data });
    expect(reply.status, `${method} ${path} → ${JSON.stringify(reply.body)}`).toBeLessThan(300);
    return reply.body;
  }

  dispose(): Promise<void> {
    return this.context.dispose();
  }
}

/** API 로그인. 로그인 횟수 제한(429)에 걸리면 안내된 시간만큼 기다렸다 다시 한다. */
export async function apiLogin(context: APIRequestContext, username: string, secret: string): Promise<void> {
  const admin = new Admin(context);
  for (let attempt = 0; ; attempt += 1) {
    await admin.get("/auth/csrf");
    const reply = await admin.post("/auth/login", { username, password: secret });
    if (reply.status === 200) return;
    if (reply.status === 429 && attempt < 3) {
      const seconds = Number(reply.body?.error?.retry_after ?? 60);
      console.log(`로그인 횟수 제한: ${seconds}초 기다립니다.`);
      await new Promise((resolve) => setTimeout(resolve, (seconds + 1) * 1000));
      continue;
    }
    throw new Error(`${username} 로그인 실패: ${reply.status} ${JSON.stringify(reply.body?.error ?? reply.body)}`);
  }
}

/** 네이티브 <dialog> 에는 접근 이름이 없어 제목(h2)으로 찾는다. */
export function dialog(page: Page, title: string | RegExp): Locator {
  return page.getByRole("dialog").filter({ has: page.getByRole("heading", { name: title, exact: typeof title === "string" }) });
}

export interface Board {
  id: number;
  slug: string;
  path: string;
  access: string;
}

export async function boardBySlug(admin: Admin, slug: string): Promise<Board> {
  const boards = await admin.ok<Board[]>("GET", "/boards");
  const found = boards.find((board) => board.slug === slug);
  expect(found, `게시판 ${slug}`).toBeTruthy();
  return found!;
}

/** 제목에 runId 가 든 글을 모두 지운다(소프트 삭제). 지운 글의 첨부 asset id 를 돌려준다. */
export async function deletePosts(admin: Admin, id: string): Promise<string[]> {
  const list = await admin.ok<{ results: { id: number }[] }>("GET", `/posts?q=${id}&page_size=100`);
  const assets: string[] = [];
  for (const row of list.results) {
    const detail = await admin.ok("GET", `/posts/${row.id}`);
    for (const item of detail.editing?.attachments ?? []) assets.push(item.asset.id);
    await admin.ok("DELETE", `/posts/${row.id}`);
  }
  return assets;
}

export const anonymousStatus = async (path: string): Promise<number> => {
  const context = await visitor();
  try {
    return (await context.get(path, { maxRedirects: 0 })).status();
  } finally {
    await context.dispose();
  }
};

export const anonymousHtml = async (path: string): Promise<string> => {
  const context = await visitor();
  try {
    const response = await context.get(path);
    expect(response.status(), path).toBe(200);
    return await response.text();
  } finally {
    await context.dispose();
  }
};

export { API_URL, BASE_URL };
