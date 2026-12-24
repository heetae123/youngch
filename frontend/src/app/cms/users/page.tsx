import type { Metadata } from "next";
import { Suspense } from "react";

import { UsersView } from "@/components/cms/users/UsersView";
import { Spinner } from "@/components/ui/Feedback";

export const metadata: Metadata = { title: "계정·권한" };

export default function UsersPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <UsersView />
    </Suspense>
  );
}
