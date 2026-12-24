import type { Metadata } from "next";

import { AuditView } from "@/components/cms/audit/AuditView";

export const metadata: Metadata = { title: "변경 이력" };

export default function AuditPage() {
  return <AuditView />;
}
