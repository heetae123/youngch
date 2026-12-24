import type { Metadata } from "next";
import { Suspense } from "react";

import { Spinner } from "@/components/ui/Feedback";

import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "로그인" };

export default function LoginPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <LoginForm />
    </Suspense>
  );
}
