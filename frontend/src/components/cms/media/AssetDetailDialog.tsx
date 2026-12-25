"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button, buttonClass } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { Spinner } from "@/components/ui/Feedback";
import { SelectField, TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminAsset, AssetUsage } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { LoadError } from "@/lib/cms/states";
import { useResource } from "@/lib/cms/useResource";
import { ASSET_KIND_LABEL, ASSET_USAGE_LABEL, ASSET_VISIBILITY_LABEL, COPY } from "@/lib/copy";
import { formatBytes, formatDateTime } from "@/lib/format";

import { AssetThumb } from "./AssetThumb";

interface Props {
  assetId: string | null;
  onClose: () => void;
  onChanged: () => void;
  onDeleted: () => void;
}

export function AssetDetailDialog({ assetId, onClose, onChanged, onDeleted }: Props) {
  // 저장하지 않은 설명이 있으면 닫기 전에 확인한다. 저장했는지까지 아는 이 확인만 쓰고, Dialog 의 공통 확인은 끈다.
  const [dirty, setDirty] = useState(false);
  const close = () => {
    if (dirty && !window.confirm(COPY.unsavedLeave)) return false;
    setDirty(false);
    onClose();
    return true;
  };
  return (
    <Dialog open={!!assetId} title="파일 정보" onClose={close} guard={false} wide>
      {assetId ? <Detail key={assetId} id={assetId} onDirty={setDirty} onChanged={onChanged} onDeleted={() => { setDirty(false); onDeleted(); }} /> : null}
    </Dialog>
  );
}

function Detail({ id, onDirty, onChanged, onDeleted }: { id: string; onDirty: (dirty: boolean) => void; onChanged: () => void; onDeleted: () => void }) {
  const { data, error, reload, setData } = useResource(() => adminApi.get<AdminAsset>(`/media/${id}`), id);
  if (error) return <LoadError error={error} onRetry={reload} />;
  if (!data) return <Spinner />;
  return (
    <Loaded
      asset={data}
      onDirty={onDirty}
      onSaved={(saved) => {
        setData({ ...saved, usage: data.usage });
        onChanged();
      }}
      onDeleted={onDeleted}
      onUsage={setData}
    />
  );
}

interface LoadedProps {
  asset: AdminAsset;
  onDirty: (dirty: boolean) => void;
  onSaved: (asset: AdminAsset) => void;
  onDeleted: () => void;
  onUsage: (asset: AdminAsset) => void;
}

function Loaded({ asset, onDirty, onSaved, onDeleted, onUsage }: LoadedProps) {
  const { me } = useSession();
  const toast = useToast();
  const [alt, setAlt] = useState(asset.alt);
  const [visibility, setVisibility] = useState(asset.visibility);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const canEdit = hasCap(me, "media.manage") || asset.created_by?.id === me.id;
  const dirty = alt !== asset.alt || visibility !== asset.visibility;
  const usage = asset.usage ?? [];

  const change = (nextAlt: string, nextVisibility: AdminAsset["visibility"]) => {
    setAlt(nextAlt);
    setVisibility(nextVisibility);
    onDirty(nextAlt !== asset.alt || nextVisibility !== asset.visibility);
  };

  const save = async () => {
    setBusy(true);
    try {
      const saved = await adminApi.patch<AdminAsset>(`/media/${asset.id}`, { alt_text: alt.trim(), visibility });
      setAlt(saved.alt);
      onDirty(false);
      onSaved(saved);
      toast.success(COPY.saved);
    } catch (error) {
      toast.error(error);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await adminApi.delete(`/media/${asset.id}`);
      toast.success("파일을 지웠습니다.");
      onDeleted();
    } catch (error) {
      setConfirming(false);
      if (error instanceof ApiError && error.code === "in_use") {
        setBlocked(true);
        try {
          onUsage(await adminApi.get<AdminAsset>(`/media/${asset.id}`));
        } catch {
          /* 사용처를 다시 못 읽어도 안내는 남는다 */
        }
      } else {
        toast.error(error);
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-5 md:grid-cols-2">
      <div className="flex flex-col gap-3">
        <AssetThumb asset={asset} contain className="h-52 w-full rounded-lg md:h-64" />
        <p className="font-semibold">{asset.filename}</p>
        <dl className="grid grid-cols-[6rem_1fr] gap-x-3 gap-y-1 text-sm">
          <dt className="text-muted">종류</dt>
          <dd>{ASSET_KIND_LABEL[asset.kind]}</dd>
          <dt className="text-muted">크기</dt>
          <dd>{formatBytes(asset.size)}</dd>
          {asset.width && asset.height ? (
            <>
              <dt className="text-muted">가로×세로</dt>
              <dd>
                {asset.width}×{asset.height}
              </dd>
            </>
          ) : null}
          <dt className="text-muted">올린 사람</dt>
          <dd>{asset.created_by?.name ?? "알 수 없음"}</dd>
          <dt className="text-muted">올린 날</dt>
          <dd>{formatDateTime(asset.created_at)}</dd>
        </dl>
        <a href={asset.admin_url} download={asset.filename} className={buttonClass("secondary")}>
          <Download className="size-5" aria-hidden /> 원본 내려받기
        </a>
      </div>

      <div className="flex min-w-0 flex-col gap-4">
        {asset.kind === "image" ? (
          <TextField label="대체 텍스트(사진 설명)" value={alt} maxLength={255} disabled={!canEdit} hint={COPY.altHint} onChange={(event) => change(event.target.value, visibility)} />
        ) : null}
        <SelectField label="공개 범위" value={visibility} disabled={!canEdit} onChange={(event) => change(alt, event.target.value as AdminAsset["visibility"])}>
          <option value="public">{ASSET_VISIBILITY_LABEL.public}</option>
          <option value="private">{ASSET_VISIBILITY_LABEL.private}</option>
        </SelectField>
        {canEdit ? (
          <Button variant="primary" busy={busy && !confirming} disabled={!dirty} onClick={() => void save()}>
            바꾼 내용 저장
          </Button>
        ) : (
          <p className="text-sm text-muted">다른 사람이 올린 파일은 보기만 할 수 있습니다.</p>
        )}

        <section aria-labelledby="asset-usage" className="flex flex-col gap-2 border-t border-line pt-3">
          <h3 id="asset-usage" className="font-sans font-bold">이 파일을 쓰는 곳</h3>
          {blocked ? (
            <p role="alert" className="rounded-lg border border-danger/30 bg-danger/5 px-3 py-2 text-danger">
              이 파일은 아래 글·페이지에서 쓰고 있어 지울 수 없습니다. 먼저 그곳에서 파일을 빼 주세요.
            </p>
          ) : null}
          {usage.length === 0 ? (
            <p className="text-muted">{asset.in_use ? "사용처를 확인할 수 없습니다." : "아직 아무 곳에서도 쓰지 않습니다."}</p>
          ) : (
            <ul className="flex flex-col gap-1">
              {usage.map((item) => (
                <UsageRow key={`${item.type}-${item.id}`} item={item} />
              ))}
            </ul>
          )}
          {usage.length > 0 ? <p className="text-sm text-muted">예전 버전에서만 쓰는 경우도 목록에 남습니다.</p> : null}
        </section>

        {canEdit ? (
          <Button variant="ghost" className="self-start !text-danger" onClick={() => setConfirming(true)}>
            이 파일 지우기
          </Button>
        ) : null}
      </div>

      <ConfirmDialog
        open={confirming}
        title="파일을 지울까요?"
        message={`‘${asset.filename}’ 파일을 지우면 사진·파일 목록에서 사라지고 다시 쓸 수 없습니다.`}
        confirmLabel="지우기"
        danger
        busy={busy}
        onClose={() => setConfirming(false)}
        onConfirm={() => void remove()}
      />
    </div>
  );
}

function UsageRow({ item }: { item: AssetUsage }) {
  const href = item.type === "page" ? `/cms/pages/${item.id}` : item.type === "post" ? `/cms/posts/${item.id}` : item.type === "site" ? "/cms/site" : null;
  const body = (
    <>
      <span className="text-sm text-muted">{ASSET_USAGE_LABEL[item.type]}</span>
      <span className="min-w-0 flex-1 font-semibold">{item.title}</span>
      <Badge tone={item.published ? "success" : "neutral"}>{item.published ? "게시됨" : "게시 안 됨"}</Badge>
    </>
  );
  const className = "tap flex items-center gap-2 rounded-lg border border-line px-3 py-1";
  return (
    <li>
      {href ? (
        <Link href={href} className={`${className} hover:bg-soft`}>
          {body}
        </Link>
      ) : (
        <span className={className}>{body}</span>
      )}
    </li>
  );
}
