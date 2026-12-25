"use client";

import { useEffect } from "react";

import { COPY } from "@/lib/copy";

/**
 * 저장하지 않은 변경이 있으면 새로고침·창 닫기·링크 이동·뒤로 가기 전에 묻는다.
 * 한 화면의 여러 조각이 함께 써도 한 번만 묻는다.
 *
 * 뒤로 가기는 막을 수 없고 끝난 뒤에야 알 수 있다. 그래서 입력이 시작되면 같은 주소를 방문 기록에 한 칸 겹쳐 두고,
 * 겹친 칸에서 그 아래 칸으로 내려온 순간에 묻는다. 저장했으면 묻지 않고 한 칸 더 내려가 원래 가려던 곳으로 보낸다.
 */
const MARK = "ychLeaveGuard";

/** 지금 화면에서 이 확인을 쓰는 조각 수. 편집 화면이 아니면 0. */
let mounted = 0;
/** 저장하지 않은 변경이 있는 조각 수. */
let unsaved = 0;
/** 지금 겹친 칸 위에 있으면 그 주소. */
let overlaid: string | null = null;
let installed = false;

/** 버튼으로 화면을 옮기기 전에 부른다. 떠나도 되면 true. */
export function confirmLeave(): boolean {
  return unsaved === 0 || window.confirm(COPY.unsavedLeave);
}

function isMarked(state: unknown): boolean {
  return Boolean((state as Record<string, unknown> | null)?.[MARK]);
}

function onPopState(event: PopStateEvent): void {
  const steppedDown = mounted > 0 && overlaid === window.location.href && !isMarked(event.state);
  overlaid = isMarked(event.state) ? window.location.href : null;
  if (!steppedDown) return;
  // 화면은 그대로이므로 Next 가 다시 그리지 않게 한다.
  event.stopImmediatePropagation();
  // 다시 겹치지(pushState) 않고 앞으로 돌아간다. 누른 것 없이 만든 기록은 브라우저가 뒤로 가기에서 건너뛴다.
  if (confirmLeave()) window.history.back();
  else window.history.forward();
}

/**
 * 겹쳐 둔 칸에서 내려온다. 저장한 뒤 이 화면의 기록을 다른 주소로 바꾸기(replace) 전에 부른다.
 * 그러지 않으면 겹친 칸만 바뀌고 그 아래에 저장 전 화면이 남아, 뒤로 가면 빈 작성 화면이 나온다.
 */
export function leaveOverlay(): Promise<void> {
  if (overlaid !== window.location.href) return Promise.resolve();
  overlaid = null;
  return new Promise((resolve) => {
    const onArrive = (event: PopStateEvent) => {
      event.stopImmediatePropagation();
      resolve();
    };
    window.addEventListener("popstate", onArrive, { capture: true, once: true });
    window.history.back();
  });
}

function onClick(event: MouseEvent): void {
  if (unsaved === 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const target = event.target as Element | null;
  const anchor = target?.closest?.<HTMLAnchorElement>("a[href]");
  if (!anchor || anchor.target === "_blank" || anchor.hasAttribute("download")) return;
  // 편집기 본문·미리보기 안의 링크는 눌러도 화면을 떠나지 않는다.
  if (anchor.pathname === window.location.pathname || anchor.closest("[contenteditable], [data-no-leave]")) return;
  if (!confirmLeave()) {
    event.preventDefault();
    event.stopPropagation();
  }
}

function onBeforeUnload(event: BeforeUnloadEvent): void {
  event.preventDefault();
  event.returnValue = "";
}

function install(): void {
  if (installed) return;
  installed = true;
  window.addEventListener("popstate", onPopState, true);
  document.addEventListener("click", onClick, true);
}

export function useLeaveGuard(dirty: boolean): void {
  useEffect(() => {
    install();
    mounted += 1;
    // 화면을 새로 열 때마다 지금 칸을 보고 다시 정한다. 링크로 떠났다가 같은 주소로 돌아오면 예전 값이 남아 있다.
    if (mounted === 1) overlaid = isMarked(window.history.state) ? window.location.href : null;
    return () => {
      mounted -= 1;
    };
  }, []);

  useEffect(() => {
    if (!dirty) return;
    unsaved += 1;
    if (unsaved === 1) {
      window.addEventListener("beforeunload", onBeforeUnload);
      if (overlaid !== window.location.href) {
        // state 를 그대로 넘기면 Next 는 화면 이동으로 보지 않는다.
        window.history.pushState({ ...window.history.state, [MARK]: true }, "", window.location.href);
        overlaid = window.location.href;
      }
    }
    return () => {
      unsaved -= 1;
      if (unsaved === 0) window.removeEventListener("beforeunload", onBeforeUnload);
    };
  }, [dirty]);
}
