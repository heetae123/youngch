"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { fetchAll, ListHeader, Loadable, NoPermission, Note, useLoad } from "@/components/cms/ops/shared";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/Feedback";
import { SelectField, TextField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { adminApi } from "@/lib/api/client";
import type { AdminBoard, AdminRole, AdminUser, AuditEntry, CapabilityCatalog, Paginated } from "@/lib/api/types";
import { AUDIT_ACTION_LABEL, AUDIT_RESOURCE_LABEL, SITE_SETTING_LABEL } from "@/lib/copy";
import { hasCap, useSession } from "@/lib/cms/session";
import { formatDateTime } from "@/lib/format";

import { SummaryDetail } from "./SummaryDetail";
import type { Lookup } from "./SummaryDetail";

const COLUMNS = "xl:grid-cols-[9rem_8rem_12rem_minmax(0,1fr)_7rem]";
const EMPTY = { action: "", resource_type: "", actor: "", date_from: "", date_to: "" };

function targetName(entry: AuditEntry): string {
  if (entry.resource_type === "themesetting") return "테마(색·글꼴)";
  if (entry.resource_type === "sitesetting") return SITE_SETTING_LABEL[entry.resource_label] ?? "사이트 설정";
  if (entry.resource_type === "urlredirect") return entry.resource_label.replace(/ -> 410$/, " → 삭제됨").replace(" -> ", " → ");
  if (entry.resource_type === "backupcatalog") return `백업 ${entry.resource_id}번`;
  return entry.resource_label;
}

function targetHref(entry: AuditEntry): string | null {
  if (entry.action.endsWith(".delete")) return null;
  if (entry.resource_type === "page") return `/cms/pages/${entry.resource_id}`;
  if (entry.resource_type === "post") return `/cms/posts/${entry.resource_id}`;
  if (entry.resource_type === "board") return "/cms/boards";
  if (entry.resource_type === "menu") return "/cms/menus";
  return null;
}

function Row({ entry, lookup }: { entry: AuditEntry; lookup: Lookup }) {
  const [open, setOpen] = useState(false);
  const href = targetHref(entry);
  const name = targetName(entry);
  const hasSummary = Object.keys(entry.summary).length > 0;
  return (
    <li>
      {/* 좁은 화면: 한 일·대상을 먼저, 시각·사람은 한 줄로. 넓은 화면: 열 */}
      <div className={`grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 px-4 py-3 ${COLUMNS}`}>
        <p className="col-span-2 text-sm text-muted xl:col-span-1 xl:text-ink">{formatDateTime(entry.created_at)}</p>
        <p className="col-span-2 font-semibold xl:col-span-1">{entry.actor?.name ?? (typeof entry.summary.username === "string" ? entry.summary.username : "시스템")}</p>
        <p className="col-span-2 font-semibold text-primary xl:col-span-1 xl:font-normal xl:text-ink">{AUDIT_ACTION_LABEL[entry.action] ?? entry.action}</p>
        <p className="min-w-0 break-all">
          <span className="text-sm text-muted">{AUDIT_RESOURCE_LABEL[entry.resource_type] ?? "기타"}</span>{" "}
          {href ? (
            <Link href={href} className="tap inline-flex items-center font-semibold text-primary underline">
              {name || "열기"}
            </Link>
          ) : (
            name
          )}
        </p>
        <Button size="sm" variant="ghost" aria-expanded={open} onClick={() => setOpen(!open)} icon={open ? <ChevronUp className="size-4" aria-hidden /> : <ChevronDown className="size-4" aria-hidden />}>
          {open ? "접기" : "자세히"}
        </Button>
      </div>
      {open ? (
        <div className="border-t border-line bg-soft px-4 py-3">
          {hasSummary ? <SummaryDetail summary={entry.summary} lookup={lookup} /> : <p className="text-muted">더 남긴 내용이 없습니다.</p>}
          <p className="mt-2 break-all text-xs text-muted">
            문의할 때 알려 주는 번호: {entry.request_id && entry.request_id !== "-" ? entry.request_id : `기록 ${entry.id}번`}
          </p>
        </div>
      ) : null}
    </li>
  );
}

function AuditList() {
  const { me } = useSession();
  const [filters, setFilters] = useState(EMPTY);
  const [page, setPage] = useState(1);
  const backwards = !!filters.date_from && !!filters.date_to && filters.date_from > filters.date_to;
  const state = useLoad(`audit:${JSON.stringify(filters)}:${page}`, () => adminApi.get<Paginated<AuditEntry>>("/audit", { ...filters, page }));
  // 이름 찾기용 자료. 일부를 볼 권한이 없어도 화면은 동작해야 한다.
  const extra = useLoad("audit-lookup", async () => {
    const manage = hasCap(me, "user.manage");
    const [boards, catalog, roles, users, recent] = await Promise.all([
      adminApi.get<AdminBoard[]>("/boards").catch(() => []),
      adminApi.get<CapabilityCatalog>("/capabilities").catch(() => null),
      manage ? fetchAll<AdminRole>("/roles").catch(() => []) : Promise.resolve([]),
      manage ? fetchAll<AdminUser>("/users").catch(() => []) : Promise.resolve([]),
      adminApi.get<Paginated<AuditEntry>>("/audit", { page_size: 100 }).catch(() => null),
    ]);
    const people = new Map<number, string>([[me.id, me.display_name || me.username]]);
    for (const user of users) people.set(user.id, user.display_name || user.username);
    for (const entry of recent?.results ?? []) if (entry.actor) people.set(entry.actor.id, entry.actor.name);
    const lookup: Lookup = {
      boards: new Map(boards.map((board) => [board.id, board.name])),
      capabilities: new Map((catalog?.capabilities ?? []).map((item) => [item.code, item.label])),
      roles: new Map(roles.map((role) => [role.code, role.name])),
    };
    return { lookup, people: Array.from(people) };
  });
  const lookup: Lookup = extra.data?.lookup ?? { boards: new Map(), capabilities: new Map(), roles: new Map() };
  const change = (patch: Partial<typeof EMPTY>) => {
    setFilters((current) => ({ ...current, ...patch }));
    setPage(1);
  };
  const filtered = Object.values(filters).some(Boolean);

  return (
    <div className="flex flex-col gap-4">
      <Note>누가 언제 무엇을 바꿨는지 남는 기록입니다. 볼 수만 있고, 고치거나 지울 수 없습니다.</Note>
      <div className="grid gap-3 rounded-xl border border-line bg-surface p-4 sm:grid-cols-2 xl:grid-cols-5">
        <SelectField label="한 일" value={filters.action} onChange={(event) => change({ action: event.target.value })}>
          <option value="">전체</option>
          {Object.entries(AUDIT_ACTION_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        <SelectField label="대상 종류" value={filters.resource_type} onChange={(event) => change({ resource_type: event.target.value })}>
          <option value="">전체</option>
          {Object.entries(AUDIT_RESOURCE_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        <SelectField label="사람" value={filters.actor} onChange={(event) => change({ actor: event.target.value })}>
          <option value="">전체</option>
          {(extra.data?.people ?? []).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </SelectField>
        <TextField label="시작 날짜" type="date" value={filters.date_from} onChange={(event) => change({ date_from: event.target.value })} />
        <TextField label="끝 날짜" type="date" value={filters.date_to} onChange={(event) => change({ date_to: event.target.value })} error={backwards ? "시작 날짜보다 빠릅니다." : null} />
        {filtered ? (
          <div className="sm:col-span-2 xl:col-span-5">
            <Button size="sm" onClick={() => change(EMPTY)}>
              조건 지우기
            </Button>
          </div>
        ) : null}
      </div>
      <Loadable state={state}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="조건에 맞는 기록이 없습니다" description="조건을 지우거나 날짜 범위를 넓혀 보세요." />
          ) : (
            <>
              <p className="text-sm text-muted" role="status">
                기록 {data.count.toLocaleString("ko-KR")}건{state.loading ? " · 불러오는 중…" : ""}
              </p>
              <div className="overflow-hidden rounded-xl border border-line bg-surface">
                <ListHeader columns={COLUMNS} labels={["시각", "누가", "한 일", "대상", "내용"]} />
                <ul className="divide-y divide-line">
                  {data.results.map((entry) => (
                    <Row key={entry.id} entry={entry} lookup={lookup} />
                  ))}
                </ul>
              </div>
              <Pagination page={data.page} totalPages={data.total_pages} onChange={setPage} />
            </>
          )
        }
      </Loadable>
    </div>
  );
}

export function AuditView() {
  const { me } = useSession();
  return (
    <>
      <CmsPageHeader title="변경 이력" description="홈페이지에서 일어난 일을 시간 순서로 봅니다." />
      {hasCap(me, "audit.view") ? <AuditList /> : <NoPermission />}
    </>
  );
}
