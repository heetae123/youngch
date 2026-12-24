"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Feedback";
import { TextField } from "@/components/ui/Field";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import type { Me } from "@/lib/api/types";
import { COPY } from "@/lib/copy";

/** 로그인 뒤 갈 곳. 같은 사이트의 /cms 아래 주소만 허용한다(열린 리디렉션 방지). */
function safeNext(next: string | null): string {
  if (!next) return "/cms";
  const url = new URL(next, window.location.origin);
  const inside = url.pathname === "/cms" || url.pathname.startsWith("/cms/");
  if (!next.startsWith("/cms") || url.origin !== window.location.origin || !inside || url.pathname === "/cms/login") return "/cms";
  return url.pathname + url.search + url.hash;
}

function loginError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "invalid_credentials") return "아이디 또는 비밀번호가 올바르지 않습니다.";
    if (error.status === 429) return `시도가 너무 많습니다. ${error.retryAfter ?? 60}초 뒤에 다시 해 주세요.`;
  }
  return errorMessage(error);
}

export function LoginForm() {
  const router = useRouter();
  const next = useSearchParams().get("next");
  const [checking, setChecking] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    adminApi.get<Me>("/auth/me").then(
      () => {
        if (!cancelled) router.replace(safeNext(next));
      },
      () => {
        if (!cancelled) setChecking(false);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [router, next]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("아이디와 비밀번호를 모두 입력해 주세요.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await adminApi.post<Me>("/auth/login", { username: username.trim(), password });
      router.replace(safeNext(next));
    } catch (caught) {
      setError(loginError(caught));
      setBusy(false);
    }
  };

  if (checking) return <Spinner label="로그인 상태를 확인하는 중입니다…" />;

  return (
    <main className="flex min-h-screen items-center justify-center bg-paper p-4 font-sans">
      <div className="w-full max-w-sm rounded-xl border border-line bg-surface p-6 shadow-sm">
        <h1 className="font-sans text-2xl font-bold text-primary">{COPY.siteName} 관리</h1>
        <p className="mt-1 text-muted">홈페이지를 관리하는 분만 로그인할 수 있습니다.</p>
        <form onSubmit={(event) => void submit(event)} className="mt-6 flex flex-col gap-4" noValidate>
          <TextField label="아이디" name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} value={username} onChange={(event) => setUsername(event.target.value)} autoFocus />
          <TextField label="비밀번호" name="password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} />
          {error ? (
            <p role="alert" className="rounded-lg border border-danger/30 bg-danger/5 px-3 py-2 text-danger">
              {error}
            </p>
          ) : null}
          <Button type="submit" variant="primary" busy={busy}>
            로그인
          </Button>
        </form>
        <p className="mt-4 text-sm text-muted">비밀번호를 잊으셨다면 시스템 관리자에게 알려 주세요.</p>
        <Link href="/" className="tap mt-1 inline-flex items-center text-sm font-medium text-primary underline">
          홈페이지로 가기
        </Link>
      </div>
    </main>
  );
}
