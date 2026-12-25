import type { Metadata } from "next";
import { Suspense } from "react";

import { Spinner } from "@/components/ui/Feedback";
import { getSite } from "@/lib/site/data";

import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "로그인" };

export default async function LoginPage() {
  const { identity } = await getSite();
  return (
    <Suspense fallback={<Spinner />}>
      <LoginForm siteName={identity.name} />
    </Suspense>
  );
}
