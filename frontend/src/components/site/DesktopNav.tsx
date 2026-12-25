"use client";

import { ChevronDown } from "lucide-react";
import { usePathname } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import type { MenuNode } from "@/lib/api/types";
import { findTrail, menuPath } from "@/lib/site/menu";
import { MenuLink } from "./MenuLink";

/** 데스크톱 대메뉴: 마우스를 올리거나 클릭·Enter 로 그 메뉴 바로 아래에 펼치고, Esc·초점 이탈로 닫는다. 한 줄에 다 들어가지 않으면 줄을 바꾼다. */
export function DesktopNav({ items }: { items: MenuNode[] }) {
  const pathname = usePathname();
  // 열림 상태에 열 때의 주소를 함께 둔다 → 화면을 옮기면 저절로 닫힌다.
  const [state, setState] = useState<{ id: number; path: string; byHover: boolean } | null>(null);
  const openId = state && state.path === pathname ? state.id : null;
  const root = useRef<HTMLElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const here = menuPath(pathname);
  const activeTop = findTrail(items, here)[0]?.id;

  const cancel = () => {
    if (timer.current) clearTimeout(timer.current);
  };
  const close = () => {
    cancel();
    setState(null);
  };

  // 펼친 칸을 누른 메뉴 바로 아래에 둔다. 화면 오른쪽을 넘으면 넘는 만큼 왼쪽으로 당긴다.
  useLayoutEffect(() => {
    if (openId === null) return;
    const panel = document.getElementById(`mega-${openId}`);
    const trigger = root.current?.querySelector(`[data-menu="${openId}"]`);
    if (!panel?.offsetParent || !trigger) return;
    const edge = 16;
    const rightmost = document.documentElement.clientWidth - edge - panel.offsetWidth;
    const left = Math.max(edge, Math.min(trigger.getBoundingClientRect().left, rightmost));
    panel.style.left = `${left - panel.offsetParent.getBoundingClientRect().left}px`;
  }, [openId]);

  // 터치 기기·Safari 는 누른 버튼에 초점을 주지 않으므로 바깥 누름도 따로 닫는다.
  useEffect(() => {
    if (openId === null) return;
    const onDown = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setState(null);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [openId]);

  return (
    <nav
      ref={root}
      aria-label="주 메뉴"
      className="hidden min-w-0 self-stretch lg:flex"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) close();
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && openId !== null) {
          event.currentTarget.querySelector<HTMLButtonElement>(`[data-menu="${openId}"]`)?.focus();
          close();
        }
      }}
    >
      <ul className="flex min-w-0 flex-wrap justify-end">
        {items.map((top) => {
          if (top.children.length === 0) {
            return (
              <li key={top.id} className="flex min-w-0 items-center">
                <MenuLink node={top} current={here} className="min-w-0 font-semibold" oneLine />
              </li>
            );
          }
          const open = openId === top.id;
          const direct = top.children.filter((child) => child.children.length === 0);
          const groups = top.children.filter((child) => child.children.length > 0);
          return (
            <li
              key={top.id}
              className="flex min-w-0 items-stretch"
              onPointerEnter={(event) => {
                if (event.pointerType !== "mouse") return;
                cancel();
                if (!open) setState({ id: top.id, path: pathname, byHover: true });
              }}
              onPointerLeave={(event) => {
                if (event.pointerType !== "mouse") return;
                cancel();
                timer.current = setTimeout(() => setState(null), 180);
              }}
            >
              <button
                type="button"
                data-menu={top.id}
                aria-expanded={open}
                aria-controls={`mega-${top.id}`}
                aria-current={activeTop === top.id ? "true" : undefined}
                title={top.label}
                onClick={() => setState(open && !state?.byHover ? null : { id: top.id, path: pathname, byHover: false })}
                className={`tap relative flex min-w-0 cursor-pointer items-center gap-1 px-3 font-semibold hover:text-primary xl:px-4 ${open || activeTop === top.id ? "text-primary" : "text-ink"}`}
              >
                <span className="truncate">{top.label}</span>
                <ChevronDown className={`size-4 shrink-0 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
                <span className={`absolute inset-x-3 bottom-0 h-[3px] rounded-t ${activeTop === top.id ? "bg-accent" : "bg-transparent"}`} aria-hidden />
              </button>
              <div id={`mega-${top.id}`} hidden={!open} className="absolute top-full w-max max-w-[calc(100vw-2rem)] rounded-b-card border border-line bg-surface shadow-lg">
                <div className="flex max-h-[calc(100vh-6rem)] items-start gap-3 overflow-y-auto p-3">
                  {(direct.length > 0 || top.href) && (
                    <ul className="w-56 shrink-0">
                      {top.href && (
                        <li>
                          <MenuLink node={{ ...top, label: `${top.label} 처음` }} current={here} onNavigate={close} />
                        </li>
                      )}
                      {direct.map((leaf) => (
                        <li key={leaf.id}>
                          <MenuLink node={leaf} current={here} onNavigate={close} />
                        </li>
                      ))}
                    </ul>
                  )}
                  {groups.length > 0 && (
                    // 묶음이 셋 이상이면 두 줄로 접어, 펼친 칸이 누른 메뉴에서 멀리 뻗지 않게 한다.
                    <div className={`grid items-start gap-x-3 gap-y-4 pt-2 ${groups.length > 2 ? "grid-cols-2" : ""} ${direct.length > 0 || top.href ? "border-l border-line pl-3" : ""}`}>
                      {groups.map((group) => (
                        <div key={group.id} className={group.children.length > 5 ? "w-72" : "w-40"}>
                          <p className="mb-1 border-b border-line px-3 pb-2 font-bold text-accent">{group.label}</p>
                          <ul className={group.children.length > 5 ? "grid grid-cols-2 gap-x-2" : ""}>
                            {group.href && (
                              <li>
                                <MenuLink node={{ ...group, label: `${group.label} 처음` }} current={here} onNavigate={close} />
                              </li>
                            )}
                            {group.children.map((leaf) => (
                              <li key={leaf.id}>
                                <MenuLink node={leaf} current={here} onNavigate={close} />
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
