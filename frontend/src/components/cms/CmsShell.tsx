"use client";

import {
  Activity, FileText, FolderOpen, Globe, History, Home, Image as ImageIcon, LayoutDashboard, ListTree, LogOut, Menu as MenuIcon,
  MessagesSquare, Settings, UserCog, Users, Video, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { ComponentType, ReactNode } from "react";

import { Spinner } from "@/components/ui/Feedback";
import { ToastProvider } from "@/components/ui/Toast";
import { adminApi, ApiError, onSignedOut } from "@/lib/api/client";
import type { CmsConfig, Me } from "@/lib/api/types";
import { SessionContext, canEditHome, canSeePages, canSeePosts, canSeeVideoShortcut, canUseMedia, hasCap } from "@/lib/cms/session";
import type { Session } from "@/lib/cms/session";
import { confirmLeave } from "@/lib/cms/useLeaveGuard";

import { SignInAgain } from "./SignInAgain";

interface NavItem {
  href: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  show: (me: Me) => boolean;
  /** 정확히 일치할 때만 현재 위치로 표시 */
  exact?: boolean;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

/** 관리 메뉴(하위계획서 P06-1). 권한이 없는 항목은 보이지 않는다. */
const NAV: NavGroup[] = [
  {
    title: "",
    items: [{ href: "/cms", label: "대시보드", icon: LayoutDashboard, show: () => true, exact: true }],
  },
  {
    title: "화면 구성",
    items: [
      { href: "/cms/pages/home", label: "홈페이지 편집", icon: Home, show: canEditHome },
      { href: "/cms/pages", label: "일반 페이지", icon: FileText, show: canSeePages },
      { href: "/cms/menus", label: "메뉴 관리", icon: ListTree, show: (me) => hasCap(me, "menu.manage") },
    ],
  },
  {
    title: "게시판",
    items: [
      { href: "/cms/posts", label: "게시글", icon: MessagesSquare, show: canSeePosts },
      { href: "/cms/videos", label: "예배 영상", icon: Video, show: canSeeVideoShortcut },
      { href: "/cms/boards", label: "게시판 설정", icon: FolderOpen, show: (me) => hasCap(me, "board.manage") },
      { href: "/cms/media", label: "사진·파일", icon: ImageIcon, show: canUseMedia },
    ],
  },
  {
    title: "사이트",
    items: [
      { href: "/cms/site", label: "사이트 설정", icon: Settings, show: (me) => hasCap(me, "site.manage") },
      { href: "/cms/seo", label: "검색 노출·주소", icon: Globe, show: (me) => hasCap(me, "seo.manage") },
    ],
  },
  {
    title: "관리",
    items: [
      { href: "/cms/users", label: "계정·권한", icon: Users, show: (me) => hasCap(me, "user.manage") },
      { href: "/cms/audit", label: "변경 이력", icon: History, show: (me) => hasCap(me, "audit.view") },
      { href: "/cms/ops", label: "운영·백업", icon: Activity, show: (me) => hasCap(me, "ops.manage") },
    ],
  },
];

function isCurrent(pathname: string, item: NavItem): boolean {
  if (item.exact) return pathname === item.href;
  if (item.href === "/cms/pages") return pathname.startsWith("/cms/pages") && !pathname.startsWith("/cms/pages/home");
  return pathname === item.href || pathname.startsWith(`${item.href}/`);
}

function NavList({ me, pathname, onNavigate }: { me: Me; pathname: string; onNavigate?: () => void }) {
  return (
    <nav aria-label="관리 메뉴" className="flex flex-col gap-5">
      {NAV.map((group) => {
        const items = group.items.filter((item) => item.show(me));
        if (items.length === 0) return null;
        return (
          <div key={group.title || "root"}>
            {group.title ? <p className="px-3 pb-1 text-sm font-semibold text-muted">{group.title}</p> : null}
            <ul className="flex flex-col gap-0.5">
              {items.map((item) => {
                const current = isCurrent(pathname, item);
                const Icon = item.icon;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      onClick={onNavigate}
                      aria-current={current ? "page" : undefined}
                      className={`tap flex items-center gap-3 rounded-lg px-3 text-base font-medium ${
                        current ? "bg-primary text-white" : "text-ink hover:bg-soft"
                      }`}
                    >
                      <Icon className="size-5 shrink-0" aria-hidden />
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}

/** 관리 화면의 틀. 로그인 화면에는 틀도 로그인 확인도 없다. */
export function CmsShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return <ToastProvider>{pathname === "/cms/login" ? children : <SignedIn pathname={pathname}>{children}</SignedIn>}</ToastProvider>;
}

type Loaded = Pick<Session, "me" | "config">;

async function loadSession(): Promise<Loaded> {
  const [me, config] = await Promise.all([adminApi.get<Me>("/auth/me"), adminApi.get<CmsConfig>("/config")]);
  return { me, config };
}

function SignedIn({ pathname, children }: { pathname: string; children: ReactNode }) {
  const router = useRouter();
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [signedOut, setSignedOut] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  // 미리보기는 방문자 화면 그대로 보여야 하므로 관리 화면의 틀(사이드바·상단 바)을 그리지 않는다. 로그인 확인은 똑같이 한다.
  const bare = pathname.startsWith("/cms/preview/");

  useEffect(() => {
    let cancelled = false;
    loadSession().then(
      (data) => {
        if (!cancelled) setLoaded(data);
      },
      (error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
          const next = window.location.pathname + window.location.search;
          router.replace(`/cms/login?next=${encodeURIComponent(next)}`);
        } else {
          setFailed(true);
        }
      },
    );
    return () => {
      cancelled = true;
    };
  }, [router, attempt]);

  useEffect(() => onSignedOut(() => setSignedOut(true)), []);

  // 이미 쓰고 있는 화면은 다시 불러오기가 실패해도 치우지 않는다(쓰던 내용이 사라진다).
  const refresh = useCallback(() => loadSession().then(setLoaded, () => undefined), []);
  const session = useMemo(() => (loaded ? { ...loaded, refresh } : null), [loaded, refresh]);

  const logout = async () => {
    if (!confirmLeave()) return;
    try {
      await adminApi.post("/auth/logout");
    } finally {
      setLoaded(null);
      router.replace("/cms/login");
    }
  };

  if (failed) {
    const retry = () => {
      setFailed(false);
      setAttempt((count) => count + 1);
    };
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-6 text-center">
        <p className="text-xl font-bold">관리 서버에 연결하지 못했습니다</p>
        <p className="text-muted">잠시 후 다시 시도해 주세요. 계속되면 시스템 관리자에게 알려 주세요.</p>
        <button type="button" onClick={retry} className="tap rounded-lg bg-primary px-5 font-semibold text-white">
          다시 시도
        </button>
      </main>
    );
  }

  if (!session) return <Spinner label="로그인 상태를 확인하는 중입니다…" />;
  const { me, config } = session;
  const title = `${config.site_name} 관리`;

  if (bare) return <SessionContext.Provider value={session}>{children}</SessionContext.Provider>;

  return (
    <SessionContext.Provider value={session}>
      <div className="flex min-h-screen flex-col bg-paper font-sans lg:flex-row">
        {/* 모바일 상단 바 */}
        <header className="sticky top-0 z-40 flex items-center justify-between border-b border-line bg-surface px-4 py-2 lg:hidden">
          <Link href="/cms" className="tap flex min-w-0 items-center font-sans text-lg font-bold text-primary">
            <span className="truncate">{title}</span>
          </Link>
          <button type="button" onClick={() => setDrawerOpen(true)} aria-label="관리 메뉴 열기" aria-expanded={drawerOpen} className="tap inline-flex items-center justify-center rounded-lg hover:bg-soft">
            <MenuIcon className="size-6" aria-hidden />
          </button>
        </header>

        {/* 데스크톱 사이드바 */}
        <aside className="hidden w-64 shrink-0 flex-col gap-6 border-r border-line bg-surface p-4 lg:flex">
          <Link href="/cms" className="tap flex items-center px-3 font-sans text-xl font-bold text-primary">
            {title}
          </Link>
          <div className="flex-1 overflow-y-auto">
            <NavList me={me} pathname={pathname} />
          </div>
          <AccountBox me={me} onLogout={logout} />
        </aside>

        {/* 모바일 서랍 */}
        {drawerOpen ? (
          <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="관리 메뉴">
            <button type="button" aria-label="메뉴 닫기" className="absolute inset-0 bg-black/50" onClick={() => setDrawerOpen(false)} />
            <div className="absolute inset-y-0 right-0 flex w-[min(20rem,88vw)] flex-col gap-4 overflow-y-auto bg-surface p-4 shadow-2xl">
              <div className="flex items-center justify-between">
                <p className="px-3 text-lg font-bold">관리 메뉴</p>
                <button type="button" onClick={() => setDrawerOpen(false)} aria-label="메뉴 닫기" className="tap inline-flex items-center justify-center rounded-lg hover:bg-soft">
                  <X className="size-6" aria-hidden />
                </button>
              </div>
              <NavList me={me} pathname={pathname} onNavigate={() => setDrawerOpen(false)} />
              <AccountBox me={me} onLogout={logout} />
            </div>
          </div>
        ) : null}

        <main id="cms-main" className="min-w-0 flex-1 px-4 py-6 md:px-8 md:py-8">
          {me.must_change_password && pathname !== "/cms/account" ? (
            // 임시 비밀번호 상태에서는 서버가 다른 관리 기능을 모두 거부한다(password_change_required). 화면도 같은 안내만 보여 준다.
            <div role="alert" className="mx-auto mt-10 max-w-xl rounded-xl border border-warn/40 bg-warn/10 p-6 text-center text-ink">
              <h1 className="font-sans text-xl font-bold">비밀번호를 먼저 바꿔 주세요</h1>
              <p className="mt-2 text-muted">임시 비밀번호로 로그인했습니다. 새 비밀번호를 정한 뒤에 관리 기능을 쓸 수 있습니다.</p>
              <Link href="/cms/account" className="tap mt-5 inline-flex items-center justify-center rounded-lg bg-primary px-5 font-semibold text-white">
                비밀번호 바꾸러 가기
              </Link>
            </div>
          ) : (
            children
          )}
        </main>
      </div>
      <SignInAgain
        me={me}
        open={signedOut}
        onClose={() => setSignedOut(false)}
        onDone={() => {
          setSignedOut(false);
          void refresh();
        }}
      />
    </SessionContext.Provider>
  );
}

function AccountBox({ me, onLogout }: { me: Me; onLogout: () => void }) {
  return (
    <div className="flex flex-col gap-1 border-t border-line pt-3">
      <p className="px-3 text-sm text-muted">
        <span className="block truncate text-base font-semibold text-ink">{me.display_name || me.username}</span>
        {me.roles.map((role) => role.name).join(" · ") || (me.is_superuser ? "최고 관리자" : "역할 없음")}
      </p>
      <Link href="/cms/account" className="tap flex items-center gap-3 rounded-lg px-3 text-base hover:bg-soft">
        <UserCog className="size-5" aria-hidden /> 내 계정
      </Link>
      <a href="/" target="_blank" rel="noreferrer" className="tap flex items-center gap-3 rounded-lg px-3 text-base hover:bg-soft">
        <Globe className="size-5" aria-hidden /> 홈페이지 보기
      </a>
      <button type="button" onClick={onLogout} className="tap flex items-center gap-3 rounded-lg px-3 text-left text-base hover:bg-soft">
        <LogOut className="size-5" aria-hidden /> 로그아웃
      </button>
    </div>
  );
}

/** 관리 화면 공통 머리말: 제목 + 설명 + 우측 동작 버튼. */
export function CmsPageHeader({ title, description, actions, back }: { title: string; description?: string; actions?: ReactNode; back?: { href: string; label: string } }) {
  return (
    <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
      <div className="min-w-0">
        {back ? (
          <Link href={back.href} className="tap inline-flex items-center text-sm font-medium text-primary hover:underline">
            ← {back.label}
          </Link>
        ) : null}
        <h1 className="font-sans text-2xl font-bold text-ink">{title}</h1>
        {description ? <p className="mt-1 text-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2 md:max-w-[60%] md:shrink-0 md:justify-end">{actions}</div> : null}
    </div>
  );
}
