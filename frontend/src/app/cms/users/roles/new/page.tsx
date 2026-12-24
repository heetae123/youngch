import type { Metadata } from "next";

import { RoleEditor } from "@/components/cms/users/RoleEditor";

export const metadata: Metadata = { title: "새 역할" };

export default function NewRolePage() {
  return <RoleEditor roleId={null} />;
}
