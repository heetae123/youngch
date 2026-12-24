import type { Metadata } from "next";

import { HomeEditor } from "@/components/cms/pages/HomeEditor";

export const metadata: Metadata = { title: "홈페이지 편집" };

export default function HomePageEditor() {
  return <HomeEditor />;
}
