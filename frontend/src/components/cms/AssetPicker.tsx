"use client";

import { useCallback, useId, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

import { AssetGrid } from "@/components/cms/media/AssetGrid";
import { AssetThumb } from "@/components/cms/media/AssetThumb";
import { MediaFilters } from "@/components/cms/media/MediaFilters";
import { UploadZone } from "@/components/cms/media/UploadZone";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { EmptyState, Spinner } from "@/components/ui/Feedback";
import { TextField } from "@/components/ui/Field";
import { Pagination } from "@/components/ui/Pagination";
import { adminApi, errorMessage } from "@/lib/api/client";
import type { AdminAsset, AssetKind, Paginated } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { LoadError } from "@/lib/cms/states";
import { useResource } from "@/lib/cms/useResource";
import { ASSET_KIND_LABEL, COPY } from "@/lib/copy";
import { formatBytes } from "@/lib/format";

/**
 * 사진·파일 고르기 창(미디어 라이브러리에서 고르거나 새로 올리기).
 * 이 파일의 props 는 여러 화면(블록 편집기·게시글 편집기·사이트 설정·SEO)이 함께 쓰는 계약이다. 바꾸지 않는다.
 */
export interface AssetPickerProps {
  open: boolean;
  onClose: () => void;
  onPick: (asset: AdminAsset) => void;
  /** 고를 수 있는 종류 제한. 생략하면 전체. */
  kind?: "image" | "document";
  title?: string;
}

const noop = () => () => {};

export function AssetPicker({ open, onClose, onPick, kind, title }: AssetPickerProps) {
  const inBrowser = useSyncExternalStore(noop, () => true, () => false);
  if (!inBrowser) return null;
  // 폼·레이블 안에서 열어도 바깥 폼이 제출되지 않도록 body 에 그린다.
  return createPortal(
    <Dialog open={open} onClose={onClose} guard={false} title={title ?? (kind === "image" ? "사진 고르기" : kind === "document" ? "문서 고르기" : "사진·파일 고르기")} wide>
      <PickerBody kind={kind} onClose={onClose} onPick={onPick} />
    </Dialog>,
    document.body,
  );
}

function PickerBody({ kind, onClose, onPick }: Pick<AssetPickerProps, "kind" | "onClose" | "onPick">) {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<AssetKind | "">("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<AdminAsset | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const effectiveKind = kind ?? filter;

  const list = useResource(
    () => adminApi.get<Paginated<AdminAsset>>("/media", { q, kind: effectiveKind, page, page_size: 20 }),
    JSON.stringify([q, effectiveKind, page]),
  );

  const search = useCallback((value: string) => {
    setQ(value);
    setPage(1);
  }, []);

  const uploaded = (asset: AdminAsset) => {
    if (kind && asset.kind !== kind) {
      setNotice(`‘${asset.filename}’ 파일은 올렸지만 ${ASSET_KIND_LABEL[kind]}이(가) 아니라서 여기서는 고를 수 없습니다.`);
    } else {
      setNotice(null);
      setSelected(asset);
    }
    setQ("");
    setPage(1);
    list.reload();
  };

  const assets = list.data?.results ?? [];

  return (
    <div className="flex flex-col gap-4">
      <UploadZone kind={kind} onUploaded={uploaded} inputRef={input} compact />
      {notice ? <p role="status" className="rounded-lg border border-warn/40 bg-warn/10 px-3 py-2 text-sm">{notice}</p> : null}
      <MediaFilters
        q={q}
        onSearch={search}
        kind={filter}
        onKind={
          kind
            ? undefined
            : (value) => {
                setFilter(value);
                setPage(1);
              }
        }
      />
      {list.error ? (
        <LoadError error={list.error} onRetry={list.reload} />
      ) : !list.data ? (
        <Spinner />
      ) : assets.length === 0 ? (
        <EmptyState
          title={q ? COPY.empty.search : COPY.empty.media}
          action={
            <Button variant="primary" onClick={() => input.current?.click()}>
              파일 올리기
            </Button>
          }
        />
      ) : (
        <div aria-busy={list.loading}>
          <AssetGrid
            assets={assets}
            selectedId={selected?.id ?? null}
            onSelect={(asset) => {
              setSelected(asset);
              setNotice(null);
            }}
          />
          <Pagination page={list.data.page} totalPages={list.data.total_pages} onChange={setPage} />
        </div>
      )}
      <SelectedBar
        key={selected?.id ?? "none"}
        asset={selected}
        onCancel={onClose}
        onConfirm={(asset) => {
          onPick(asset);
          onClose();
        }}
      />
    </div>
  );
}

/** 창 아래에 붙어 있는 선택 결과 + 대체 텍스트 입력. */
function SelectedBar({ asset, onCancel, onConfirm }: { asset: AdminAsset | null; onCancel: () => void; onConfirm: (asset: AdminAsset) => void }) {
  const { me } = useSession();
  const [alt, setAlt] = useState(asset?.alt ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const hintId = useId();
  const canEdit = !!asset && (hasCap(me, "media.manage") || asset.created_by?.id === me.id);

  const confirm = async () => {
    if (!asset) return;
    if (asset.kind !== "image" || !canEdit || alt.trim() === asset.alt) {
      onConfirm(asset);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const saved = await adminApi.patch<AdminAsset>(`/media/${asset.id}`, { alt_text: alt.trim() });
      onConfirm(saved);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="sticky -bottom-4 z-10 -mx-5 -mb-4 flex flex-col gap-3 border-t border-line bg-surface px-5 py-3">
      {asset ? (
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-3">
            <AssetThumb asset={asset} className="size-14 shrink-0 rounded-lg" />
            <p className="min-w-0 text-sm">
              <span className="line-clamp-1 font-semibold break-all">{asset.filename}</span>
              <span className="text-muted">{formatBytes(asset.size)} 선택함</span>
            </p>
          </div>
          {asset.kind === "image" ? (
            <div id={hintId}>
              <TextField
                label="대체 텍스트(사진 설명)"
                value={alt}
                maxLength={255}
                disabled={!canEdit}
                onChange={(event) => setAlt(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") event.preventDefault();
                }}
                hint={canEdit ? "사진을 볼 수 없는 방문자에게 읽어 줍니다." : "다른 사람이 올린 사진의 설명은 바꿀 수 없습니다."}
              />
            </div>
          ) : null}
          {asset.visibility === "private" ? <p className="text-sm text-warn">{COPY.privateAssetWarning}</p> : null}
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
        </div>
      ) : (
        <p className="text-sm text-muted">위에서 파일을 눌러 고르거나 새로 올려 주세요.</p>
      )}
      <div className="flex justify-end gap-2">
        <Button onClick={onCancel}>취소</Button>
        <Button variant="primary" disabled={!asset} busy={busy} onClick={() => void confirm()}>
          {asset?.kind === "image" ? "이 사진 고르기" : "이 파일 고르기"}
        </Button>
      </div>
    </div>
  );
}

/** 폼 안에서 에셋 하나를 고르고 지우는 필드(썸네일 + "고르기"/"지우기"). */
export interface AssetFieldProps {
  label: string;
  asset: AdminAsset | null | undefined;
  onChange: (asset: AdminAsset | null) => void;
  kind?: "image" | "document";
  hint?: string;
}

export function AssetField({ label, asset, onChange, kind, hint }: AssetFieldProps) {
  const [open, setOpen] = useState(false);
  const labelId = useId();

  return (
    <div className="flex flex-col gap-1.5" role="group" aria-labelledby={labelId}>
      <span id={labelId} className="text-sm font-semibold text-ink">{label}</span>
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-line bg-surface p-3">
        {asset ? (
          <>
            <AssetThumb asset={asset} contain className="h-20 w-24 shrink-0 rounded-md" />
            <span className="min-w-0 flex-[1_1_8rem] text-sm">
              <span className="line-clamp-2 font-semibold break-all">{asset.filename}</span>
              <span className="text-muted">{formatBytes(asset.size)}</span>
              {asset.visibility === "private" ? <span className="block text-warn">{COPY.privateAssetWarning}</span> : null}
            </span>
          </>
        ) : (
          <span className="flex-[1_1_8rem] text-muted">고른 파일이 없습니다.</span>
        )}
        <span className="flex gap-2">
          <Button size="sm" onClick={() => setOpen(true)} aria-label={`${label} ${asset ? "바꾸기" : "고르기"}`}>
            {asset ? "바꾸기" : "고르기"}
          </Button>
          {asset ? (
            <Button size="sm" variant="ghost" onClick={() => onChange(null)} aria-label={`${label} 지우기`}>
              지우기
            </Button>
          ) : null}
        </span>
      </div>
      {hint ? <p className="text-sm text-muted">{hint}</p> : null}
      <AssetPicker open={open} onClose={() => setOpen(false)} onPick={onChange} kind={kind} title={`${label} 고르기`} />
    </div>
  );
}
