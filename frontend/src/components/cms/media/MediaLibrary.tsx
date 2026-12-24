"use client";

import { useCallback, useRef, useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { Button } from "@/components/ui/Button";
import { EmptyState, Spinner } from "@/components/ui/Feedback";
import { CheckField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { useToast } from "@/components/ui/Toast";
import { adminApi } from "@/lib/api/client";
import type { AdminAsset, AssetKind, Paginated } from "@/lib/api/types";
import { canUseMedia, useSession } from "@/lib/cms/session";
import { LoadError, NoPermission } from "@/lib/cms/states";
import { useResource } from "@/lib/cms/useResource";
import { COPY } from "@/lib/copy";

import { AssetDetailDialog } from "./AssetDetailDialog";
import { AssetGrid } from "./AssetGrid";
import { MediaFilters } from "./MediaFilters";
import { UploadZone } from "./UploadZone";

export function MediaLibrary() {
  const { me } = useSession();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [kind, setKind] = useState<AssetKind | "">("");
  const [mine, setMine] = useState(false);
  const [page, setPage] = useState(1);
  const [openId, setOpenId] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const list = useResource(
    () => adminApi.get<Paginated<AdminAsset>>("/media", { q, kind, mine: mine ? "true" : undefined, page, page_size: 20 }),
    JSON.stringify([q, kind, mine, page]),
  );

  const search = useCallback((value: string) => {
    setQ(value);
    setPage(1);
  }, []);

  if (!canUseMedia(me)) return <NoPermission />;

  const assets = list.data?.results ?? [];
  const filtered = !!(q || kind || mine);

  return (
    <div className="mx-auto max-w-6xl">
      <CmsPageHeader title="사진·파일" description="홈페이지와 게시글에 쓰는 사진과 문서를 올리고 관리합니다." />
      <div className="flex flex-col gap-4">
        <UploadZone
          inputRef={input}
          onUploaded={(asset) => {
            toast.success(`‘${asset.filename}’ 파일을 올렸습니다.`);
            setQ("");
            setKind("");
            setPage(1);
            list.reload();
          }}
        />
        <MediaFilters
          q={q}
          onSearch={search}
          kind={kind}
          onKind={(value) => {
            setKind(value);
            setPage(1);
          }}
        />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CheckField
            label="내가 올린 것만"
            checked={mine}
            onChange={(event) => {
              setMine(event.target.checked);
              setPage(1);
            }}
          />
          {list.data && list.data.count > 0 ? <p className="text-muted">모두 {list.data.count.toLocaleString("ko-KR")}개 · 눌러서 자세히 보기</p> : null}
        </div>
        {list.error ? (
          <LoadError error={list.error} onRetry={list.reload} />
        ) : !list.data ? (
          <Spinner />
        ) : assets.length === 0 ? (
          <EmptyState
            title={filtered ? COPY.empty.search : COPY.empty.media}
            action={
              <Button variant="primary" onClick={() => input.current?.click()}>
                파일 올리기
              </Button>
            }
          />
        ) : (
          <div aria-busy={list.loading}>
            <AssetGrid assets={assets} onSelect={(asset) => setOpenId(asset.id)} />
            <Pagination page={list.data.page} totalPages={list.data.total_pages} onChange={setPage} />
          </div>
        )}
      </div>
      <AssetDetailDialog
        assetId={openId}
        onClose={() => setOpenId(null)}
        onChanged={list.reload}
        onDeleted={() => {
          setOpenId(null);
          // 마지막 쪽의 마지막 파일을 지우면 앞쪽으로.
          if (assets.length === 1 && page > 1) setPage(page - 1);
          else list.reload();
        }}
      />
    </div>
  );
}
