import type { MenuNode } from "@/lib/api/types";
import { samePath } from "@/lib/site/menu";
import { SiteLink } from "./SiteLink";

export function PendingTag() {
  return <span className="shrink-0 rounded-full border border-line bg-soft px-2 py-0.5 text-xs font-medium text-ink">준비 중</span>;
}

export function MenuLink({ node, current, className = "", onNavigate }: { node: MenuNode; current?: string | null; className?: string; onNavigate?: () => void }) {
  if (!node.href) return null;
  const active = samePath(node.href, current ?? null);
  return (
    <SiteLink
      href={node.href}
      newTab={node.new_tab}
      reload={node.restricted}
      aria-current={active ? "page" : undefined}
      onClick={onNavigate}
      className={`tap flex items-center gap-2 rounded-lg px-3 py-2 leading-snug hover:bg-soft ${active ? "bg-soft font-bold text-primary" : "text-ink"} ${className}`}
    >
      <span className="min-w-0">{node.label}</span>
      {node.restricted && <PendingTag />}
    </SiteLink>
  );
}
