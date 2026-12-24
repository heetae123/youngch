import type { Metadata } from "next";

import { CmsShell } from "@/components/cms/CmsShell";

export const metadata: Metadata = {
  title: { default: "영흥교회 관리", template: "%s | 영흥교회 관리" },
  robots: { index: false, follow: false },
};

export default function CmsLayout({ children }: LayoutProps<"/cms">) {
  return <CmsShell>{children}</CmsShell>;
}
