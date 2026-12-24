"use client";

import { Lock } from "lucide-react";
import Link from "next/link";

import { Button, buttonClass } from "@/components/ui/Button";
import { ErrorState } from "@/components/ui/Feedback";
import { ApiError, errorMessage } from "@/lib/api/client";
import { COPY } from "@/lib/copy";

export function NoPermission() {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-xl border border-line bg-surface px-6 py-12 text-center">
      <Lock className="size-8 text-muted" aria-hidden />
      <p className="text-lg font-semibold">{COPY.noPermission.title}</p>
      <p className="max-w-md text-muted">{COPY.noPermission.body}</p>
      <Link href="/cms" className={buttonClass("primary")}>
        대시보드로 가기
      </Link>
    </div>
  );
}

/** 불러오기 실패: 403 은 권한 안내, 나머지는 다시 시도. */
export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  if (error instanceof ApiError && error.status === 403) return <NoPermission />;
  if (error instanceof ApiError && error.status === 401) {
    return (
      <div role="alert" className="flex flex-col items-center gap-3 rounded-xl border border-line bg-surface px-6 py-10 text-center">
        <p className="text-lg font-semibold">로그인이 만료되었습니다</p>
        <a href="/cms/login" target="_blank" rel="noreferrer" className={buttonClass("primary")}>
          새 창에서 다시 로그인
        </a>
        <Button onClick={onRetry}>다시 불러오기</Button>
      </div>
    );
  }
  return <ErrorState message={errorMessage(error)} onRetry={onRetry} />;
}
