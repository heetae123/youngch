import type { Metadata } from "next";

import { BoardsScreen } from "@/components/cms/boards/BoardsScreen";

export const metadata: Metadata = { title: "게시판 설정" };

export default function Page() {
  return <BoardsScreen />;
}
