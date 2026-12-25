"use client";

import { X } from "lucide-react";
import { useEffect, useId, useRef } from "react";
import type { ReactNode } from "react";

import { COPY } from "@/lib/copy";

import { Button } from "./Button";

interface DialogProps {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
  /** 입력한 것이 있으면 바깥 누르기·Esc·X 로 닫기 전에 묻는다. 찾기 칸만 있는 창은 false. */
  guard?: boolean;
}

/**
 * 네이티브 <dialog>: 포커스 가두기·Esc 닫기·배경 비활성화를 브라우저가 처리한다.
 * footer 의 '취소' 는 일부러 누른 것이므로 묻지 않는다.
 */
export function Dialog({ open, title, onClose, children, footer, wide, guard = true }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const wanted = useRef(open);
  const typed = useRef(false);
  const pressedOutside = useRef(false);
  const titleId = useId();

  const mayClose = () => !guard || !typed.current || window.confirm(COPY.unsavedClose);

  useEffect(() => {
    wanted.current = open;
    typed.current = false;
  }, [open]);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (open && !node.open) node.showModal();
    if (!open && node.open) node.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={open ? titleId : undefined}
      // 안쪽에 겹쳐 연 대화상자의 이벤트도 여기까지 올라오므로 모두 이 창의 것인지 확인한다.
      onInput={(event) => {
        if ((event.target as Element).closest("dialog") === ref.current) typed.current = true;
      }}
      onCancel={(event) => {
        if (event.target !== ref.current) return;
        event.preventDefault();
        if (mayClose()) onClose();
      }}
      onClose={(event) => {
        // Esc 를 이어서 누르면 브라우저가 onCancel 없이 바로 닫는다. 부모가 닫은 경우(wanted=false)는 할 일이 없다.
        const node = ref.current;
        if (!node || event.target !== node || !wanted.current) return;
        if (mayClose()) onClose();
        window.setTimeout(() => {
          if (wanted.current && node.isConnected && !node.open) node.showModal();
        }, 50);
      }}
      onPointerDown={(event) => {
        pressedOutside.current = event.target === ref.current;
      }}
      onClick={(event) => {
        // 안에서 글자를 끌어 선택하다 바깥에서 손을 떼도 click 이 온다. 바깥에서 누르기 시작했을 때만 닫는다.
        if (event.target === ref.current && pressedOutside.current && mayClose()) onClose();
      }}
      className={`m-auto w-[calc(100%-2rem)] rounded-xl border border-line bg-surface p-0 text-ink shadow-2xl backdrop:bg-black/50 ${wide ? "max-w-4xl" : "max-w-lg"}`}
    >
      {open ? (
        <div className="flex max-h-[85vh] flex-col">
          <header className="flex items-center justify-between gap-4 border-b border-line px-5 py-3">
            <h2 id={titleId} className="font-sans text-lg font-bold">{title}</h2>
            <button
              type="button"
              onClick={() => {
                if (mayClose()) onClose();
              }}
              aria-label="닫기"
              className="tap inline-flex items-center justify-center rounded-lg text-muted hover:bg-soft"
            >
              <X className="size-5" aria-hidden />
            </button>
          </header>
          <div className="overflow-y-auto px-5 py-4">{children}</div>
          {footer ? <footer className="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer> : null}
        </div>
      ) : null}
    </dialog>
  );
}

interface ConfirmProps {
  open: boolean;
  title: string;
  message: ReactNode;
  confirmLabel: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onClose: () => void;
}

export function ConfirmDialog({ open, title, message, confirmLabel, danger, busy, onConfirm, onClose }: ConfirmProps) {
  return (
    <Dialog
      open={open}
      title={title}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button variant={danger ? "danger" : "primary"} busy={busy} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="text-base leading-relaxed">{message}</div>
    </Dialog>
  );
}
