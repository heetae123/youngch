import type { Metadata } from "next";

import { SiteShell } from "@/components/site/SiteShell";
import { getSite } from "@/lib/site/data";

export async function generateMetadata(): Promise<Metadata> {
  const site = await getSite();
  const { naver, google } = site.verification;
  // 색인은 운영 환경에서 NEXT_PUBLIC_ALLOW_INDEXING=true 일 때만 연다.
  const blocked = process.env.NEXT_PUBLIC_ALLOW_INDEXING !== "true";
  return {
    title: site.seo.default_title,
    description: site.seo.default_description || undefined,
    ...(blocked ? { robots: { index: false, follow: false } } : {}),
    verification: {
      ...(google ? { google } : {}),
      ...(naver ? { other: { "naver-site-verification": naver } } : {}),
    },
  };
}

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return <SiteShell>{children}</SiteShell>;
}
