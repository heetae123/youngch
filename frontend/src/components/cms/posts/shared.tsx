"use client";

import { Lock } from "lucide-react";
import Link from "next/link";

import { buttonClass } from "@/components/ui/Button";
import { ErrorState } from "@/components/ui/Feedback";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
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

export function LoadError({ error, onRetry, denied, back }: { error: unknown; onRetry: () => void; denied: string; back: { href: string; label: string } }) {
  if (error instanceof ApiError && error.status === 403) return <NoPermission message={denied} {...back} />;
  if (error instanceof ApiError && error.status === 404) return <NoPermission message="찾을 수 없습니다. 지워졌거나 주소가 잘못되었을 수 있습니다." {...back} />;
  return <ErrorState message={errorMessage(error)} onRetry={onRetry} />;
}
