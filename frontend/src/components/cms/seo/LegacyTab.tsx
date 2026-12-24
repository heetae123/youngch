"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Cell, ListHeader, Loadable, Note, useLoad } from "@/components/cms/ops/shared";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, EmptyState } from "@/components/ui/Feedback";
import { SelectField, TextField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { adminApi } from "@/lib/api/client";
import type { AdminBoard, LegacyMapEntry, MigrationRunItem, Paginated } from "@/lib/api/types";
import { LEGACY_ENTITY_LABEL, LEGACY_SOURCE_LABEL, MIGRATION_MODE_LABEL, MIGRATION_STATUS_LABEL } from "@/lib/copy";
import { formatDateTime } from "@/lib/format";
import { hasCap, useSession } from "@/lib/cms/session";

const COLUMNS = "xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1.4fr)]";

function targetHref(entry: LegacyMapEntry): string | null {
  if (entry.target_type === "post") return `/cms/posts/${entry.target_id}`;
  if (entry.target_type === "page") return `/cms/pages/${entry.target_id}`;
  if (entry.target_type === "board") return "/cms/boards";
  return null;
}

function MigrationRuns() {
  const [page, setPage] = useState(1);
  const state = useLoad(`migration-runs:${page}`, () => adminApi.get<Paginated<MigrationRunItem>>("/migration-runs", { page }));
  return (
    <Card title="최근 자료 이관 기록">
      <Loadable state={state}>
        {(data) =>
          data.results.length === 0 ? (
            <p className="text-muted">아직 자료를 옮긴 기록이 없습니다. 이관은 시스템 담당자가 서버에서 실행합니다.</p>
          ) : (
            <>
              <ul className="divide-y divide-line">
                {data.results.map((run) => (
                  <li key={run.id} className="flex flex-wrap items-center gap-2 py-2">
                    <span className="font-semibold">{MIGRATION_MODE_LABEL[run.mode] ?? "기타 작업"}</span>
                    <Badge tone={run.status === "succeeded" ? "success" : run.status === "failed" ? "danger" : "warn"}>{MIGRATION_STATUS_LABEL[run.status] ?? "확인 필요"}</Badge>
                    <span className="text-sm text-muted">{formatDateTime(run.started_at)}</span>
                    <span className="text-sm">
                      오류 {run.error_count}건 · 주의 {run.warning_count}건
                    </span>
                  </li>
                ))}
              </ul>
              <Pagination page={data.page} totalPages={data.total_pages} onChange={setPage} />
            </>
          )
        }
      </Loadable>
    </Card>
  );
}

export function LegacyTab() {
  const { me } = useSession();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState({ q: "", type: "", page: 1 });
  const state = useLoad(`legacy:${query.q}:${query.type}:${query.page}`, () =>
    adminApi.get<Paginated<LegacyMapEntry>>("/legacy-map", { q: query.q, entity_type: query.type, page: query.page }),
  );

  const boards = useLoad("legacy-boards", () => adminApi.get<AdminBoard[]>("/boards"));

  return (
    <div className="flex flex-col gap-4">
      <Note>
        예전 홈페이지의 글·게시판에는 번호가 있었습니다(예: <span className="break-all font-semibold">/board/6051</span>). 이 표는 그 번호가 새 홈페이지의 어느
        내용이 되었는지 보여 줍니다. 대상이 게시되어 있으면 옛 주소로 들어온 방문자가 자동으로 새 주소에 도착합니다. 여기서는 보기만 할 수 있습니다.
      </Note>
      <form
        className="flex flex-col gap-3 md:flex-row md:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          setQuery({ ...query, q: search.trim(), page: 1 });
        }}
      >
        <div className="min-w-0 flex-1">
          <TextField label="번호 찾기" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="예: 6051" inputMode="numeric" />
        </div>
        <div className="md:w-48">
          <SelectField label="종류" value={query.type} onChange={(event) => setQuery({ ...query, type: event.target.value, page: 1 })}>
            <option value="">전체</option>
            {Object.entries(LEGACY_ENTITY_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </SelectField>
        </div>
        <Button type="submit" variant="primary" icon={<Search className="size-4" aria-hidden />}>
          찾기
        </Button>
      </form>
      <Loadable state={state}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="연결된 번호가 없습니다" description="검색 조건을 바꿔 보세요. 아직 자료를 옮기기 전이라면 비어 있는 것이 정상입니다." />
          ) : (
            <>
              <div className="overflow-hidden rounded-xl border border-line bg-surface">
                <ListHeader columns={COLUMNS} labels={["예전 번호", "출처", "새 홈페이지의 내용"]} />
                <ul className="divide-y divide-line">
                  {data.results.map((entry) => {
                    const href = targetHref(entry);
                    const boardName = entry.target_type === "board" ? boards.data?.find((board) => String(board.id) === entry.target_id)?.name : undefined;
                    const target = boardName ?? `${LEGACY_ENTITY_LABEL[entry.target_type] ?? "항목"} ${entry.target_id}번`;
                    return (
                      <li key={entry.id} className={`flex flex-col gap-2 px-4 py-3 xl:grid xl:items-center xl:gap-3 ${COLUMNS}`}>
                        <Cell label="예전 번호">
                          <p className="font-semibold">
                            {LEGACY_ENTITY_LABEL[entry.entity_type] ?? "항목"} {entry.legacy_id}번
                          </p>
                        </Cell>
                        <Cell label="출처">
                          <p>{LEGACY_SOURCE_LABEL[entry.source_system] ?? "기타 자료"}</p>
                        </Cell>
                        <Cell label="새 내용">
                          <span className="flex flex-wrap items-center gap-2">
                            {href ? (
                              <Link href={href} className="tap inline-flex items-center font-semibold text-primary underline">
                                {target} 열기
                              </Link>
                            ) : (
                              <span>{target}</span>
                            )}
                            {entry.locally_modified ? <Badge tone="warn">옮긴 뒤 수정함</Badge> : null}
                          </span>
                        </Cell>
                      </li>
                    );
                  })}
                </ul>
              </div>
              <Pagination page={data.page} totalPages={data.total_pages} onChange={(page) => setQuery({ ...query, page })} />
            </>
          )
        }
      </Loadable>
      {hasCap(me, "ops.manage") ? <MigrationRuns /> : null}
    </div>
  );
}
