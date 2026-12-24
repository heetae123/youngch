import { ChevronLeft, ChevronRight } from "lucide-react";

interface Props {
  page: number;
  totalPages: number;
  /** 링크 방식(공개 화면, 서버 렌더링) */
  hrefFor?: (page: number) => string;
  /** 버튼 방식(관리 화면) */
  onChange?: (page: number) => void;
}

function pageWindow(page: number, total: number): number[] {
  const start = Math.max(1, Math.min(page - 2, total - 4));
  const end = Math.min(total, start + 4);
  return Array.from({ length: end - start + 1 }, (_, index) => start + index);
}

export function Pagination({ page, totalPages, hrefFor, onChange }: Props) {
  if (totalPages <= 1) return null;
  const cell = "tap inline-flex items-center justify-center rounded-lg px-3 text-base font-medium";
  const render = (target: number, content: React.ReactNode, label: string, current = false, disabled = false) => {
    const className = `${cell} ${current ? "bg-primary text-white" : "text-ink hover:bg-soft"} ${disabled ? "pointer-events-none opacity-40" : ""}`;
    if (hrefFor) {
      return (
        <a key={label} href={hrefFor(target)} aria-label={label} aria-current={current ? "page" : undefined} aria-disabled={disabled || undefined} tabIndex={disabled ? -1 : undefined} className={className}>
          {content}
        </a>
      );
    }
    return (
      <button key={label} type="button" onClick={() => onChange?.(target)} aria-label={label} aria-current={current ? "page" : undefined} disabled={disabled} className={className}>
        {content}
      </button>
    );
  };
  return (
    <nav aria-label="페이지 이동" className="flex flex-wrap items-center justify-center gap-1 py-6">
      {render(page - 1, <ChevronLeft className="size-5" aria-hidden />, "이전 페이지", false, page <= 1)}
      {pageWindow(page, totalPages).map((number) => render(number, number, `${number}쪽`, number === page))}
      {render(page + 1, <ChevronRight className="size-5" aria-hidden />, "다음 페이지", false, page >= totalPages)}
    </nav>
  );
}
