"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { buttonClass } from "@/components/ui/Button";
import { EmptyState, Spinner } from "@/components/ui/Feedback";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminPageDetail } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { LoadError } from "@/lib/cms/states";

import { PageEditor } from "./PageEditor";

/** 홈 화면으로 지정된 페이지를 찾아 바로 편집한다. */
export function HomeEditor() {
  const { me } = useSession();
  const canReadSite = hasCap(me, "site.manage");
  const [pageId, setPageId] = useState<number | null>(null);
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    adminApi.get<AdminPageDetail>("/pages/home").then(
      (page) => {
        if (!cancelled) setPageId(page.id);
      },
      (failure: unknown) => {
        if (cancelled) return;
        // 지정된 홈 화면이 없으면 404(home_not_set)로 알려 준다.
        if (failure instanceof ApiError && failure.status === 404) setMissing(true);
        else setError(failure);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  if (pageId !== null) return <PageEditor pageId={pageId} justCreated={false} />;
  if (error) {
    return (
      <LoadError
        error={error}
        onRetry={() => {
          setError(null);
          setAttempt((value) => value + 1);
        }}
      />
    );
  }
  if (!missing) return <Spinner label="홈 화면을 여는 중입니다…" />;
  return (
    <EmptyState
      title="홈 화면으로 지정된 페이지가 없습니다"
      description={
        canReadSite
          ? "사이트 설정에서 홈 화면으로 쓸 페이지를 고른 뒤 다시 열어 주세요. 페이지가 아직 없다면 먼저 만들어 주세요."
          : "사이트 설정 권한이 있는 관리자에게 홈 화면 지정을 요청해 주세요."
      }
      action={
        <div className="flex flex-wrap justify-center gap-2">
          {canReadSite ? (
            <Link href="/cms/site" className={buttonClass("primary")}>
              사이트 설정 열기
            </Link>
          ) : null}
          <Link href="/cms/pages" className={buttonClass("secondary")}>
            페이지 목록
          </Link>
        </div>
      }
    />
  );
}
