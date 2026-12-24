"use client";

import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import type { LinkItem } from "@/lib/api/types";

export function linkHrefError(href: string): string | null {
  const value = href.trim();
  if (!value) return "주소를 입력해 주세요.";
  if (/[\s\\]/.test(value)) return "주소에는 빈칸이나 \\ 를 넣을 수 없습니다.";
  if (/^\/(?!\/)/.test(value) || /^https?:\/\/[^/]+/i.test(value)) return null;
  return "/ 로 시작하는 홈페이지 안 주소나 https:// 주소를 입력해 주세요.";
}

export function footerInvalid(links: LinkItem[]): boolean {
  return links.some((link) => !link.label.trim() || linkHrefError(link.href));
}

export function FooterLinks({ links, onChange }: { links: LinkItem[]; onChange: (links: LinkItem[]) => void }) {
  const update = (index: number, patch: Partial<LinkItem>) => onChange(links.map((link, i) => (i === index ? { ...link, ...patch } : link)));
  const move = (index: number, step: -1 | 1) => {
    const next = [...links];
    [next[index], next[index + step]] = [next[index + step], next[index]];
    onChange(next);
  };

  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="mb-2 text-sm font-semibold">바닥글 바로가기 (최대 12개)</legend>
      {links.length === 0 ? <p className="text-muted">바로가기가 없습니다. 아래 버튼으로 추가해 주세요.</p> : null}
      {links.map((link, index) => (
        // 입력 중에도 칸이 유지되도록 순서를 key 로 쓴다(입력값은 모두 바깥 상태가 갖는다).
        <div key={index} className="flex flex-col gap-3 rounded-lg border border-line p-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label={`${index + 1}번 이름`} value={link.label} maxLength={60} onChange={(event) => update(index, { label: event.target.value })} error={link.label.trim() ? null : "이름을 입력해 주세요."} />
            <TextField label={`${index + 1}번 주소`} value={link.href} maxLength={500} inputMode="url" placeholder="/about/location" onChange={(event) => update(index, { href: event.target.value })} error={linkHrefError(link.href)} />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" icon={<ArrowUp className="size-4" aria-hidden />} disabled={index === 0} onClick={() => move(index, -1)} aria-label={`${link.label || index + 1} 위로`}>
              위로
            </Button>
            <Button size="sm" icon={<ArrowDown className="size-4" aria-hidden />} disabled={index === links.length - 1} onClick={() => move(index, 1)} aria-label={`${link.label || index + 1} 아래로`}>
              아래로
            </Button>
            <Button size="sm" variant="ghost" icon={<Trash2 className="size-4" aria-hidden />} onClick={() => onChange(links.filter((_, i) => i !== index))} aria-label={`${link.label || index + 1} 빼기`}>
              빼기
            </Button>
          </div>
        </div>
      ))}
      <Button className="self-start" icon={<Plus className="size-5" aria-hidden />} disabled={links.length >= 12} onClick={() => onChange([...links, { label: "", href: "" }])}>
        바로가기 추가
      </Button>
    </fieldset>
  );
}
