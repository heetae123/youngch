import type { Metadata } from "next";

import { MediaLibrary } from "@/components/cms/media/MediaLibrary";

export const metadata: Metadata = { title: "사진·파일" };

export default function MediaPage() {
  return <MediaLibrary />;
}
