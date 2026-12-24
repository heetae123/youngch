import type { Metadata } from "next";
import { Suspense } from "react";

import { NewPost } from "@/components/cms/posts/NewPost";
import { Spinner } from "@/components/ui/Feedback";

export const metadata: Metadata = { title: "새 글 쓰기" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner />}>
      <NewPost />
    </Suspense>
  );
}
