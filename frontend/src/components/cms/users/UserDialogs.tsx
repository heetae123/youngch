"use client";

import { Copy } from "lucide-react";
import { useState } from "react";
import type { FormEvent } from "react";

import { fieldMessages, Note, plainError } from "@/components/cms/ops/shared";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { CheckField, TextField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminRole, AdminUser, Me } from "@/lib/api/types";
import { useSession } from "@/lib/cms/session";

import { PasswordInput } from "./PasswordInput";

/** 계정 작업에서 서버가 거절한 이유를 사람 말로. */
export function accountError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "last_admin") return "관리 권한을 가진 계정이 하나는 남아 있어야 합니다. 다른 계정에 시스템 관리자 역할을 먼저 준 뒤 다시 시도해 주세요.";
    if (error.status === 403) return "내가 가진 권한보다 큰 권한이 들어 있는 계정·역할은 바꿀 수 없습니다. 시스템 관리자에게 부탁해 주세요.";
  }
  return plainError(error);
}

const exceedsMine = (me: Me, role: AdminRole) => !me.is_superuser && role.capabilities.some((cap) => !me.capabilities.includes(cap));

function RolePicker({ roles, selected, onChange, disabled }: { roles: AdminRole[]; selected: string[]; onChange: (codes: string[]) => void; disabled?: boolean }) {
  const { me } = useSession();
  return (
    <fieldset className="flex flex-col gap-1">
      <legend className="mb-1 text-sm font-semibold">역할 (여러 개 고를 수 있습니다)</legend>
      {roles.map((role) => {
        const tooBig = exceedsMine(me, role);
        return (
          <CheckField
            key={role.id}
            label={role.name}
            hint={tooBig ? "내게 없는 권한이 포함되어 줄 수 없습니다." : role.description || "설명이 없습니다."}
            disabled={disabled || tooBig}
            checked={selected.includes(role.code)}
            onChange={(event) => onChange(event.target.checked ? [...selected, role.code] : selected.filter((code) => code !== role.code))}
          />
        );
      })}
    </fieldset>
  );
}

function FormError({ text }: { text?: string }) {
  return text ? (
    <p role="alert" className="rounded-lg border border-danger/40 bg-danger/5 px-3 py-2 text-danger">
      {text}
    </p>
  ) : null;
}

/**
 * 만들거나 재설정한 직후에만 볼 수 있는 임시 비밀번호. 창을 닫으면 다시 볼 수 없으므로 복사해서 전하게 한다.
 * "확인"이 아닌 길(바깥 클릭·Esc·X)로 닫을 때 아직 복사하지 않았으면 한 번 묻는다.
 */
function IssuedDialog({ title, username, password, onDone }: { title: string; username: string; password: string; onDone: () => void }) {
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(password);
      setCopied(true);
      toast.success("임시 비밀번호를 복사했습니다.");
    } catch {
      toast.error("복사하지 못했습니다. 비밀번호 글자를 직접 선택해서 복사해 주세요.");
    }
  };
  const close = () => {
    if (copied || window.confirm("임시 비밀번호를 적어 두었나요? 이 창을 닫으면 다시 볼 수 없습니다.")) onDone();
  };
  return (
    <Dialog
      open
      title={title}
      onClose={close}
      guard={false}
      footer={
        <Button variant="primary" onClick={onDone}>
          확인
        </Button>
      }
    >
      <div className="flex flex-col gap-4">
        <Note tone="warn">
          이 창을 닫으면 임시 비밀번호를 <strong>다시 볼 수 없습니다.</strong> 지금 복사하거나 적어서 본인에게 전해 주세요.
        </Note>
        <dl className="flex flex-col gap-3 rounded-lg border border-line bg-paper p-4">
          <div>
            <dt className="text-sm font-semibold text-muted">아이디</dt>
            <dd className="select-all break-all text-lg font-semibold">{username}</dd>
          </div>
          <div>
            <dt className="text-sm font-semibold text-muted">임시 비밀번호</dt>
            <dd className="select-all break-all font-mono text-lg font-semibold">{password}</dd>
          </div>
        </dl>
        <Button className="self-start" icon={<Copy className="size-4" aria-hidden />} onClick={() => void copy()}>
          임시 비밀번호 복사
        </Button>
        <p className="text-sm text-muted">처음 로그인하면 새 비밀번호로 바꾸게 됩니다.</p>
      </div>
    </Dialog>
  );
}

export function CreateUserDialog({ roles, onClose, onSaved }: { roles: AdminRole[]; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [form, setForm] = useState({ username: "", display_name: "", email: "", password: "", role_codes: [] as string[] });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [issued, setIssued] = useState<{ username: string; password: string } | null>(null);
  const change = (patch: Partial<typeof form>) => {
    setForm((current) => ({ ...current, ...patch }));
    setErrors({});
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const missing: Record<string, string> = {};
    if (!form.username.trim()) missing.username = "아이디를 입력해 주세요.";
    else if (!/^[\p{L}\p{N}@.+_-]+$/u.test(form.username.trim())) missing.username = "아이디에는 띄어쓰기 없이 글자, 숫자, @ . + - _ 만 쓸 수 있습니다.";
    if (!form.password) missing.password = "임시 비밀번호를 입력하거나 '안전한 비밀번호 만들기'를 눌러 주세요.";
    if (Object.keys(missing).length) {
      setErrors(missing);
      return;
    }
    setBusy(true);
    try {
      await adminApi.post("/users", { ...form, username: form.username.trim(), display_name: form.display_name.trim(), email: form.email.trim() });
      toast.success("계정을 만들었습니다.");
      setIssued({ username: form.username.trim(), password: form.password });
    } catch (error) {
      const fields = fieldMessages(error);
      setErrors(Object.keys(fields).length ? fields : { form: accountError(error) });
      toast.error(accountError(error));
    } finally {
      setBusy(false);
    }
  };

  if (issued) return <IssuedDialog title="계정을 만들었습니다" {...issued} onDone={onSaved} />;

  return (
    <Dialog
      open
      title="새 계정 만들기"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button type="submit" form="create-user" variant="primary" busy={busy}>
            계정 만들기
          </Button>
        </>
      }
    >
      <form id="create-user" onSubmit={submit} noValidate className="flex flex-col gap-4">
        <TextField label="아이디" required autoComplete="off" value={form.username} onChange={(event) => change({ username: event.target.value })} hint="로그인할 때 씁니다. 나중에 바꿀 수 없습니다." error={errors.username} />
        <TextField label="이름" value={form.display_name} onChange={(event) => change({ display_name: event.target.value })} hint="화면과 변경 이력에 보이는 이름입니다." error={errors.display_name} />
        <TextField label="이메일" type="email" autoComplete="off" value={form.email} onChange={(event) => change({ email: event.target.value })} error={errors.email} />
        <RolePicker roles={roles} selected={form.role_codes} onChange={(role_codes) => change({ role_codes })} />
        <FormError text={errors.role_codes} />
        <PasswordInput value={form.password} onChange={(password) => change({ password })} error={errors.password} />
        <FormError text={errors.form} />
      </form>
    </Dialog>
  );
}

export function EditUserDialog({ user, roles, onClose, onSaved }: { user: AdminUser; roles: AdminRole[]; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const { me, refresh } = useSession();
  const self = me.id === user.id;
  const locked = user.is_superuser && !me.is_superuser;
  const [form, setForm] = useState({
    display_name: user.display_name,
    email: user.email,
    is_active: user.is_active,
    role_codes: user.roles.map((role) => role.code),
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const change = (patch: Partial<typeof form>) => {
    setForm((current) => ({ ...current, ...patch }));
    setErrors({});
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    const body = { display_name: form.display_name.trim(), email: form.email.trim() };
    try {
      await adminApi.patch(`/users/${user.id}`, self ? body : { ...body, is_active: form.is_active, role_codes: form.role_codes });
      toast.success("계정 정보를 저장했습니다.");
      if (self) await refresh();
      onSaved();
    } catch (error) {
      const fields = fieldMessages(error);
      setErrors(Object.keys(fields).length ? fields : { form: accountError(error) });
      toast.error(accountError(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open
      title={`계정 수정 — ${user.display_name || user.username}`}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button type="submit" form="edit-user" variant="primary" busy={busy} disabled={locked}>
            저장하기
          </Button>
        </>
      }
    >
      <form id="edit-user" onSubmit={submit} noValidate className="flex flex-col gap-4">
        <p className="text-muted">아이디: {user.username}</p>
        {locked ? <Note tone="warn">최고 관리자 계정은 최고 관리자만 바꿀 수 있습니다.</Note> : null}
        {self ? <Note tone="warn">내 계정의 역할과 상태는 다른 관리자만 바꿀 수 있습니다.</Note> : null}
        <TextField label="이름" value={form.display_name} disabled={locked} onChange={(event) => change({ display_name: event.target.value })} error={errors.display_name} />
        <TextField label="이메일" type="email" value={form.email} disabled={locked} onChange={(event) => change({ email: event.target.value })} error={errors.email} />
        <RolePicker roles={roles} selected={form.role_codes} onChange={(role_codes) => change({ role_codes })} disabled={self || locked} />
        <FormError text={errors.role_codes} />
        <CheckField
          label="이 계정 사용하기(활성)"
          hint="계정은 삭제하지 않습니다. 그만두신 분은 이 체크를 끄면 로그인할 수 없고, 이전 기록은 남습니다."
          disabled={self || locked}
          checked={form.is_active}
          onChange={(event) => change({ is_active: event.target.checked })}
        />
        {!form.is_active && user.is_active ? <Note tone="warn">저장하면 이 사람은 더 이상 로그인할 수 없습니다. 언제든 다시 켤 수 있습니다.</Note> : null}
        <FormError text={errors.form} />
      </form>
    </Dialog>
  );
}

export function ResetPasswordDialog({ user, onClose, onSaved }: { user: AdminUser; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [issued, setIssued] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!password) {
      setErrors({ new_password: "임시 비밀번호를 입력하거나 '안전한 비밀번호 만들기'를 눌러 주세요." });
      return;
    }
    setBusy(true);
    try {
      await adminApi.post(`/users/${user.id}/set-password`, { new_password: password });
      toast.success("임시 비밀번호로 바꿨습니다.");
      setIssued(true);
    } catch (error) {
      const fields = fieldMessages(error);
      setErrors(Object.keys(fields).length ? fields : { form: accountError(error) });
      toast.error(accountError(error));
    } finally {
      setBusy(false);
    }
  };

  if (issued) return <IssuedDialog title="비밀번호를 바꿨습니다" username={user.username} password={password} onDone={onSaved} />;

  return (
    <Dialog
      open
      title={`비밀번호 재설정 — ${user.display_name || user.username}`}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button type="submit" form="reset-password" variant="primary" busy={busy}>
            비밀번호 바꾸기
          </Button>
        </>
      }
    >
      <form id="reset-password" onSubmit={submit} noValidate className="flex flex-col gap-4">
        <Note tone="warn">바꾸면 지금 비밀번호는 더 이상 쓸 수 없고, 이 사람이 로그인해 둔 화면도 모두 로그아웃됩니다.</Note>
        <PasswordInput
          value={password}
          onChange={(value) => {
            setPassword(value);
            setErrors({});
          }}
          error={errors.new_password}
        />
        <FormError text={errors.form} />
      </form>
    </Dialog>
  );
}
