"use client";

import { useRouter, useSearchParams } from "next/navigation";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { NoPermission, Tabs } from "@/components/cms/ops/shared";
import { hasCap, useSession } from "@/lib/cms/session";

import { CheckTab } from "./CheckTab";
import { LegacyTab } from "./LegacyTab";
import { RedirectsTab } from "./RedirectsTab";
import { RoutesTab } from "./RoutesTab";

const TABS = [
  { key: "routes", label: "주소 목록" },
  { key: "redirects", label: "주소 연결" },
  { key: "check", label: "점검" },
  { key: "legacy", label: "이전 사이트 번호" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

export function SeoView() {
  const { me } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const tab: TabKey = TABS.find((item) => item.key === params.get("tab"))?.key ?? "routes";
  const search = params.get("q") ?? "";

  return (
    <>
      <CmsPageHeader title="검색 노출·주소" description="홈페이지의 주소를 관리하고, 옛 주소로 온 방문자를 안내합니다." />
      {hasCap(me, "seo.manage") ? (
        <>
          <Tabs label="검색 노출·주소 메뉴" tabs={[...TABS]} current={tab} onChange={(key) => router.replace(`/cms/seo?tab=${key}`, { scroll: false })} />
          {tab === "routes" ? <RoutesTab /> : null}
          {tab === "redirects" ? <RedirectsTab key={search} initialSearch={search} /> : null}
          {tab === "check" ? <CheckTab /> : null}
          {tab === "legacy" ? <LegacyTab /> : null}
        </>
      ) : (
        <NoPermission />
      )}
    </>
  );
}
