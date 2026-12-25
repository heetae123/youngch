"use client";

import { Lock } from "lucide-react";
import Link from "next/link";

import { buttonClass } from "@/components/ui/Button";
import { EmptyState, ErrorState } from "@/components/ui/Feedback";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import { hasCap, useSession } from "@/lib/cms/session";
import { useResource } from "@/lib/cms/useResource";

/** GET 하나를 useResource 로 감싼다. path 가 null 이면 부르지 않는다. */
export function useGet<T>(path: string | null) {
  const resource = useResource<T | undefined>(() => (path === null ? Promise.resolve(undefined) : adminApi.get<T>(path)), path ?? "");
  return { data: resource.data, error: resource.error, loading: resource.loading, reload: resource.reload };
}

export function NoPermission({ message, href, label }: { message: string; href: string; label: string }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-xl border border-line bg-surface px-6 py-12 text-center">
      <Lock className="size-8 text-muted" aria-hidden />
      <p className="max-w-md text-lg font-semibold text-ink">{message}</p>
      <Link href={href} className={buttonClass("primary")}>
        {label}
      </Link>
    </div>
  );
}

/** 고를 게시판이 없을 때. 아직 하나도 없고 만들 수 있는 사람이면 만드는 곳으로, 아니면 권한을 요청하도록 안내한다. */
export function NoBoards({ none, what = "게시판", denied }: { none: boolean; what?: string; denied: string }) {
  const { me } = useSession();
  if (!none || !hasCap(me, "board.manage")) return <NoPermission message={`${denied} 담당자에게 권한을 요청해 주세요.`} href="/cms" label="대시보드" />;
  return (
    <EmptyState
      title={`아직 ${what}이 없습니다.`}
      description={`게시판 설정에서 ${what}을 먼저 만들어 주세요.`}
      action={
        <Link href="/cms/boards" className={buttonClass("primary")}>
          게시판 설정으로 가기
        </Link>
      }
    />
  );
}

export function LoadError({ error, onRetry, denied, back }: { error: unknown; onRetry: () => void; denied: string; back: { href: string; label: string } }) {
  if (error instanceof ApiError && error.status === 403) return <NoPermission message={denied} {...back} />;
  if (error instanceof ApiError && error.status === 404) return <NoPermission message="찾을 수 없습니다. 지워졌거나 주소가 잘못되었을 수 있습니다." {...back} />;
  return <ErrorState message={errorMessage(error)} onRetry={onRetry} />;
}
