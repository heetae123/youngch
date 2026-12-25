"use client";

import { ExternalLink, Search } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";

import { Cell, fieldMessages, ListHeader, Loadable, Note, plainError, useLoad } from "@/components/cms/ops/shared";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonClass } from "@/components/ui/Button";
import { pathProblem } from "@/components/cms/pages/paths";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { EmptyState } from "@/components/ui/Feedback";
import { SelectField, TextField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminRoute, Paginated } from "@/lib/api/types";
import { useSession } from "@/lib/cms/session";

const COLUMNS = "xl:grid-cols-[minmax(0,2.4fr)_minmax(0,1.2fr)_7rem_15rem]";
const TARGET_LABEL = { page: "페이지", board: "게시판" } as const;

function ChangeDialog({ route, onClose, onSaved }: { route: AdminRoute; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const { config } = useSession();
  const [path, setPath] = useState(route.path);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const value = path.trim().replace(/(.)\/+$/, "$1");
  // 서버와 같은 규칙을 미리 알려 준다(최종 판단은 서버).
  const problem = value ? pathProblem(value, config.reserved_prefixes) : null;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!value || problem) {
      setError(problem ?? "새 주소를 입력해 주세요.");
      return;
    }
    setBusy(true);
    try {
      await adminApi.put(`/routes/target/${route.target_type}/${route.target.id}`, { path: value });
      toast.success("주소를 바꿨습니다. 옛 주소는 새 주소로 자동 이동합니다.");
      onSaved();
    } catch (failure) {
      setError(fieldMessages(failure).path ?? plainError(failure));
      toast.error(plainError(failure));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open
      title="주소 바꾸기"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button type="submit" form="route-form" variant="primary" busy={busy} disabled={value === route.path}>
            주소 바꾸기
          </Button>
        </>
      }
    >
      <form id="route-form" onSubmit={submit} noValidate className="flex flex-col gap-4">
        <p>
          <span className="font-semibold">{route.target.title}</span> {TARGET_LABEL[route.target_type]}의 지금 주소는 <span className="break-all font-semibold">{route.path}</span> 입니다.
        </p>
        <TextField
          label="새 주소"
          required
          value={path}
          onChange={(event) => {
            setPath(event.target.value);
            setError(null);
          }}
          hint="예: /about/our-vision (영문 소문자·숫자·한글·하이픈)"
          error={error ?? problem}
        />
        <Note>
          옛 주소는 지워지지 않고 <strong>새 주소로 자동 이동</strong>합니다(301 영구 이동). 즐겨찾기나 검색 결과로 들어오는 방문자도 그대로 볼 수 있습니다.
        </Note>
      </form>
    </Dialog>
  );
}

export function RoutesTab() {
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState({ q: "", type: "", page: 1 });
  const [changing, setChanging] = useState<AdminRoute | null>(null);
  const [removing, setRemoving] = useState<AdminRoute | null>(null);
  const [disabling, setDisabling] = useState<AdminRoute | null>(null);
  const [busy, setBusy] = useState(false);
  const state = useLoad(`routes:${query.q}:${query.type}:${query.page}`, async () => {
    try {
      return await adminApi.get<Paginated<AdminRoute>>("/routes", { q: query.q, target_type: query.type, page: query.page });
    } catch (error) {
      // 그 쪽이 없어졌으면(서버는 404) 오류 화면 대신 첫 쪽을 보여 준다.
      if (query.page > 1 && error instanceof ApiError && error.status === 404) setQuery((old) => ({ ...old, page: 1 }));
      throw error;
    }
  });

  const run = async (action: () => Promise<unknown>, message: string, removes = false) => {
    setBusy(true);
    try {
      await action();
      toast.success(message);
      setRemoving(null);
      setDisabling(null);
      // 마지막 쪽의 마지막 주소를 지우면 앞쪽으로.
      if (removes && query.page > 1 && state.data?.results.length === 1) setQuery({ ...query, page: query.page - 1 });
      else state.reload();
    } catch (error) {
      toast.error(plainError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <Note>
        <strong>대표 주소</strong>는 페이지·게시판의 진짜 주소입니다. <strong>옛 주소</strong>로 들어온 방문자는 대표 주소로 자동 이동합니다. 대표 주소는 지울 수
        없고, &lsquo;주소 바꾸기&rsquo;로 바꾸면 이전 주소가 옛 주소로 남습니다.
      </Note>
      <form
        className="flex flex-col gap-3 md:flex-row md:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          setQuery({ ...query, q: search.trim(), page: 1 });
        }}
      >
        <div className="min-w-0 flex-1">
          <TextField label="주소 찾기" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="예: about" />
        </div>
        <div className="md:w-48">
          <SelectField label="종류" value={query.type} onChange={(event) => setQuery({ ...query, type: event.target.value, page: 1 })}>
            <option value="">전체</option>
            <option value="page">페이지</option>
            <option value="board">게시판</option>
          </SelectField>
        </div>
        <Button type="submit" variant="primary" icon={<Search className="size-4" aria-hidden />}>
          찾기
        </Button>
      </form>
      <Loadable state={state}>
        {(data) =>
          data.results.length === 0 ? (
            query.q || query.type ? (
              <EmptyState title="찾는 주소가 없습니다" description="검색어를 지우거나 종류를 '전체'로 바꿔 보세요." />
            ) : (
              <EmptyState title="아직 주소가 없습니다" description="페이지나 게시판을 만들면 그 주소가 여기에 나타납니다." />
            )
          ) : (
            <>
              <p className="text-sm text-muted">주소 {data.count}개</p>
              <div className="overflow-hidden rounded-xl border border-line bg-surface">
                <ListHeader columns={COLUMNS} labels={["주소", "연결된 곳", "구분", "관리"]} />
                <ul className="divide-y divide-line">
                  {data.results.map((route) => (
                    <li key={route.id} className={`flex flex-col gap-2 px-4 py-3 xl:grid xl:items-center xl:gap-3 ${COLUMNS}`}>
                      <Cell label="주소">
                        <p className="break-all font-semibold">{route.path}</p>
                      </Cell>
                      <Cell label="연결된 곳">
                        <p>
                          {route.target.title} <span className="text-sm text-muted">({TARGET_LABEL[route.target_type]})</span>
                        </p>
                      </Cell>
                      <Cell label="구분">
                        <span className="flex flex-wrap gap-1">
                          <Badge tone={route.is_primary ? "info" : "neutral"}>{route.is_primary ? "대표 주소" : "옛 주소"}</Badge>
                          {route.is_active ? null : <Badge tone="warn">꺼짐</Badge>}
                        </span>
                        {route.is_primary ? null : <p className="text-sm text-muted">대표 주소로 자동 이동</p>}
                      </Cell>
                      <div className="flex flex-wrap gap-1">
                        <a href={route.path} target="_blank" rel="noreferrer" className={buttonClass("ghost", "sm")} aria-label={`${route.path} 새 창에서 보기`}>
                          <ExternalLink className="size-4" aria-hidden /> 보기
                        </a>
                        {route.is_primary ? (
                          <Button size="sm" onClick={() => setChanging(route)}>
                            주소 바꾸기
                          </Button>
                        ) : null}
                        <Button
                          size="sm"
                          disabled={busy}
                          onClick={() =>
                            route.is_active ? setDisabling(route) : void run(() => adminApi.patch(`/routes/${route.id}`, { is_active: true }), "주소를 켰습니다.")
                          }
                        >
                          {route.is_active ? "끄기" : "켜기"}
                        </Button>
                        {route.is_primary ? null : (
                          <Button size="sm" variant="ghost" className="!text-danger" onClick={() => setRemoving(route)}>
                            삭제
                          </Button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
              <Pagination page={data.page} totalPages={data.total_pages} onChange={(page) => setQuery({ ...query, page })} />
            </>
          )
        }
      </Loadable>
      {changing ? (
        <ChangeDialog
          route={changing}
          onClose={() => setChanging(null)}
          onSaved={() => {
            setChanging(null);
            state.reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={removing !== null}
        danger
        busy={busy}
        title="옛 주소 삭제"
        confirmLabel="삭제하기"
        onClose={() => setRemoving(null)}
        onConfirm={() => removing && void run(() => adminApi.delete(`/routes/${removing.id}`), "옛 주소를 삭제했습니다.", true)}
        message={
          <>
            <p className="break-all font-semibold">{removing?.path}</p>
            <p>이 옛 주소로 들어온 방문자는 &lsquo;찾을 수 없음&rsquo;을 보게 됩니다.</p>
          </>
        }
      />
      <ConfirmDialog
        open={disabling !== null}
        danger
        busy={busy}
        title="주소 끄기"
        confirmLabel="끄기"
        onClose={() => setDisabling(null)}
        onConfirm={() => disabling && void run(() => adminApi.patch(`/routes/${disabling.id}`, { is_active: false }), "주소를 껐습니다.")}
        message={
          <>
            <p className="break-all font-semibold">{disabling?.path}</p>
            <p>
              {disabling?.is_primary
                ? `끄면 '${disabling.target.title}'에 방문자가 들어올 수 없고, 메뉴에서도 숨겨집니다. 언제든 다시 켤 수 있습니다.`
                : "끄면 이 옛 주소로 들어온 방문자는 '찾을 수 없음'을 보게 됩니다. 언제든 다시 켤 수 있습니다."}
            </p>
          </>
        }
      />
    </div>
  );
}
