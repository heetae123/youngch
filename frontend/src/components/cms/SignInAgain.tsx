"use client";

import Link from "next/link";
import { useState } from "react";
import type { FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import type { Me } from "@/lib/api/types";
import { signIn, signInError } from "@/lib/cms/login";

interface Props {
  me: Me;
  open: boolean;
  onClose: () => void;
  onDone: () => void;
}

/** 로그인이 끊겼을 때 그 자리에서 다시 로그인한다. 화면을 옮기지 않으므로 쓰던 내용이 그대로 남는다. */
export function SignInAgain({ me, open, onClose, onDone }: Props) {
  const toast = useToast();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!password) {
      setError("비밀번호를 입력해 주세요.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await signIn(me.username, password);
      setPassword("");
      toast.success("다시 로그인했습니다. 하던 일을 이어서 해 주세요.");
      onDone();
    } catch (caught) {
      setError(signInError(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} title="다시 로그인해 주세요" onClose={onClose} guard={false}>
      <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
        <p>
          로그인이 끊겼습니다. 쓰던 내용은 이 화면에 그대로 있으니, 로그인한 뒤 <b>한 번 더 저장</b>해 주세요.
        </p>
        <p>
          <span className="text-muted">아이디</span> <b>{me.username}</b>
        </p>
        {/* 비밀번호 관리자가 어느 계정인지 알 수 있게 한다. */}
        <input type="text" name="username" autoComplete="username" value={me.username} readOnly hidden />
        <TextField label="비밀번호" name="password" type="password" autoComplete="current-password" value={password} error={error ?? undefined} onChange={(event) => setPassword(event.target.value)} autoFocus />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link href="/cms/login" className="tap inline-flex items-center text-sm font-medium text-primary underline">
            다른 계정으로 로그인
          </Link>
          <Button type="submit" variant="primary" busy={busy}>
            로그인
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
