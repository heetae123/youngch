import type { Metadata } from "next";

import { MenuManager } from "@/components/cms/menus/MenuManager";

export const metadata: Metadata = { title: "메뉴 관리" };

export default function MenusPage() {
  return <MenuManager />;
}
