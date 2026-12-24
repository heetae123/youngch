"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { SeoPanel } from "@/components/cms/SeoPanel";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { Card } from "@/components/ui/Feedback";
import { SelectField, TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AccessLevel, AdminPageDetail } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { ACCESS_LABEL, PAGE_COPY } from "@/lib/copy";

import { friendlyError } from "./blockModel";

interface Props {
  page: AdminPageDetail;
  lockVersion: number;
  locked: boolean;
  /** 저장 성공: 새 lock_version 등이 담긴 상세 */
  onSaved: (detail: AdminPageDetail) => void;
  onConflict: () => void;
}

export function SettingsPanel({ page, lockVersion, locked, onSaved, onConflict }: Props) {
  const { me } = useSession();
  const router = useRouter();
  const toast = useToast();
  const [access, setAccess] = useState<AccessLevel>(page.access);
  const [slug, setSlug] = useState(page.slug);
  const [slugError, setSlugError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [blocked, setBlocked] = useState(false);

  const canSlug = page.can_edit && (page.published === null || page.can_publish);
  const changed = access !== page.access || slug !== page.slug;

  const save = async () => {
    setBusy(true);
    setSlugError(null);
    try {
      const detail = await adminApi.patch<AdminPageDetail>(`/pages/${page.id}`, {
        ...(access !== page.access ? { access } : {}),
        ...(slug !== page.slug ? { slug } : {}),
        lock_version: lockVersion,
      });
      onSaved(detail);
      toast.success("설정을 저장했습니다.");
    } catch (error) {
      if (error instanceof ApiError && error.isConflict) onConflict();
      else {
        if (error instanceof ApiError && error.fields?.slug) setSlugError(friendlyError(error));
        toast.error(friendlyError(error));
      }
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await adminApi.delete(`/pages/${page.id}`);
      toast.success("페이지를 삭제했습니다.");
      router.push("/cms/pages");
    } catch (error) {
      if (error instanceof ApiError && error.code === "in_use") setBlocked(true);
      else toast.error(error);
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  };

  return (
    <div className="grid items-start gap-4 xl:grid-cols-2">
      <div className="flex min-w-0 flex-col gap-4">
        <Card title="공개 범위">
          <div className="flex flex-col gap-4">
            <SelectField label="누가 볼 수 있나요?" value={access} disabled={!page.can_publish || locked} hint={page.can_publish ? undefined : PAGE_COPY.noPublish} onChange={(e) => setAccess(e.target.value as AccessLevel)}>
              <option value="public">{ACCESS_LABEL.public}</option>
              <option value="restricted">{ACCESS_LABEL.restricted}</option>
            </SelectField>
            {access === "restricted" ? <p className="rounded-lg bg-warn/10 px-3 py-2 text-sm text-warn">{PAGE_COPY.restrictedPage}</p> : null}
            <details>
              <summary className="tap flex cursor-pointer items-center text-sm font-semibold text-primary">고급 설정</summary>
              <TextField label="내부 이름(slug)" maxLength={80} disabled={!canSlug || locked} error={slugError} hint="관리용 이름입니다. 영문 소문자·숫자·하이픈만 씁니다. 방문자 주소와는 별개입니다." value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase())} />
            </details>
            {changed ? <p className="text-sm text-muted">{access !== page.access ? "공개 범위는 저장하면 바로 방문자 화면에 반영됩니다." : ""}</p> : null}
            <Button variant="primary" busy={busy} disabled={!changed || locked} onClick={() => void save()}>
              설정 저장
            </Button>
          </div>
        </Card>
        {hasCap(me, "menu.manage") ? (
          <Card title="메뉴">
            <p className="mb-3 text-muted">방문자가 메뉴로 찾아오려면 이 페이지를 메뉴에 연결해야 합니다.</p>
            <Link href="/cms/menus" className="tap inline-flex items-center font-semibold text-primary underline">
              메뉴에 연결하기
            </Link>
          </Card>
        ) : null}
        {hasCap(me, "page.publish") ? (
          <Card title="페이지 삭제">
            <p className="mb-3 text-muted">삭제하면 방문자 화면과 관리 목록에서 사라집니다.</p>
            {blocked ? (
              <div role="alert" className="mb-3 rounded-lg bg-danger/10 px-3 py-2 text-danger">
                {PAGE_COPY.pageInUse}{" "}
                <Link href="/cms/menus" className="tap inline-flex items-center font-semibold underline">
                  메뉴 관리로 가기
                </Link>
              </div>
            ) : null}
            <Button variant="danger" onClick={() => setConfirming(true)}>
              이 페이지 삭제
            </Button>
          </Card>
        ) : null}
      </div>
      <Card title="검색 노출(SEO)" className="min-w-0">
        <SeoPanel targetType="page" targetId={page.id} />
      </Card>
      <ConfirmDialog
        open={confirming}
        title="페이지 삭제"
        message={
          <>
            <strong>{page.title}</strong> 페이지를 삭제합니다. 방문자는 이 주소의 내용을 더 이상 볼 수 없고, 화면에서 직접 되살릴 수 없습니다.
          </>
        }
        confirmLabel="삭제"
        danger
        busy={busy}
        onClose={() => setConfirming(false)}
        onConfirm={() => void remove()}
      />
    </div>
  );
}
