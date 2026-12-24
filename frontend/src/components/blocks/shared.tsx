import type { Asset, PublicBlock } from "@/lib/api/types";

/** 블록 공용 도우미. 서버·클라이언트 양쪽에서 쓰므로 순수 코드만 둔다. */

export interface BlockProps {
  block: PublicBlock;
}

export function str(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function list<T = Record<string, unknown>>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

export function asset(block: PublicBlock, id: unknown): Asset | null {
  return (typeof id === "string" && block.data?.assets?.[id]) || null;
}

export function BlockHeading({ children, action }: { children: React.ReactNode; action?: React.ReactNode }) {
  if (!children && !action) return null;
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-x-4 border-b-2 border-primary pb-2">
      {children ? <h2 className="text-[1.4rem] font-bold text-primary">{children}</h2> : <span />}
      {action}
    </div>
  );
}

export const RATIO: Record<string, string> = {
  auto: "",
  "16:9": "aspect-video",
  "4:3": "aspect-[4/3]",
  "1:1": "aspect-square",
};

export function Picture({ image, alt, ratio = "auto", eager = false }: { image: Asset; alt?: string; ratio?: string; eager?: boolean }) {
  return (
    <img
      src={image.url}
      alt={alt || image.alt || ""}
      width={image.width ?? undefined}
      height={image.height ?? undefined}
      loading={eager ? "eager" : "lazy"}
      className={`w-full rounded-card ${RATIO[ratio] ? `${RATIO[ratio]} object-cover` : "h-auto"}`}
    />
  );
}
