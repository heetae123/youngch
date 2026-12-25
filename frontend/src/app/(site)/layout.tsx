import type { Metadata, Viewport } from "next";

import { SiteShell } from "@/components/site/SiteShell";
import { ALLOW_INDEXING, SITE_URL } from "@/lib/env";
import { getSite } from "@/lib/site/data";

export async function generateMetadata(): Promise<Metadata> {
  const site = await getSite();
  const { naver, google } = site.verification;
  return {
    metadataBase: new URL(SITE_URL),
    title: site.seo.default_title,
    description: site.seo.default_description || undefined,
    ...(ALLOW_INDEXING ? {} : { robots: { index: false, follow: false } }),
    verification: {
      ...(google ? { google } : {}),
      ...(naver ? { other: { "naver-site-verification": naver } } : {}),
    },
  };
}

/** 휴대폰 브라우저의 주소창 색을 관리자가 정한 주색에 맞춘다. */
export async function generateViewport(): Promise<Viewport> {
  return { themeColor: (await getSite()).theme.color_primary };
}

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return <SiteShell>{children}</SiteShell>;
}
