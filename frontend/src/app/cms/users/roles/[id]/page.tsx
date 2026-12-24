import type { Metadata } from "next";

import { RoleEditor } from "@/components/cms/users/RoleEditor";

export const metadata: Metadata = { title: "역할 편집" };

export default async function EditRolePage({ params }: PageProps<"/cms/users/roles/[id]">) {
  const { id } = await params;
  return <RoleEditor roleId={id} />;
}
