"use client";

import { useEffect } from "react";

import { COPY } from "@/lib/copy";

/**
 * 저장하지 않은 변경이 있을 때 화면을 떠나기 전에 묻는다.
 * 새로 고침·탭 닫기는 beforeunload, 화면 안 링크(사이드바·뒤로 링크)는 클릭을 먼저 가로챈다.
 * 브라우저의 뒤로 가기 버튼은 App Router 에서 안전하게 막을 방법이 없어 다루지 않는다.
 */
export function useLeaveGuard(dirty: boolean): void {
  useEffect(() => {
    if (!dirty) return;
    const beforeUnload = (event: BeforeUnloadEvent) => event.preventDefault();
    const click = (event: MouseEvent) => {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
      const anchor = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      // 새 탭으로 열리는 링크와, 편집기·미리보기 안의 예시 링크는 화면을 떠나지 않는다.
      if (!anchor || anchor.target === "_blank" || anchor.getAttribute("href")?.startsWith("#") || anchor.closest("[contenteditable], [data-no-leave]")) return;
      if (!window.confirm(COPY.unsavedLeave)) {
        event.preventDefault();
        event.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", beforeUnload);
    window.addEventListener("click", click, true);
    return () => {
      window.removeEventListener("beforeunload", beforeUnload);
      window.removeEventListener("click", click, true);
    };
  }, [dirty]);
}
