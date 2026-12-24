import type { MetadataRoute } from "next";

export const dynamic = "force-dynamic";

const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3010").replace(/\/$/, "");

export default function robots(): MetadataRoute.Robots {
  // 개발·검수 환경은 전체 차단. 운영에서 NEXT_PUBLIC_ALLOW_INDEXING=true 로만 연다.
  if (process.env.NEXT_PUBLIC_ALLOW_INDEXING !== "true") {
    return { rules: { userAgent: "*", disallow: "/" } };
  }
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/cms", "/api", "/ych-status", "/search"] },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
