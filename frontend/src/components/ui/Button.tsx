import clsx from "clsx";
import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "md" | "sm";

const VARIANT: Record<Variant, string> = {
  primary: "bg-primary text-white hover:bg-primary-strong disabled:bg-primary/50",
  secondary: "border border-line bg-surface text-ink hover:bg-soft disabled:text-muted",
  ghost: "text-primary hover:bg-soft disabled:text-muted",
  danger: "bg-danger text-white hover:brightness-90 disabled:opacity-50",
};

/** 모든 버튼은 최소 44px 높이(터치 타깃). sm 도 높이는 유지하고 좌우 여백만 줄인다. */
const SIZE: Record<Size, string> = {
  md: "min-h-11 px-4 text-base",
  sm: "min-h-11 px-3 text-sm",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  busy?: boolean;
  icon?: ReactNode;
}

export function buttonClass(variant: Variant = "secondary", size: Size = "md", extra?: string): string {
  return clsx(
    "inline-flex items-center justify-center gap-2 rounded-lg font-semibold transition-colors disabled:cursor-not-allowed",
    VARIANT[variant],
    SIZE[size],
    extra,
  );
}

export function Button({ variant = "secondary", size = "md", busy, icon, className, children, disabled, type, ...rest }: ButtonProps) {
  return (
    <button
      type={type ?? "button"}
      className={buttonClass(variant, size, className)}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...rest}
    >
      {busy ? <span className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden /> : icon}
      {children}
    </button>
  );
}
