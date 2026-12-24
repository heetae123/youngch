"use client";

import { Search } from "lucide-react";
import { useEffect, useState } from "react";

import { ASSET_KIND_LABEL } from "@/lib/copy";
import type { AssetKind } from "@/lib/api/types";

const CONTROL = "min-h-11 rounded-lg border border-line bg-surface px-3 text-base";

interface Props {
  q: string;
  onSearch: (q: string) => void;
  kind: AssetKind | "";
  /** 생략하면 종류 선택을 숨긴다(종류가 이미 정해진 고르기 창). */
  onKind?: (kind: AssetKind | "") => void;
}

/** 검색어는 입력을 잠깐 멈추면 반영한다. */
export function MediaFilters({ q, onSearch, kind, onKind }: Props) {
  const [text, setText] = useState(q);

  useEffect(() => {
    if (text.trim() === q) return;
    const timer = window.setTimeout(() => onSearch(text.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [text, q, onSearch]);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <label className="relative min-w-0 flex-[1_1_14rem]">
        <span className="sr-only">파일 이름이나 설명으로 찾기</span>
        <Search className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-muted" aria-hidden />
        <input
          type="search"
          value={text}
          maxLength={100}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              onSearch(text.trim());
            }
          }}
          placeholder="이름·설명으로 찾기"
          className={`${CONTROL} w-full pl-10`}
        />
      </label>
      {onKind ? (
        <label>
          <span className="sr-only">파일 종류</span>
          <select value={kind} onChange={(event) => onKind(event.target.value as AssetKind | "")} className={CONTROL}>
            <option value="">모든 종류</option>
            {Object.entries(ASSET_KIND_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      ) : null}
    </div>
  );
}
