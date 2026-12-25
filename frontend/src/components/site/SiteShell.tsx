import { Search } from "lucide-react";
import Link from "next/link";

import { getMenus, getSite } from "@/lib/site/data";
import { themeStyle } from "@/lib/site/theme";
import { DesktopNav } from "./DesktopNav";
import { MobileNav } from "./MobileNav";
import { SiteFooter } from "./SiteFooter";

/** 공개 화면 공통 틀: 본문 바로가기 · 고정 머리말 · main · 바닥글. 관리자 테마를 여기서 덮어쓴다. */
export async function SiteShell({ children }: { children: React.ReactNode }) {
  const [site, menus] = await Promise.all([getSite(), getMenus()]);
  const { name, logo } = site.identity;
  return (
    <div style={themeStyle(site.theme)} className="flex min-h-screen flex-1 flex-col bg-paper text-ink">
      <a href="#content" className="skip-link">
        본문 바로가기
      </a>
      <header className="sticky top-0 z-40 border-b border-line bg-surface">
        <div className="container-page flex min-h-16 items-center justify-between gap-3 lg:min-h-20">
          <Link href="/" prefetch={false} className="tap flex min-w-0 items-center gap-2 lg:max-w-xs lg:shrink-0" aria-label={`${name} 홈`}>
            {logo ? (
              <img src={logo.url} alt={logo.alt || name} width={logo.width ?? undefined} height={logo.height ?? undefined} className="h-10 w-auto max-w-[12rem] object-contain lg:h-12" />
            ) : (
              <span className="truncate font-heading text-2xl font-bold text-primary lg:text-[1.7rem]">{name}</span>
            )}
          </Link>
          <div className="flex min-w-0 shrink-0 items-center gap-1 self-stretch lg:shrink">
            <DesktopNav items={menus} />
            <Link href="/search" prefetch={false} className="tap inline-flex shrink-0 flex-col items-center justify-center rounded-lg px-2 text-ink hover:bg-soft">
              <Search className="size-6 lg:size-5" aria-hidden />
              <span className="text-xs font-medium leading-tight">검색</span>
            </Link>
            <MobileNav items={menus} siteName={name} />
          </div>
        </div>
      </header>
      <main id="content" tabIndex={-1} className="flex-1 outline-none">
        {children}
      </main>
      <SiteFooter site={site} />
    </div>
  );
}
