import "server-only";

import { connection } from "next/server";
import { cache } from "react";

import { publicApi } from "@/lib/api/server";
import type { MenuNode, PublicSite } from "@/lib/api/types";
import { COPY } from "@/lib/copy";

/** 요청 한 번 안에서만 중복 호출을 없앤다(응답 캐시 아님 — ADR-010). */

const FALLBACK_SITE: PublicSite = {
  identity: { name: COPY.siteName, tagline: "", logo: null },
  contact: { address: "", phone: "", fax: "", email: "", office_hours: "" },
  footer: { copyright: `© ${COPY.siteName}`, links: [] },
  social: { youtube: "", instagram: "", blog: "" },
  seo: { default_title: COPY.siteName, title_suffix: ` | ${COPY.siteName}`, default_description: "", og_image: null },
  verification: { naver: "", google: "" },
  theme: {},
  home_page_slug: null,
};

/** 머리말·바닥글은 백엔드가 잠시 멈춰도 화면이 깨지지 않아야 한다(레이아웃 오류는 error.tsx 가 잡지 못한다). */
export const getSite = cache(async (): Promise<PublicSite> => {
  // 요청 시점 렌더링임을 먼저 알린다. 빌드 때 정적 렌더링을 시도하다가 아래 catch 가 그 신호를 오류로 삼키지 않게 한다.
  await connection();
  try {
    return await publicApi.site();
  } catch (error) {
    console.error("[site] 사이트 설정을 불러오지 못했습니다", error);
    return FALLBACK_SITE;
  }
});

export const getMenus = cache(async (): Promise<MenuNode[]> => {
  await connection();
  try {
    return await publicApi.menus();
  } catch (error) {
    console.error("[site] 메뉴를 불러오지 못했습니다", error);
    return [];
  }
});

export const resolvePath = cache((path: string) => publicApi.resolve(path));
export const getPage = cache((slug: string) => publicApi.page(slug));
export const getHome = cache(() => publicApi.home());
export const getBoard = cache((slug: string) => publicApi.board(slug));
export const getPost = cache((slug: string, id: number) => publicApi.post(slug, id));
