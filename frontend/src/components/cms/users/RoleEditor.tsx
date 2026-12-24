"use client";

import { Plus, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { fieldMessages, Loadable, NoPermission, Note, useLoad } from "@/components/cms/ops/shared";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { Card } from "@/components/ui/Feedback";
import { CheckField, SelectField, TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi } from "@/lib/api/client";
import type { AdminRole, CapabilityCatalog } from "@/lib/api/types";
import { CAPABILITY_GROUPS, CAPABILITY_HELP, GRANT_ACTION_LABEL, GRANT_SCOPE_LABEL } from "@/lib/copy";
import { hasCap, useSession } from "@/lib/cms/session";

import { loadNames } from "./RolesTab";
import { roleSummary } from "./roleSummary";
import { accountError } from "./UserDialogs";

type Draft = Pick<AdminRole, "code" | "name" | "description" | "capabilities" | "board_permissions" | "page_permissions">;
type BoardRow = AdminRole["board_permissions"][number];
type PageRow = AdminRole["page_permissions"][number];
type Extra = Awaited<ReturnType<typeof loadNames>>;

const newCode = () => `role-${Math.random().toString(36).slice(2, 8)}`;
const BLANK: Omit<Draft, "code"> = { name: "", description: "", capabilities: [], board_permissions: [], page_permissions: [] };

function Form({ role, catalog, extra }: { role: AdminRole | null; catalog: CapabilityCatalog; extra: Extra }) {
  const router = useRouter();
  const toast = useToast();
  const { me, refresh } = useSession();
  const [initial] = useState<Draft>(() => role ?? { ...BLANK, code: newCode() });
  const [draft, setDraft] = useState<Draft>(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const fixedCaps = role?.code === "sysadmin";
  const dirty = !saved && JSON.stringify(draft) !== JSON.stringify(initial);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const change = (patch: Partial<Draft>) => {
    setDraft((current) => ({ ...current, ...patch }));
    setErrors({});
  };
  const back = () => router.push("/cms/users?tab=roles");
  const labelOf = (code: string) => catalog.capabilities.find((item) => item.code === code)?.label;
  const setBoardRow = (index: number, patch: Partial<BoardRow>) => change({ board_permissions: draft.board_permissions.map((row, i) => (i === index ? { ...row, ...patch } : row)) });
  const setPageRow = (index: number, patch: Partial<PageRow>) => change({ page_permissions: draft.page_permissions.map((row, i) => (i === index ? { ...row, ...patch } : row)) });
  // 서버는 같은 게시판·동작을 두 번 받지 않는다.
  const duplicated = <T,>(rows: T[], key: (row: T) => string) => new Set(rows.map(key)).size !== rows.length;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!draft.name.trim()) found.name = "역할 이름을 입력해 주세요.";
    if (!role?.is_system && !/^[-a-zA-Z0-9_]+$/.test(draft.code)) found.code = "영문, 숫자, - 와 _ 만 쓸 수 있습니다.";
    if (duplicated(draft.board_permissions, (row) => `${row.board_id}:${row.action}`)) found.board_permissions = "같은 게시판의 같은 동작이 두 번 들어 있습니다. 한 줄을 지워 주세요.";
    if (duplicated(draft.page_permissions, (row) => `${row.page_id}:${row.action}`)) found.page_permissions = "같은 페이지의 같은 동작이 두 번 들어 있습니다. 한 줄을 지워 주세요.";
    if (Object.keys(found).length) {
      setErrors(found);
      toast.error(Object.values(found)[0]);
      return;
    }
    const body: Partial<Draft> = { ...draft, name: draft.name.trim(), description: draft.description.trim() };
    if (role?.is_system) delete body.code;
    if (fixedCaps) delete body.capabilities;
    setBusy(true);
    try {
      if (role) await adminApi.patch(`/roles/${role.id}`, body);
      else await adminApi.post("/roles", body);
      setSaved(true);
      toast.success("역할을 저장했습니다.");
      await refresh();
      back();
    } catch (error) {
      const fields = fieldMessages(error);
      setErrors(Object.keys(fields).length ? fields : { form: accountError(error) });
      toast.error(accountError(error));
      setBusy(false);
    }
  };

  const firstBoard = extra.boards[0]?.id;
  const firstPage = extra.pages[0]?.id;
  const sentences = roleSummary(draft, extra.names);

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <Card title="기본 정보">
        <div className="flex flex-col gap-4">
          <TextField label="역할 이름" required value={draft.name} maxLength={80} placeholder="예: 유치부 편집자" onChange={(event) => change({ name: event.target.value })} error={errors.name} />
          <TextField label="설명" value={draft.description} maxLength={255} onChange={(event) => change({ description: event.target.value })} hint="누구에게 주는 역할인지 적어 두세요." error={errors.description} />
          <TextField
            label="역할 코드"
            value={draft.code}
            maxLength={60}
            disabled={role?.is_system}
            onChange={(event) => change({ code: event.target.value })}
            hint={role?.is_system ? "기본 제공 역할의 코드는 바꿀 수 없습니다." : "시스템이 구분할 때 쓰는 영문 이름입니다. 자동으로 채워지며 그대로 두어도 됩니다."}
            error={errors.code}
          />
        </div>
      </Card>

      <Card title="전체 권한 (홈페이지 모든 곳)">
        <div className="flex flex-col gap-4">
          <Note>
            <strong>편집</strong>은 초안을 만들고 고치는 일, <strong>게시</strong>는 방문자에게 보이게 하는 일입니다. 부서 담당자에게는 여기를 모두 비워 두고 아래
            &lsquo;위임&rsquo;만 사용하세요.
          </Note>
          {fixedCaps ? <Note tone="warn">시스템 관리자의 전체 권한은 바꿀 수 없습니다. 모두 켜져 있어야 관리가 가능합니다.</Note> : null}
          {CAPABILITY_GROUPS.map((group) => (
            <fieldset key={group.title} className="rounded-lg border border-line px-3 pb-2">
              <legend className="px-1 font-bold">{group.title}</legend>
              {group.note ? <p className="py-1 text-sm text-muted">{group.note}</p> : null}
              <div className="grid gap-x-4 md:grid-cols-2">
                {group.codes.map((code) => {
                  const label = labelOf(code);
                  if (!label) return null;
                  const lacking = !me.is_superuser && !me.capabilities.includes(code);
                  return (
                    <CheckField
                      key={code}
                      label={label.replace("SEO·URL·리디렉션", "주소·검색 노출")}
                      hint={lacking ? "내게 없는 권한이라 바꿀 수 없습니다." : CAPABILITY_HELP[code]}
                      disabled={fixedCaps || lacking}
                      checked={draft.capabilities.includes(code)}
                      onChange={(event) => change({ capabilities: event.target.checked ? [...draft.capabilities, code] : draft.capabilities.filter((item) => item !== code) })}
                    />
                  );
                })}
              </div>
            </fieldset>
          ))}
          {errors.capabilities ? <p role="alert" className="text-danger">{errors.capabilities}</p> : null}
        </div>
      </Card>

      <Card title="게시판별 위임 (그 게시판만 맡기기)">
        <div className="flex flex-col gap-3">
          <Note>
            예: &lsquo;청년부 담당 교사&rsquo;는 <strong>청년부 게시판</strong>에 글을 쓸 수 있지만 게시는 승인하는 사람이 합니다. → 게시판: 청년부, 할 수 있는 일:
            초안 작성·수정
          </Note>
          {draft.board_permissions.length === 0 ? <p className="text-muted">맡긴 게시판이 없습니다.</p> : null}
          <ul className="flex flex-col gap-3">
            {draft.board_permissions.map((row, index) => (
              <li key={index} className="grid gap-3 rounded-lg border border-line p-3 md:grid-cols-[1.4fr_1fr_1fr_auto] md:items-end">
                <SelectField label="게시판" value={row.board_id} onChange={(event) => setBoardRow(index, { board_id: Number(event.target.value) })}>
                  {extra.names.boards.has(row.board_id) ? null : <option value={row.board_id}>게시판 {row.board_id}번</option>}
                  {extra.boards.map((board) => (
                    <option key={board.id} value={board.id}>
                      {distinctName(board.name, board.path, extra.boards.map((item) => item.name))}
                    </option>
                  ))}
                </SelectField>
                <SelectField label="할 수 있는 일" value={row.action} onChange={(event) => setBoardRow(index, { action: event.target.value as BoardRow["action"] })}>
                  {catalog.board_actions.map((action) => (
                    <option key={action.code} value={action.code}>
                      {GRANT_ACTION_LABEL[action.code] ?? action.label}
                    </option>
                  ))}
                </SelectField>
                <SelectField label="어느 글까지" value={row.scope} onChange={(event) => setBoardRow(index, { scope: event.target.value as BoardRow["scope"] })}>
                  {Object.entries(GRANT_SCOPE_LABEL).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </SelectField>
                <Button variant="ghost" className="!text-danger" aria-label={`${index + 1}번째 게시판 위임 지우기`} icon={<Trash2 className="size-4" aria-hidden />} onClick={() => change({ board_permissions: draft.board_permissions.filter((_, i) => i !== index) })}>
                  지우기
                </Button>
              </li>
            ))}
          </ul>
          {errors.board_permissions ? <p role="alert" className="text-danger">{errors.board_permissions}</p> : null}
          <div>
            <Button icon={<Plus className="size-4" aria-hidden />} disabled={!firstBoard} onClick={() => change({ board_permissions: [...draft.board_permissions, { board_id: firstBoard, action: "post.edit", scope: "all" }] })}>
              게시판 추가
            </Button>
          </div>
        </div>
      </Card>

      <Card title="페이지별 위임 (그 페이지만 맡기기)">
        <div className="flex flex-col gap-3">
          {draft.page_permissions.length === 0 ? <p className="text-muted">맡긴 페이지가 없습니다. 예: 청년부 담당에게 &lsquo;청년부 소개&rsquo; 페이지 편집을 맡길 수 있습니다.</p> : null}
          <ul className="flex flex-col gap-3">
            {draft.page_permissions.map((row, index) => (
              <li key={index} className="grid gap-3 rounded-lg border border-line p-3 md:grid-cols-[1.4fr_1fr_auto] md:items-end">
                <SelectField label="페이지" value={row.page_id} onChange={(event) => setPageRow(index, { page_id: Number(event.target.value) })}>
                  {extra.names.pages.has(row.page_id) ? null : <option value={row.page_id}>페이지 {row.page_id}번</option>}
                  {extra.pages.map((page) => (
                    <option key={page.id} value={page.id}>
                      {distinctName(page.title, page.path, extra.pages.map((item) => item.title))}
                    </option>
                  ))}
                </SelectField>
                <SelectField label="할 수 있는 일" value={row.action} onChange={(event) => setPageRow(index, { action: event.target.value as PageRow["action"] })}>
                  {catalog.page_actions.map((action) => (
                    <option key={action.code} value={action.code}>
                      {GRANT_ACTION_LABEL[action.code] ?? action.label}
                    </option>
                  ))}
                </SelectField>
                <Button variant="ghost" className="!text-danger" aria-label={`${index + 1}번째 페이지 위임 지우기`} icon={<Trash2 className="size-4" aria-hidden />} onClick={() => change({ page_permissions: draft.page_permissions.filter((_, i) => i !== index) })}>
                  지우기
                </Button>
              </li>
            ))}
          </ul>
          {errors.page_permissions ? <p role="alert" className="text-danger">{errors.page_permissions}</p> : null}
          <div>
            <Button icon={<Plus className="size-4" aria-hidden />} disabled={!firstPage} onClick={() => change({ page_permissions: [...draft.page_permissions, { page_id: firstPage, action: "page.edit" }] })}>
              페이지 추가
            </Button>
          </div>
        </div>
      </Card>

      <div role="status" className="rounded-xl border border-primary/30 bg-primary/5 px-4 py-3">
        <p className="font-bold">이 역할이 할 수 있는 일</p>
        {sentences.map((sentence) => (
          <p key={sentence}>{sentence}</p>
        ))}
      </div>
      {errors.form ? <p role="alert" className="rounded-lg border border-danger/40 bg-danger/5 px-3 py-2 text-danger">{errors.form}</p> : null}
      <div className="flex flex-wrap justify-end gap-2">
        <Button onClick={() => (dirty ? setLeaving(true) : back())}>취소</Button>
        <Button type="submit" variant="primary" busy={busy}>
          {role ? "저장하기" : "역할 만들기"}
        </Button>
      </div>
      <ConfirmDialog open={leaving} title="저장하지 않은 변경" message="저장하지 않은 변경이 있습니다. 이 화면을 떠날까요?" confirmLabel="떠나기" danger onConfirm={back} onClose={() => setLeaving(false)} />
    </form>
  );
}

/** 같은 이름이 둘 이상일 때만 주소를 붙여 구분한다. */
function distinctName(name: string, path: string | null, all: string[]): string {
  return path && all.filter((item) => item === name).length > 1 ? `${name} (${path})` : name;
}

export function RoleEditor({ roleId }: { roleId: string | null }) {
  const { me } = useSession();
  const allowed = hasCap(me, "user.manage");
  return (
    <>
      <CmsPageHeader title={roleId ? "역할 편집" : "새 역할 만들기"} back={{ href: "/cms/users?tab=roles", label: "역할 목록" }} />
      {allowed ? <Loader roleId={roleId} /> : <NoPermission />}
    </>
  );
}

function Loader({ roleId }: { roleId: string | null }) {
  const state = useLoad(`role:${roleId}`, async () => {
    const [role, catalog, extra] = await Promise.all([
      roleId ? adminApi.get<AdminRole>(`/roles/${encodeURIComponent(roleId)}`) : Promise.resolve(null),
      adminApi.get<CapabilityCatalog>("/capabilities"),
      loadNames(),
    ]);
    return { role, catalog, extra };
  });
  return <Loadable state={state}>{(data) => <Form role={data.role} catalog={data.catalog} extra={data.extra} />}</Loadable>;
}
