import type { Metadata } from "next";

import { CmsShell } from "@/components/cms/CmsShell";
import { getSite } from "@/lib/site/data";

export async function generateMetadata(): Promise<Metadata> {
  const { identity } = await getSite();
  return {
    title: { default: `${identity.name} 관리`, template: `%s | ${identity.name} 관리` },
    robots: { index: false, follow: false },
  };
}

export default function CmsLayout({ children }: LayoutProps<"/cms">) {
  return <CmsShell>{children}</CmsShell>;
}
