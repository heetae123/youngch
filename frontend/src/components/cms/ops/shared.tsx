"use client";

/** 관리 화면(주소·계정·이력·운영)이 함께 쓰는 작은 도구들. */
import clsx from "clsx";
import { Lock } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import { buttonClass } from "@/components/ui/Button";
import { ErrorState, Spinner } from "@/components/ui/Feedback";
import { adminApi, ApiError, errorMessage, fieldErrors } from "@/lib/api/client";
import type { Paginated } from "@/lib/api/types";

/** 데이터 불러오기. 다시 불러오는 동안에는 이전 내용을 그대로 보여 준다. */
export function useLoad<T>(key: string, fetcher: () => Promise<T>) {
  const [tick, setTick] = useState(0);
  const full = `${key}#${tick}`;
  const [state, setState] = useState<{ full: string; data?: T; error?: unknown } | null>(null);
  const fetcherRef = useRef(fetcher);

  useEffect(() => {
    fetcherRef.current = fetcher;
  });
  useEffect(() => {
    let cancelled = false;
    fetcherRef.current().then(
      (data) => {
        if (!cancelled) setState({ full, data });
      },
      (error: unknown) => {
        if (!cancelled) setState((previous) => ({ full, data: previous?.data, error }));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [full]);

  return {
    data: state?.data,
    error: state?.full === full ? state.error : undefined,
    loading: state?.full !== full,
    reload: () => setTick((value) => value + 1),
  };
}

/** 모든 쪽을 이어 받아 한 목록으로 만든다(이름 찾기용, 건수가 적은 목록에만 쓴다). */
export async function fetchAll<T>(path: string, query: Record<string, string> = {}): Promise<T[]> {
  const all: T[] = [];
  for (let page = 1; page <= 20; page += 1) {
    const data = await adminApi.get<Paginated<T>>(path, { ...query, page, page_size: 100 });
    all.push(...data.results);
    if (page >= data.total_pages) break;
  }
  return all;
}

/** 서버 오류를 영어 항목 이름 없이 사람 말로만 보여 준다. */
export function plainError(error: unknown): string {
  const lines = fieldErrors(error).map((line) => line.replace(/^[a-z_0-9.]+: /, ""));
  if (lines.length > 0) return Array.from(new Set(lines)).slice(0, 3).join(" ");
  return errorMessage(error);
}

/** 검증 오류를 입력 칸별 문장으로 나눈다. */
export function fieldMessages(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !error.fields) return {};
  const result: Record<string, string> = {};
  const collect = (value: unknown): string[] => {
    if (Array.isArray(value)) return value.flatMap(collect);
    if (value && typeof value === "object") return Object.values(value).flatMap(collect);
    return value === null || value === undefined ? [] : [String(value)];
  };
  for (const [key, value] of Object.entries(error.fields)) result[key] = Array.from(new Set(collect(value))).join(" ");
  return result;
}

export function NoPermission() {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-xl border border-line bg-surface px-6 py-14 text-center">
      <Lock className="size-9 text-muted" aria-hidden />
      <p className="text-xl font-bold">이 화면을 볼 권한이 없습니다</p>
      <p className="max-w-md text-muted">이 화면이 업무에 필요하면 시스템 관리자에게 권한을 요청해 주세요.</p>
      <Link href="/cms" className={buttonClass("primary")}>
        관리 첫 화면으로
      </Link>
    </div>
  );
}

/** 불러오는 중 / 권한 없음 / 오류를 한곳에서 처리하고, 데이터가 있으면 children 을 그린다. */
export function Loadable<T>({ state, children }: { state: { data?: T; error?: unknown; reload: () => void }; children: (data: T) => ReactNode }) {
  if (state.error instanceof ApiError && state.error.status === 403) return <NoPermission />;
  if (state.error) return <ErrorState message={plainError(state.error)} onRetry={state.reload} />;
  if (state.data === undefined) return <Spinner />;
  return <>{children(state.data)}</>;
}

export function Tabs<K extends string>({ label, tabs, current, onChange }: { label: string; tabs: { key: K; label: string }[]; current: K; onChange: (key: K) => void }) {
  return (
    <div role="tablist" aria-label={label} className="mb-5 grid grid-cols-2 gap-1 rounded-xl border border-line bg-surface p-1 sm:flex sm:flex-wrap">
      {tabs.map((tab) => (
        <button
          key={tab.key}
          type="button"
          role="tab"
          aria-selected={tab.key === current}
          onClick={() => onChange(tab.key)}
          className={clsx("tap rounded-lg px-4 text-base font-semibold", tab.key === current ? "bg-primary text-white" : "text-ink hover:bg-soft")}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

/** 화면 위쪽의 쉬운 설명 상자. */
export function Note({ tone = "info", children }: { tone?: "info" | "warn" | "danger"; children: ReactNode }) {
  return (
    <div
      className={clsx(
        "rounded-xl border px-4 py-3 text-base leading-relaxed text-ink",
        tone === "info" && "border-primary/20 bg-primary/5",
        tone === "warn" && "border-warn/40 bg-warn/10",
        tone === "danger" && "border-danger/40 bg-danger/5",
      )}
    >
      {children}
    </div>
  );
}

/** 목록 한 줄의 "이름: 값". 모바일에서는 이름이 보이고, 넓은 화면에서는 열 머리글을 쓰므로 숨긴다. */
export function Cell({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={clsx("flex min-w-0 gap-3 xl:block", className)}>
      <span className="w-24 shrink-0 text-sm font-semibold text-muted xl:hidden">{label}</span>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

/** 넓은 화면에서만 보이는 열 머리글. columns 는 줄과 같은 grid 클래스. */
export function ListHeader({ columns, labels }: { columns: string; labels: string[] }) {
  return (
    <div aria-hidden className={clsx("hidden gap-3 border-b border-line bg-soft px-4 py-2 text-sm font-semibold text-muted xl:grid", columns)}>
      {labels.map((label) => (
        <span key={label}>{label}</span>
      ))}
    </div>
  );
}
