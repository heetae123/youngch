import type { Metadata } from "next";

import { AccountForm } from "./AccountForm";

export const metadata: Metadata = { title: "내 계정" };

export default function AccountPage() {
  return <AccountForm />;
}
