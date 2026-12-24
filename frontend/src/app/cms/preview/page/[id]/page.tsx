import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { PreviewView } from "@/components/cms/pages/PreviewView";

export const metadata: Metadata = { title: "페이지 미리보기" };

export default async function PreviewPage({ params }: PageProps<"/cms/preview/page/[id]">) {
  const { id } = await params;
  if (!/^\d{1,15}$/.test(id)) notFound();
  return <PreviewView pageId={Number(id)} />;
}
