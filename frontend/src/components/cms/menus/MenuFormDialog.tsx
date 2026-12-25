"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { CheckField, SelectField, TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminMenuNode, BoardOption, MenuTargetType, PageOption } from "@/lib/api/types";
import { friendlyError } from "@/lib/cms/errors";
import { useSession } from "@/lib/cms/session";
import { BOARD_STATUS_LABEL, MENU_TARGET_LABEL, STATUS_LABEL } from "@/lib/copy";

import { parentOptions } from "./tree";

interface Props {
  tree: AdminMenuNode[];
  /** null 이면 새 메뉴 */
  node: AdminMenuNode | null;
  pages: PageOption[];
  boards: BoardOption[];
  onClose: () => void;
  onSaved: () => void;
}

function targetHint(type: MenuTargetType, page?: PageOption, board?: BoardOption): string | null {
  const target = type === "page" ? page : type === "board" ? board : undefined;
  if (!target) return null;
  if (target.access === "restricted") return "이 대상은 공개 승인 전이라, 방문자에게는 ‘준비 중인 메뉴입니다’ 안내만 보입니다.";
  if (type === "page" && page && page.status !== "published") return "아직 게시되지 않은 페이지입니다. 게시하기 전까지 이 메뉴는 방문자에게 보이지 않습니다.";
  if (type === "board" && board && board.status !== "active") return "운영 중이 아닌 게시판입니다. 이 메뉴는 방문자에게 보이지 않습니다.";
  if (!target.path) return "이 대상에는 주소가 없어 메뉴가 방문자에게 보이지 않습니다.";
  return null;
}

export function MenuFormDialog({ tree, node, pages, boards, onClose, onSaved }: Props) {
  const toast = useToast();
  const { config } = useSession();
  // pageId 는 "페이지" 메뉴의 연결 페이지이자, "묶음" 메뉴를 눌렀을 때 열 페이지(선택)다.
  const [initial] = useState(() => ({
    label: node?.label ?? "",
    type: (node?.target_type ?? "page") as MenuTargetType,
    pageId: node?.page?.id ?? "",
    boardId: node?.board?.id ?? "",
    url: node?.external_url ?? "",
    parentId: (node?.parent_id ?? "") as number | "",
    newTab: node?.open_in_new_tab ?? false,
    visible: node?.visible ?? true,
  }));
  const [form, setForm] = useState(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<typeof form>) => {
    setForm((current) => ({ ...current, ...patch }));
    setErrors({});
    setMessage(null);
  };

  const save = async () => {
    const found: Record<string, string> = {};
    if (!form.label.trim()) found.label = "메뉴 이름을 입력해 주세요.";
    if (form.type === "page" && !form.pageId) found.page_id = "연결할 페이지를 골라 주세요.";
    if (form.type === "board" && !form.boardId) found.board_id = "연결할 게시판을 골라 주세요.";
    if (form.type === "external" && !/^https?:\/\/[^/\s]+[^\s]*$/i.test(form.url.trim())) found.external_url = "https:// 로 시작하는 전체 주소를 입력해 주세요.";
    setErrors(found);
    if (Object.keys(found).length) return;

    const body: Record<string, unknown> = {
      label: form.label.trim(),
      target_type: form.type,
      parent_id: form.parentId === "" ? null : form.parentId,
      open_in_new_tab: form.newTab,
      visible: form.visible,
    };
    if (form.type === "page") body.page_id = Number(form.pageId);
    // 묶음은 눌렀을 때 열 페이지를 고를 수도, 비워 둘 수도 있다.
    if (form.type === "container") body.page_id = form.pageId ? Number(form.pageId) : null;
    if (form.type === "board") body.board_id = Number(form.boardId);
    if (form.type === "external") body.external_url = form.url.trim();

    setBusy(true);
    try {
      if (node) await adminApi.patch(`/menus/${node.id}`, body);
      else await adminApi.post("/menus", body);
      toast.success(node ? "메뉴를 고쳤습니다." : "메뉴를 추가했습니다.");
      onSaved();
    } catch (error) {
      if (error instanceof ApiError && error.fields) {
        setErrors(Object.fromEntries(Object.entries(error.fields).map(([name, value]) => [name, (Array.isArray(value) ? value : [value]).join(" ")])));
      }
      setMessage(friendlyError(error));
    } finally {
      setBusy(false);
    }
  };

  const hint = targetHint(form.type, pages.find((page) => page.id === Number(form.pageId)), boards.find((board) => board.id === Number(form.boardId)));

  return (
    <Dialog
      open
      title={node ? "메뉴 고치기" : "새 메뉴 추가"}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button variant="primary" busy={busy} onClick={() => void save()}>
            {node ? "저장하기" : "추가하기"}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <TextField label="메뉴 이름" value={form.label} maxLength={60} error={errors.label} onChange={(event) => set({ label: event.target.value })} />
        <SelectField label="누르면 어디로 갈까요?" value={form.type} error={errors.target_type} onChange={(event) => set({ type: event.target.value as MenuTargetType })}>
          {Object.entries(MENU_TARGET_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        {form.type === "page" ? (
          <SelectField label="연결할 페이지" value={form.pageId} error={errors.page_id} onChange={(event) => set({ pageId: event.target.value ? Number(event.target.value) : "" })}>
            <option value="">골라 주세요</option>
            {pages.map((page) => (
              <option key={page.id} value={page.id}>
                {page.title}
                {page.status === "published" ? "" : ` (${STATUS_LABEL[page.status]})`}
              </option>
            ))}
          </SelectField>
        ) : null}
        {form.type === "container" ? (
          <SelectField
            label="눌렀을 때 열 페이지(선택)"
            value={form.pageId}
            error={errors.page_id}
            hint="비워 두면 눌러도 하위 메뉴만 펼쳐집니다. 묶음의 첫 화면으로 쓸 페이지가 있으면 고르세요."
            onChange={(event) => set({ pageId: event.target.value ? Number(event.target.value) : "" })}
          >
            <option value="">없음(하위 메뉴만)</option>
            {pages.map((page) => (
              <option key={page.id} value={page.id}>
                {page.title}
                {page.status === "published" ? "" : ` (${STATUS_LABEL[page.status]})`}
              </option>
            ))}
          </SelectField>
        ) : null}
        {form.type === "board" ? (
          <SelectField label="연결할 게시판" value={form.boardId} error={errors.board_id} onChange={(event) => set({ boardId: event.target.value ? Number(event.target.value) : "" })}>
            <option value="">골라 주세요</option>
            {boards.map((board) => (
              <option key={board.id} value={board.id}>
                {board.name}
                {board.status === "active" ? "" : ` (${BOARD_STATUS_LABEL[board.status]})`}
              </option>
            ))}
          </SelectField>
        ) : null}
        {form.type === "external" ? (
          <TextField label="바깥 사이트 주소" value={form.url} maxLength={500} inputMode="url" placeholder="https://" error={errors.external_url} onChange={(event) => set({ url: event.target.value })} />
        ) : null}
        {hint ? (
          <p role="status" className="rounded-lg border border-warn/40 bg-warn/10 px-3 py-2 text-sm">
            {hint}
          </p>
        ) : null}
        <SelectField label="어느 묶음 아래에 둘까요?" value={form.parentId} error={errors.parent_id} hint={`메뉴는 ${config.menu_max_depth}단계까지 만들 수 있습니다.`} onChange={(event) => set({ parentId: event.target.value ? Number(event.target.value) : "" })}>
          <option value="">맨 위(대메뉴)</option>
          {parentOptions(tree, node, config.menu_max_depth).map((option) => (
            <option key={option.id} value={option.id}>
              {option.label}
            </option>
          ))}
        </SelectField>
        <CheckField label="새 창에서 열기" checked={form.newTab} onChange={(event) => set({ newTab: event.target.checked })} />
        <CheckField label="방문자 메뉴에 보이기" checked={form.visible} onChange={(event) => set({ visible: event.target.checked })} />
        {message ? (
          <p role="alert" className="rounded-lg border border-danger/30 bg-danger/5 px-3 py-2 text-danger">
            {message}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
