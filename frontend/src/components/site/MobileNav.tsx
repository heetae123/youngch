"use client";

import { ChevronDown, Home, Menu, Search, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import type { MenuNode } from "@/lib/api/types";
import { findTrail, menuPath } from "@/lib/site/menu";
import { MenuLink } from "./MenuLink";

/** 모바일 서랍 메뉴. 네이티브 <dialog> 로 초점 가두기·Esc·배경 비활성을 처리한다. 햄버거 → 대메뉴 → 항목(3탭). */
export function MobileNav({ items, siteName }: { items: MenuNode[]; siteName: string }) {
  const pathname = usePathname();
  const here = menuPath(pathname);
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState<number | null>(null);

  const show = () => {
    setExpanded(findTrail(items, here)[0]?.id ?? null);
    dialog.current?.showModal();
    setOpen(true);
  };
  const close = () => dialog.current?.close();

  useEffect(() => {
    dialog.current?.close();
  }, [pathname]);

  useEffect(() => {
    if (!open) return;
    const root = document.documentElement;
    const previous = root.style.overflow;
    root.style.overflow = "hidden";
    const desktop = window.matchMedia("(min-width: 1024px)");
    const onChange = () => desktop.matches && dialog.current?.close();
    desktop.addEventListener("change", onChange);
    return () => {
      root.style.overflow = previous;
      desktop.removeEventListener("change", onChange);
    };
  }, [open]);

  const rowClass = "tap flex min-h-14 w-full items-center gap-2 px-5 text-left text-lg font-semibold";

  return (
    <div className="lg:hidden">
      <button type="button" onClick={show} aria-expanded={open} aria-controls="mobile-menu" className="tap site-menu-button inline-flex cursor-pointer flex-col items-center justify-center rounded-lg px-2 text-ink hover:bg-soft">
        <Menu className="size-6" aria-hidden />
        <span className="text-xs font-medium leading-tight">메뉴</span>
      </button>
      <dialog
        id="mobile-menu"
        ref={dialog}
        aria-label="전체 메뉴"
        onClose={() => setOpen(false)}
        onClick={(event) => {
          if (event.target === event.currentTarget) close();
        }}
        className="site-drawer bg-surface text-ink"
      >
        <div className="flex h-full flex-col">
          <div className="flex items-center justify-between gap-3 border-b border-line py-2 pl-5 pr-2">
            <p className="min-w-0 truncate font-heading text-lg font-bold text-primary">{siteName}</p>
            <button type="button" onClick={close} className="tap inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-lg px-3 font-medium hover:bg-soft">
              <X className="size-6" aria-hidden />
              닫기
            </button>
          </div>
          <nav aria-label="모바일 메뉴" className="min-h-0 flex-1 overflow-y-auto overscroll-contain pb-8">
            <div className="grid grid-cols-2 gap-2 p-4">
              <Link href="/" prefetch={false} onClick={close} className="tap flex items-center justify-center gap-2 rounded-lg border border-line font-semibold">
                <Home className="size-5" aria-hidden /> 홈
              </Link>
              <Link href="/search" prefetch={false} onClick={close} className="tap flex items-center justify-center gap-2 rounded-lg border border-line font-semibold">
                <Search className="size-5" aria-hidden /> 검색
              </Link>
            </div>
            <ul className="border-t border-line">
              {items.map((top) => {
                const isOpen = expanded === top.id;
                return (
                  <li key={top.id} className="border-b border-line">
                    {top.children.length === 0 ? (
                      <MenuLink node={top} current={here} onNavigate={close} className={rowClass} />
                    ) : (
                      <>
                        <button
                          type="button"
                          data-menu={top.id}
                          aria-expanded={isOpen}
                          aria-controls={`drawer-${top.id}`}
                          onClick={() => setExpanded(isOpen ? null : top.id)}
                          className={`${rowClass} cursor-pointer justify-between ${isOpen ? "bg-soft text-primary" : ""}`}
                        >
                          {top.label}
                          <ChevronDown className={`size-5 transition-transform ${isOpen ? "rotate-180" : ""}`} aria-hidden />
                        </button>
                        <ul id={`drawer-${top.id}`} hidden={!isOpen} className="px-3 py-2">
                          {top.href && (
                            <li>
                              <MenuLink node={{ ...top, label: `${top.label} 처음` }} current={here} onNavigate={close} className="min-h-12" />
                            </li>
                          )}
                          {top.children.map((child) => (
                            <li key={child.id}>
                              {child.children.length === 0 ? (
                                <MenuLink node={child} current={here} onNavigate={close} className="min-h-12" />
                              ) : (
                                <div className="my-2 rounded-lg border border-line p-1">
                                  <p className="px-3 py-1 text-base font-bold text-accent">{child.label}</p>
                                  <ul className="grid grid-cols-2 gap-x-1">
                                    {child.href && (
                                      <li>
                                        <MenuLink node={{ ...child, label: `${child.label} 처음` }} current={here} onNavigate={close} className="min-h-12" />
                                      </li>
                                    )}
                                    {child.children.map((leaf) => (
                                      <li key={leaf.id}>
                                        <MenuLink node={leaf} current={here} onNavigate={close} className="min-h-12 flex-wrap" />
                                      </li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                            </li>
                          ))}
                        </ul>
                      </>
                    )}
                  </li>
                );
              })}
            </ul>
          </nav>
        </div>
      </dialog>
    </div>
  );
}
