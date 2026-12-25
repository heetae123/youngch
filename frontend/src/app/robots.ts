import type { MetadataRoute } from "next";

import { ALLOW_INDEXING, SITE_URL } from "@/lib/env";

export const dynamic = "force-dynamic";

export default function robots(): MetadataRoute.Robots {
  // 개발·검수 환경은 전체 차단한다.
  if (!ALLOW_INDEXING) return { rules: { userAgent: "*", disallow: "/" } };
  return {
    // 사진·첨부(/api/v1/public/media)는 열어 둔다. 막으면 사진 검색과 공유 그림에 나오지 않는다.
    rules: { userAgent: "*", allow: "/", disallow: ["/cms/", "/api/v1/admin/", "/ych-status/", "/search?"] },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
