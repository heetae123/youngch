import "server-only";

import { headers } from "next/headers";

import { BACKEND_URL } from "@/lib/env";

import type {
  MenuNode,
  Paginated,
  PostSummary,
  PublicBoard,
  PublicPage,
  PublicPost,
  PublicSite,
  Resolved,
  SearchResult,
  SitemapData,
} from "./types";

/**
 * 서버(RSC·proxy·route handler)에서 공개 API 를 호출한다.
 * - 항상 no-store: 게시 즉시 반영, 초안 미노출을 캐시 없이 보장(ADR-010).
 * - 쿠키를 넘기지 않는다: 공개 화면은 로그인 여부와 무관하게 같은 결과여야 한다.
 */

/** 백엔드가 멈추면 화면도 끝없이 기다리지 않고 오류 안내를 보여 준다. */
const TIMEOUT_MS = 8000;

export class BackendError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

type Params = Record<string, string | number | undefined>;

async function getJson<T>(path: string, params?: Params, extra?: Record<string, string>): Promise<T> {
  const url = new URL(`${BACKEND_URL}/api/v1/public${path}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== "") url.searchParams.set(key, String(value));
  }
  const response = await fetch(url, { cache: "no-store", headers: { Accept: "application/json", ...extra }, signal: AbortSignal.timeout(TIMEOUT_MS) });
  if (!response.ok) {
    let code = "server_error";
    try {
      code = (await response.json())?.error?.code ?? code;
    } catch {
      /* 본문이 JSON 이 아니면 기본 코드 사용 */
    }
    throw new BackendError(response.status, code, `backend ${response.status} ${path}`);
  }
  return (await response.json()) as T;
}

/** 404 만 null 로 바꾼다(없음·비공개는 구분되지 않는다). 그 외 오류는 그대로 던진다. */
async function getOrNull<T>(path: string, params?: Params): Promise<T | null> {
  try {
    return await getJson<T>(path, params);
  } catch (error) {
    if (error instanceof BackendError && error.status === 404) return null;
    throw error;
  }
}

export const publicApi = {
  site: () => getJson<PublicSite>("/site"),
  menus: () => getJson<{ items: MenuNode[] }>("/menus").then((data) => data.items),
  resolve: (path: string, query = "") => getJson<Resolved>("/resolve", { path, query }),
  home: () => getOrNull<PublicPage>("/home"),
  page: (slug: string) => getOrNull<PublicPage>(`/pages/${encodeURIComponent(slug)}`),
  board: (slug: string) => getOrNull<PublicBoard>(`/boards/${encodeURIComponent(slug)}`),
  posts: (slug: string, params: { page?: number; q?: string; page_size?: number }) =>
    getOrNull<Paginated<PostSummary>>(`/boards/${encodeURIComponent(slug)}/posts`, params),
  post: (slug: string, id: number) => getOrNull<PublicPost>(`/boards/${encodeURIComponent(slug)}/posts/${id}`),
  /** 검색 횟수는 방문자 주소별로 센다. 이 서버 하나로 세지 않도록 방문자 주소를 함께 전한다. */
  search: async (q: string, page = 1) => {
    const visitor = (await headers()).get("x-forwarded-for");
    return getJson<Paginated<SearchResult>>("/search", { q, page }, visitor ? { "X-Forwarded-For": visitor } : undefined);
  },
  sitemap: () => getJson<SitemapData>("/sitemap"),
};
