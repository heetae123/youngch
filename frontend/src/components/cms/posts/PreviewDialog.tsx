"use client";

import { Monitor, Smartphone } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { POST_COPY } from "@/lib/copy";

const DESKTOP_WIDTH = 1200;
const VIEW_HEIGHT = 520;

export function PreviewDialog({ postId, dirty, onClose }: { postId: number; dirty: boolean; onClose: () => void }) {
  const [mode, setMode] = useState<"desktop" | "mobile">("desktop");
  const [box, setBox] = useState<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(0);
  const [stamp] = useState(() => Date.now());

  useEffect(() => {
    if (!box) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(box);
    return () => observer.disconnect();
  }, [box]);

  // 데스크톱 모습은 넓은 화면으로 그린 뒤 창 너비에 맞춰 줄여 보여 준다.
  const scale = mode === "desktop" && width ? Math.min(1, width / DESKTOP_WIDTH) : 1;
  const frameWidth = mode === "desktop" ? DESKTOP_WIDTH : Math.min(390, width || 390);

  return (
    <Dialog open wide title="미리보기" onClose={onClose}>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap gap-2" role="group" aria-label="화면 크기">
          <Button size="sm" variant={mode === "desktop" ? "primary" : "secondary"} aria-pressed={mode === "desktop"} icon={<Monitor className="size-4" aria-hidden />} onClick={() => setMode("desktop")}>
            데스크톱
          </Button>
          <Button size="sm" variant={mode === "mobile" ? "primary" : "secondary"} aria-pressed={mode === "mobile"} icon={<Smartphone className="size-4" aria-hidden />} onClick={() => setMode("mobile")}>
            모바일
          </Button>
        </div>
        <p className="text-sm text-muted">{POST_COPY.previewSaved}</p>
        {dirty ? <p className="text-sm font-semibold text-warn">저장하지 않은 변경은 미리보기에 없습니다. 먼저 초안을 저장해 주세요.</p> : null}
        <div ref={setBox} className="w-full overflow-hidden rounded-lg border border-line bg-soft" style={{ height: VIEW_HEIGHT }}>
          {width ? (
            <iframe
              title="게시글 미리보기"
              src={`/cms/preview/post/${postId}?v=${stamp}`}
              className="mx-auto block origin-top-left border-0 bg-paper"
              style={{ width: frameWidth, height: VIEW_HEIGHT / scale, transform: scale < 1 ? `scale(${scale})` : undefined }}
            />
          ) : null}
        </div>
      </div>
    </Dialog>
  );
}
