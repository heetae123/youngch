"use client";

import { useCallback, useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { Spinner } from "@/components/ui/Feedback";
import { adminApi } from "@/lib/api/client";
import type { AdminSite, AdminTheme, PageOption } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { LoadError, NoPermission } from "@/lib/cms/states";
import { useLeaveGuard } from "@/lib/cms/useLeaveGuard";
import { useResource } from "@/lib/cms/useResource";

import { ContactSection, FooterSection, HomeSection, IdentitySection, SeoSection, SocialSection, VerificationSection } from "./sections";
import { ThemeSection } from "./ThemeSection";

const TABS = [
  ["identity", "기본 정보"],
  ["contact", "연락처"],
  ["footer", "바닥글"],
  ["social", "SNS"],
  ["seo", "검색 노출"],
  ["verification", "소유 확인"],
  ["home", "홈 화면"],
  ["theme", "테마"],
] as const;

type Tab = (typeof TABS)[number][0];

export function SiteSettings() {
  const { me } = useSession();
  if (!hasCap(me, "site.manage")) return <NoPermission />;
  return <Loader />;
}

function Loader() {
  const { data, error, reload } = useResource(
    async () => {
      const [site, theme, pages] = await Promise.all([adminApi.get<AdminSite>("/site"), adminApi.get<AdminTheme>("/theme"), adminApi.get<PageOption[]>("/pages/options")]);
      return { site, theme, pages };
    },
    "site",
  );
  return (
    <div className="mx-auto max-w-3xl">
      <CmsPageHeader title="사이트 설정" description="홈페이지 전체에 적용되는 정보입니다. 묶음마다 따로 저장합니다." />
      {error ? <LoadError error={error} onRetry={reload} /> : !data ? <Spinner /> : <Tabs {...data} />}
    </div>
  );
}

function Tabs({ site, theme, pages }: { site: AdminSite; theme: AdminTheme; pages: PageOption[] }) {
  const [tab, setTab] = useState<Tab>("identity");
  const [dirty, setDirty] = useState<Partial<Record<Tab, boolean>>>({});
  useLeaveGuard(Object.values(dirty).some(Boolean));

  const [handlers] = useState(() => {
    const make = (name: Tab) => (value: boolean) => setDirty((current) => (!!current[name] === value ? current : { ...current, [name]: value }));
    return Object.fromEntries(TABS.map(([name]) => [name, make(name)])) as Record<Tab, (dirty: boolean) => void>;
  });

  const panel = useCallback((name: Tab) => ({ id: `panel-${name}`, hidden: tab !== name }), [tab]);
  const s = site.settings;

  return (
    <>
      <nav aria-label="설정 묶음" className="mb-4 grid grid-cols-2 gap-1 sm:grid-cols-4">
        {TABS.map(([name, label]) => (
          <button
            key={name}
            type="button"
            aria-current={tab === name ? "true" : undefined}
            aria-controls={`panel-${name}`}
            onClick={() => setTab(name)}
            className={`tap rounded-lg border px-3 font-semibold ${tab === name ? "border-primary bg-primary text-white" : "border-line bg-surface hover:bg-soft"}`}
          >
            {label}
            {dirty[name] ? <span className={`ml-1 text-sm ${tab === name ? "text-white" : "text-warn"}`}>(저장 전)</span> : null}
          </button>
        ))}
      </nav>
      {/* 다른 묶음을 봐도 입력한 내용이 남도록 모두 그려 두고 숨긴다. */}
      <div {...panel("identity")}>
        <IdentitySection entry={s.identity} schema={site.schemas.identity} onDirty={handlers.identity} />
      </div>
      <div {...panel("contact")}>
        <ContactSection entry={s.contact} schema={site.schemas.contact} onDirty={handlers.contact} />
      </div>
      <div {...panel("footer")}>
        <FooterSection entry={s.footer} schema={site.schemas.footer} onDirty={handlers.footer} />
      </div>
      <div {...panel("social")}>
        <SocialSection entry={s.social} schema={site.schemas.social} onDirty={handlers.social} />
      </div>
      <div {...panel("seo")}>
        <SeoSection entry={s.seo} schema={site.schemas.seo} onDirty={handlers.seo} />
      </div>
      <div {...panel("verification")}>
        <VerificationSection entry={s.verification} schema={site.schemas.verification} onDirty={handlers.verification} />
      </div>
      <div {...panel("home")}>
        <HomeSection entry={s.home} onDirty={handlers.home} pages={pages} />
      </div>
      <div {...panel("theme")}>
        <ThemeSection theme={theme} onDirty={handlers.theme} />
      </div>
    </>
  );
}
