"use client";

import { CheckCircle2, CircleAlert, X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import { friendlyError } from "@/lib/cms/errors";

interface ToastItem {
  id: number;
  tone: "success" | "error";
  text: string;
}

interface ToastApi {
  success: (text: string) => void;
  error: (error: unknown) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(1);
  const region = useRef<HTMLDivElement>(null);

  // 대화상자(<dialog>)는 최상위 레이어에 뜬다. 알림이 그 뒤에 가려지지 않도록 popover 로 다시 올린다.
  useEffect(() => {
    const node = region.current;
    if (!node || typeof node.showPopover !== "function") return;
    if (node.matches(":popover-open")) node.hidePopover();
    if (items.length > 0) node.showPopover();
  }, [items]);

  const dismiss = useCallback((id: number) => setItems((current) => current.filter((item) => item.id !== id)), []);
  const push = useCallback(
    (tone: ToastItem["tone"], text: string) => {
      const id = nextId.current++;
      setItems((current) => [...current.slice(-3), { id, tone, text }]);
      // 오류는 읽을 시간을 더 준다.
      window.setTimeout(() => dismiss(id), tone === "error" ? 9000 : 4000);
    },
    [dismiss],
  );

  const api = useMemo<ToastApi>(
    () => ({
      success: (text) => push("success", text),
      error: (error) => push("error", typeof error === "string" ? error : friendlyError(error)),
    }),
    [push],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        ref={region}
        popover="manual"
        className="pointer-events-none fixed inset-x-0 bottom-4 top-auto z-[100] m-0 flex w-full max-w-none flex-col items-center gap-2 overflow-visible border-0 bg-transparent px-4 py-0"
        aria-live="polite"
      >
        {items.map((item) => (
          <div
            key={item.id}
            role={item.tone === "error" ? "alert" : "status"}
            className={`pointer-events-auto flex w-full max-w-md items-start gap-3 rounded-xl border px-4 py-3 text-base shadow-lg ${
              item.tone === "error" ? "border-danger/40 bg-white text-danger" : "border-success/40 bg-white text-ink"
            }`}
          >
            {item.tone === "error" ? <CircleAlert className="mt-1 size-5 shrink-0" aria-hidden /> : <CheckCircle2 className="mt-1 size-5 shrink-0 text-success" aria-hidden />}
            <p className="flex-1">{item.text}</p>
            <button type="button" aria-label="알림 닫기" onClick={() => dismiss(item.id)} className="tap -m-2 inline-flex items-center justify-center text-muted">
              <X className="size-4" aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) throw new Error("ToastProvider 안에서만 쓸 수 있습니다.");
  return api;
}
