"use client";

import { Plus, Search } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";

import { Cell, ListHeader, Loadable, Note, plainError, fieldMessages, useLoad } from "@/components/cms/ops/shared";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { EmptyState } from "@/components/ui/Feedback";
import { SelectField, TextField, CheckField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { useToast } from "@/components/ui/Toast";
import { adminApi } from "@/lib/api/client";
import type { AdminRedirect, Paginated } from "@/lib/api/types";
import { REDIRECT_STATUS_LABEL } from "@/lib/copy";
import { formatDateTime } from "@/lib/format";

import { joinAddress, parseAddress } from "./address";
import { AddressTester } from "./AddressTester";

const COLUMNS = "xl:grid-cols-[minmax(0,2fr)_minmax(0,1.6fr)_10rem_7rem_11rem]";

interface Draft {
  id: number | null;
  source: string;
  target: string;
  status: 301 | 308 | 410;
  note: string;
  active: boolean;
}

const EMPTY: Draft = { id: null, source: "", target: "", status: 301, note: "", active: true };

/** 서버 거절 사유를 쉬운 말로 덧붙인다. */
function reason(message: string): string {
  if (message.includes("순환")) return "옛 주소와 새 주소가 서로를 가리키면 방문자가 끝없이 맴돌게 됩니다.";
  if (message.includes("체인")) return "주소가 여러 번 옮겨 가면 느려지고 검색엔진이 따라가지 못할 수 있습니다. 마지막 도착 주소를 바로 적어 주세요.";
  if (message.includes("페이지·게시판 주소")) return "지금 페이지나 게시판이 쓰는 주소는 그 내용이 먼저 보여서, 연결이 동작하지 않습니다.";
  if (message.includes("내부 경로")) return "다른 사이트(https://…)로는 보낼 수 없습니다. 우리 홈페이지 주소를 / 부터 적어 주세요.";
  if (message.includes("이미 있습니다")) return "목록에서 그 항목을 찾아 수정해 주세요.";
  return "";
}

function targetProblem(target: string): string | null {
  const value = target.trim();
  if (!value) return null;
  if (/^[a-z][a-z0-9+.-]*:/i.test(value) || value.startsWith("//")) {
    return "다른 사이트 주소는 넣을 수 없습니다. 우리 홈페이지 안의 주소를 / 부터 적어 주세요. 예: /news/notice";
  }
  if (!value.startsWith("/")) return "새 주소는 / 로 시작해야 합니다. 예: /news/notice";
  return null;
}

function RedirectDialog({ initial, onClose, onSaved }: { initial: Draft; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [draft, setDraft] = useState(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const parsed = parseAddress(draft.source);
  const gone = draft.status === 410;
  const clientTarget = gone ? null : targetProblem(draft.target);
  const change = (patch: Partial<Draft>) => {
    setDraft((current) => ({ ...current, ...patch }));
    setErrors({});
  };
  const withReason = (message?: string) => (message ? `${message} ${reason(message)}`.trim() : null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!parsed) {
      setErrors({ source_path: "옛 주소를 입력해 주세요." });
      return;
    }
    if (!gone && (!draft.target.trim() || clientTarget)) {
      setErrors({ target_path: clientTarget ?? "새 주소를 입력해 주세요." });
      return;
    }
    setBusy(true);
    const body = {
      source_path: parsed.path,
      source_query: parsed.query,
      target_path: gone ? "" : draft.target.trim(),
      status_code: draft.status,
      note: draft.note.trim(),
      is_active: draft.active,
    };
    try {
      if (draft.id === null) await adminApi.post("/redirects", body);
      else await adminApi.patch(`/redirects/${draft.id}`, body);
      toast.success("주소 연결을 저장했습니다.");
      onSaved();
    } catch (error) {
      const messages = fieldMessages(error);
      setErrors(Object.keys(messages).length ? messages : { form: plainError(error) });
      toast.error(plainError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open
      title={draft.id === null ? "주소 연결 추가" : "주소 연결 수정"}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button type="submit" form="redirect-form" variant="primary" busy={busy}>
            저장하기
          </Button>
        </>
      }
    >
      <form id="redirect-form" onSubmit={submit} noValidate className="flex flex-col gap-4">
        <div>
          <TextField
            label="옛 주소"
            required
            value={draft.source}
            placeholder="http://예전주소.kr/board/view.do?no=5"
            onChange={(event) => change({ source: event.target.value })}
            hint="예전 홈페이지에서 복사한 전체 주소를 그대로 붙여 넣어도 됩니다."
            error={withReason(errors.source_path) ?? withReason(errors.source_query)}
          />
          {parsed ? (
            <dl className="mt-2 rounded-lg bg-soft px-3 py-2 text-sm">
              <div className="flex gap-2">
                <dt className="w-24 shrink-0 font-semibold">경로</dt>
                <dd className="min-w-0 break-all">{parsed.path}</dd>
              </div>
              <div className="flex gap-2">
                <dt className="w-24 shrink-0 font-semibold">? 뒤 조건</dt>
                <dd className="min-w-0 break-all">{parsed.query || "없음"}</dd>
              </div>
              {parsed.host ? <p className="text-muted">도메인({parsed.host})은 빼고 저장합니다.</p> : null}
            </dl>
          ) : null}
        </div>
        <SelectField
          label="방식"
          value={draft.status}
          onChange={(event) => change({ status: Number(event.target.value) as Draft["status"] })}
          hint={REDIRECT_STATUS_LABEL[draft.status].help}
          error={errors.status_code}
        >
          {([301, 308, 410] as const).map((code) => (
            <option key={code} value={code}>
              {REDIRECT_STATUS_LABEL[code].short}
            </option>
          ))}
        </SelectField>
        {gone ? null : (
          <TextField
            label="새 주소"
            required
            value={draft.target}
            placeholder="/news/notice"
            onChange={(event) => change({ target: event.target.value })}
            hint="우리 홈페이지 안의 주소만 됩니다. / 로 시작해 주세요. 다른 사이트 주소는 넣을 수 없습니다."
            error={withReason(errors.target_path) ?? clientTarget}
          />
        )}
        <TextField label="메모" value={draft.note} maxLength={255} onChange={(event) => change({ note: event.target.value })} hint="나중에 알아볼 수 있게 적어 두세요." error={errors.note} />
        <CheckField label="이 연결 사용하기" checked={draft.active} onChange={(event) => change({ active: event.target.checked })} />
        {errors.form ? (
          <p role="alert" className="text-danger">
            {errors.form}
          </p>
        ) : null}
      </form>
    </Dialog>
  );
}

export function RedirectsTab({ initialSearch }: { initialSearch: string }) {
  const toast = useToast();
  const [search, setSearch] = useState(initialSearch);
  const [query, setQuery] = useState({ q: initialSearch, page: 1 });
  const [editing, setEditing] = useState<Draft | null>(null);
  const [removing, setRemoving] = useState<AdminRedirect | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const state = useLoad(`redirects:${query.q}:${query.page}`, () => adminApi.get<Paginated<AdminRedirect>>("/redirects", { q: query.q, page: query.page }));

  const toggle = async (item: AdminRedirect) => {
    setBusyId(item.id);
    try {
      await adminApi.patch(`/redirects/${item.id}`, { is_active: !item.is_active });
      toast.success(item.is_active ? "연결을 껐습니다." : "연결을 켰습니다.");
      state.reload();
    } catch (error) {
      toast.error(plainError(error));
    } finally {
      setBusyId(null);
    }
  };

  const remove = async () => {
    if (!removing) return;
    setBusyId(removing.id);
    try {
      await adminApi.delete(`/redirects/${removing.id}`);
      toast.success("주소 연결을 삭제했습니다.");
      setRemoving(null);
      // 마지막 쪽의 마지막 항목을 지우면 앞쪽으로 간다.
      if (query.page > 1 && state.data?.results.length === 1) setQuery({ ...query, page: query.page - 1 });
      else state.reload();
    } catch (error) {
      toast.error(plainError(error));
    } finally {
      setBusyId(null);
    }
  };

  const edit = (item: AdminRedirect) =>
    setEditing({ id: item.id, source: joinAddress(item.source_path, item.source_query), target: item.target_path, status: item.status_code, note: item.note, active: item.is_active });

  return (
    <div className="flex flex-col gap-4">
      <Note>
        예전 홈페이지 주소로 들어온 방문자와 검색엔진을 새 주소로 안내합니다. 즐겨찾기나 검색 결과에 남아 있는 옛 주소가 &lsquo;찾을 수 없음&rsquo;이 되지
        않도록, 옛 주소와 보여 줄 새 주소를 짝지어 두세요. 내용을 없앤 주소는 &lsquo;삭제됨(410)&rsquo;으로 알릴 수 있습니다.
      </Note>
      <AddressTester />
      <form
        className="flex flex-col gap-3 md:flex-row md:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          setQuery({ q: search.trim(), page: 1 });
        }}
      >
        <div className="min-w-0 flex-1">
          <TextField label="주소 찾기" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="옛 주소나 새 주소의 일부" />
        </div>
        <Button type="submit" icon={<Search className="size-4" aria-hidden />}>
          찾기
        </Button>
        <Button variant="primary" icon={<Plus className="size-4" aria-hidden />} onClick={() => setEditing(EMPTY)}>
          연결 추가
        </Button>
      </form>
      <Loadable state={state}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState
              title={query.q ? "찾는 주소 연결이 없습니다" : "등록된 주소 연결이 없습니다"}
              description={query.q ? "다른 낱말로 찾아보세요." : "예전 홈페이지 주소가 있다면 '연결 추가'로 등록해 주세요."}
            />
          ) : (
            <>
              <div className="overflow-hidden rounded-xl border border-line bg-surface">
                <ListHeader columns={COLUMNS} labels={["옛 주소", "새 주소", "방식·상태", "사용", "관리"]} />
                <ul className="divide-y divide-line">
                  {data.results.map((item) => (
                    <li key={item.id} className={`flex flex-col gap-2 px-4 py-3 xl:grid xl:items-center xl:gap-3 ${COLUMNS}`}>
                      <Cell label="옛 주소">
                        <p className="break-all font-semibold">{joinAddress(item.source_path, item.source_query)}</p>
                        {item.note ? <p className="text-sm text-muted">{item.note}</p> : null}
                      </Cell>
                      <Cell label="새 주소">
                        <p className="break-all">{item.status_code === 410 ? "삭제됨(410) — 보낼 곳 없음" : item.target_path}</p>
                      </Cell>
                      <Cell label="방식·상태">
                        <span className="flex flex-wrap gap-1" title={REDIRECT_STATUS_LABEL[item.status_code].help}>
                          <Badge tone={item.status_code === 410 ? "danger" : "info"}>
                            {item.status_code === 410 ? "410 삭제됨" : `${item.status_code} 영구 이동`}
                          </Badge>
                          <Badge tone={item.is_active ? "success" : "neutral"}>{item.is_active ? "켜짐" : "꺼짐"}</Badge>
                        </span>
                      </Cell>
                      <Cell label="사용">
                        <p>{item.hit_count.toLocaleString("ko-KR")}번</p>
                        <p className="text-sm text-muted">{item.last_hit_at ? formatDateTime(item.last_hit_at) : "아직 없음"}</p>
                      </Cell>
                      <div className="flex flex-wrap gap-1">
                        <Button size="sm" onClick={() => edit(item)}>
                          수정
                        </Button>
                        <Button size="sm" busy={busyId === item.id && !removing} onClick={() => void toggle(item)}>
                          {item.is_active ? "끄기" : "켜기"}
                        </Button>
                        <Button size="sm" variant="ghost" className="!text-danger" onClick={() => setRemoving(item)}>
                          삭제
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
              <p className="text-sm text-muted">
                방식 안내 — 301 영구 이동: {REDIRECT_STATUS_LABEL[301].help} 308: {REDIRECT_STATUS_LABEL[308].help} 410: {REDIRECT_STATUS_LABEL[410].help}
              </p>
              <Pagination page={data.page} totalPages={data.total_pages} onChange={(page) => setQuery({ ...query, page })} />
            </>
          )
        }
      </Loadable>
      {editing ? (
        <RedirectDialog
          initial={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            state.reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={removing !== null}
        danger
        title="주소 연결 삭제"
        confirmLabel="삭제하기"
        busy={busyId !== null}
        onClose={() => setRemoving(null)}
        onConfirm={() => void remove()}
        message={
          removing ? (
            <>
              <p className="break-all font-semibold">{joinAddress(removing.source_path, removing.source_query)}</p>
              <p>삭제하면 이 옛 주소로 들어온 방문자는 더 이상 안내를 받지 못하고 &lsquo;찾을 수 없음&rsquo;을 보게 될 수 있습니다.</p>
            </>
          ) : null
        }
      />
    </div>
  );
}
