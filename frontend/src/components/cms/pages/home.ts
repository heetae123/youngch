import type { PublicSite } from "@/lib/api/types";

/**
 * 홈 화면으로 지정된 페이지의 내부 이름(slug).
 * 관리 API 의 /site 는 site.manage 권한이 필요하므로, 누구나 읽을 수 있는 공개 사이트 정보를 쓴다.
 */
export async function fetchHomeSlug(): Promise<string | null> {
  try {
    const response = await fetch("/api/v1/public/site", { cache: "no-store" });
    if (!response.ok) return null;
    return ((await response.json()) as PublicSite).home_page_slug;
  } catch {
    return null;
  }
}
