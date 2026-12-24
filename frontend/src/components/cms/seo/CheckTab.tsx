"use client";

import { CheckCircle2, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { fetchAll, Loadable, useLoad } from "@/components/cms/ops/shared";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonClass } from "@/components/ui/Button";
import { adminApi } from "@/lib/api/client";
import type { AdminRoute, SeoCheck } from "@/lib/api/types";
import { SEO_ISSUE_GUIDE } from "@/lib/copy";

type Issue = SeoCheck["issues"][number];

const PREVIEW = 5;

/** 문제를 고치는 화면. */
function fixLink(issue: Issue, routes: AdminRoute[]): { href: string; label: string } {
  if (issue.code.startsWith("redirect_")) {
    const source = (issue.path ?? "").split("?")[0];
    return { href: `/cms/seo?tab=redirects&q=${encodeURIComponent(source)}`, label: "주소 연결에서 고치기" };
  }
  if (issue.code.startsWith("menu_")) return { href: "/cms/menus", label: "메뉴 관리 열기" };
  if (issue.code === "board_without_route") return { href: "/cms/boards", label: "게시판 설정 열기" };
  if (issue.code.startsWith("page_")) {
    if (issue.path === "/") return { href: "/cms/pages/home", label: "홈페이지 편집 열기" };
    const route = routes.find((item) => item.path === issue.path && item.target_type === "page");
    return route ? { href: `/cms/pages/${route.target.id}`, label: "이 페이지 편집" } : { href: "/cms/pages", label: "페이지 목록 열기" };
  }
  return { href: "/cms/seo?tab=routes", label: "주소 목록 열기" };
}

function Group({ code, items, routes }: { code: string; items: Issue[]; routes: AdminRoute[] }) {
  const [all, setAll] = useState(false);
  const guide = SEO_ISSUE_GUIDE[code];
  const error = items[0].severity === "error";
  return (
    <li className="rounded-xl border border-line bg-surface">
      <div className="border-b border-line px-4 py-3">
        <p className="flex flex-wrap items-center gap-2 text-lg font-bold">
          <Badge tone={error ? "danger" : "warn"}>{error ? "오류" : "주의"}</Badge>
          {guide?.title ?? items[0].message}
          <span className="text-base font-medium text-muted">{items.length}건</span>
        </p>
        {guide ? <p className="mt-1 text-base">고치는 방법: {guide.fix}</p> : null}
      </div>
      <ul className="divide-y divide-line">
        {(all ? items : items.slice(0, PREVIEW)).map((issue, index) => {
          const link = fixLink(issue, routes);
          return (
            <li key={`${issue.path}-${index}`} className="flex flex-col gap-1 px-4 py-2 md:flex-row md:items-center md:justify-between md:gap-4">
              <div className="min-w-0">
                <p>{issue.message}</p>
                {issue.path ? <p className="break-all text-sm text-muted">{issue.path}</p> : null}
              </div>
              <Link href={link.href} className={buttonClass("secondary", "sm", "shrink-0 self-start md:self-auto")}>
                {link.label}
              </Link>
            </li>
          );
        })}
      </ul>
      {items.length > PREVIEW ? (
        <div className="border-t border-line px-4 py-1">
          <Button variant="ghost" size="sm" onClick={() => setAll(!all)} aria-expanded={all}>
            {all ? "접기" : `나머지 ${items.length - PREVIEW}건 모두 보기`}
          </Button>
        </div>
      ) : null}
    </li>
  );
}

export function CheckTab() {
  const state = useLoad("seo-check", async () => {
    const [check, routes] = await Promise.all([adminApi.get<SeoCheck>("/seo/check"), fetchAll<AdminRoute>("/routes")]);
    return { check, routes };
  });

  return (
    <Loadable state={state}>
      {({ check, routes }) => {
        const groups = new Map<string, Issue[]>();
        const ordered = [...check.issues].sort((a, b) => Number(a.severity !== "error") - Number(b.severity !== "error"));
        for (const issue of ordered) groups.set(issue.code, [...(groups.get(issue.code) ?? []), issue]);
        const tiles = [
          { label: "주소 수", value: check.summary.routes, tone: "" },
          { label: "주소 연결 수", value: check.summary.redirects, tone: "" },
          { label: "오류", value: check.summary.errors, tone: check.summary.errors ? "text-danger" : "text-success" },
          { label: "주의", value: check.summary.warnings, tone: check.summary.warnings ? "text-warn" : "text-success" },
        ];
        return (
          <div className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-muted">오류는 방문자가 겪는 문제이고, 주의는 확인해 보면 좋은 항목입니다.</p>
              <Button icon={<RefreshCw className="size-4" aria-hidden />} busy={state.loading} onClick={state.reload}>
                다시 점검
              </Button>
            </div>
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {tiles.map((tile) => (
                <div key={tile.label} className="rounded-xl border border-line bg-surface px-4 py-3">
                  <dt className="text-sm font-semibold text-muted">{tile.label}</dt>
                  <dd className={`text-3xl font-bold ${tile.tone}`}>{tile.value}</dd>
                </div>
              ))}
            </dl>
            {groups.size === 0 ? (
              <div className="flex flex-col items-center gap-2 rounded-xl border border-success/40 bg-success/10 px-6 py-10 text-center">
                <CheckCircle2 className="size-9 text-success" aria-hidden />
                <p className="text-xl font-bold">문제가 없습니다</p>
                <p>주소와 연결이 모두 정상입니다.</p>
              </div>
            ) : (
              <ul className="flex flex-col gap-3">
                {Array.from(groups, ([code, items]) => (
                  <Group key={code} code={code} items={items} routes={routes} />
                ))}
              </ul>
            )}
          </div>
        );
      }}
    </Loadable>
  );
}
