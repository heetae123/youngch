"use client";

import { ArrowLeft, Eye, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";

import { BlockRenderer } from "@/components/blocks/BlockRenderer";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { ErrorState, Spinner } from "@/components/ui/Feedback";
import { adminApi, errorMessage } from "@/lib/api/client";
import type { PublicPage, RevisionItem } from "@/lib/api/types";
import { PAGE_COPY } from "@/lib/copy";
import { formatDateTime } from "@/lib/format";

interface Props {
  pageId: number;
  canPublish: boolean;
  /** 지금 방문자에게 게시 중인 페이지인가. 게시를 취소했으면 false */
  live: boolean;
  onClose: () => void;
  /** 성공하면 true */
  onRestore: (revision: RevisionItem) => Promise<boolean>;
}

/** 변경 기록. 열 때마다 새로 읽는다(부모가 열려 있을 때만 그린다). */
export function HistoryDialog({ pageId, canPublish, live, onClose, onRestore }: Props) {
  const [items, setItems] = useState<RevisionItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [viewing, setViewing] = useState<RevisionItem | null>(null);
  const [view, setView] = useState<PublicPage | null>(null);
  const [viewError, setViewError] = useState<string | null>(null);
  const [restoring, setRestoring] = useState<RevisionItem | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    adminApi.get<RevisionItem[]>(`/pages/${pageId}/revisions`).then(
      (data) => {
        if (cancelled) return;
        setItems(data);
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

  const openRevision = (revision: RevisionItem) => {
    setViewing(revision);
    setView(null);
    setViewError(null);
    adminApi.get<PublicPage>(`/pages/${pageId}/preview`, { revision: revision.id }).then(setView, (failure: unknown) => setViewError(errorMessage(failure)));
  };

  const restoreButton = (revision: RevisionItem) =>
    revision.frozen_at && !revision.is_published ? (
      <Button size="sm" icon={<RotateCcw className="size-4" aria-hidden />} disabled={!canPublish} onClick={() => setRestoring(revision)}>
        이 버전으로 복원
      </Button>
    ) : null;

  return (
    <>
      <Dialog open title={viewing ? `버전 ${viewing.version} 내용 보기` : "변경 기록"} onClose={onClose} wide>
        {!canPublish ? <p className="mb-3 rounded-lg bg-soft px-3 py-2 text-sm">{PAGE_COPY.noPublish}</p> : null}
        {viewing ? (
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Button size="sm" icon={<ArrowLeft className="size-4" aria-hidden />} onClick={() => setViewing(null)}>
                목록으로
              </Button>
              {restoreButton(viewing)}
            </div>
            <p className="font-semibold">{view?.title ?? viewing.title}</p>
            {viewError ? <ErrorState message={viewError} onRetry={() => openRevision(viewing)} /> : null}
            {!view && !viewError ? <Spinner /> : null}
            {view ? (
              <div
                data-no-leave
                className="overflow-hidden rounded-lg border border-line bg-paper p-4"
                onClickCapture={(event) => {
                  if ((event.target as HTMLElement).closest("a")) event.preventDefault();
                }}
              >
                {view.blocks.length ? <BlockRenderer blocks={view.blocks} preview /> : <p className="p-5 text-muted">이 버전에는 블록이 없습니다.</p>}
              </div>
            ) : null}
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />
        ) : !items ? (
          <Spinner />
        ) : (
          <ol className="flex flex-col gap-3">
            {items.map((revision) => (
              <li key={revision.id} data-version={revision.version} className="flex flex-col gap-2 rounded-lg border border-line p-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2">
                    <strong>버전 {revision.version}</strong>
                    {revision.is_published ? live ? <Badge tone="success">현재 게시 중</Badge> : <Badge>마지막으로 게시한 버전</Badge> : null}
                    {!revision.frozen_at ? <Badge tone="warn">작성 중인 초안</Badge> : null}
                    {revision.restored_from_version ? <Badge tone="info">버전 {revision.restored_from_version}에서 복원</Badge> : null}
                  </p>
                  <p className="text-sm text-muted">
                    {formatDateTime(revision.frozen_at ?? revision.created_at)} · {revision.created_by?.name ?? "알 수 없음"}
                  </p>
                  <p className="break-words text-sm">
                    {revision.title}
                    {revision.change_note && !revision.restored_from_version ? ` — ${revision.change_note}` : ""}
                  </p>
                </div>
                <div className="flex shrink-0 flex-wrap gap-2">
                  <Button size="sm" icon={<Eye className="size-4" aria-hidden />} onClick={() => openRevision(revision)}>
                    내용 보기
                  </Button>
                  {restoreButton(revision)}
                </div>
              </li>
            ))}
          </ol>
        )}
      </Dialog>
      <ConfirmDialog
        open={restoring !== null}
        title={`버전 ${restoring?.version ?? ""}(으)로 복원`}
        message={PAGE_COPY.restoreConfirm}
        confirmLabel="이 버전으로 복원"
        busy={busy}
        onClose={() => setRestoring(null)}
        onConfirm={() => {
          if (!restoring) return;
          setBusy(true);
          void onRestore(restoring).then((done) => {
            setBusy(false);
            setRestoring(null);
            if (done) onClose();
          });
        }}
      />
    </>
  );
}
