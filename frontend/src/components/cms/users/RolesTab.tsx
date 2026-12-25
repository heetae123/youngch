"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { fetchAll, Loadable, Note, useLoad } from "@/components/cms/ops/shared";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonClass } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminRole, BoardOption, PageOption } from "@/lib/api/types";

import { roleSummary } from "./roleSummary";
import type { Names } from "./roleSummary";
import { accountError } from "./UserDialogs";

export async function loadNames() {
  // 고르기 목록 전용 API. 계정 관리 권한만 있어도 전체 게시판·페이지 이름을 받는다.
  const [boards, pages] = await Promise.all([adminApi.get<BoardOption[]>("/boards/options"), adminApi.get<PageOption[]>("/pages/options")]);
  const names: Names = {
    boards: new Map(boards.map((board) => [board.id, board.name])),
    pages: new Map(pages.map((page) => [page.id, page.title])),
  };
  return { boards, pages, names };
}

function deleteError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "system_role") return "처음부터 제공되는 기본 역할은 삭제할 수 없습니다.";
    if (error.code === "in_use") return "이 역할을 쓰는 계정이 있어 삭제할 수 없습니다. '계정' 탭에서 그 계정의 역할을 먼저 빼 주세요.";
  }
  return accountError(error);
}

export function RolesTab() {
  const toast = useToast();
  const [removing, setRemoving] = useState<AdminRole | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const state = useLoad("roles-list", async () => {
    const [roles, extra] = await Promise.all([fetchAll<AdminRole>("/roles"), loadNames()]);
    return { roles, names: extra.names };
  });

  const close = () => {
    setRemoving(null);
    setProblem(null);
  };
  const remove = async () => {
    if (!removing) return;
    setBusy(true);
    try {
      await adminApi.delete(`/roles/${removing.id}`);
      toast.success(`'${removing.name}' 역할을 삭제했습니다.`);
      close();
      state.reload();
    } catch (error) {
      setProblem(deleteError(error));
      toast.error(deleteError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <Note>
        <strong>역할</strong>은 &lsquo;할 수 있는 일&rsquo;의 묶음입니다. 계정에 역할을 주면 그 일을 할 수 있습니다. 부서 담당자에게는 해당 게시판만 맡기는 역할을
        만들어 주세요.
      </Note>
      <div className="flex justify-end">
        <Link href="/cms/users/roles/new" className={buttonClass("primary")}>
          <Plus className="size-4" aria-hidden /> 새 역할
        </Link>
      </div>
      <Loadable state={state}>
        {({ roles, names }) => (
          <ul className="flex flex-col gap-3">
            {roles.map((role) => (
              <li key={role.id} className="flex flex-col gap-3 rounded-xl border border-line bg-surface px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2 text-lg font-bold">
                    {role.name}
                    {role.is_system ? <Badge tone="info">기본 제공</Badge> : null}
                    <span className="text-sm font-medium text-muted">계정 {role.user_count}명</span>
                  </p>
                  {role.description ? <p className="text-muted">{role.description}</p> : null}
                  <ul className="mt-1 text-base">
                    {roleSummary(role, names).map((sentence) => (
                      <li key={sentence}>{sentence}</li>
                    ))}
                  </ul>
                </div>
                <div className="flex shrink-0 flex-wrap gap-2">
                  <Link href={`/cms/users/roles/${role.id}`} className={buttonClass("secondary", "sm")}>
                    편집
                  </Link>
                  {role.is_system ? null : (
                    <Button size="sm" variant="ghost" className="!text-danger" onClick={() => setRemoving(role)}>
                      삭제
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Loadable>
      <p className="text-sm text-muted">&lsquo;기본 제공&rsquo; 역할은 삭제할 수 없습니다.</p>
      <Dialog
        open={removing !== null}
        title="역할 삭제"
        onClose={close}
        footer={
          <>
            <Button onClick={close}>취소</Button>
            <Button variant="danger" busy={busy} onClick={() => void remove()}>
              삭제하기
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-3">
          <p>
            <strong>{removing?.name}</strong> 역할을 삭제합니다. 삭제하면 되돌릴 수 없고, 게시판·페이지 위임도 함께 사라집니다.
          </p>
          {removing && removing.user_count > 0 ? (
            <Note tone="warn">지금 {removing.user_count}명이 이 역할을 쓰고 있습니다. 먼저 &lsquo;계정&rsquo; 탭에서 역할을 빼야 삭제할 수 있습니다.</Note>
          ) : null}
          {problem ? (
            <p role="alert" className="text-danger">
              {problem}
            </p>
          ) : null}
        </div>
      </Dialog>
    </div>
  );
}
