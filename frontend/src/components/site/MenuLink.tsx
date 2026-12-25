import type { MenuNode } from "@/lib/api/types";
import { samePath } from "@/lib/site/menu";
import { SiteLink } from "./SiteLink";

export function PendingTag() {
  return <span className="shrink-0 rounded-full border border-line bg-soft px-2 py-0.5 text-xs font-medium text-ink">준비 중</span>;
}

interface Props {
  node: MenuNode;
  current?: string | null;
  className?: string;
  /** 한 줄로만 보이고 넘치면 줄인다(머리말의 대메뉴) */
  oneLine?: boolean;
  onNavigate?: () => void;
}

export function MenuLink({ node, current, className = "", oneLine = false, onNavigate }: Props) {
  if (!node.href) return null;
  const active = samePath(node.href, current ?? null);
  return (
    <SiteLink
      href={node.href}
      newTab={node.new_tab}
      reload={node.restricted}
      aria-current={active ? "page" : undefined}
      onClick={onNavigate}
      // 지금 화면은 색을 채워 표시한다. 마우스가 올라간 항목(옅은 배경)과 헷갈려 두 개가 선택된 것처럼 보이면 안 된다.
      className={`tap flex items-center gap-2 rounded-lg px-3 py-2 leading-snug ${active ? "bg-primary font-bold text-white hover:bg-primary-strong" : "text-ink hover:bg-soft"} ${className}`}
    >
      <span className={oneLine ? "truncate" : "min-w-0"} title={oneLine ? node.label : undefined}>
        {node.label}
      </span>
      {node.restricted && <PendingTag />}
    </SiteLink>
  );
}
