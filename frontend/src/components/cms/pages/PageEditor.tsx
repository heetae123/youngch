"use client";

import clsx from "clsx";
import { ExternalLink, History, Save, Send, Settings, Undo2, EyeOff, PencilLine } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { AccessBadge, StatusBadge } from "@/components/ui/Badge";
import { Button, buttonClass } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { ErrorState, Spinner } from "@/components/ui/Feedback";
import { TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import type { AdminAsset, AdminBoard, AdminMenuNode, AdminPageDetail, BlockTypeDef, RevisionItem } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { COPY, PAGE_COPY } from "@/lib/copy";

import { BlockList } from "./BlockList";
import { friendlyError, splitErrors, toEditorBlock, toPayload } from "./blockModel";
import type { EditorBlock } from "./blockModel";
import { HistoryDialog } from "./HistoryDialog";
import { fetchHomeSlug } from "./home";
import { cleanPath, PATH_HINT, pathProblem } from "./paths";
import { PreviewFrame } from "./PreviewFrame";
import { SettingsPanel } from "./SettingsPanel";
import { useLeaveGuard } from "./useLeaveGuard";

interface Form {
  title: string;
  note: string;
  blocks: EditorBlock[];
}

interface Editor {
  page: AdminPageDetail;
  form: Form;
  /** 마지막으로 저장(또는 불러온) 내용. 지금 화면과 다르면 "저장하지 않은 변경"이다. */
  baseline: string;
  assets: Record<string, AdminAsset>;
}

const serialize = (form: Form) => JSON.stringify({ title: form.title, note: form.note, blocks: form.blocks.map(toPayload) });

function fromDetail(page: AdminPageDetail): Editor {
  const editing = page.editing;
  const form: Form = {
    title: editing?.title ?? page.title,
    note: editing?.is_draft ? editing.change_note : "",
    blocks: (editing?.blocks ?? []).map(toEditorBlock),
  };
  return { page, form, baseline: serialize(form), assets: editing?.assets ?? {} };
}

function menuLinks(nodes: AdminMenuNode[], pageId: number): boolean {
  return nodes.some((node) => node.page?.id === pageId || menuLinks(node.children, pageId));
}

type Confirm = "publish" | "unpublish" | "discard" | null;

export function PageEditor({ pageId, justCreated }: { pageId: number; justCreated?: boolean }) {
  const { me } = useSession();
  const toast = useToast();
  const [editor, setEditor] = useState<Editor | null>(null);
  const [types, setTypes] = useState<BlockTypeDef[]>([]);
  const [boards, setBoards] = useState<AdminBoard[]>([]);
  const [homeSlug, setHomeSlug] = useState<string | null>(null);
  const [linked, setLinked] = useState<boolean | null>(null);
  const [failure, setFailure] = useState<{ status: number; message: string } | null>(null);
  const [reload, setReload] = useState(0);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [blockErrors, setBlockErrors] = useState<Record<string, string[]>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [tab, setTab] = useState<"edit" | "preview">("edit");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [routeOpen, setRouteOpen] = useState(false);
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [conflict, setConflict] = useState<"dialog" | "kept" | null>(null);
  const [busy, setBusy] = useState<"save" | "action" | null>(null);
  const [previewVersion, setPreviewVersion] = useState(1);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const [detail, typeList] = await Promise.all([
          adminApi.get<AdminPageDetail>(`/pages/${pageId}`),
          adminApi.get<BlockTypeDef[]>("/block-types"),
        ]);
        const [boardList, home, menus] = await Promise.all([
          adminApi.get<AdminBoard[]>("/boards").catch(() => [] as AdminBoard[]),
          fetchHomeSlug(),
          adminApi.get<{ items: AdminMenuNode[] }>("/menus").catch(() => null),
        ]);
        if (cancelled) return;
        setTypes(typeList);
        setBoards(boardList);
        setHomeSlug(home);
        setLinked(menus ? menuLinks(menus.items, pageId) : null);
        setEditor(fromDetail(detail));
        setFailure(null);
        setBlockErrors({});
        setFormError(null);
        setConflict(null);
        setOpen(new Set());
      } catch (error) {
        if (!cancelled) setFailure({ status: error instanceof ApiError ? error.status : 0, message: errorMessage(error) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [pageId, reload]);

  const current = useMemo(() => (editor ? serialize(editor.form) : ""), [editor]);
  const dirty = editor !== null && current !== editor.baseline;
  useLeaveGuard(dirty);

  const typeMap = useMemo(() => new Map(types.map((type) => [type.type, type])), [types]);

  if (failure) {
    const back = (
      <Link href="/cms/pages" className={buttonClass("secondary", "md")}>
        페이지 목록으로
      </Link>
    );
    if (failure.status === 403 || failure.status === 404) {
      return (
        <div role="alert" className="mx-auto flex max-w-lg flex-col items-center gap-4 rounded-xl border border-line bg-surface p-8 text-center">
          <h1 className="font-sans text-xl font-bold">{failure.status === 403 ? "권한 없음" : "페이지를 찾을 수 없습니다"}</h1>
          <p>{failure.status === 403 ? PAGE_COPY.noAccess : "삭제되었거나 잘못된 주소입니다."}</p>
          {back}
        </div>
      );
    }
    return <ErrorState message={failure.message} onRetry={() => setReload((value) => value + 1)} />;
  }
  if (!editor || editor.page.id !== pageId) return <Spinner />;

  const { page, form, assets } = editor;
  const locked = conflict !== null;
  const readOnly = !page.can_edit;
  const isHome = page.slug === homeSlug;
  const address = isHome ? "/" : page.path;
  const publishable = dirty || page.has_unpublished_changes || page.status !== "published";

  const setForm = (patch: Partial<Form>) => setEditor((old) => (old ? { ...old, form: { ...old.form, ...patch } } : old));
  /** 서버가 돌려준 상세를 반영한다(화면의 입력 내용은 그대로 둔다). */
  const adopt = (detail: AdminPageDetail) =>
    setEditor((old) => (old ? { ...old, page: detail, assets: { ...old.assets, ...(detail.editing?.assets ?? {}) } } : old));
  const refreshPreview = () => setPreviewVersion((value) => value + 1);

  const handleError = (error: unknown) => {
    if (error instanceof ApiError && error.isConflict) setConflict("dialog");
    else toast.error(friendlyError(error));
  };

  /** 초안 저장. 성공하면 새 상세, 실패하면 null. */
  const save = async (): Promise<AdminPageDetail | null> => {
    const sent = form;
    setFormError(null);
    setBlockErrors({});
    if (!sent.title.trim()) {
      setFormError("페이지 제목을 입력해 주세요.");
      toast.error("페이지 제목을 입력해 주세요.");
      return null;
    }
    try {
      const detail = await adminApi.put<AdminPageDetail>(`/pages/${page.id}/draft`, {
        title: sent.title,
        blocks: sent.blocks.map(toPayload),
        change_note: sent.note,
        lock_version: page.lock_version,
      });
      setEditor((old) => (old ? { ...old, page: detail, baseline: serialize(sent), assets: { ...old.assets, ...(detail.editing?.assets ?? {}) } } : old));
      refreshPreview();
      return detail;
    } catch (error) {
      const { blocks } = splitErrors(error);
      if (blocks.size) {
        const mapped: Record<string, string[]> = {};
        for (const [index, messages] of blocks) if (sent.blocks[index]) mapped[sent.blocks[index].uid] = messages;
        setBlockErrors(mapped);
        setOpen((old) => new Set([...old, ...Object.keys(mapped)]));
        setTab("edit");
        const first = Object.keys(mapped)[0];
        window.setTimeout(() => document.getElementById(`block-${first}`)?.scrollIntoView({ block: "start", behavior: "smooth" }), 80);
      }
      handleError(error);
      return null;
    }
  };

  const saveClicked = async () => {
    setBusy("save");
    if (await save()) toast.success(`초안을 저장했습니다. ${COPY.draftNotice}`);
    setBusy(null);
  };

  const run = async (action: () => Promise<void>) => {
    setBusy("action");
    try {
      await action();
    } catch (error) {
      handleError(error);
    } finally {
      setBusy(null);
      setConfirm(null);
    }
  };

  const publish = () =>
    run(async () => {
      let version = page.lock_version;
      if (dirty) {
        const saved = await save();
        if (!saved) return;
        version = saved.lock_version;
      }
      adopt(await adminApi.post<AdminPageDetail>(`/pages/${page.id}/publish`, { lock_version: version }));
      refreshPreview();
      toast.success("게시했습니다. 방문자 화면에 반영되었습니다.");
    });

  const unpublish = () =>
    run(async () => {
      adopt(await adminApi.post<AdminPageDetail>(`/pages/${page.id}/unpublish`, { lock_version: page.lock_version }));
      toast.success("게시를 취소했습니다. 방문자에게는 보이지 않습니다.");
    });

  const discard = () =>
    run(async () => {
      const detail = await adminApi.delete<AdminPageDetail>(`/pages/${page.id}/draft?lock_version=${page.lock_version}`);
      setEditor(fromDetail(detail));
      setOpen(new Set());
      setBlockErrors({});
      refreshPreview();
      toast.success("초안을 버리고 게시 중인 내용으로 돌아왔습니다.");
    });

  const restore = async (revision: RevisionItem) => {
    try {
      const detail = await adminApi.post<AdminPageDetail>(`/pages/${page.id}/revisions/${revision.id}/restore`, { lock_version: page.lock_version });
      // 저장하지 않은 입력이 있으면 지우지 않는다.
      if (dirty) adopt(detail);
      else {
        setEditor(fromDetail(detail));
        setOpen(new Set());
      }
      refreshPreview();
      toast.success(`버전 ${revision.version}의 내용으로 복원해 게시했습니다.`);
      return true;
    } catch (error) {
      handleError(error);
      return false;
    }
  };

  const note = !page.can_edit ? PAGE_COPY.noEdit : !page.can_publish ? PAGE_COPY.noPublish : null;
  const tabClass = (value: "edit" | "preview") =>
    clsx("tap flex-1 text-base font-semibold", tab === value ? "bg-primary text-white" : "bg-surface text-ink");

  return (
    <div className="mx-auto w-full max-w-[100rem]">
      <CmsPageHeader title={isHome ? "홈페이지 편집" : "페이지 편집"} back={{ href: "/cms/pages", label: "페이지 목록" }} />

      {justCreated && !isHome && linked === false ? (
        <div role="status" className="mb-4 rounded-xl border border-success/40 bg-success/10 px-4 py-3">
          <p className="font-semibold">페이지를 만들었습니다.</p>
          <p>블록을 넣어 내용을 채우고 게시한 다음, 메뉴에 연결해 주세요.</p>
          {hasCap(me, "menu.manage") ? (
            <Link href="/cms/menus" className="tap inline-flex items-center font-semibold text-primary underline">
              메뉴에 연결하기
            </Link>
          ) : null}
        </div>
      ) : null}

      <section className="mb-4 flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
        <fieldset disabled={readOnly} className="min-w-0">
          <TextField label="페이지 제목" required maxLength={200} value={form.title} error={formError} className="text-lg font-bold" onChange={(e) => setForm({ title: e.target.value })} />
        </fieldset>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={page.status} hasDraft={page.has_unpublished_changes} />
          <AccessBadge access={page.access} />
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <p className="min-w-0 break-all text-sm">
            <span className="font-semibold">주소 </span>
            {isHome ? "/ (홈 화면)" : (page.path ?? "주소 없음 — 방문자가 열 수 없습니다")}
          </p>
          {hasCap(me, "seo.manage") && !isHome ? (
            <Button variant="ghost" size="sm" icon={<PencilLine className="size-4" aria-hidden />} onClick={() => setRouteOpen(true)}>
              주소 변경
            </Button>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2">
          {page.status === "published" && address ? (
            <a href={address} target="_blank" rel="noreferrer" className={buttonClass("secondary", "sm")}>
              <ExternalLink className="size-4" aria-hidden /> 방문자 화면 보기
            </a>
          ) : null}
          <Button size="sm" icon={<History className="size-4" aria-hidden />} onClick={() => setHistoryOpen(true)}>
            변경 기록
          </Button>
          <Button size="sm" icon={<Settings className="size-4" aria-hidden />} aria-expanded={settingsOpen} onClick={() => setSettingsOpen((value) => !value)}>
            {settingsOpen ? "설정 닫기" : "설정"}
          </Button>
          {page.has_unpublished_changes && page.published ? (
            <Button size="sm" icon={<Undo2 className="size-4" aria-hidden />} disabled={readOnly || locked || busy !== null} onClick={() => setConfirm("discard")}>
              초안 버리기
            </Button>
          ) : null}
          {page.status === "published" ? (
            <Button size="sm" icon={<EyeOff className="size-4" aria-hidden />} disabled={!page.can_publish || locked || busy !== null} title={page.can_publish ? undefined : PAGE_COPY.noPublish} onClick={() => setConfirm("unpublish")}>
              게시 취소
            </Button>
          ) : null}
        </div>
      </section>

      {settingsOpen ? (
        <div className="mb-4">
          <SettingsPanel key={`${page.id}-${page.access}-${page.slug}`} page={page} lockVersion={page.lock_version} locked={locked} onSaved={adopt} onConflict={() => setConflict("dialog")} />
        </div>
      ) : null}

      <div className="sticky top-[3.8rem] z-30 -mx-4 mb-4 border-y border-line bg-surface px-4 py-2 md:mx-0 md:rounded-xl md:border lg:top-0">
        <div className="flex flex-wrap items-center gap-2">
          <p className="min-w-0 basis-full text-sm sm:flex-1 sm:basis-0" aria-live="polite">
            {dirty ? <strong className="text-warn">● 저장하지 않은 변경이 있습니다</strong> : <span className="text-muted">모든 변경을 저장했습니다{publishable ? "" : " · 방문자 화면과 같은 내용입니다"}</span>}
            {note ? <span className="block text-muted">{note}</span> : page.has_unpublished_changes ? <span className="block text-muted">{COPY.draftNotice}</span> : null}
          </p>
          <Button className="flex-1 sm:flex-none" icon={<Save className="size-4" aria-hidden />} busy={busy === "save"} disabled={!dirty || readOnly || locked || busy !== null} onClick={() => void saveClicked()}>
            초안 저장
          </Button>
          <Button className="flex-1 sm:flex-none" variant="primary" icon={<Send className="size-4" aria-hidden />} disabled={!page.can_publish || !publishable || locked || busy !== null} title={page.can_publish ? undefined : PAGE_COPY.noPublish} onClick={() => setConfirm("publish")}>
            게시하기
          </Button>
        </div>
        {conflict === "kept" ? (
          <div role="alert" className="mt-2 flex flex-wrap items-center gap-2 rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">
            <p className="flex-1 basis-60">다른 사람이 먼저 저장해서 지금은 저장할 수 없습니다. 필요한 글은 복사해 둔 뒤 최신 내용을 불러오세요.</p>
            <Button size="sm" onClick={() => setReload((value) => value + 1)}>
              최신 내용 불러오기
            </Button>
          </div>
        ) : null}
      </div>

      <div role="group" aria-label="편집과 미리보기 전환" className="mb-4 flex overflow-hidden rounded-lg border border-line xl:hidden">
        <button type="button" className={tabClass("edit")} aria-pressed={tab === "edit"} onClick={() => setTab("edit")}>
          편집
        </button>
        <button type="button" className={tabClass("preview")} aria-pressed={tab === "preview"} onClick={() => setTab("preview")}>
          미리보기
        </button>
      </div>

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        {/* 글 편집기 도구 막대는 위에 붙어 있는 저장 막대에 가리지 않게 그 아래에 붙인다. */}
        <div className={clsx("flex min-w-0 flex-col gap-4 max-lg:[&_[role=toolbar]]:!static lg:[&_[role=toolbar]]:!top-20", tab !== "edit" && "hidden xl:flex")}>
          <BlockList
            blocks={form.blocks}
            onChange={(blocks) => setForm({ blocks })}
            open={open}
            setOpen={setOpen}
            errors={blockErrors}
            ctx={{
              assets,
              addAsset: (asset) => setEditor((old) => (old ? { ...old, assets: { ...old.assets, [asset.id]: asset } } : old)),
              boards,
              types: typeMap,
              disabled: readOnly,
            }}
          />
          {!readOnly ? (
            <TextField label="변경 메모 (선택)" maxLength={255} placeholder="예: 예배 시간 수정" hint="변경 기록에 남아, 나중에 어느 버전인지 알아보기 쉽습니다." value={form.note} onChange={(e) => setForm({ note: e.target.value })} />
          ) : null}
        </div>

        <aside aria-label="미리보기" className={clsx("min-w-0 xl:sticky xl:top-24", tab !== "preview" && "hidden xl:block")}>
          <div className="mb-3 flex flex-col gap-2 rounded-lg bg-soft px-3 py-2 text-sm">
            <p>{PAGE_COPY.previewNotice}</p>
            {dirty && !readOnly ? (
              <Button size="sm" busy={busy === "save"} disabled={locked || busy !== null} onClick={() => void saveClicked()}>
                저장하고 미리보기 새로 고침
              </Button>
            ) : null}
          </div>
          <PreviewFrame pageId={page.id} version={previewVersion} />
        </aside>
      </div>

      <ConfirmDialog
        open={confirm === "publish"}
        title="게시하기"
        message={
          <div className="flex flex-col gap-2">
            <p>
              <strong>{form.title}</strong> · 블록 {form.blocks.length}개
            </p>
            <p>{PAGE_COPY.publishConfirm}</p>
            {dirty ? <p>저장하지 않은 수정도 함께 저장해 게시합니다.</p> : null}
            {page.access === "restricted" ? <p className="text-warn">{PAGE_COPY.restrictedPage}</p> : null}
            {!address ? <p className="text-warn">주소가 없어 방문자가 열 수 없습니다.</p> : null}
          </div>
        }
        confirmLabel="게시하기"
        busy={busy !== null}
        onClose={() => setConfirm(null)}
        onConfirm={() => void publish()}
      />
      <ConfirmDialog open={confirm === "unpublish"} title="게시 취소" message={PAGE_COPY.unpublishConfirm} confirmLabel="게시 취소하기" danger busy={busy !== null} onClose={() => setConfirm(null)} onConfirm={() => void unpublish()} />
      <ConfirmDialog open={confirm === "discard"} title="초안 버리기" message={PAGE_COPY.discardConfirm} confirmLabel="초안 버리기" danger busy={busy !== null} onClose={() => setConfirm(null)} onConfirm={() => void discard()} />

      <Dialog
        open={conflict === "dialog"}
        title="수정 충돌"
        onClose={() => setConflict("kept")}
        footer={
          <>
            <Button onClick={() => setConflict("kept")}>내 내용 유지하고 계속 편집</Button>
            <Button variant="primary" onClick={() => setReload((value) => value + 1)}>
              최신 내용 불러오기
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-2">
          <p className="font-semibold">{COPY.conflict}</p>
          <p>‘최신 내용 불러오기’를 누르면 지금 화면에서 고친 내용은 사라집니다.</p>
          <p>‘내 내용 유지’를 고르면 입력한 내용은 화면에 남지만, 최신 내용을 불러오기 전까지는 저장할 수 없습니다. 필요한 글을 먼저 복사해 두세요.</p>
        </div>
      </Dialog>

      {historyOpen ? <HistoryDialog pageId={page.id} canPublish={page.can_publish && !locked} onClose={() => setHistoryOpen(false)} onRestore={restore} /> : null}
      {routeOpen ? (
        <RouteDialog
          pageId={page.id}
          path={page.path}
          onClose={() => setRouteOpen(false)}
          onSaved={(detail) => setEditor((old) => (old ? { ...old, page: { ...old.page, path: detail.path, routes: detail.routes } } : old))}
        />
      ) : null}
    </div>
  );
}

function RouteDialog({ pageId, path, onClose, onSaved }: { pageId: number; path: string | null; onClose: () => void; onSaved: (detail: AdminPageDetail) => void }) {
  const toast = useToast();
  const [value, setValue] = useState(path ?? "/");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const problem = pathProblem(value);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await adminApi.put(`/routes/target/page/${pageId}`, { path: value });
      onSaved(await adminApi.get<AdminPageDetail>(`/pages/${pageId}`));
      toast.success("주소를 바꿨습니다.");
      onClose();
    } catch (failure) {
      setError(friendlyError(failure));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open
      title="주소 변경"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button variant="primary" busy={busy} disabled={problem !== null || value === path} onClick={() => void save()}>
            주소 바꾸기
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <p>바꾸면 바로 적용됩니다. 예전 주소도 계속 동작하며 새 주소로 자동으로 넘어갑니다.</p>
        <TextField label="새 주소" value={value} hint={PATH_HINT} error={error ?? (value !== "/" ? problem : null)} onChange={(e) => setValue(cleanPath(e.target.value))} />
      </div>
    </Dialog>
  );
}
