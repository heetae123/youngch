"use client";

import clsx from "clsx";
import { CheckCircle2, CircleAlert, Upload } from "lucide-react";
import { useRef, useState } from "react";
import type { DragEvent, Ref } from "react";

import { Button } from "@/components/ui/Button";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import type { AdminAsset } from "@/lib/api/types";
import { useSession } from "@/lib/cms/session";
import { formatBytes } from "@/lib/format";

interface Item {
  key: number;
  name: string;
  size: number;
  state: "waiting" | "uploading" | "done" | "failed";
  message?: string;
}

const STATE_TEXT: Record<Item["state"], string> = {
  waiting: "차례를 기다리는 중",
  uploading: "올리는 중…",
  done: "올렸습니다",
  failed: "올리지 못했습니다",
};

/** 서버의 파일 검증 문구를 그대로 쓴다(필드 이름은 빼고). */
function uploadError(error: unknown): string {
  if (error instanceof ApiError) {
    const fields = Object.values(error.fields ?? {}).flat().filter((value) => typeof value === "string");
    if (fields.length) return fields.join(" ");
    if (error.status === 413) return "파일이 너무 큽니다.";
  }
  return errorMessage(error);
}

interface Props {
  onUploaded: (asset: AdminAsset) => void;
  kind?: "image" | "document";
  /** 빈 상태의 "파일 올리기" 버튼에서 파일 창을 열 때 쓴다. */
  inputRef?: Ref<HTMLInputElement>;
  compact?: boolean;
}

export function UploadZone({ onUploaded, kind, inputRef, compact }: Props) {
  const [items, setItems] = useState<Item[]>([]);
  const [over, setOver] = useState(false);
  // 올릴 수 있는 확장자와 용량은 서버가 정한다(GET /admin/config).
  const { upload } = useSession().config;
  const extensions = kind ? upload.extensions[kind] : Object.values(upload.extensions).flat();
  const accept = extensions.map((extension) => `.${extension}`).join(",");
  const nextKey = useRef(1);
  // 여러 번 나눠 고른 파일도 한 번에 하나씩 올린다.
  const queue = useRef<Promise<void>>(Promise.resolve());

  const update = (key: number, patch: Partial<Item>) => setItems((list) => list.map((item) => (item.key === key ? { ...item, ...patch } : item)));

  const add = (files: FileList | null) => {
    if (!files?.length) return;
    const batch = Array.from(files).map((file) => ({ file, key: nextKey.current++ }));
    setItems((list) => [...list.filter((item) => item.state !== "done"), ...batch.map(({ file, key }) => ({ key, name: file.name, size: file.size, state: "waiting" as const }))]);
    for (const { file, key } of batch) {
      queue.current = queue.current.then(async () => {
        update(key, { state: "uploading" });
        const form = new FormData();
        form.append("file", file);
        try {
          const asset = await adminApi.upload<AdminAsset>("/media", form);
          update(key, { state: "done" });
          onUploaded(asset);
        } catch (error) {
          update(key, { state: "failed", message: uploadError(error) });
        }
      });
    }
  };

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    add(event.dataTransfer.files);
  };

  return (
    <div className="flex flex-col gap-2">
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={clsx(
          "flex flex-col items-center gap-2 rounded-xl border-2 border-dashed px-4 text-center",
          compact ? "py-3" : "py-6",
          over ? "border-primary bg-primary/10" : "border-line bg-paper",
        )}
      >
        <label className="tap inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg bg-primary px-4 font-semibold text-white hover:bg-primary-strong has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-primary">
          <Upload className="size-5" aria-hidden />
          {kind === "image" ? "컴퓨터에서 사진 올리기" : "컴퓨터에서 파일 올리기"}
          <input
            ref={inputRef}
            type="file"
            multiple
            accept={accept}
            className="sr-only"
            onChange={(event) => {
              add(event.target.files);
              event.target.value = "";
            }}
          />
        </label>
        <p className="text-sm text-muted">또는 여기로 끌어다 놓으세요 · 여러 개도 됩니다 · 한 파일 {formatBytes(upload.max_bytes).replace(".0", "")}까지</p>
      </div>
      {items.length > 0 ? (
        <>
          <ul className="flex flex-col gap-1" aria-live="polite">
            {items.map((item) => (
              <li key={item.key} className={clsx("flex items-start gap-2 rounded-lg border px-3 py-2 text-sm", item.state === "failed" ? "border-danger/40 bg-danger/5" : "border-line bg-surface")}>
                {item.state === "done" ? (
                  <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-success" aria-hidden />
                ) : item.state === "failed" ? (
                  <CircleAlert className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden />
                ) : (
                  <span className="mt-0.5 size-5 shrink-0 animate-spin rounded-full border-2 border-primary border-t-transparent" aria-hidden />
                )}
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{item.name}</span>
                  <span className={item.state === "failed" ? "text-danger" : "text-muted"}>
                    {STATE_TEXT[item.state]} · {formatBytes(item.size)}
                    {item.message ? ` — ${item.message}` : ""}
                  </span>
                </span>
              </li>
            ))}
          </ul>
          {items.every((item) => item.state === "done" || item.state === "failed") ? (
            <Button size="sm" variant="ghost" className="self-end" onClick={() => setItems([])}>
              올린 목록 지우기
            </Button>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
