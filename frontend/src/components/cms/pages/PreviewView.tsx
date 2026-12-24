"use client";

import { useEffect, useState } from "react";

import { BlockRenderer, HomeBlocks } from "@/components/blocks/BlockRenderer";
import { ErrorState, Spinner } from "@/components/ui/Feedback";
import { adminApi, errorMessage } from "@/lib/api/client";
import type { PublicBlock, PublicPage } from "@/lib/api/types";
import { usePublicTheme } from "@/lib/cms/usePublicTheme";
import { themeStyle } from "@/lib/site/theme";

/** 노출 기간 밖의 배너도 미리보기에서는 보이게 기간만 걷어 낸다(편집기가 "지금은 안 보임"을 따로 알린다). */
function showAll(block: PublicBlock): PublicBlock {
  if (!block.data?.outside_window) return block;
  return { ...block, config: { ...block.config, starts_at: undefined, ends_at: undefined } };
}

/** 방문자 화면과 같은 배치: 홈은 배너가 화면 폭 전체, 나머지 페이지는 제목 띠 + 가운데 본문. */
function Body({ page }: { page: PublicPage }) {
  const blocks = page.blocks.map(showAll);
  if (page.path === "/") return <HomeBlocks blocks={blocks} fallbackTitle={page.title} />;
  return (
    <>
      <div className="border-b border-line bg-soft">
        <div className="container-page py-6 md:py-8">
          <h1 className="font-heading text-[1.75rem] font-bold leading-snug text-primary md:text-4xl">{page.title}</h1>
        </div>
      </div>
      <div className="container-page py-6 md:py-10">
        <div className="mx-auto min-w-0 max-w-4xl">
          {blocks.length ? <BlockRenderer blocks={blocks} preview /> : <p className="text-center text-muted">아직 블록이 없습니다.</p>}
        </div>
      </div>
    </>
  );
}

export function PreviewView({ pageId }: { pageId: number }) {
  const [data, setData] = useState<PublicPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const theme = usePublicTheme();

  useEffect(() => {
    let cancelled = false;
    adminApi.get<PublicPage>(`/pages/${pageId}/preview`).then(
      (result) => {
        if (cancelled) return;
        setData(result);
        setError(null);
      },
      (failure: unknown) => {
        if (!cancelled) setError(errorMessage(failure));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [pageId, reload]);

  return (
    <div style={themeStyle(theme)} className="min-h-screen bg-paper text-ink">
      {error ? (
        <div className="p-4">
          <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />
        </div>
      ) : !data ? (
        <Spinner label="미리보기를 준비하는 중입니다…" />
      ) : (
        // 미리보기 안의 링크는 눌러도 이동하지 않는다.
        <div
          onClickCapture={(event) => {
            if ((event.target as HTMLElement).closest("a")) event.preventDefault();
          }}
        >
          <Body page={data} />
        </div>
      )}
    </div>
  );
}
