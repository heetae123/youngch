import clsx from "clsx";
import { FileArchive, FileText, ImageOff } from "lucide-react";

import type { AdminAsset } from "@/lib/api/types";

/** 사진은 관리자용 주소로 보여 준다(게시 전 파일은 공개 주소가 404). 문서는 아이콘 + 확장자. */
export function AssetThumb({ asset, className, contain }: { asset: AdminAsset; className?: string; contain?: boolean }) {
  if (asset.kind === "image") {
    return (
      // 세션 쿠키가 필요한 관리자 파일이라 next/image 를 쓰지 않는다.
      <img src={asset.admin_url} alt={asset.alt || asset.filename} loading="lazy" className={clsx("bg-soft", contain ? "object-contain" : "object-cover", className)} />
    );
  }
  const Icon = asset.kind === "document" ? FileText : asset.kind === "other" ? FileArchive : ImageOff;
  const ext = asset.filename.includes(".") ? asset.filename.split(".").pop()!.toUpperCase() : "";
  return (
    <span className={clsx("flex flex-col items-center justify-center gap-1 overflow-hidden bg-soft text-muted", className)}>
      <Icon className="size-7" aria-hidden />
      <span className="text-xs font-semibold">{ext}</span>
    </span>
  );
}
