import { ChevronDown, ChevronRight } from "lucide-react";

import type { MenuNode } from "@/lib/api/types";
import { findTrail } from "@/lib/site/menu";
import { MenuLink } from "./MenuLink";
import { SiteLink } from "./SiteLink";

function LocalList({ top, current }: { top: MenuNode; current: string }) {
  return (
    <ul className="space-y-0.5">
      {top.href && (
        <li>
          <MenuLink node={{ ...top, label: `${top.label} 처음` }} current={current} />
        </li>
      )}
      {top.children.map((child) => (
        <li key={child.id}>
          {child.children.length === 0 ? (
            <MenuLink node={child} current={current} />
          ) : (
            <div className="py-1">
              <p className="px-3 py-1 font-bold text-accent">{child.label}</p>
              <ul className="ml-3 space-y-0.5 border-l border-line pl-1">
                {child.href && (
                  <li>
                    <MenuLink node={{ ...child, label: `${child.label} 처음` }} current={current} />
                  </li>
                )}
                {child.children.map((leaf) => (
                  <li key={leaf.id}>
                    <MenuLink node={leaf} current={current} />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

/**
 * 하위 화면 틀: 현재 위치 + 제목 띠 + 같은 대메뉴의 이웃 메뉴.
 * headingAs="p" 는 본문이 h1 을 갖는 게시글 화면에서 쓴다(화면당 h1 1개).
 */
export function SubPage({
  menus,
  path,
  title,
  description,
  headingAs: Heading = "h1",
  children,
}: {
  menus: MenuNode[];
  path: string;
  title: string;
  description?: string;
  headingAs?: "h1" | "p";
  children: React.ReactNode;
}) {
  const trail = findTrail(menus, path);
  const top = trail[0]?.children.length ? trail[0] : null;
  const crumbs = trail.length > 0 ? trail : null;
  const crumbLink = "tap inline-flex items-center justify-center rounded underline-offset-4 hover:underline";
  return (
    <>
      <div className="border-b border-line bg-soft">
        <div className={`container-page pt-1 ${Heading === "h1" ? "pb-6 md:pb-8" : "pb-4"}`}>
          <nav aria-label="현재 위치">
            <ol className="flex flex-wrap items-center gap-x-1 text-base">
              <li>
                <SiteLink href="/" className={`${crumbLink} -mx-3.5`}>
                  홈
                </SiteLink>
              </li>
              {(crumbs ?? [{ id: 0, label: title, href: null }]).map((crumb, index, all) => {
                const last = index === all.length - 1;
                return (
                  <li key={crumb.id} className="flex min-w-0 items-center gap-x-1">
                    <ChevronRight className="size-4 shrink-0 text-accent" aria-hidden />
                    {crumb.href && !(last && Heading === "h1") ? (
                      <SiteLink href={crumb.href} className={crumbLink}>
                        {crumb.label}
                      </SiteLink>
                    ) : (
                      <span className={`py-2 ${last ? "line-clamp-1 font-semibold" : ""}`} aria-current={last && Heading === "h1" ? "page" : undefined}>
                        {crumb.label}
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
          </nav>
          <Heading className={`mt-1 font-heading font-bold leading-snug text-primary ${Heading === "h1" ? "text-[1.75rem] md:text-4xl" : "text-2xl"}`}>{title}</Heading>
          {description && <p className="mt-2 max-w-content">{description}</p>}
        </div>
      </div>
      <div className={`container-page py-6 md:py-10 ${top ? "lg:grid lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-10" : ""}`}>
        {top && (
          <>
            <details key={path} className="group mb-6 rounded-card border border-line bg-surface lg:hidden">
              <summary className="tap flex min-h-12 cursor-pointer list-none items-center justify-between gap-2 px-4 font-semibold [&::-webkit-details-marker]:hidden">
                {top.label} 메뉴 보기
                <ChevronDown className="size-5 shrink-0 transition-transform group-open:rotate-180" aria-hidden />
              </summary>
              <nav aria-label="같은 메뉴의 다른 페이지" className="border-t border-line p-2">
                <LocalList top={top} current={path} />
              </nav>
            </details>
            <aside className="hidden lg:block">
              <nav aria-label="같은 메뉴의 다른 페이지" className="rounded-card border border-line bg-surface p-2">
                <p className="mb-1 border-b border-line px-3 py-2 font-heading text-lg font-bold text-primary">{top.label}</p>
                <LocalList top={top} current={path} />
              </nav>
            </aside>
          </>
        )}
        <div className={top ? "min-w-0" : "mx-auto min-w-0 max-w-4xl"}>{children}</div>
      </div>
    </>
  );
}
