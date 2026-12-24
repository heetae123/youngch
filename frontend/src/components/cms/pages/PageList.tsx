"use client";

import { ChevronRight, Plus, Search } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { AccessBadge, StatusBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { EmptyState, ErrorState, Spinner } from "@/components/ui/Feedback";
import { SelectField, TextField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import type { AccessLevel, AdminPageDetail, AdminPageListItem, ContentStatus, Paginated } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { ACCESS_LABEL, PAGE_COPY, STATUS_LABEL } from "@/lib/copy";
import { formatDateTime } from "@/lib/format";

import { friendlyError, humanize } from "./blockModel";
import { fetchHomeSlug } from "./home";
import { cleanPath, PATH_HINT, pathProblem, suggestSlug } from "./paths";

export function PageList() {
  const { me } = useSession();
  const canCreate = hasCap(me, "page.edit");
  const [input, setInput] = useState("");
  const [query, setQuery] = useState<{ q: string; status: ContentStatus | ""; page: number }>({ q: "", status: "", page: 1 });
  const [data, setData] = useState<Paginated<AdminPageListItem> | null>(null);
  const [homeSlug, setHomeSlug] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    void fetchHomeSlug().then(setHomeSlug);
  }, []);

  useEffect(() => {
    let cancelled = false;
    adminApi.get<Paginated<AdminPageListItem>>("/pages", query).then(
      (result) => {
        if (cancelled) return;
        setData(result);
        setError(null);
      },
      (failure: unknown) => {
        if (!cancelled) setError(errorMessage(failure));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [query, reload]);

  // 입력을 멈추면 검색한다.
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery((old) => (old.q === input.trim() ? old : { ...old, q: input.trim(), page: 1 })), 350);
    return () => window.clearTimeout(timer);
  }, [input]);

  const filtered = Boolean(query.q || query.status);
  const newButton = canCreate ? (
    <Button variant="primary" icon={<Plus className="size-5" aria-hidden />} onClick={() => setCreating(true)}>
      새 페이지
    </Button>
  ) : null;

  return (
    <div className="mx-auto w-full max-w-5xl">
      <CmsPageHeader title="일반 페이지" description="교회 소개·부서 안내 같은 화면을 만들고 고칩니다." actions={newButton} />

      <form
        role="search"
        className="mb-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_12rem]"
        onSubmit={(event) => {
          event.preventDefault();
          setQuery((old) => ({ ...old, q: input.trim(), page: 1 }));
        }}
      >
        <div className="relative">
          <TextField label="페이지 찾기" type="search" placeholder="제목으로 검색" value={input} onChange={(e) => setInput(e.target.value)} className="pr-10" />
          <Search className="pointer-events-none absolute bottom-3 right-3 size-5 text-muted" aria-hidden />
        </div>
        <SelectField label="게시 상태" value={query.status} onChange={(e) => setQuery((old) => ({ ...old, status: e.target.value as ContentStatus | "", page: 1 }))}>
          <option value="">전체</option>
          {(Object.keys(STATUS_LABEL) as ContentStatus[]).map((status) => (
            <option key={status} value={status}>
              {STATUS_LABEL[status]}
            </option>
          ))}
        </SelectField>
      </form>

      {error ? (
        <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />
      ) : !data ? (
        <Spinner />
      ) : data.results.length === 0 ? (
        filtered ? (
          <EmptyState title="조건에 맞는 페이지가 없습니다" description="다른 낱말이나 상태로 찾아보세요." />
        ) : (
          <EmptyState
            title={canCreate ? "아직 페이지가 없습니다" : "담당하는 페이지가 없습니다"}
            description={canCreate ? PAGE_COPY.explain : "편집할 페이지를 지정해 달라고 관리자에게 요청해 주세요."}
            action={newButton}
          />
        )
      ) : (
        <>
          <p className="mb-2 text-sm text-muted" aria-live="polite">
            모두 {data.count}개
          </p>
          <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface">
            {data.results.map((page) => (
              <li key={page.id}>
                <Link href={`/cms/pages/${page.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-soft">
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="break-words font-semibold">{page.title}</span>
                      <StatusBadge status={page.status} hasDraft={page.has_unpublished_changes} />
                      <AccessBadge access={page.access} />
                    </span>
                    <span className="flex flex-col text-sm text-muted sm:flex-row sm:justify-between sm:gap-4">
                      <span className="min-w-0 break-all">{page.slug === homeSlug ? "/ (홈 화면)" : (page.path ?? "주소 없음")}</span>
                      <span className="shrink-0">마지막 수정 {formatDateTime(page.updated_at)}</span>
                    </span>
                  </span>
                  <ChevronRight className="size-5 shrink-0 text-muted" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
          <Pagination page={data.page} totalPages={data.total_pages} onChange={(page) => setQuery((old) => ({ ...old, page }))} />
        </>
      )}

      {creating ? <NewPageDialog onClose={() => setCreating(false)} /> : null}
    </div>
  );
}

function NewPageDialog({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [path, setPath] = useState("/");
  const [slug, setSlug] = useState<string | null>(null);
  const [access, setAccess] = useState<AccessLevel>("public");
  const [advanced, setAdvanced] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<"title" | "path" | "slug" | "form", string>>>({});
  const [busy, setBusy] = useState(false);

  // 직접 고치지 않았으면 주소·제목에서 만든다. 한글 제목뿐이면 시각으로 구분한다.
  const [fallback] = useState(() => `page-${Date.now().toString(36)}`);
  const effectiveSlug = slug ?? (suggestSlug(path, title) || fallback);
  const problem = pathProblem(path);

  const submit = async () => {
    if (!title.trim() || problem) {
      setErrors({ title: title.trim() ? undefined : "제목을 입력해 주세요.", path: problem ?? undefined });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      const page = await adminApi.post<AdminPageDetail>("/pages", { title: title.trim(), path, slug: effectiveSlug, access });
      router.push(`/cms/pages/${page.id}?created=1`);
    } catch (error) {
      const next: typeof errors = {};
      if (error instanceof ApiError && error.fields) {
        for (const key of ["title", "path", "slug"] as const) {
          const value = error.fields[key];
          if (value) next[key] = humanize(String(Array.isArray(value) ? value[0] : value));
        }
      }
      if (next.slug) setAdvanced(true);
      if (!Object.keys(next).length) next.form = friendlyError(error);
      setErrors(next);
      setBusy(false);
    }
  };

  return (
    <Dialog
      open
      title="새 페이지"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button variant="primary" busy={busy} type="submit" form="new-page">
            만들기
          </Button>
        </>
      }
    >
      <form
        id="new-page"
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <TextField label="제목" required maxLength={200} placeholder="예: 청년부 소개" value={title} error={errors.title} onChange={(e) => setTitle(e.target.value)} />
        <TextField
          label="주소"
          required
          maxLength={255}
          autoCapitalize="none"
          spellCheck={false}
          value={path}
          hint={`이 페이지의 인터넷 주소가 됩니다. ${PATH_HINT}`}
          error={errors.path ?? (path !== "/" ? problem : null)}
          onChange={(e) => setPath(cleanPath(e.target.value))}
        />
        <SelectField label="공개 범위" value={access} hint={access === "restricted" ? PAGE_COPY.restrictedPage : "게시하기 전까지는 어느 쪽이든 방문자에게 보이지 않습니다."} onChange={(e) => setAccess(e.target.value as AccessLevel)}>
          <option value="public">{ACCESS_LABEL.public}</option>
          <option value="restricted">{ACCESS_LABEL.restricted}</option>
        </SelectField>
        <details open={advanced} onToggle={(e) => setAdvanced(e.currentTarget.open)}>
          <summary className="tap flex cursor-pointer items-center text-sm font-semibold text-primary">고급</summary>
          <TextField label="내부 이름(slug)" maxLength={80} value={effectiveSlug} error={errors.slug} hint="관리용 이름입니다. 주소에서 자동으로 만들어지며 그대로 두어도 됩니다." onChange={(e) => setSlug(e.target.value.toLowerCase())} />
        </details>
        {errors.form ? (
          <p role="alert" className="text-danger">
            {errors.form}
          </p>
        ) : null}
      </form>
    </Dialog>
  );
}
