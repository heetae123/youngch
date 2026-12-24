import type { Metadata } from "next";
import type { PublicSite, Seo } from "@/lib/api/types";

/** API 의 절대 canonical 을 metadataBase 기준 상대 경로로 바꾼다. */
export function relativeUrl(value: string | null | undefined): string | undefined {
  if (!value) return undefined;
  try {
    const url = new URL(value, "http://relative.invalid");
    return `${url.pathname}${url.search}`;
  } catch {
    return undefined;
  }
}

export function withSuffix(title: string, site: PublicSite): string {
  const suffix = site.seo.title_suffix;
  if (!title || title === site.seo.default_title) return site.seo.default_title;
  return suffix && !title.endsWith(suffix) ? `${title}${suffix}` : title;
}

export function seoMetadata(seo: Seo, site: PublicSite, options: { canonical?: string; title?: string; noindex?: boolean } = {}): Metadata {
  const title = withSuffix(options.title ?? seo.title, site);
  const description = seo.description || site.seo.default_description || undefined;
  const canonical = options.canonical ?? relativeUrl(seo.canonical);
  const image = seo.og_image ?? site.seo.og_image;
  return {
    title: { absolute: title },
    description,
    alternates: canonical ? { canonical } : undefined,
    openGraph: {
      type: "website",
      locale: "ko_KR",
      siteName: site.identity.name,
      title,
      description,
      url: canonical,
      images: image ? [image] : undefined,
    },
    // 색인 허용 시에는 값을 두지 않아 레이아웃(환경별 차단 설정)을 그대로 물려받는다.
    ...(seo.noindex || options.noindex ? { robots: { index: false } } : {}),
  };
}
