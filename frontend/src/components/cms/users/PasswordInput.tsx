"use client";

import { Eye, EyeOff, Wand2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { useSession } from "@/lib/cms/session";

/** 헷갈리는 글자(0/O, 1/l/I)를 뺀 임시 비밀번호. */
export function generatePassword(length = 14): string {
  const groups = ["abcdefghijkmnpqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "!@#$%*?"];
  const random = (max: number) => {
    const limit = Math.floor(0x100000000 / max) * max;
    const buffer = new Uint32Array(1);
    do crypto.getRandomValues(buffer);
    while (buffer[0] >= limit);
    return buffer[0] % max;
  };
  const pick = (set: string) => set[random(set.length)];
  const all = groups.join("");
  const chars = [...groups.map(pick), ...Array.from({ length: length - groups.length }, () => pick(all))];
  for (let i = chars.length - 1; i > 0; i -= 1) {
    const j = random(i + 1);
    [chars[i], chars[j]] = [chars[j], chars[i]];
  }
  return chars.join("");
}

export function PasswordInput({ value, onChange, error }: { value: string; onChange: (value: string) => void; error?: string }) {
  const [shown, setShown] = useState(false);
  const { config } = useSession();
  return (
    <div className="flex flex-col gap-2">
      <TextField
        label="임시 비밀번호"
        required
        type={shown ? "text" : "password"}
        autoComplete="new-password"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        hint={`${config.password_min_length}자 이상, 흔한 낱말이나 숫자만으로는 안 됩니다. 본인에게 전해 주세요. 처음 로그인하면 새 비밀번호로 바꾸게 됩니다.`}
        error={error}
      />
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          icon={<Wand2 className="size-4" aria-hidden />}
          onClick={() => {
            onChange(generatePassword(Math.max(14, config.password_min_length)));
            setShown(true);
          }}
        >
          안전한 비밀번호 만들기
        </Button>
        <Button size="sm" variant="ghost" aria-pressed={shown} icon={shown ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />} onClick={() => setShown(!shown)}>
          {shown ? "비밀번호 가리기" : "비밀번호 보기"}
        </Button>
      </div>
    </div>
  );
}
