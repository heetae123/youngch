"use client";

import { useId } from "react";

import { Button } from "@/components/ui/Button";
import { SelectField } from "@/components/ui/Field";
import { adminApi } from "@/lib/api/client";
import type { AdminTheme, ThemeTokens } from "@/lib/api/types";

import { SectionForm } from "./SectionForm";
import { useSection } from "./useSection";
import type { Values } from "./useSection";

const COLORS = [
  ["color_primary", "주색", "버튼·제목·링크"],
  ["color_accent", "강조색", "작은 장식과 강조"],
  ["color_bg", "바탕색", "화면 전체의 바탕"],
  ["color_surface", "상자색", "카드·머리말 상자"],
  ["color_text", "글자색", "본문 글자"],
] as const;

/** 처음 디자인의 값(app/globals.css 와 같음). */
const DESIGN_DEFAULTS: ThemeTokens = {
  color_primary: "#22405f",
  color_accent: "#96631a",
  color_bg: "#faf8f3",
  color_surface: "#ffffff",
  color_text: "#1c2430",
  font_heading: "serif",
  radius: "md",
};

const HEX = /^#[0-9a-fA-F]{6}$/;
const RADIUS = { none: "0px", sm: "6px", md: "10px", lg: "18px" } as const;

function luminance(hex: string): number {
  const channel = (start: number) => {
    const value = parseInt(hex.slice(start, start + 2), 16) / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
}

export function contrast(a: string, b: string): number {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

const toEntry = (theme: AdminTheme) => ({ value: { ...theme.tokens } as Values, revision: theme.revision });

export function ThemeSection({ theme, onDirty }: { theme: AdminTheme; onDirty: (dirty: boolean) => void }) {
  const section = useSection(
    toEntry(theme),
    async () => toEntry(await adminApi.get<AdminTheme>("/theme")),
    async (tokens, revision) => toEntry(await adminApi.patch<AdminTheme>("/theme", { tokens, revision })),
  );
  const tokens = section.draft as ThemeTokens;
  const color = (name: (typeof COLORS)[number][0]) => {
    const value = tokens[name] ?? "";
    return HEX.test(value) ? value : (DESIGN_DEFAULTS[name] as string);
  };
  const invalid = COLORS.some(([name]) => !HEX.test(tokens[name] ?? ""));

  const warnings = [
    ["바탕색 위의 글자", contrast(color("color_text"), color("color_bg"))],
    ["상자색 위의 글자", contrast(color("color_text"), color("color_surface"))],
    ["바탕색 위의 주색 글자", contrast(color("color_primary"), color("color_bg"))],
    ["주색 버튼의 흰 글자", contrast("#ffffff", color("color_primary"))],
  ].filter(([, ratio]) => (ratio as number) < 4.5) as [string, number][];

  return (
    <SectionForm title="테마(색·글꼴)" description="방문자가 보는 홈페이지의 색과 모양입니다. 아래 미리보기로 확인한 뒤 저장해 주세요." section={section} onDirty={onDirty} invalid={invalid}>
      <div className="grid gap-4 sm:grid-cols-2">
        {COLORS.map(([name, label, hint]) => (
          <ColorField key={name} label={label} hint={hint} value={tokens[name] ?? ""} picker={color(name)} onChange={(value) => section.set(name, value)} />
        ))}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField label="제목 글꼴" value={tokens.font_heading ?? "serif"} onChange={(event) => section.set("font_heading", event.target.value)}>
          <option value="serif">명조(차분한 느낌)</option>
          <option value="sans">고딕(또렷한 느낌)</option>
        </SelectField>
        <SelectField label="모서리 둥글기" value={tokens.radius ?? "md"} onChange={(event) => section.set("radius", event.target.value)}>
          <option value="none">각지게</option>
          <option value="sm">조금 둥글게</option>
          <option value="md">보통</option>
          <option value="lg">많이 둥글게</option>
        </SelectField>
      </div>

      <div aria-label="미리보기" role="group" className="border border-line p-4" style={{ background: color("color_bg"), color: color("color_text"), borderRadius: RADIUS[tokens.radius ?? "md"] }}>
        <p className="text-sm font-semibold" style={{ color: color("color_accent") }}>
          미리보기
        </p>
        <p className={`text-xl font-bold ${tokens.font_heading === "sans" ? "font-sans" : "font-heading"}`} style={{ color: color("color_primary") }}>
          주일 예배 안내
        </p>
        <div className="mt-2 p-3" style={{ background: color("color_surface"), borderRadius: RADIUS[tokens.radius ?? "md"] }}>
          <p>말씀과 기도로 함께하는 예배에 초대합니다.</p>
          <span className="mt-2 inline-block px-4 py-2 font-semibold" style={{ background: color("color_primary"), color: "#ffffff", borderRadius: RADIUS[tokens.radius ?? "md"] }}>
            오시는 길
          </span>
        </div>
      </div>

      {warnings.length ? (
        <div role="alert" className="rounded-lg border border-warn/40 bg-warn/10 px-4 py-3">
          <p className="font-semibold">글자가 잘 안 보일 수 있습니다. 더 진하거나 밝은 색을 골라 주세요.</p>
          <ul className="mt-1 text-sm">
            {warnings.map(([label, ratio]) => (
              <li key={label}>
                {label}: 명도 대비 {ratio.toFixed(1)} (4.5 이상이어야 합니다)
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <Button className="self-start" onClick={() => section.setDraft({ ...DESIGN_DEFAULTS } as Values)}>
        처음 디자인 색으로 채우기
      </Button>
    </SectionForm>
  );
}

function ColorField({ label, hint, value, picker, onChange }: { label: string; hint: string; value: string; picker: string; onChange: (value: string) => void }) {
  const id = useId();
  const valid = HEX.test(value);
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label} <span className="font-normal text-muted">· {hint}</span>
      </label>
      <div className="flex items-center gap-2">
        <input type="color" value={picker} onChange={(event) => onChange(event.target.value)} aria-label={`${label} 색 고르기`} className="h-11 w-14 shrink-0 cursor-pointer rounded-lg border border-line bg-surface p-1" />
        <input id={id} value={value} maxLength={7} spellCheck={false} onChange={(event) => onChange(event.target.value.trim())} aria-invalid={!valid || undefined} className="min-h-11 w-full min-w-0 rounded-lg border border-line bg-surface px-3 text-base" />
      </div>
      {valid ? null : (
        <p role="alert" className="text-sm text-danger">
          # 뒤에 6자리(0~9, a~f)로 입력해 주세요.
        </p>
      )}
    </div>
  );
}
