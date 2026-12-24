"use client";

import { useEffect } from "react";

import { COPY } from "@/lib/copy";

/** 저장하지 않은 변경이 있으면 새로고침·창 닫기·화면 안 링크 이동 전에 확인한다. */
export function useLeaveGuard(dirty: boolean): void {
  useEffect(() => {
    if (!dirty) return;
    const beforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    // Next 의 화면 이동은 beforeunload 를 거치지 않으므로 링크 클릭을 먼저 가로챈다.
    const click = (event: MouseEvent) => {
      const anchor = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!anchor || anchor.target === "_blank" || anchor.hasAttribute("download") || event.metaKey || event.ctrlKey || event.shiftKey) return;
      if (anchor.pathname === window.location.pathname) return;
      if (!window.confirm(COPY.unsavedLeave)) {
        event.preventDefault();
        event.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", beforeUnload);
    document.addEventListener("click", click, true);
    return () => {
      window.removeEventListener("beforeunload", beforeUnload);
      document.removeEventListener("click", click, true);
    };
  }, [dirty]);
}
