"use client";

import { ListTree, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { LoadError, NoPermission } from "@/components/cms/posts/shared";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonClass } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { EmptyState, Spinner } from "@/components/ui/Feedback";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminBoard } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { useResource } from "@/lib/cms/useResource";
import { ACCESS_LABEL, BOARD_STATUS_LABEL, BOARD_TYPE_LABEL } from "@/lib/copy";

import { BoardDialog } from "./BoardDialog";

export function BoardsScreen() {
  const { me } = useSession();
  if (!hasCap(me, "board.manage")) {
    return (
      <>
        <CmsPageHeader title="게시판 설정" />
        <NoPermission message="게시판 설정을 볼 권한이 없습니다. 게시판을 만들거나 바꿔야 하면 담당자에게 알려 주세요." href="/cms" label="대시보드" />
      </>
    );
  }
  return <Boards />;
}

function Boards() {
  const { me } = useSession();
  const toast = useToast();
  const list = useResource(() => adminApi.get<AdminBoard[]>("/boards"), "boards");
  /** undefined: 닫힘, null: 새 게시판 */
  const [editing, setEditing] = useState<AdminBoard | null | undefined>(undefined);
  const [created, setCreated] = useState<AdminBoard | null>(null);
  const [deleting, setDeleting] = useState<AdminBoard | null>(null);
  const [busy, setBusy] = useState(false);

  const remove = async () => {
    if (!deleting) return;
    setBusy(true);
    try {
      await adminApi.delete(`/boards/${deleting.id}`);
      toast.success("게시판을 지웠습니다.");
      list.reload();
    } catch (error) {
      toast.error(
        error instanceof ApiError && error.code === "in_use"
          ? "글이 있거나 메뉴에 연결된 게시판은 지울 수 없습니다(삭제한 글도 포함). 더 쓰지 않으면 상태를 ‘보관’으로 바꿔 주세요."
          : error,
      );
    } finally {
      setBusy(false);
      setDeleting(null);
    }
  };

  const boards = list.data ? [...list.data].sort((a, b) => (a.requirement_id || "Z").localeCompare(b.requirement_id || "Z") || a.name.localeCompare(b.name, "ko")) : null;
  const addButton = (
    <Button variant="primary" onClick={() => setEditing(null)} icon={<Plus className="size-4" aria-hidden />}>
      새 게시판
    </Button>
  );

  return (
    <div>
      <CmsPageHeader title="게시판 설정" description="게시판의 이름, 공개 범위, 목록 모양을 정합니다." actions={addButton} />
      {list.error && !boards ? (
        <LoadError error={list.error} onRetry={list.reload} denied="게시판 설정을 볼 권한이 없습니다." back={{ href: "/cms", label: "대시보드" }} />
      ) : !boards ? (
        <Spinner />
      ) : boards.length === 0 ? (
        <EmptyState title="아직 게시판이 없습니다." action={addButton} />
      ) : (
        <ul className="grid gap-2 xl:grid-cols-2">
          {boards.map((board) => (
            <li key={board.id} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
              <div className="min-w-0">
                <h2 className="font-sans text-lg font-bold">{board.name}</h2>
                <p className="mt-1 flex flex-wrap items-center gap-1.5">
                  <Badge tone={board.access === "public" ? "success" : "danger"}>{ACCESS_LABEL[board.access]}</Badge>
                  <Badge tone={board.status === "active" ? "neutral" : "warn"}>{BOARD_STATUS_LABEL[board.status]}</Badge>
                  <Badge>{BOARD_TYPE_LABEL[board.type]}</Badge>
                </p>
                <p className="mt-1 text-sm text-muted">
                  <span className="break-all">{board.path ? `주소 ${board.path}` : "주소 없음"}</span> · 글 {board.post_count}건
                </p>
              </div>
              <div className="mt-auto flex flex-wrap justify-end gap-2">
                {board.can_edit_posts || board.can_publish_posts ? (
                  <Link href={`/cms/posts?board=${board.id}`} className={buttonClass("ghost", "sm")} aria-label={`${board.name} 글 보기`}>
                    글 보기
                  </Link>
                ) : null}
                <Button size="sm" aria-label={`${board.name} 고치기`} onClick={() => setEditing(board)} icon={<Pencil className="size-4" aria-hidden />}>
                  고치기
                </Button>
                <Button size="sm" className="text-danger" aria-label={`${board.name} 지우기`} onClick={() => setDeleting(board)} icon={<Trash2 className="size-4" aria-hidden />}>
                  지우기
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {editing !== undefined ? (
        <BoardDialog
          key={editing?.id ?? "new"}
          board={editing}
          onClose={() => setEditing(undefined)}
          onPartialSave={list.reload}
          onSaved={(board, isNew) => {
            setEditing(undefined);
            if (isNew) setCreated(board);
            list.reload();
          }}
        />
      ) : null}

      <Dialog
        open={created !== null}
        title="게시판을 만들었습니다"
        onClose={() => setCreated(null)}
        footer={
          <>
            <Button onClick={() => setCreated(null)}>닫기</Button>
            {hasCap(me, "menu.manage") ? (
              <Link href="/cms/menus" className={buttonClass("primary")}>
                <ListTree className="size-4" aria-hidden /> 메뉴에 연결하기
              </Link>
            ) : null}
          </>
        }
      >
        <p>
          “{created?.name}” 게시판은 {created?.access === "public" ? "공개" : "제한(방문자에게 안 보임)"} 상태입니다.
        </p>
        <p className="mt-2">홈페이지 메뉴에서 찾을 수 있게 하려면 메뉴에 연결해 주세요.</p>
        {hasCap(me, "menu.manage") ? null : <p className="mt-2 text-muted">메뉴 연결은 메뉴 관리 담당자에게 요청해 주세요.</p>}
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        title="게시판을 지울까요?"
        message={`“${deleting?.name ?? ""}” 게시판을 지웁니다. 지운 게시판은 되돌릴 수 없습니다. 글이 있거나 메뉴에 연결된 게시판은 지워지지 않습니다.`}
        confirmLabel="지우기"
        danger
        busy={busy}
        onClose={() => setDeleting(null)}
        onConfirm={() => void remove()}
      />
    </div>
  );
}
