"use client";

import clsx from "clsx";
import { Check } from "lucide-react";

import { Badge } from "@/components/ui/Badge";
import type { AdminAsset } from "@/lib/api/types";
import { formatBytes } from "@/lib/format";

import { AssetThumb } from "./AssetThumb";

interface Props {
  assets: AdminAsset[];
  selectedId?: string | null;
  onSelect: (asset: AdminAsset) => void;
}

export function AssetGrid({ assets, selectedId, onSelect }: Props) {
  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5">
      {assets.map((asset) => {
        const selected = asset.id === selectedId;
        return (
          <li key={asset.id} className="min-w-0">
            <button
              type="button"
              onClick={() => onSelect(asset)}
              aria-pressed={selectedId === undefined ? undefined : selected}
              className={clsx("relative flex h-full w-full flex-col overflow-hidden rounded-xl border bg-surface text-left hover:border-primary", selected ? "border-primary ring-3 ring-primary/40" : "border-line")}
            >
              <AssetThumb asset={asset} className="aspect-[4/3] w-full" />
              {selected ? (
                <span className="absolute right-2 top-2 rounded-full bg-primary p-1 text-white">
                  <Check className="size-4" aria-hidden />
                </span>
              ) : null}
              <span className="flex flex-col gap-1 px-2 py-2">
                <span className="line-clamp-2 text-sm font-semibold leading-snug">{asset.filename}</span>
                <span className="flex flex-wrap items-center gap-1 text-xs text-muted">
                  {formatBytes(asset.size)}
                  {asset.visibility === "private" ? <Badge tone="warn">관리자만</Badge> : null}
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
