"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { Button } from "@/components/ui/Button";
import { Card, Spinner } from "@/components/ui/Feedback";
import { SelectField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi } from "@/lib/api/client";
import type { AdminBoard, AdminPostDetail } from "@/lib/api/types";
import { leaveOverlay, useLeaveGuard } from "@/lib/cms/useLeaveGuard";
import { COPY, POST_COPY } from "@/lib/copy";

import { EMPTY_FORM, formErrors, hasText, parseVideoId, payloadOf } from "./form";
import type { FormErrors, PostForm } from "./form";
import { PostFields } from "./PostFields";
import { PublishDialog, publishedAt } from "./PublishDialog";
import { LoadError, NoBoards, useGet } from "./shared";

export function NewPost() {
  const requested = Number(useSearchParams().get("board")) || null;
  const boards = useGet<AdminBoard[]>("/boards");

  if (boards.error) return <LoadError error={boards.error} onRetry={boards.reload} denied={POST_COPY.noPermissionPost} back={{ href: "/cms", label: "대시보드" }} />;
  if (!boards.data) return <Spinner />;
  const writable = boards.data.filter((board) => board.can_edit_posts && board.status !== "archived");
  if (writable.length === 0) {
    return (
      <>
        <CmsPageHeader title="새 글 쓰기" />
        <NoBoards none={boards.data.length === 0} denied="글을 쓸 수 있는 게시판이 없습니다." />
      </>
    );
  }
  // 게시판이 여럿인데 지정이 없으면 미리 골라 두지 않는다(엉뚱한 게시판에 올리는 일을 막는다).
  const initial = writable.find((board) => board.id === requested) ?? (writable.length === 1 ? writable[0] : undefined);
  return <NewPostForm boards={writable} initialId={initial?.id ?? null} />;
}

function NewPostForm({ boards, initialId }: { boards: AdminBoard[]; initialId: number | null }) {
  const router = useRouter();
  const toast = useToast();
  const [boardId, setBoardId] = useState(initialId);
  const [form, setForm] = useState<PostForm>(EMPTY_FORM);
  const [errors, setErrors] = useState<FormErrors>({});
  const [busy, setBusy] = useState<"save" | "publish" | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [date, setDate] = useState("");

  const board = boards.find((item) => item.id === boardId);
  const restricted = board?.access === "restricted";
  const written = !!form.title.trim() || hasText(form.body) || !!form.cover || form.images.length + form.files.length > 0 || Object.values(form.sermon).some(Boolean);
  useLeaveGuard(written);

  const change = (patch: Partial<PostForm>) => {
    setForm((current) => ({ ...current, ...patch }));
    setErrors({});
  };

  const titleMissing = () => {
    if (form.title.trim()) return false;
    setErrors({ title: "제목을 입력해 주세요." });
    toast.error("제목을 입력해 주세요.");
    return true;
  };

  const create = async (publish: boolean) => {
    if (!board) return;
    setBusy(publish ? "publish" : "save");
    let created: AdminPostDetail;
    try {
      created = await adminApi.post<AdminPostDetail>("/posts", { board_id: board.id, ...payloadOf(form, board.type) });
    } catch (error) {
      const found = formErrors(error);
      setErrors(found);
      toast.error(Object.keys(found).length ? "입력값을 확인해 주세요. 표시한 칸을 고치면 됩니다." : error);
      setConfirming(false);
      setDate("");
      setBusy(null);
      return;
    }
    // 여기부터는 글이 만들어진 상태라, 게시에 실패해도 편집 화면으로 옮겨 중복 작성을 막는다.
    if (publish) {
      try {
        await adminApi.post(`/posts/${created.id}/publish`, { lock_version: created.lock_version, published_at: publishedAt(date) });
        toast.success(restricted ? "게시했습니다. 제한 게시판이라 방문자에게는 보이지 않습니다." : "게시했습니다.");
      } catch (error) {
        toast.error(error);
        toast.error("초안은 저장되었지만 게시하지 못했습니다.");
      }
    } else {
      toast.success("초안을 저장했습니다. 방문자에게는 아직 보이지 않습니다.");
    }
    await leaveOverlay();
    router.replace(`/cms/posts/${created.id}`);
  };

  return (
    <div className="max-w-4xl">
      <CmsPageHeader title="새 글 쓰기" back={{ href: board ? `/cms/posts?board=${board.id}` : "/cms/posts", label: "게시글 목록" }} />

      <div className="flex flex-col gap-4">
        <Card>
          <SelectField
            label="게시판"
            required
            value={board?.id ?? ""}
            error={errors.board_id}
            hint={board ? undefined : "글을 올릴 게시판을 먼저 골라 주세요."}
            disabled={boards.length === 1}
            onChange={(event) => setBoardId(event.target.value ? Number(event.target.value) : null)}
          >
            {board ? null : <option value="">게시판을 고르세요</option>}
            {boards.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
                {item.access === "restricted" ? " (제한)" : ""}
              </option>
            ))}
          </SelectField>
          {restricted ? <p className="mt-2 text-sm text-danger">{POST_COPY.restrictedBoard}.</p> : null}
        </Card>
        <PostFields form={form} onChange={change} boardType={board?.type ?? "general"} errors={errors} />
        <p className="text-sm text-muted">{COPY.draftNotice}</p>
      </div>

      <div className="sticky bottom-0 z-30 -mx-4 -mb-6 mt-4 flex flex-col gap-2 border-t border-line bg-paper px-4 py-3 md:-mx-8 md:-mb-8 md:px-8">
        <div className="grid grid-cols-2 gap-2 sm:flex sm:justify-end">
          <Button busy={busy === "save"} disabled={!board || busy !== null} onClick={() => (titleMissing() ? undefined : void create(false))}>
            초안 저장
          </Button>
          <Button variant="primary" disabled={!board?.can_publish_posts || busy !== null} onClick={() => (titleMissing() ? undefined : setConfirming(true))}>
            게시하기
          </Button>
        </div>
        {!board ? <p className="text-sm text-muted">게시판을 고르면 저장하거나 게시할 수 있습니다.</p> : board.can_publish_posts ? null : <p className="text-sm text-muted">{POST_COPY.noPublish}</p>}
      </div>

      <PublishDialog
        open={confirming}
        onClose={() => {
          setConfirming(false);
          setDate("");
        }}
        onConfirm={() => void create(true)}
        busy={busy === "publish"}
        date={date}
        onDate={setDate}
        restricted={restricted}
        missingVideo={board?.type === "video" && !parseVideoId(form.sermon.video)}
      />
    </div>
  );
}
