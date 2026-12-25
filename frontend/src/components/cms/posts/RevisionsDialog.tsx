"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { ErrorState, Spinner } from "@/components/ui/Feedback";
import { errorMessage } from "@/lib/api/client";
import type { PostRevisionDetail, PostRevisionItem } from "@/lib/api/types";
import { ATTACHMENT_ROLE_LABEL } from "@/lib/copy";
import { formatDateTime } from "@/lib/format";

import { withAdminFileUrls } from "./form";
import { useGet } from "./shared";

interface Props {
  postId: number;
  canRestore: boolean;
  busy: boolean;
  /** 저장해 둔 초안이나 화면에서 고친 내용이 있는지 */
  hasDraft: boolean;
  /** 지금 방문자에게 게시 중인 글인가. 게시를 취소한 글이면 false */
  live: boolean;
  onRestore: (revision: PostRevisionItem) => void;
  onClose: () => void;
}

export function RevisionsDialog({ postId, canRestore, busy, hasDraft, live, onRestore, onClose }: Props) {
  const list = useGet<PostRevisionItem[]>(`/posts/${postId}/revisions`);
  const [viewing, setViewing] = useState<number | null>(null);
  const [asking, setAsking] = useState<PostRevisionItem | null>(null);
  const detail = useGet<PostRevisionDetail>(viewing === null ? null : `/posts/${postId}/revisions/${viewing}`);

  if (asking) {
    return (
      <Dialog
        open
        title="이 버전으로 복원할까요?"
        onClose={() => setAsking(null)}
        footer={
          <>
            <Button onClick={() => setAsking(null)}>취소</Button>
            <Button variant="primary" busy={busy} onClick={() => onRestore(asking)}>
              복원하고 게시
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-2">
          <p>
            <strong>버전 {asking.version}</strong> “{asking.title}”의 내용이 <strong>바로 게시</strong>됩니다. 지금 게시 중인 내용은 이력에 남습니다.
          </p>
          {hasDraft ? <p className="text-warn">고치던 초안은 지워지지 않고 그대로 남습니다.</p> : null}
        </div>
      </Dialog>
    );
  }

  return (
    <Dialog open wide title="이력" onClose={onClose}>
      {list.loading && !list.data ? <Spinner /> : null}
      {list.error ? <ErrorState message={errorMessage(list.error)} onRetry={list.reload} /> : null}
      <ul className="flex flex-col gap-2">
        {list.data?.map((item) => (
          <li key={item.id} className="rounded-lg border border-line p-3">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2">
                  <strong>버전 {item.version}</strong>
                  {item.is_published ? live ? <Badge tone="success">현재 게시 중</Badge> : <Badge>마지막으로 게시한 버전</Badge> : null}
                  {item.frozen_at ? null : <Badge tone="warn">고치는 중인 초안</Badge>}
                </p>
                <p className="line-clamp-2">{item.title}</p>
                <p className="text-sm text-muted">
                  {formatDateTime(item.frozen_at ?? item.created_at)} · {item.created_by?.name ?? "시스템"}
                  {item.restored_from_version ? ` · 버전 ${item.restored_from_version}에서 복원` : item.change_note ? ` · ${item.change_note}` : ""}
                </p>
              </div>
              <div className="flex shrink-0 flex-wrap gap-2">
                <Button size="sm" aria-expanded={viewing === item.id} aria-label={`버전 ${item.version} 내용 ${viewing === item.id ? "접기" : "보기"}`} onClick={() => setViewing(viewing === item.id ? null : item.id)}>
                  {viewing === item.id ? "접기" : "내용 보기"}
                </Button>
                {canRestore && item.frozen_at && !item.is_published ? (
                  <Button size="sm" variant="primary" aria-label={`버전 ${item.version}으로 복원`} onClick={() => setAsking(item)}>
                    이 버전으로 복원
                  </Button>
                ) : null}
              </div>
            </div>
            {viewing === item.id ? (
              <div className="mt-3 border-t border-line pt-3">
                {detail.loading ? <Spinner /> : null}
                {detail.error ? <ErrorState message={errorMessage(detail.error)} onRetry={detail.reload} /> : null}
                {!detail.loading && detail.data?.id === item.id ? (
                  <>
                    <p className="font-semibold">{detail.data.title}</p>
                    {/* 서버에서 정제(sanitize)해 저장한 본문이다. */}
                    <div className="rich-text mt-2" dangerouslySetInnerHTML={{ __html: withAdminFileUrls(detail.data.body) || "<p>(본문 없음)</p>" }} />
                    {detail.data.metadata.sermon ? (
                      <p className="mt-2 text-sm text-muted">
                        설교 정보: {[detail.data.metadata.sermon.preached_on, detail.data.metadata.sermon.preacher, detail.data.metadata.sermon.scripture, detail.data.metadata.sermon.worship_type].filter(Boolean).join(" · ")}
                      </p>
                    ) : null}
                    {detail.data.attachments.length ? (
                      <ul className="mt-2 text-sm text-muted">
                        {detail.data.attachments.map((row) => (
                          <li key={`${row.role}-${row.asset.id}`} className="break-all">
                            {ATTACHMENT_ROLE_LABEL[row.role]}: {row.asset.filename}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </>
                ) : null}
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
