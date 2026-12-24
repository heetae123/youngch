import { Inbox } from "lucide-react";
import type { ReactNode } from "react";

export function Spinner({ label = "불러오는 중입니다…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-3 py-12 text-muted">
      <span className="size-5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden />
      <span>{label}</span>
    </div>
  );
}

/** 빈 상태에는 항상 "다음에 할 수 있는 일"(action)을 함께 둔다. */
export function EmptyState({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-line bg-surface px-6 py-12 text-center">
      <Inbox className="size-8 text-muted" aria-hidden />
      <p className="text-lg font-semibold text-ink">{title}</p>
      {description ? <p className="max-w-md text-muted">{description}</p> : null}
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-xl border border-danger/30 bg-danger/5 px-6 py-10 text-center">
      <p className="text-lg font-semibold text-danger">내용을 불러오지 못했습니다</p>
      <p className="max-w-md text-ink">{message}</p>
      {onRetry ? (
        <button type="button" onClick={onRetry} className="tap rounded-lg border border-line bg-surface px-4 font-semibold hover:bg-soft">
          다시 시도
        </button>
      ) : null}
    </div>
  );
}

export function Card({ title, actions, children, className = "" }: { title?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-line bg-surface ${className}`}>
      {title || actions ? (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
          {title ? <h2 className="font-sans text-lg font-bold">{title}</h2> : <span />}
          {actions}
        </header>
      ) : null}
      <div className="p-5">{children}</div>
    </section>
  );
}
