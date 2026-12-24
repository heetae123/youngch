import type { Metadata } from "next";

import { PostPreview } from "@/components/cms/posts/PostPreview";

export const metadata: Metadata = { title: "글 미리보기" };

export default async function Page({ params }: PageProps<"/cms/preview/post/[id]">) {
  const { id } = await params;
  return <PostPreview id={Number(id)} />;
}
