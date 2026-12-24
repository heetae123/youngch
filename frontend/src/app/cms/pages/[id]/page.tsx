import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { PageEditor } from "@/components/cms/pages/PageEditor";

export const metadata: Metadata = { title: "페이지 편집" };

export default async function EditPage({ params, searchParams }: PageProps<"/cms/pages/[id]">) {
  const { id } = await params;
  const { created } = await searchParams;
  if (!/^\d{1,15}$/.test(id)) notFound();
  return <PageEditor key={id} pageId={Number(id)} justCreated={created === "1"} />;
}
