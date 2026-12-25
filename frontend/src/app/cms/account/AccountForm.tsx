"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Feedback";
import { TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import { useSession } from "@/lib/cms/session";
import { useLeaveGuard } from "@/lib/cms/useLeaveGuard";

type Errors = Partial<Record<"old_password" | "new_password" | "confirm", string>>;

const EMPTY = { old_password: "", new_password: "", confirm: "" };

export function AccountForm() {
  const { me, config, refresh } = useSession();
  const minLength = config.password_min_length;
  const toast = useToast();
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  useLeaveGuard(Object.values(form).some(Boolean));

  const set = (name: keyof typeof EMPTY) => (event: { target: { value: string } }) => {
    setForm((current) => ({ ...current, [name]: event.target.value }));
    setErrors((current) => ({ ...current, [name]: undefined }));
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const next: Errors = {};
    if (!form.old_password) next.old_password = "지금 쓰는 비밀번호를 입력해 주세요.";
    if (form.new_password.length < minLength) next.new_password = `새 비밀번호는 ${minLength}자 이상이어야 합니다.`;
    if (form.confirm !== form.new_password) next.confirm = "새 비밀번호와 똑같이 입력해 주세요.";
    setErrors(next);
    if (Object.keys(next).length) return;
    setBusy(true);
    try {
      await adminApi.post("/auth/password", { old_password: form.old_password, new_password: form.new_password });
      setForm(EMPTY);
      toast.success("비밀번호를 바꿨습니다.");
      await refresh();
    } catch (error) {
      if (error instanceof ApiError && error.fields) {
        const fields = error.fields;
        const text = (name: string) => (Array.isArray(fields[name]) ? (fields[name] as string[]).join(" ") : undefined);
        setErrors({ old_password: text("old_password"), new_password: text("new_password") });
      }
      toast.error(error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl">
      <CmsPageHeader title="내 계정" description="내 정보를 확인하고 비밀번호를 바꿉니다." />
      <div className="flex flex-col gap-6">
        <Card title="내 정보">
          <dl className="grid gap-x-6 gap-y-2 grid-cols-[5rem_1fr] sm:grid-cols-[8rem_1fr]">
            <dt className="text-muted">이름</dt>
            <dd className="font-semibold">{me.display_name || me.username}</dd>
            <dt className="text-muted">아이디</dt>
            <dd>{me.username}</dd>
            <dt className="text-muted">이메일</dt>
            <dd>{me.email || "등록되지 않음"}</dd>
            <dt className="text-muted">역할</dt>
            <dd>{me.roles.map((role) => role.name).join(" · ") || (me.is_superuser ? "최고 관리자" : "역할 없음")}</dd>
          </dl>
          <p className="mt-3 text-sm text-muted">이름이나 역할을 바꾸려면 시스템 관리자에게 알려 주세요.</p>
        </Card>
        <Card title="비밀번호 바꾸기">
          <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
            {/* 비밀번호 관리 도구가 어느 계정인지 알 수 있게 */}
            <input type="text" name="username" autoComplete="username" value={me.username} readOnly hidden />
            <TextField label="지금 비밀번호" type="password" autoComplete="current-password" value={form.old_password} onChange={set("old_password")} error={errors.old_password} />
            <TextField label="새 비밀번호" type="password" autoComplete="new-password" value={form.new_password} onChange={set("new_password")} error={errors.new_password} hint={`${minLength}자 이상. 숫자만으로 만들거나 흔한 비밀번호는 쓸 수 없습니다.`} />
            <TextField label="새 비밀번호 한 번 더" type="password" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} error={errors.confirm} />
            <Button type="submit" variant="primary" busy={busy} className="self-start">
              비밀번호 바꾸기
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
