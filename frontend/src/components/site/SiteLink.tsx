import Link from "next/link";
import type { AnchorHTMLAttributes } from "react";

type Props = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> & {
  href: string;
  newTab?: boolean;
  /** 전체 문서 요청이 필요할 때(제한 안내는 403 문서 응답이어야 한다) */
  reload?: boolean;
};

/** 내부 링크는 next/link, 외부·파일 링크는 안전한 <a>. */
export function SiteLink({ href, newTab, reload, children, ...rest }: Props) {
  const internal = href.startsWith("/") && !href.startsWith("//");
  const target = newTab ? "_blank" : undefined;
  const rel = newTab || /^https?:/i.test(href) ? "noopener noreferrer" : undefined;
  if (!internal || reload || href.startsWith("/api/")) {
    return (
      <a href={href} target={target} rel={rel} {...rest}>
        {children}
        {newTab && <span className="sr-only"> (새 창)</span>}
      </a>
    );
  }
  return (
    <Link href={href} prefetch={false} target={target} rel={rel} {...rest}>
      {children}
      {newTab && <span className="sr-only"> (새 창)</span>}
    </Link>
  );
}
