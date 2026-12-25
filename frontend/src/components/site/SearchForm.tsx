import { Search } from "lucide-react";

import { SEARCH_MAX } from "@/lib/limits";

export function SearchForm({ action, defaultValue, label }: { action: string; defaultValue?: string; label: string }) {
  return (
    <form action={action} method="get" role="search" className="flex w-full max-w-xl gap-2">
      <label className="min-w-0 flex-1">
        <span className="sr-only">{label}</span>
        <input
          type="search"
          name="q"
          defaultValue={defaultValue}
          placeholder={label}
          maxLength={SEARCH_MAX}
          className="h-12 w-full rounded-lg border border-muted bg-surface px-3 text-base text-ink placeholder:text-muted"
        />
      </label>
      <button type="submit" className="tap inline-flex h-12 shrink-0 cursor-pointer items-center gap-1 rounded-lg bg-primary px-4 font-semibold text-white hover:bg-primary-strong">
        <Search className="size-5" aria-hidden />
        검색
      </button>
    </form>
  );
}
