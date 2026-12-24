import type { Metadata } from "next";

import { PageList } from "@/components/cms/pages/PageList";

export const metadata: Metadata = { title: "일반 페이지" };

export default function PagesPage() {
  return <PageList />;
}
