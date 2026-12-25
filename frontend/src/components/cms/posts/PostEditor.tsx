"use client";

import { ExternalLink, Eye, History, Pin, PinOff, RotateCcw, Trash2, Undo2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { SeoPanel } from "@/components/cms/SeoPanel";
import { Badge, StatusBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { Card, Spinner } from "@/components/ui/Feedback";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminBoard, AdminPostDetail, PostRevisionItem } from "@/lib/api/types";
import { useLeaveGuard } from "@/lib/cms/useLeaveGuard";
import { COPY, POST_COPY } from "@/lib/copy";
import { formatDate, formatDateTime } from "@/lib/format";

import { formErrors, formFrom, parseVideoId, payloadOf } from "./form";
import type { FormErrors, PostForm } from "./form";
import { PostFields } from "./PostFields";
import { PreviewDialog } from "./PreviewDialog";
import { PublishDialog, publishedAt } from "./PublishDialog";
import { RevisionsDialog } from "./RevisionsDialog";
import { LoadError, useGet } from "./shared";

export function PostEditor({ id }: { id: number }) {
  const load = useGet<AdminPostDetail>(`/posts/${id}`);
  const boards = useGet<AdminBoard[]>("/boards");
  const back = { href: "/cms/posts", label: "게시글 목록" };

  if (load.error) return <LoadError error={load.error} onRetry={load.reload} denied={POST_COPY.noPermissionPost} back={back} />;
  if (load.loading || !load.data) return <Spinner />;
  return <Editor initial={load.data} board={boards.data?.find((board) => board.id === load.data?.board.id)} onReload={load.reload} />;
}

type OpenDialog = "publish" | "unpublish" | "discard" | "delete" | "history" | "preview" | null;

function Editor({ initial, board, onReload }: { initial: AdminPostDetail; board?: AdminBoard; onReload: () => void }) {
  const router = useRouter();
  const toast = useToast();
  const type = initial.board.type;
  const serialize = (value: PostForm) => JSON.stringify(payloadOf(value, type));

  const [post, setPost] = useState(initial);
  const [form, setForm] = useState<PostForm>(() => formFrom(initial.editing));
  const [baseline, setBaseline] = useState(() => serialize(formFrom(initial.editing)));
  const [busy, setBusy] = useState<string | null>(null);
  const [errors, setErrors] = useState<FormErrors>({});
  const [conflict, setConflict] = useState<"ask" | "blocked" | null>(null);
  const [dialog, setDialog] = useState<OpenDialog>(null);
  const [date, setDate] = useState("");
  const [seoOpened, setSeoOpened] = useState(false);

  const dirty = serialize(form) !== baseline;
  useLeaveGuard(dirty);

  const deleted = post.deleted_at !== null;
  const editable = post.can_edit && !deleted;
  const blocked = conflict !== null;
  const restricted = board?.access === "restricted";
  const listHref = `/cms/posts?board=${post.board.id}`;
  const change = (patch: Partial<PostForm>) => {
    setForm((current) => ({ ...current, ...patch }));
    setErrors({});
  };

  /** 서버 내용으로 입력란을 바꾼다. */
  const replaceForm = (next: AdminPostDetail) => {
    const fresh = formFrom(next.editing);
    setForm(fresh);
    setBaseline(serialize(fresh));
  };

  const fail = (error: unknown) => {
    setDialog(null);
    setDate("");
    if (error instanceof ApiError && error.isConflict) {
      setConflict("ask");
      return;
    }
    const found = formErrors(error);
    setErrors(found);
    toast.error(Object.keys(found).length ? "입력값을 확인해 주세요. 표시한 칸을 고치면 됩니다." : error);
    if (error instanceof ApiError && error.code === "post_deleted") onReload();
  };

  /** 초안을 저장한다. 실패하면 null. 저장하는 동안 더 입력한 내용은 덮어쓰지 않는다. */
  const putDraft = async (): Promise<AdminPostDetail | null> => {
    if (!form.title.trim()) {
      setDialog(null);
      setDate("");
      setErrors({ title: "제목을 입력해 주세요." });
      toast.error("제목을 입력해 주세요.");
      return null;
    }
    const sent = serialize(form);
    try {
      const next = await adminApi.put<AdminPostDetail>(`/posts/${post.id}/draft`, { ...payloadOf(form, type), lock_version: post.lock_version });
      const fresh = formFrom(next.editing);
      setPost(next);
      setForm((current) => (serialize(current) === sent ? fresh : current));
      setBaseline(serialize(fresh));
      setErrors({});
      return next;
    } catch (error) {
      fail(error);
      return null;
    }
  };

  const run = async (name: string, task: () => Promise<void>) => {
    setBusy(name);
    try {
      await task();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(null);
    }
  };

  const save = () =>
    run("save", async () => {
      if (await putDraft()) toast.success(`초안을 저장했습니다. ${post.status === "published" ? "방문자에게는 이전 내용이 보입니다." : "방문자에게는 아직 보이지 않습니다."}`);
    });

  const publish = () =>
    run("publish", async () => {
      let current = post;
      if (dirty && editable) {
        const saved = await putDraft();
        if (!saved) return;
        current = saved;
      }
      const next = await adminApi.post<AdminPostDetail>(`/posts/${post.id}/publish`, { lock_version: current.lock_version, published_at: publishedAt(date) });
      setPost(next);
      replaceForm(next);
      setDialog(null);
      setDate("");
      toast.success(restricted ? "게시했습니다. 제한 게시판이라 방문자에게는 보이지 않습니다." : "게시했습니다.");
    });

  const unpublish = () =>
    run("unpublish", async () => {
      setPost(await adminApi.post<AdminPostDetail>(`/posts/${post.id}/unpublish`, { lock_version: post.lock_version }));
      setDialog(null);
      toast.success("게시를 취소했습니다. 방문자에게 보이지 않습니다.");
    });

  const pin = () =>
    run("pin", async () => {
      const next = await adminApi.post<AdminPostDetail>(`/posts/${post.id}/pin`, { pinned: !post.pinned, lock_version: post.lock_version });
      setPost(next);
      toast.success(next.pinned ? "목록 맨 위에 고정했습니다." : "상단 고정을 해제했습니다.");
    });

  const discard = () =>
    run("discard", async () => {
      const next = await adminApi.delete<AdminPostDetail>(`/posts/${post.id}/draft?lock_version=${post.lock_version}`);
      setPost(next);
      replaceForm(next);
      setDialog(null);
      toast.success("초안을 버리고 게시 중인 내용으로 되돌렸습니다.");
    });

  const remove = () =>
    run("delete", async () => {
      await adminApi.delete(`/posts/${post.id}`);
      toast.success("삭제했습니다. “삭제된 글”에서 복구할 수 있습니다.");
      router.push(listHref);
    });

  const undelete = () =>
    run("undelete", async () => {
      const next = await adminApi.post<AdminPostDetail>(`/posts/${post.id}/undelete`);
      setPost(next);
      replaceForm(next);
      toast.success("복구했습니다. 숨김 상태이니 필요하면 다시 게시해 주세요.");
    });

  const restore = (revision: PostRevisionItem) =>
    run("restore", async () => {
      const wasDirty = dirty;
      const next = await adminApi.post<AdminPostDetail>(`/posts/${post.id}/revisions/${revision.id}/restore`, { lock_version: post.lock_version });
      setPost(next);
      if (!wasDirty) replaceForm(next);
      setDialog(null);
      toast.success(`버전 ${revision.version}의 내용을 다시 게시했습니다.`);
    });

  const nothingNew = post.status === "published" && !post.has_unpublished_changes && !dirty;
  const publishReason = !post.can_publish ? POST_COPY.noPublish : nothingNew ? "게시 중인 내용과 같아 새로 게시할 것이 없습니다." : "";
  const canDelete = post.can_delete;
  const inline = post.editing.attachments.filter((row) => row.role === "inline").map((row) => row.asset);
  const working = busy !== null;

  return (
    <div>
      <CmsPageHeader title="글 고치기" description={post.board.name} back={{ href: listHref, label: "게시글 목록" }} />

      {deleted ? (
        <div role="alert" className="mb-4 flex flex-col gap-3 rounded-xl border border-danger/30 bg-danger/5 p-4 sm:flex-row sm:items-center sm:justify-between">
          <p>삭제된 글입니다. 복구하기 전에는 고치거나 게시할 수 없습니다.</p>
          {post.can_publish ? (
            <Button variant="primary" busy={busy === "undelete"} onClick={() => void undelete()} icon={<Undo2 className="size-4" aria-hidden />}>
              복구
            </Button>
          ) : null}
        </div>
      ) : null}

      <div className="mb-4 flex flex-col gap-2">
        {publishReason && !deleted ? <p className="text-sm text-muted sm:hidden">{publishReason}</p> : null}
        {!post.can_edit ? <p className="rounded-lg bg-soft px-4 py-2">{POST_COPY.noEdit}</p> : null}
        {restricted ? (
          <p className="rounded-lg border border-danger/30 bg-danger/5 px-4 py-2 text-danger">
            {POST_COPY.restrictedBoard}.
          </p>
        ) : null}
        {post.has_unpublished_changes && !deleted ? <p className="rounded-lg bg-warn/10 px-4 py-2 text-warn">{COPY.draftNotice}</p> : null}
        {conflict === "blocked" ? (
          <div role="alert" className="flex flex-col gap-2 rounded-lg border border-danger/40 bg-danger/5 p-4">
            <p>
              <strong>{COPY.conflict}</strong> 지금 화면의 내용은 저장할 수 없습니다. 필요한 글은 복사해 두세요.
            </p>
            <Button className="self-start" onClick={onReload}>
              내 변경을 버리고 최신 내용 불러오기
            </Button>
          </div>
        ) : null}
      </div>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="flex min-w-0 flex-col gap-4">
          <PostFields form={form} onChange={change} boardType={type} inline={inline} disabled={!editable} errors={errors} />
        </div>

        <div className="flex min-w-0 flex-col gap-4">
          <Card title="게시 정보">
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
              <dt className="text-muted">게시판</dt>
              <dd>{post.board.name}</dd>
              <dt className="text-muted">작성자</dt>
              <dd>{post.author_display || "-"}</dd>
              <dt className="text-muted">게시일</dt>
              <dd>{formatDate(post.published_at) || "아직 게시 전"}</dd>
              <dt className="text-muted">마지막 저장</dt>
              <dd>
                {formatDateTime(post.editing.updated_at)}
                {post.editing.updated_by ? ` · ${post.editing.updated_by.name}` : ""}
              </dd>
            </dl>
            {post.pinned ? (
              <p className="mt-2">
                <Badge tone="info">상단 고정</Badge>
              </p>
            ) : null}
            {post.status === "published" && !deleted && !restricted && post.path ? (
              <a href={post.path} target="_blank" rel="noreferrer" className="tap mt-2 inline-flex items-center gap-2 font-semibold text-primary underline">
                <ExternalLink className="size-4" aria-hidden /> 방문자 화면 보기
              </a>
            ) : null}
            {post.path ? <p className="mt-1 break-all text-sm text-muted">주소: {post.path}</p> : null}
          </Card>

          <Card title="글 관리">
            <div className="flex flex-col gap-2">
              <Button onClick={() => setDialog("history")} icon={<History className="size-4" aria-hidden />}>
                이력
              </Button>
              {post.can_publish && !deleted ? (
                <>
                  <Button busy={busy === "pin"} disabled={blocked || working} onClick={() => void pin()} icon={post.pinned ? <PinOff className="size-4" aria-hidden /> : <Pin className="size-4" aria-hidden />}>
                    {post.pinned ? "상단 고정 해제" : "상단 고정"}
                  </Button>
                  {post.status === "published" ? (
                    <Button disabled={blocked || working} onClick={() => setDialog("unpublish")}>
                      게시 취소
                    </Button>
                  ) : null}
                </>
              ) : null}
              {editable && post.published && post.has_unpublished_changes ? (
                <Button disabled={blocked || working} onClick={() => setDialog("discard")} icon={<RotateCcw className="size-4" aria-hidden />}>
                  초안 버리기
                </Button>
              ) : null}
              {!deleted && canDelete ? (
                <Button className="text-danger" disabled={blocked || working} onClick={() => setDialog("delete")} icon={<Trash2 className="size-4" aria-hidden />}>
                  삭제
                </Button>
              ) : null}
              {!post.can_publish ? <p className="text-sm text-muted">게시 취소·상단 고정은 게시 승인자만 할 수 있습니다.</p> : null}
            </div>
          </Card>
          {deleted ? null : (
            <details className="rounded-xl border border-line bg-surface" onToggle={(event) => event.currentTarget.open && setSeoOpened(true)}>
              <summary className="tap flex cursor-pointer items-center px-5 py-3 text-lg font-bold">검색 노출</summary>
              <div className="border-t border-line p-4">{seoOpened ? <SeoPanel targetType="post" targetId={post.id} /> : null}</div>
            </details>
          )}
        </div>
      </div>

      {deleted ? null : (
        <div className="sticky bottom-0 z-30 -mx-4 -mb-6 mt-4 flex flex-col gap-2 border-t border-line bg-paper px-4 py-3 md:-mx-8 md:-mb-8 md:px-8">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={post.status} hasDraft={post.has_unpublished_changes} />
              <span role="status" className={`text-sm ${dirty ? "font-semibold text-warn" : "text-muted"}`}>
                {dirty ? "저장하지 않은 변경 있음" : "모두 저장됨"}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2 sm:flex">
              <Button size="sm" onClick={() => setDialog("preview")} icon={<Eye className="hidden size-4 sm:block" aria-hidden />}>
                미리보기
              </Button>
              <Button size="sm" busy={busy === "save"} disabled={!editable || !dirty || blocked || working} onClick={() => void save()}>
                초안 저장
              </Button>
              <Button size="sm" variant="primary" disabled={!!publishReason || blocked || working} onClick={() => setDialog("publish")}>
                게시하기
              </Button>
            </div>
          </div>
          {publishReason ? <p className="hidden text-sm text-muted sm:block">{publishReason}</p> : null}
        </div>
      )}

      <PublishDialog
        open={dialog === "publish"}
        onClose={() => {
          setDialog(null);
          setDate("");
        }}
        onConfirm={() => void publish()}
        busy={busy === "publish"}
        date={date}
        onDate={setDate}
        restricted={restricted}
        missingVideo={type === "video" && !parseVideoId(form.sermon.video)}
      />
      <ConfirmDialog
        open={dialog === "unpublish"}
        title="게시를 취소할까요?"
        message="방문자 화면에서 바로 사라집니다. 글은 지워지지 않으며 다시 게시할 수 있습니다."
        confirmLabel="게시 취소하기"
        danger
        busy={busy === "unpublish"}
        onClose={() => setDialog(null)}
        onConfirm={() => void unpublish()}
      />
      <ConfirmDialog
        open={dialog === "discard"}
        title="초안을 버릴까요?"
        message="게시한 뒤에 고친 내용이 모두 사라지고, 지금 게시 중인 내용으로 돌아갑니다. 되돌릴 수 없습니다."
        confirmLabel="초안 버리기"
        danger
        busy={busy === "discard"}
        onClose={() => setDialog(null)}
        onConfirm={() => void discard()}
      />
      <ConfirmDialog
        open={dialog === "delete"}
        title="이 글을 삭제할까요?"
        message="방문자 화면과 글 목록에서 사라집니다. “삭제된 글”에서 게시 승인자가 다시 복구할 수 있습니다."
        confirmLabel="삭제하기"
        danger
        busy={busy === "delete"}
        onClose={() => setDialog(null)}
        onConfirm={() => void remove()}
      />
      <Dialog
        open={conflict === "ask"}
        title="수정 충돌"
        onClose={() => setConflict("blocked")}
        footer={
          <>
            <Button onClick={() => setConflict("blocked")}>내 내용 유지</Button>
            <Button variant="primary" onClick={onReload}>
              최신 내용 불러오기
            </Button>
          </>
        }
      >
        <p>
          <strong>{COPY.conflict}</strong>
        </p>
        <p className="mt-2">“최신 내용 불러오기”를 누르면 이 화면에서 고친 내용은 버려집니다. “내 내용 유지”를 누르면 화면의 글은 그대로 남지만, 다시 불러오기 전까지 저장할 수 없습니다.</p>
      </Dialog>
      {dialog === "history" ? (
        <RevisionsDialog
          postId={post.id}
          canRestore={post.can_publish && !deleted && !blocked}
          busy={busy === "restore"}
          hasDraft={post.has_unpublished_changes || dirty}
          live={post.status === "published"}
          onRestore={(revision) => void restore(revision)}
          onClose={() => setDialog(null)}
        />
      ) : null}
      {dialog === "preview" ? <PreviewDialog postId={post.id} dirty={dirty} onClose={() => setDialog(null)} /> : null}
    </div>
  );
}
