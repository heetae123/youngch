"use client";

import { createContext, useContext } from "react";

import type { CmsConfig, Me } from "@/lib/api/types";

/**
 * 로그인한 관리 계정과 권한. 메뉴·버튼을 숨기는 데만 쓴다(편의).
 * 실제 차단은 서버가 한다 — 여기서 true 여도 API 가 403 을 줄 수 있고, 그때는 안내를 보여 준다.
 */
export interface Session {
  me: Me;
  /** 서버가 정한 한도·규칙과 교회 이름. */
  config: CmsConfig;
  refresh: () => Promise<void>;
}

export const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("CmsShell 안에서만 쓸 수 있습니다.");
  return session;
}

export function hasCap(me: Me, ...capabilities: string[]): boolean {
  return capabilities.some((capability) => me.capabilities.includes(capability));
}

/** 페이지를 하나라도 편집·게시할 수 있는가(전역 권한 또는 위임). */
export function canSeePages(me: Me): boolean {
  return hasCap(me, "page.edit", "page.publish") || me.page_grants.length > 0;
}

export function canSeePosts(me: Me): boolean {
  return hasCap(me, "post.edit", "post.publish") || me.board_grants.length > 0;
}

export function canUseMedia(me: Me): boolean {
  return (
    hasCap(me, "media.upload", "media.manage") ||
    me.board_grants.some((grant) => grant.action === "post.edit") ||
    me.page_grants.some((grant) => grant.action === "page.edit")
  );
}

/**
 * 홈 화면은 위임받은 한두 페이지만 맡은 편집자가 고칠 대상이 아니다. 전역 페이지 권한이 있을 때만 바로가기를 보여 준다.
 * (홈 페이지 하나만 위임받은 드문 경우에는 "일반 페이지" 목록에서 들어간다.)
 */
export function canEditHome(me: Me): boolean {
  return hasCap(me, "page.edit", "page.publish");
}

/** "예배 영상" 바로가기는 게시판 전체를 다루는 사람에게만 보인다. 위임 편집자는 "게시글"에서 자기 게시판만 본다. */
export function canSeeVideoShortcut(me: Me): boolean {
  return hasCap(me, "post.edit", "post.publish");
}
