"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { TextField } from "@/components/ui/Field";

interface Props {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  busy: boolean;
  date: string;
  onDate: (value: string) => void;
  restricted: boolean;
  missingVideo: boolean;
}

export function PublishDialog({ open, onClose, onConfirm, busy, date, onDate, restricted, missingVideo }: Props) {
  return (
    <Dialog
      open={open}
      title="게시할까요?"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button variant="primary" busy={busy} onClick={onConfirm}>
            게시
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <p>{restricted ? "제한 게시판이라 게시해도 방문자에게는 보이지 않습니다." : "게시하면 방문자에게 바로 보입니다."}</p>
        {missingVideo ? <p className="rounded-lg bg-warn/10 px-3 py-2 text-warn">영상 주소가 비어 있습니다. 영상 없이 게시됩니다.</p> : null}
        <DateChoice date={date} onDate={onDate} />
      </div>
    </Dialog>
  );
}

/** 고른 날짜가 있으면 펼쳐서 보여 준다(접힌 채로 몰래 적용되지 않게). 창을 열 때마다 새로 그린다. */
function DateChoice({ date, onDate }: { date: string; onDate: (value: string) => void }) {
  const [opened, setOpened] = useState(Boolean(date));
  return (
    <details open={opened || Boolean(date)} onToggle={(event) => setOpened(event.currentTarget.open)}>
      <summary className="tap flex cursor-pointer items-center font-semibold text-primary">게시 날짜 지정(선택)</summary>
      <TextField label="게시 날짜" type="date" value={date} onChange={(event) => onDate(event.target.value)} hint="지난 주보처럼 날짜를 맞출 때만 고릅니다. 비워 두면 그대로 둡니다(처음 게시는 지금)." />
    </details>
  );
}

export function publishedAt(date: string): string | undefined {
  return date ? `${date}T09:00:00+09:00` : undefined;
}
