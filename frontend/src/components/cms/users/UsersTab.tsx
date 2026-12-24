"use client";

import { Plus, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Cell, fetchAll, ListHeader, Loadable, useLoad } from "@/components/cms/ops/shared";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/Feedback";
import { TextField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { adminApi } from "@/lib/api/client";
import type { AdminRole, AdminUser, Paginated } from "@/lib/api/types";
import { useSession } from "@/lib/cms/session";
import { formatDateTime } from "@/lib/format";

import { CreateUserDialog, EditUserDialog, ResetPasswordDialog } from "./UserDialogs";

const COLUMNS = "xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1.3fr)_6rem_9rem_13rem]";

type Open = { kind: "create" } | { kind: "edit"; user: AdminUser } | { kind: "password"; user: AdminUser } | null;

export function UsersTab() {
  const { me } = useSession();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState({ q: "", page: 1 });
  const [open, setOpen] = useState<Open>(null);
  const state = useLoad(`users:${query.q}:${query.page}`, () => adminApi.get<Paginated<AdminUser>>("/users", { q: query.q, page: query.page }));
  const roles = useLoad("roles-for-users", () => fetchAll<AdminRole>("/roles"));
  const done = () => {
    setOpen(null);
    state.reload();
  };

  return (
    <div className="flex flex-col gap-4">
      <form
        className="flex flex-col gap-3 md:flex-row md:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          setQuery({ q: search.trim(), page: 1 });
        }}
      >
        <div className="min-w-0 flex-1">
          <TextField label="계정 찾기" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="이름, 아이디, 이메일" />
        </div>
        <Button type="submit" icon={<Search className="size-4" aria-hidden />}>
          찾기
        </Button>
        <Button variant="primary" icon={<Plus className="size-4" aria-hidden />} disabled={!roles.data} onClick={() => setOpen({ kind: "create" })}>
          새 계정
        </Button>
      </form>
      <Loadable state={state}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="찾는 계정이 없습니다" description="검색어를 지우거나 '새 계정'으로 만들어 주세요." />
          ) : (
            <>
              <p className="text-sm text-muted">계정 {data.count}개</p>
              <div className="overflow-hidden rounded-xl border border-line bg-surface">
                <ListHeader columns={COLUMNS} labels={["이름 · 아이디", "역할", "상태", "마지막 로그인", "관리"]} />
                <ul className="divide-y divide-line">
                  {data.results.map((user) => (
                    <li key={user.id} className={`flex flex-col gap-2 px-4 py-3 xl:grid xl:items-center xl:gap-3 ${COLUMNS}`}>
                      <Cell label="이름">
                        <p className="font-semibold">
                          {user.display_name || user.username} {user.id === me.id ? <Badge tone="info">나</Badge> : null}
                        </p>
                        <p className="break-all text-sm text-muted">아이디 {user.username}</p>
                      </Cell>
                      <Cell label="역할">
                        <p>{user.roles.map((role) => role.name).join(", ") || (user.is_superuser ? "최고 관리자" : "역할 없음")}</p>
                      </Cell>
                      <Cell label="상태">
                        <Badge tone={user.is_active ? "success" : "neutral"}>{user.is_active ? "활성" : "비활성"}</Badge>
                        {user.must_change_password ? <p className="text-sm text-muted">임시 비밀번호</p> : null}
                      </Cell>
                      <Cell label="마지막 로그인">
                        <p className="text-sm">{user.last_login ? formatDateTime(user.last_login) : "아직 없음"}</p>
                      </Cell>
                      <div className="flex flex-wrap gap-1">
                        <Button size="sm" disabled={!roles.data} onClick={() => setOpen({ kind: "edit", user })}>
                          수정
                        </Button>
                        {user.id === me.id ? (
                          <Link href="/cms/account" className="tap inline-flex items-center px-2 text-sm font-semibold text-primary underline">
                            내 비밀번호 바꾸기
                          </Link>
                        ) : (
                          <Button size="sm" disabled={user.is_superuser && !me.is_superuser} onClick={() => setOpen({ kind: "password", user })}>
                            비밀번호 재설정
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
      {open?.kind === "create" && roles.data ? <CreateUserDialog roles={roles.data} onClose={() => setOpen(null)} onSaved={done} /> : null}
      {open?.kind === "edit" && roles.data ? <EditUserDialog user={open.user} roles={roles.data} onClose={() => setOpen(null)} onSaved={done} /> : null}
      {open?.kind === "password" ? <ResetPasswordDialog user={open.user} onClose={() => setOpen(null)} onSaved={done} /> : null}
    </div>
  );
}
