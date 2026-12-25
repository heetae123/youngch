"use client";

import { FilePlus2, Pin, PinOff, Search, Trash2, Undo2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { Badge, StatusBadge } from "@/components/ui/Badge";
import { Button, buttonClass } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { EmptyState, Spinner } from "@/components/ui/Feedback";
import { SelectField, TextField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminBoard, AdminPostListItem, Paginated } from "@/lib/api/types";
import { COPY, POST_COPY } from "@/lib/copy";
import { formatDate } from "@/lib/format";

import { LoadError, NoBoards, useGet } from "./shared";

const STATUS_FILTERS = [
  { value: "", label: "전체" },
  { value: "draft", label: "초안" },
  { value: "published", label: "게시됨" },
  { value: "hidden", label: "숨김" },
  { value: "changed", label: "게시 전 수정 있음" },
];

export function PostList({ videos = false }: { videos?: boolean }) {
  const boards = useGet<AdminBoard[]>("/boards");
  const title = videos ? "예배 영상" : "게시글";
  if (boards.error) return <LoadError error={boards.error} onRetry={boards.reload} denied="게시글을 볼 권한이 없습니다." back={{ href: "/cms", label: "대시보드" }} />;
  if (!boards.data) return <Spinner />;
  // 게시글 권한이 없는 게시판(게시판 설정 권한만 있는 경우)은 글 목록에서 뺀다.
  const usable = boards.data
    .filter((board) => (board.can_edit_posts || board.can_publish_posts) && (!videos || board.type === "video"))
    .sort((a, b) => (a.requirement_id || "Z").localeCompare(b.requirement_id || "Z") || a.name.localeCompare(b.name, "ko"));
  if (usable.length === 0) {
    return (
      <>
        <CmsPageHeader title={title} />
        {videos ? (
          <NoBoards none={!boards.data.some((board) => board.type === "video")} what="영상 게시판" denied="담당하는 영상 게시판이 없습니다." />
        ) : (
          <NoBoards none={boards.data.length === 0} denied="담당하는 게시판이 없습니다." />
        )}
      </>
    );
  }
  return <Posts boards={usable} videos={videos} title={title} />;
}

function Posts({ boards, videos, title }: { boards: AdminBoard[]; videos: boolean; title: string }) {
  const router = useRouter();
  const toast = useToast();
  const params = useSearchParams();
  const requested = Number(params.get("board"));
  // 게시판이 하나뿐이면 그 게시판을 고정하고, 영상 화면은 항상 하나를 고른다.
  const fallback = boards.length === 1 || videos ? boards[0] : undefined;
  const board = boards.find((item) => item.id === requested) ?? fallback;
  const status = params.get("status") ?? "";
  const q = params.get("q") ?? "";
  const page = Number(params.get("page")) || 1;
  const deleted = params.get("deleted") === "true";
  const base = videos ? "/cms/videos" : "/cms/posts";

  const query = new URLSearchParams({ page: String(page), page_size: "20" });
  if (board) query.set("board", String(board.id));
  if (status === "changed") {
    query.set("status", "published");
    query.set("has_draft", "true");
  } else if (status) query.set("status", status);
  if (q) query.set("q", q);
  if (deleted) query.set("deleted", "true");
  const list = useGet<Paginated<AdminPostListItem>>(`/posts?${query}`);

  const go = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params.toString());
    if (!("page" in patch)) next.delete("page");
    for (const [key, value] of Object.entries(patch)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    router.replace(next.size ? `${base}?${next}` : base, { scroll: false });
  };

  // 마지막 쪽의 글이 빠져 그 쪽이 없어지면 서버는 404 를 준다. 오류 화면 대신 첫 쪽을 보여 준다.
  const pageGone = page > 1 && list.error instanceof ApiError && list.error.status === 404;
  useEffect(() => {
    if (!pageGone) return;
    const next = new URLSearchParams(window.location.search);
    next.delete("page");
    router.replace(next.size ? `${base}?${next}` : base, { scroll: false });
  }, [pageGone, base, router]);

  const [busy, setBusy] = useState<number | null>(null);
  const [unpublishing, setUnpublishing] = useState<AdminPostListItem | null>(null);

  const act = async (row: AdminPostListItem, path: string, body: unknown, message: string) => {
    setBusy(row.id);
    try {
      await adminApi.post(`/posts/${row.id}/${path}`, body);
      toast.success(message);
      list.reload();
    } catch (error) {
      if (error instanceof ApiError && error.isConflict) {
        toast.error(`${COPY.conflict} 목록을 새로 불러왔습니다.`);
        list.reload();
      } else toast.error(error);
    } finally {
      setBusy(null);
      setUnpublishing(null);
    }
  };

  const writable = board ? board.can_edit_posts : boards.some((item) => item.can_edit_posts);
  const newHref = `/cms/posts/new${board ? `?board=${board.id}` : ""}`;
  const newLabel = videos ? "새 설교 영상 올리기" : "새 글 쓰기";
  const newButton = writable ? (
    <Link href={newHref} className={buttonClass("primary")}>
      <FilePlus2 className="size-4" aria-hidden /> {newLabel}
    </Link>
  ) : null;
  const filtered = !!(status || q);
  const boardById = new Map(boards.map((item) => [item.id, item]));

  return (
    <div>
      <CmsPageHeader
        title={deleted ? `${title} · 삭제된 글` : title}
        description={deleted ? "삭제한 글입니다. 복구하면 숨김 상태로 돌아옵니다." : videos ? "설교 영상 글을 올리고 관리합니다." : "게시판의 글을 쓰고 게시합니다."}
        actions={
          <>
            <Button onClick={() => go({ deleted: deleted ? "" : "true", status: "" })} icon={deleted ? undefined : <Trash2 className="size-4" aria-hidden />}>
              {deleted ? "← 글 목록" : "삭제된 글"}
            </Button>
            {deleted ? null : newButton}
          </>
        }
      />

      <div className="mb-4 grid gap-3 rounded-xl border border-line bg-surface p-4 md:grid-cols-[minmax(0,1fr)_minmax(0,12rem)_minmax(0,1.5fr)] md:items-end">
        <SelectField label="게시판" value={board?.id ?? ""} disabled={boards.length === 1} onChange={(event) => go({ board: event.target.value })}>
          {!fallback ? <option value="">전체 게시판</option> : null}
          {boards.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
              {item.access === "restricted" ? " (제한)" : ""}
            </option>
          ))}
        </SelectField>
        <SelectField label="상태" value={status} onChange={(event) => go({ status: event.target.value })}>
          {STATUS_FILTERS.map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </SelectField>
        {/* 주소의 q 가 바뀌면(뒤로 가기 등) 입력란도 다시 채운다 */}
        <form
          key={q}
          role="search"
          className="flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            go({ q: String(new FormData(event.currentTarget).get("q") ?? "").trim() });
          }}
        >
          <div className="min-w-0 flex-1">
            <TextField label="검색" name="q" type="search" defaultValue={q} maxLength={100} placeholder="제목·내용" />
          </div>
          <Button type="submit" icon={<Search className="size-4" aria-hidden />}>
            찾기
          </Button>
        </form>
      </div>

      {board?.access === "restricted" ? <p className="mb-4 rounded-lg border border-danger/30 bg-danger/5 px-4 py-2 text-danger">{POST_COPY.restrictedBoard}.</p> : null}

      {pageGone ? (
        <Spinner />
      ) : list.error ? (
        <LoadError error={list.error} onRetry={list.reload} denied="게시글을 볼 권한이 없습니다." back={{ href: "/cms", label: "대시보드" }} />
      ) : !list.data ? (
        <Spinner />
      ) : list.data.results.length === 0 ? (
        deleted ? (
          <EmptyState title="삭제된 글이 없습니다." />
        ) : filtered ? (
          <EmptyState title="조건에 맞는 글이 없습니다." description="다른 낱말이나 상태로 찾아보세요." action={<Button onClick={() => go({ status: "", q: "" })}>조건 지우기</Button>} />
        ) : (
          <EmptyState title={COPY.empty.posts} action={newButton ?? undefined} />
        )
      ) : (
        <div aria-busy={list.loading} className={list.loading ? "opacity-60" : ""}>
          <p className="mb-2 text-sm text-muted">모두 {list.data.count}건 · 최근에 고친 순서</p>
          <ul className="flex flex-col gap-2">
            {list.data.results.map((row) => (
              <li key={row.id} className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-3 md:flex-row md:items-center md:justify-between md:gap-4">
                <Link href={`/cms/posts/${row.id}`} className="tap block min-w-0 flex-1 rounded-lg px-1 py-1 hover:bg-soft">
                  <span className="flex flex-wrap items-center gap-1.5">
                    {row.pinned ? <Badge tone="info">상단 고정</Badge> : null}
                    {deleted ? <Badge>삭제됨</Badge> : <StatusBadge status={row.status} hasDraft={row.has_unpublished_changes} />}
                    {boardById.get(row.board.id)?.access === "restricted" ? <Badge tone="danger">제한 게시판</Badge> : null}
                  </span>
                  <span className="mt-1 line-clamp-2 text-lg font-semibold">{row.title || "(제목 없음)"}</span>
                  <span className="mt-0.5 flex flex-wrap gap-x-3 text-sm text-muted">
                    {board ? null : <span>{row.board.name}</span>}
                    <span>{row.author_display || "작성자 없음"}</span>
                    <span>{row.published_at ? `게시 ${formatDate(row.published_at)}` : "게시 전"}</span>
                    <span>{deleted ? `삭제 ${formatDate(row.deleted_at)}` : `수정 ${formatDate(row.updated_at)}`}</span>
                  </span>
                </Link>
                {row.can_publish ? (
                  <div className="flex shrink-0 flex-wrap justify-end gap-2">
                    {deleted ? (
                      <Button size="sm" busy={busy === row.id} aria-label={`${row.title} 복구`} icon={<Undo2 className="size-4" aria-hidden />} onClick={() => void act(row, "undelete", undefined, "복구했습니다. 숨김 상태이니 필요하면 다시 게시해 주세요.")}>
                        복구
                      </Button>
                    ) : (
                      <>
                        <Button
                          size="sm"
                          busy={busy === row.id}
                          aria-label={`${row.title} ${row.pinned ? "상단 고정 해제" : "상단 고정"}`}
                          icon={row.pinned ? <PinOff className="size-4" aria-hidden /> : <Pin className="size-4" aria-hidden />}
                          onClick={() => void act(row, "pin", { pinned: !row.pinned, lock_version: row.lock_version }, row.pinned ? "상단 고정을 해제했습니다." : "목록 맨 위에 고정했습니다.")}
                        >
                          {row.pinned ? "고정 해제" : "상단 고정"}
                        </Button>
                        {row.status === "published" ? (
                          <Button size="sm" aria-label={`${row.title} 게시 취소`} onClick={() => setUnpublishing(row)}>
                            게시 취소
                          </Button>
                        ) : null}
                      </>
                    )}
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
          <Pagination page={list.data.page} totalPages={list.data.total_pages} onChange={(next) => go({ page: String(next) })} />
        </div>
      )}

      <ConfirmDialog
        open={unpublishing !== null}
        title="게시를 취소할까요?"
        message={`“${unpublishing?.title ?? ""}” 글이 방문자 화면에서 바로 사라집니다. 글은 지워지지 않으며 다시 게시할 수 있습니다.`}
        confirmLabel="게시 취소하기"
        danger
        busy={busy !== null}
        onClose={() => setUnpublishing(null)}
        onConfirm={() => unpublishing && void act(unpublishing, "unpublish", { lock_version: unpublishing.lock_version }, "게시를 취소했습니다.")}
      />
    </div>
  );
}
