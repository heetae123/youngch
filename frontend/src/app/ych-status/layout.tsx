import type { Metadata } from "next";

import { SiteShell } from "@/components/site/SiteShell";

/** proxy.ts 가 403·404·410 상태로 rewrite 하는 내부 안내 화면. */
export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function StatusLayout({ children }: { children: React.ReactNode }) {
  return <SiteShell>{children}</SiteShell>;
}
