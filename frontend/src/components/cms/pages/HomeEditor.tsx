"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { buttonClass } from "@/components/ui/Button";
import { EmptyState, ErrorState, Spinner } from "@/components/ui/Feedback";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import type { AdminPageListItem, AdminSite, Paginated } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";

import { fetchHomeSlug } from "./home";

/** 홈 화면으로 지정된 페이지의 id. /admin/site 는 site.manage 가 필요해, 없으면 공개 정보의 slug 로 찾는다. */
async function findHomeId(canReadSite: boolean): Promise<number | null> {
  if (canReadSite) {
    const site = await adminApi.get<AdminSite>("/site");
    const id = site.settings.home?.value.page_id;
    return typeof id === "number" ? id : null;
  }
  const slug = await fetchHomeSlug();
  if (!slug) return null;
  const list = await adminApi.get<Paginated<AdminPageListItem>>("/pages", { q: slug, page_size: 100 });
  const found = list.results.find((page) => page.slug === slug);
  if (!found) throw new ApiError(403, { code: "permission_denied", message: "홈 화면을 편집할 권한이 없습니다." });
  return found.id;
}

export function HomeEditor() {
  const { me } = useSession();
  const router = useRouter();
  const canReadSite = hasCap(me, "site.manage");
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    findHomeId(canReadSite).then(
      (id) => {
        if (cancelled) return;
        if (id) router.replace(`/cms/pages/${id}`);
        else setMissing(true);
      },
      (failure: unknown) => {
        if (!cancelled) setError(errorMessage(failure));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [canReadSite, router]);

  if (error) return <ErrorState message={error} />;
  if (!missing) return <Spinner label="홈 화면을 여는 중입니다…" />;
  return (
    <EmptyState
      title="홈 화면으로 지정된 게시 페이지가 없습니다"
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
