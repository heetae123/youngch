import clsx from "clsx";
import type { ReactNode } from "react";

import { ACCESS_LABEL, STATUS_LABEL } from "@/lib/copy";
import type { AccessLevel, ContentStatus } from "@/lib/api/types";

type Tone = "neutral" | "success" | "warn" | "danger" | "info";

const TONE: Record<Tone, string> = {
  neutral: "bg-soft text-ink border-line",
  success: "bg-success/10 text-success border-success/30",
  warn: "bg-warn/10 text-warn border-warn/30",
  danger: "bg-danger/10 text-danger border-danger/30",
  info: "bg-primary/10 text-primary border-primary/30",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={clsx("inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-0.5 text-sm font-medium", TONE[tone])}>
      {children}
    </span>
  );
}

const STATUS_TONE: Record<ContentStatus, Tone> = { draft: "warn", published: "success", hidden: "neutral" };

/** 게시 상태 배지. 게시된 뒤 고친 초안이 있으면 "수정 중"을 함께 보여 준다. */
export function StatusBadge({ status, hasDraft }: { status: ContentStatus; hasDraft?: boolean }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <Badge tone={STATUS_TONE[status]}>{STATUS_LABEL[status]}</Badge>
      {hasDraft && status !== "draft" ? <Badge tone="warn">게시 전 수정 있음</Badge> : null}
    </span>
  );
}

export function AccessBadge({ access }: { access: AccessLevel }) {
  return access === "restricted" ? <Badge tone="danger">{ACCESS_LABEL.restricted}</Badge> : null;
}
