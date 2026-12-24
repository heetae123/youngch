"use client";

import { useState } from "react";

import { AssetField } from "@/components/cms/AssetPicker";
import { adminApi } from "@/lib/api/client";
import type { AdminAsset } from "@/lib/api/types";
import { useResource } from "@/lib/cms/useResource";

/** 설정에는 파일 id 만 저장되므로, 미리보기를 위해 파일 정보를 불러온다. */
export function AssetIdField({ label, id, onChange, hint, error }: { label: string; id: string | null; onChange: (id: string | null) => void; hint: string; error?: string }) {
  const [picked, setPicked] = useState<AdminAsset | null>(null);
  const loaded = useResource(() => (id && picked?.id !== id ? adminApi.get<AdminAsset>(`/media/${id}`) : Promise.resolve(null)), id ?? "");
  const asset = !id ? null : picked?.id === id ? picked : loaded.data?.id === id ? loaded.data : null;

  return (
    <div className="flex flex-col gap-1">
      {id && !asset && loaded.error ? (
        <p role="alert" className="text-sm text-warn">
          지정된 파일을 찾을 수 없습니다. 다른 사진을 골라 주세요.
        </p>
      ) : null}
      <AssetField
        label={label}
        kind="image"
        asset={asset}
        hint={hint}
        onChange={(next) => {
          setPicked(next);
          onChange(next?.id ?? null);
        }}
      />
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}
