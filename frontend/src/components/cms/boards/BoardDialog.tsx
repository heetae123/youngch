"use client";

import { useState } from "react";

import { pathProblem } from "@/components/cms/pages/paths";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { CheckField, SelectField, TextAreaField, TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AccessLevel, AdminBoard, AdminPostListItem, BoardListStyle, BoardType, Paginated } from "@/lib/api/types";
import { BOARD_STATUS_HINT, BOARD_STATUS_LABEL, BOARD_TYPE_LABEL, LIST_STYLE_LABEL } from "@/lib/copy";
import { hasCap, useSession } from "@/lib/cms/session";

type Errors = Partial<Record<"name" | "slug" | "path" | "description" | "settings" | "type", string>>;

const DEFAULT_STYLE: Partial<Record<BoardType, BoardListStyle>> = { video: "video", gallery: "gallery" };

function serverErrors(error: unknown): Errors {
  if (!(error instanceof ApiError) || !error.fields) return {};
  const result: Errors = {};
  for (const key of ["name", "slug", "path", "description", "settings", "type"] as const) {
    const value = error.fields[key];
    if (!value) continue;
    const text = (Array.isArray(value) ? value.join(" ") : String(value))
      .replace(/.*slug.*already exists.*/i, "이미 쓰고 있는 내부 이름입니다.")
      .replace(/.*already exists.*/i, "이미 쓰고 있는 값입니다.");
    result[key] = key === "slug" && /이미|존재/.test(text) ? "이미 쓰고 있는 내부 이름입니다. 다른 이름을 넣어 주세요." : text;
  }
  return result;
}

interface Props {
  /** null 이면 새 게시판 */
  board: AdminBoard | null;
  onClose: () => void;
  onSaved: (board: AdminBoard, created: boolean) => void;
  /** 일부만 저장된 경우(주소 변경 실패) 목록을 새로 고친다. */
  onPartialSave: () => void;
}

export function BoardDialog({ board, onClose, onSaved, onPartialSave }: Props) {
  const { me, config } = useSession();
  const toast = useToast();
  const [name, setName] = useState(board?.name ?? "");
  const [slug, setSlug] = useState(() => board?.slug ?? `board-${Date.now().toString(36).slice(-5)}`);
  const [type, setType] = useState<BoardType>(board?.type ?? "general");
  const [description, setDescription] = useState(board?.description ?? "");
  const [path, setPath] = useState(board?.path ?? "");
  const [access, setAccess] = useState<AccessLevel>(board?.access ?? "restricted");
  const [status, setStatus] = useState(board?.status ?? "active");
  const [listStyle, setListStyle] = useState<BoardListStyle>(board?.settings.list_style ?? "list");
  const [pageSize, setPageSize] = useState(String(board?.settings.page_size ?? 20));
  const [showAuthor, setShowAuthor] = useState(board?.settings.show_author ?? true);
  const [showViews, setShowViews] = useState(board?.settings.show_view_count ?? true);
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  /** 공개 전환 확인 창에 보여 줄 게시된 글 수. null 이면 확인 창이 닫힌 상태 */
  const [confirm, setConfirm] = useState<{ count: number; exact: boolean } | null>(null);

  const pathEditable = !board || hasCap(me, "seo.manage");
  // 게시판을 방문자에게 여는 일은 게시 권한이 있어야 한다(서버도 같은 규칙으로 거부한다).
  const canOpen = board ? board.can_change_access : hasCap(me, "post.publish");
  // 숨기거나 보관한 게시판을 다시 여는 일도 방문자에게 여는 일이라 같은 권한이 필요하다.
  const reopenLocked = !!board && !canOpen && board.status !== "active";
  const closing = !!board && board.status === "active" && status !== "active";

  const validate = (): boolean => {
    const found: Errors = {};
    if (!name.trim()) found.name = "게시판 이름을 입력해 주세요.";
    if (!/^[-a-zA-Z0-9_]+$/.test(slug.trim())) found.slug = "영문, 숫자, - , _ 만 쓸 수 있습니다.";
    // 주소를 새로 넣거나 바꿀 때만 본다(페이지 주소와 같은 규칙).
    const pathIssue = pathEditable && path.trim() && path.trim() !== (board?.path ?? "") ? pathProblem(path.trim(), config.reserved_prefixes) : null;
    if (pathIssue) found.path = pathIssue;
    const size = Number(pageSize);
    if (!Number.isInteger(size) || size < 5 || size > 50) found.settings = "한 쪽에 보일 글 수는 5에서 50 사이로 넣어 주세요.";
    setErrors(found);
    return Object.keys(found).length === 0;
  };

  const submit = async () => {
    if (!validate()) {
      toast.error("입력값을 확인해 주세요.");
      return;
    }
    if (access === "public" && board?.access !== "public") {
      setBusy(true);
      let info = { count: 0, exact: true };
      if (board) {
        info = { count: board.post_count, exact: false };
        if (board.can_edit_posts || board.can_publish_posts) {
          try {
            const list = await adminApi.get<Paginated<AdminPostListItem>>("/posts", { board: board.id, status: "published", page_size: 1 });
            info = { count: list.count, exact: true };
          } catch {
            /* 셀 수 없으면 전체 글 수로 안내한다 */
          }
        }
      }
      setBusy(false);
      setConfirm(info);
      return;
    }
    await save();
  };

  const save = async () => {
    setBusy(true);
    const body = {
      slug: slug.trim(),
      name: name.trim(),
      type,
      description: description.trim(),
      access,
      settings: { list_style: listStyle, page_size: Number(pageSize), show_author: showAuthor, show_view_count: showViews },
    };
    try {
      if (!board) {
        const created = await adminApi.post<AdminBoard>("/boards", { ...body, ...(path.trim() ? { path: path.trim() } : {}) });
        toast.success("게시판을 만들었습니다.");
        onSaved(created, true);
        return;
      }
      let saved = await adminApi.patch<AdminBoard>(`/boards/${board.id}`, { ...body, status });
      if (pathEditable && path.trim() && path.trim() !== (board.path ?? "")) {
        try {
          await adminApi.put(`/routes/target/board/${board.id}`, { path: path.trim() });
          saved = { ...saved, path: path.trim() };
        } catch (error) {
          const found = serverErrors(error);
          setErrors(found);
          toast.error(found.path ? `다른 설정은 저장했지만 주소는 바꾸지 못했습니다. ${found.path}` : error);
          onPartialSave();
          setBusy(false);
          setConfirm(null);
          return;
        }
      }
      toast.success("저장했습니다.");
      onSaved(saved, false);
    } catch (error) {
      const found = serverErrors(error);
      setErrors(found);
      toast.error(Object.keys(found).length ? "입력값을 확인해 주세요." : error);
      setBusy(false);
      setConfirm(null);
    }
  };

  return (
    <>
      <Dialog
        open
        title={board ? "게시판 고치기" : "새 게시판"}
        onClose={onClose}
        footer={
          <>
            <Button onClick={onClose}>취소</Button>
            <Button variant="primary" busy={busy && !confirm} onClick={() => void submit()}>
              {board ? "저장하기" : "게시판 만들기"}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          <TextField label="게시판 이름" required value={name} maxLength={80} error={errors.name} onChange={(event) => setName(event.target.value)} />
          <SelectField
            label="종류"
            value={type}
            error={errors.type}
            disabled={!!board && board.post_count > 0}
            hint={board && board.post_count > 0 ? "글이 있는 게시판은 종류를 바꾸지 않습니다." : "영상 게시판은 설교 정보를 함께 적습니다."}
            onChange={(event) => {
              const next = event.target.value as BoardType;
              setType(next);
              setListStyle(DEFAULT_STYLE[next] ?? "list");
            }}
          >
            {Object.entries(BOARD_TYPE_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
          <TextAreaField label="설명" rows={2} value={description} maxLength={255} error={errors.description} onChange={(event) => setDescription(event.target.value)} />

          <fieldset className="flex flex-col gap-1">
            <legend className="text-sm font-semibold">공개 범위</legend>
            {(
              [
                ["restricted", "제한(승인 전 비공개)", "게시한 글도 방문자에게 보이지 않습니다."],
                ["public", "공개", "게시한 글이 방문자에게 보입니다. 교회의 공개 승인이 필요합니다."],
              ] as const
            ).map(([value, label, hint]) => {
              const locked = value === "public" && !canOpen && board?.access !== "public";
              return (
                <label key={value} className={`flex min-h-11 items-start gap-3 rounded-lg border border-line p-3 ${locked ? "cursor-not-allowed opacity-70" : "cursor-pointer"}`}>
                  <input type="radio" name="access" disabled={locked} className="mt-1.5 size-5 shrink-0 accent-[var(--ych-primary)]" checked={access === value} onChange={() => setAccess(value)} />
                  <span>
                    {label}
                    <span className="block text-sm text-muted">{locked ? "게시 권한이 있는 사람만 공개로 바꿀 수 있습니다. 게시 승인자에게 요청해 주세요." : hint}</span>
                  </span>
                </label>
              );
            })}
          </fieldset>

          {board ? (
            <div className="flex flex-col gap-1">
              <SelectField label="상태" value={status} hint={BOARD_STATUS_HINT[status]} onChange={(event) => setStatus(event.target.value as AdminBoard["status"])}>
                {Object.entries(BOARD_STATUS_LABEL).map(([value, label]) => (
                  <option key={value} value={value} disabled={value === "active" && reopenLocked}>
                    {label}
                    {value === "active" && reopenLocked ? " (게시 권한 필요)" : ""}
                  </option>
                ))}
              </SelectField>
              {reopenLocked ? (
                <p className="text-sm text-muted">‘운영 중’으로 되돌리는 일은 게시 권한이 있는 사람만 할 수 있습니다. 게시 승인자에게 요청해 주세요.</p>
              ) : closing ? (
                <p className="text-sm text-warn">
                  {canOpen
                    ? "나중에 ‘운영 중’으로 되돌릴 때는 게시 권한이 필요합니다."
                    : "저장하면 직접 되돌릴 수 없습니다. ‘운영 중’으로 되돌리려면 게시 권한이 있는 사람에게 요청해야 합니다."}
                </p>
              ) : null}
            </div>
          ) : null}

          <TextField
            label="주소"
            value={path}
            maxLength={255}
            disabled={!pathEditable}
            error={errors.path}
            placeholder="/news/notice"
            hint={
              !pathEditable
                ? "주소는 ‘검색 노출·주소’ 권한이 있는 담당자만 바꿀 수 있습니다."
                : board?.path
                  ? "바꾸면 옛 주소로 들어온 방문자는 새 주소로 안내됩니다. 비워 두면 그대로 둡니다."
                  : "방문자가 들어오는 주소입니다. 메뉴에 연결하려면 필요합니다."
            }
            onChange={(event) => setPath(event.target.value)}
          />
          <TextField
            label="내부 이름"
            required
            value={slug}
            maxLength={80}
            error={errors.slug}
            hint="프로그램이 게시판을 구분하는 영문 이름입니다. 잘 모르면 그대로 두세요."
            autoCapitalize="off"
            spellCheck={false}
            onChange={(event) => setSlug(event.target.value)}
          />

          <fieldset className="flex flex-col gap-3 border-t border-line pt-3">
            <legend className="font-semibold">목록 설정</legend>
            {errors.settings ? (
              <p role="alert" className="text-sm text-danger">
                {errors.settings}
              </p>
            ) : null}
            <SelectField label="목록 모양" value={listStyle} onChange={(event) => setListStyle(event.target.value as BoardListStyle)}>
              {Object.entries(LIST_STYLE_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </SelectField>
            <TextField label="한 쪽에 보일 글 수" type="number" inputMode="numeric" min={5} max={50} value={pageSize} hint="5~50" onChange={(event) => setPageSize(event.target.value)} />
            <CheckField label="작성자 이름 보여 주기" checked={showAuthor} onChange={(event) => setShowAuthor(event.target.checked)} />
            <CheckField label="조회수 보여 주기" checked={showViews} onChange={(event) => setShowViews(event.target.checked)} />
          </fieldset>
        </div>
      </Dialog>

      <ConfirmDialog
        open={confirm !== null}
        title="방문자에게 공개할까요?"
        confirmLabel="공개하기"
        busy={busy}
        onClose={() => setConfirm(null)}
        onConfirm={() => void save()}
        message={
          <div className="flex flex-col gap-2">
            <p>
              {!board
                ? "새 게시판을 공개로 만듭니다. 앞으로 게시하는 글이 방문자에게 바로 공개됩니다."
                : confirm?.exact
                  ? `이 게시판의 게시된 글 ${confirm.count}건이 방문자에게 바로 공개됩니다.`
                  : `이 게시판의 게시된 글(전체 ${confirm?.count ?? 0}건 중)이 방문자에게 바로 공개됩니다.`}
            </p>
            <p className="font-semibold">교회의 공개 승인을 받았는지 확인해 주세요.</p>
            {status !== "active" ? <p className="text-warn">지금은 ‘{BOARD_STATUS_LABEL[status]}’ 상태라 ‘운영 중’으로 바꾸기 전까지는 보이지 않습니다.</p> : null}
          </div>
        }
      />
    </>
  );
}
