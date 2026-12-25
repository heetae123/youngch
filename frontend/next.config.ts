import type { NextConfig } from "next";

import { BACKEND_URL } from "./src/lib/env";

/**
 * 렌더링 정책(ADR-010): 공개 화면은 요청마다 서버 렌더링하고 백엔드 응답을 캐시하지 않는다.
 * "게시 즉시 반영 · 초안은 절대 노출되지 않음"을 캐시 무효화 없이 보장하기 위해서다.
 * 그래서 cacheComponents / partialPrefetching 은 켜지 않는다. 트래픽 측정 후 태그 기반 캐시를 검토한다.
 */

/** 백엔드의 업로드 한도(MB). 두 서버가 같은 환경 값을 읽는다. */
const uploadMb = Number(process.env.YCH_MEDIA_MAX_UPLOAD_MB) || 50;

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  experimental: {
    // proxy.ts 가 있으면 Next 가 요청 본문을 메모리에 버퍼링하며 기본 한도는 10MB 다(초과분은 잘린다).
    // 파일 업로드가 /api rewrite 를 지나가므로 백엔드 한도보다 조금 크게 잡는다.
    proxyClientMaxBodySize: (uploadMb + 5) * 1024 * 1024,
  },
  // 아래 rewrites 는 빌드할 때 굳는다. 서버를 켤 때 지금 값과 같은지 확인하려고 함께 남긴다(src/lib/checkEnv.ts).
  env: { YCH_BUILT_BACKEND_URL: BACKEND_URL },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      // 브라우저는 항상 같은 출처(/api)로 호출한다 → 세션 쿠키·CSRF 가 그대로 동작하고 CORS 가 필요 없다.
      { source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` },
    ];
  },
  async headers() {
    return [
      // 관리자 화면·미리보기는 색인하지 않는다(P07). 접근 통제는 인증이 담당하고 이 헤더는 보조 수단이다.
      { source: "/cms/:path*", headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow" }] },
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
        ],
      },
    ];
  },
};

export default nextConfig;
