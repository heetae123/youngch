"use client";

import { useEffect, useState } from "react";

import { AssetField } from "@/components/cms/AssetPicker";
import { Button } from "@/components/ui/Button";
import { ErrorState, Spinner } from "@/components/ui/Feedback";
import { CheckField, TextAreaField, TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import type { AdminAsset, AdminBoard, AdminPageDetail, AdminPostDetail, PublicSite, SeoInput } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";

interface Props {
  targetType: "page" | "board" | "post";
  targetId: number;
}

interface Context {
  name: string;
  path: string | null;
  suffix: string;
  defaultDescription: string;
}

const EMPTY: SeoInput = { title: "", description: "", og_asset_id: null, noindex: false };

/** 검색 결과 모양 미리보기에 쓸 이름·주소. 못 읽어도 입력은 할 수 있다. */
async function loadContext(targetType: Props["targetType"], targetId: number): Promise<Context> {
  const context: Context = { name: "", path: null, suffix: "", defaultDescription: "" };
  try {
    const response = await fetch("/api/v1/public/site", { cache: "no-store" });
    if (response.ok) {
      const site = (await response.json()) as PublicSite;
      context.suffix = site.seo.title_suffix ?? "";
      context.defaultDescription = site.seo.default_description ?? "";
    }
    if (targetType === "page") {
      const page = await adminApi.get<AdminPageDetail>(`/pages/${targetId}`);
      context.name = page.title;
      context.path = page.path;
    } else if (targetType === "post") {
      const post = await adminApi.get<AdminPostDetail>(`/posts/${targetId}`);
      context.name = post.editing.title;
      context.path = post.path;
    } else {
      const board = (await adminApi.get<AdminBoard[]>("/boards")).find((item) => item.id === targetId);
      context.name = board?.name ?? "";
      context.path = board?.path ?? null;
    }
  } catch {
    /* 미리보기 보조 정보일 뿐이다 */
  }
  return context;
}

function Counter({ value, recommended }: { value: string; recommended: number }) {
  const over = value.length > recommended;
  return (
    <p className={`-mt-2 text-sm ${over ? "text-warn" : "text-muted"}`} aria-live="polite">
      {value.length}자 / 권장 {recommended}자{over ? " · 검색 결과에서 뒷부분이 잘릴 수 있습니다" : ""}
    </p>
  );
}

/** 검색 노출 설정(제목·설명·공유 이미지·검색 제외). 페이지·게시판·게시글이 함께 쓴다. */
export function SeoPanel({ targetType, targetId }: Props) {
  const { me } = useSession();
  const toast = useToast();
  const allowed = hasCap(me, "seo.manage");
  const [data, setData] = useState<SeoInput | null>(null);
  const [saved, setSaved] = useState<SeoInput>(EMPTY);
  const [image, setImage] = useState<AdminAsset | null>(null);
  const [context, setContext] = useState<Context | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    void (async () => {
      try {
        const value = await adminApi.get<SeoInput>(`/seo/${targetType}/${targetId}`);
        const [extra, asset] = await Promise.all([
          loadContext(targetType, targetId),
          value.og_asset_id ? adminApi.get<AdminAsset>(`/media/${value.og_asset_id}`).catch(() => null) : null,
        ]);
        if (cancelled) return;
        setData(value);
        setSaved(value);
        setImage(asset);
        setContext(extra);
        setError(null);
      } catch (failure) {
        if (cancelled) return;
        if (failure instanceof ApiError && failure.status === 403) setForbidden(true);
        else setError(errorMessage(failure));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [allowed, targetType, targetId, reload]);

  const dirty = data !== null && JSON.stringify(data) !== JSON.stringify(saved);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  if (!allowed || forbidden) return <p className="text-sm text-muted">검색 노출 설정을 바꿀 권한이 없습니다. 필요하면 콘텐츠 관리자에게 요청해 주세요.</p>;
  if (error) return <ErrorState message={error} onRetry={() => setReload((value) => value + 1)} />;
  if (!data) return <Spinner />;

  const set = (patch: Partial<SeoInput>) => setData({ ...data, ...patch });
  const shownTitle = data.title || `${context?.name || "제목"}${context?.suffix ?? ""}`;
  const shownDescription = data.description || context?.defaultDescription || "설명을 비워 두면 본문 앞부분이 쓰입니다.";

  const save = async () => {
    setBusy(true);
    try {
      const value = await adminApi.put<SeoInput>(`/seo/${targetType}/${targetId}`, data);
      setData(value);
      setSaved(value);
      toast.success("검색 노출 정보를 저장했습니다.");
    } catch (failure) {
      toast.error(failure);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <TextField label="검색 제목 (선택)" maxLength={120} hint="비워 두면 페이지 제목을 씁니다." value={data.title} onChange={(e) => set({ title: e.target.value })} />
      <Counter value={data.title} recommended={60} />
      <TextAreaField label="검색 설명 (선택)" rows={3} maxLength={300} hint="검색 결과에서 제목 아래에 보이는 글입니다." value={data.description} onChange={(e) => set({ description: e.target.value })} />
      <Counter value={data.description} recommended={150} />
      <AssetField
        label="공유 이미지 (선택)"
        kind="image"
        hint="카카오톡 등에 주소를 붙였을 때 보이는 사진입니다."
        asset={image}
        onChange={(asset) => {
          setImage(asset);
          set({ og_asset_id: asset?.id ?? null });
        }}
      />
      <CheckField label="검색에서 숨기기(noindex)" hint="체크하면 네이버·구글 검색 결과에 나오지 않도록 요청합니다." checked={data.noindex} onChange={(e) => set({ noindex: e.target.checked })} />

      <div>
        <p className="mb-1 text-sm font-semibold">검색 결과에서는 이렇게 보입니다</p>
        {data.noindex ? (
          <p className="rounded-lg border border-line bg-soft px-4 py-3 text-sm text-muted">‘검색에서 숨기기’를 켰기 때문에 검색 결과에 나오지 않습니다.</p>
        ) : (
          <div data-testid="seo-snippet" className="rounded-lg border border-line bg-surface px-4 py-3">
            <p className="truncate text-sm text-success">{context?.path ?? "/"}</p>
            <p className="line-clamp-1 text-lg text-primary">{shownTitle}</p>
            <p className="line-clamp-2 text-sm text-muted">{shownDescription}</p>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" busy={busy} disabled={!dirty} onClick={() => void save()}>
          검색 정보 저장
        </Button>
        <span className="text-sm text-muted">{dirty ? "아직 저장하지 않았습니다. 저장하면 바로 반영됩니다." : "저장하면 바로 반영됩니다."}</span>
      </div>
    </div>
  );
}
