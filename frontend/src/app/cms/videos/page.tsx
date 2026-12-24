import type { Metadata } from "next";
import { Suspense } from "react";

import { PostList } from "@/components/cms/posts/PostList";
import { Spinner } from "@/components/ui/Feedback";

export const metadata: Metadata = { title: "예배 영상" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner />}>
      <PostList videos />
    </Suspense>
  );
}
