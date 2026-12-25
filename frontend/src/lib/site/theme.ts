import type { CSSProperties } from "react";
import type { ThemeTokens } from "@/lib/api/types";

const HEX = /^#[0-9a-fA-F]{6}$/;
export const RADIUS = { none: "0px", sm: "6px", md: "10px", lg: "16px" } as const;

/** 관리자 테마 설정 → --ych-* 변수. #rrggbb 형식만 받는다. */
export function themeStyle(theme: ThemeTokens | undefined): CSSProperties {
  const style: Record<string, string> = {};
  const colors: [string | undefined, string][] = [
    [theme?.color_primary, "--ych-primary"],
    [theme?.color_accent, "--ych-accent"],
    [theme?.color_bg, "--ych-bg"],
    [theme?.color_surface, "--ych-surface"],
    [theme?.color_text, "--ych-text"],
  ];
  for (const [value, name] of colors) {
    if (value && HEX.test(value)) style[name] = value;
  }
  if (style["--ych-primary"]) style["--ych-primary-strong"] = "color-mix(in srgb, var(--ych-primary) 72%, black)";
  if (theme?.radius && theme.radius in RADIUS) style["--ych-radius"] = RADIUS[theme.radius];
  if (theme?.font_heading === "sans") style["--ych-font-heading"] = "var(--font-sans)";
  return style as CSSProperties;
}
