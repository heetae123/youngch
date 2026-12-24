import type { Metadata } from "next";

import { SiteSettings } from "@/components/cms/site/SiteSettings";

export const metadata: Metadata = { title: "사이트 설정" };

export default function SitePage() {
  return <SiteSettings />;
}
