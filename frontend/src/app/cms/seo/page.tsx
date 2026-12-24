import type { Metadata } from "next";
import { Suspense } from "react";

import { SeoView } from "@/components/cms/seo/SeoView";
import { Spinner } from "@/components/ui/Feedback";

export const metadata: Metadata = { title: "검색 노출·주소" };

export default function SeoPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <SeoView />
    </Suspense>
  );
}
