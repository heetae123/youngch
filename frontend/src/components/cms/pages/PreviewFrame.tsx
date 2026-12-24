"use client";

import clsx from "clsx";
import { ExternalLink, Monitor, Smartphone } from "lucide-react";
import { useEffect, useRef, useState } from "react";

const DESKTOP_WIDTH = 1280;
const MOBILE_WIDTH = 390;
const MOBILE_HEIGHT = 760;
/** 휴대폰 모양 테두리의 두께(좌우 합) */
const BEZEL = 20;

/**
 * 저장한 초안을 실제 폭(PC 1280 / 휴대폰 390)으로 그린 뒤, 칸에 맞게 줄여 보여 준다.
 * iframe 이어야 화면 폭 기준 반응형이 방문자 화면과 똑같이 동작한다(A02).
 */
export function PreviewFrame({ pageId, version }: { pageId: number; version: number }) {
  const [mode, setMode] = useState<"desktop" | "mobile">("desktop");
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const node = box.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const mobile = mode === "mobile";
  const inner = mobile ? MOBILE_WIDTH : DESKTOP_WIDTH;
  const outer = mobile ? MOBILE_WIDTH + BEZEL : DESKTOP_WIDTH;
  const scale = width ? Math.min(1, width / outer) : 0;
  const height = mobile ? MOBILE_HEIGHT : scale ? Math.round(560 / Math.max(scale, 0.25)) : 900;
  const src = `/cms/preview/page/${pageId}`;
  const tab = (value: "desktop" | "mobile") =>
    clsx("tap inline-flex items-center gap-2 px-4 text-sm font-semibold", mode === value ? "bg-primary text-white" : "bg-surface text-ink hover:bg-soft");

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div role="group" aria-label="미리보기 화면 크기" className="inline-flex overflow-hidden rounded-lg border border-line">
          <button type="button" className={tab("desktop")} aria-pressed={!mobile} onClick={() => setMode("desktop")}>
            <Monitor className="size-4" aria-hidden /> 데스크톱
          </button>
          <button type="button" className={tab("mobile")} aria-pressed={mobile} onClick={() => setMode("mobile")}>
            <Smartphone className="size-4" aria-hidden /> 모바일
          </button>
        </div>
        <a href={src} target="_blank" rel="noreferrer" className="tap inline-flex items-center gap-1.5 rounded-lg px-3 text-sm font-semibold text-primary hover:bg-soft">
          <ExternalLink className="size-4" aria-hidden /> 크게 보기
        </a>
      </div>
      <div ref={box} className="w-full overflow-hidden">
        {scale ? (
          <div className="mx-auto" style={{ width: outer * scale, height: (height + (mobile ? BEZEL : 0)) * scale }}>
            <div
              className={clsx("origin-top-left overflow-hidden bg-paper", mobile ? "rounded-[2.5rem] border-[10px] border-ink" : "border border-line")}
              style={{ width: outer, height: height + (mobile ? BEZEL : 0), transform: `scale(${scale})` }}
            >
              <iframe
                key={version}
                title={mobile ? "모바일 미리보기" : "데스크톱 미리보기"}
                src={src}
                style={{ width: inner, height, border: 0 }}
              />
            </div>
          </div>
        ) : null}
      </div>
      {!mobile ? <p className="text-sm text-muted">PC 화면(폭 1280)을 줄여서 보여 줍니다.</p> : null}
    </div>
  );
}
