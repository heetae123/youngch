import "server-only";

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
const BACKEND = (process.env.BACKEND_INTERNAL_URL ?? "http://127.0.0.1:8010").replace(/\/$/, "");

export class BackendError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function getJson<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T> {
  const url = new URL(`${BACKEND}/api/v1/public${path}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== "") url.searchParams.set(key, String(value));
  }
  const response = await fetch(url, { cache: "no-store", headers: { Accept: "application/json" } });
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
async function getOrNull<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T | null> {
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
  search: (q: string, page = 1) => getJson<Paginated<SearchResult>>("/search", { q, page }),
  sitemap: () => getJson<SitemapData>("/sitemap"),
};
