import type { Metadata } from "next";

import { PostEditor } from "@/components/cms/posts/PostEditor";

export const metadata: Metadata = { title: "글 고치기" };

export default async function Page({ params }: PageProps<"/cms/posts/[id]">) {
  const { id } = await params;
  return <PostEditor key={id} id={Number(id)} />;
}
