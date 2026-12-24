"use client";

import { useId } from "react";

import { TextField } from "@/components/ui/Field";
import { WORSHIP_TYPES } from "@/lib/copy";
import { youtubeThumbnail } from "@/lib/format";

import { parseVideoId } from "./form";
import type { SermonForm } from "./form";

export function SermonFields({ value, onChange, disabled, error }: { value: SermonForm; onChange: (value: SermonForm) => void; disabled: boolean; error?: string }) {
  const listId = useId();
  const videoId = parseVideoId(value.video);
  const set = (patch: Partial<SermonForm>) => onChange({ ...value, ...patch });
  return (
    <div className="flex flex-col gap-4">
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
      <TextField
        label="영상 주소"
        value={value.video}
        disabled={disabled}
        inputMode="url"
        placeholder="https://www.youtube.com/watch?v=…"
        hint="YouTube 주소를 그대로 붙여 넣으세요. 영상 ID(11자리)만 넣어도 됩니다."
        error={!error && value.video.trim() && !videoId ? "YouTube 영상 주소를 확인해 주세요." : undefined}
        onChange={(event) => set({ video: event.target.value })}
      />
      {videoId ? (
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <img src={youtubeThumbnail(videoId)} alt="영상 미리보기 그림" className="aspect-video w-full max-w-60 rounded-lg border border-line bg-soft object-cover" />
          <div className="min-w-0">
            <p className="break-all text-sm text-muted">확인된 영상 ID: {videoId}</p>
            <a href={`https://www.youtube.com/watch?v=${videoId}`} target="_blank" rel="noreferrer" className="tap inline-flex items-center font-semibold text-primary underline">
              YouTube에서 영상 확인
            </a>
          </div>
        </div>
      ) : null}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="설교 날짜" type="date" value={value.preached_on} disabled={disabled} onChange={(event) => set({ preached_on: event.target.value })} />
        <TextField label="설교자" value={value.preacher} maxLength={80} disabled={disabled} onChange={(event) => set({ preacher: event.target.value })} />
        <TextField label="성경 본문" value={value.scripture} maxLength={120} disabled={disabled} placeholder="예: 요한복음 3:16-21" onChange={(event) => set({ scripture: event.target.value })} />
        <TextField label="예배 종류" value={value.worship_type} maxLength={60} disabled={disabled} list={listId} placeholder="고르거나 직접 쓰세요" onChange={(event) => set({ worship_type: event.target.value })} />
        <datalist id={listId}>
          {WORSHIP_TYPES.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
      </div>
    </div>
  );
}
