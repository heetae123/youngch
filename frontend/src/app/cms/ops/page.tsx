import type { Metadata } from "next";

import { OpsView } from "@/components/cms/ops/OpsView";

export const metadata: Metadata = { title: "운영·백업" };

export default function OpsPage() {
  return <OpsView />;
}
