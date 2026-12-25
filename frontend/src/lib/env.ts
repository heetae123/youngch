/**
 * 서버를 켤 때 읽는 환경 값(뜻은 저장소 맨 위 .env.example). 서버 코드에서만 쓴다.
 * NEXT_PUBLIC_ 로 시작하는 값은 빌드 결과에 박히므로 쓰지 않는다. 그래서 같은 빌드를 검수와 운영에 그대로 쓸 수 있다.
 */
const read = (name: string): string => process.env[name]?.trim() ?? "";
const address = (name: string, fallback: string): string => (read(name) || fallback).replace(/\/+$/, "");
/** 주소가 아니면 그대로 둔다. 서버를 켤 때 checkEnv 가 알려 준다. */
const origin = (value: string): string => (URL.canParse(value) ? new URL(value).origin : value);

/** 이 서버가 백엔드를 부르는 내부 주소 */
export const BACKEND_URL = address("BACKEND_INTERNAL_URL", "http://127.0.0.1:8010");
/** 방문자가 쓰는 홈페이지 주소(대표 주소·sitemap·공유 그림). 한글 도메인은 브라우저처럼 xn--… 꼴로 맞춘다. */
export const SITE_URL = origin(address("YCH_PUBLIC_SITE_URL", "http://localhost:3000"));
/** 검색엔진 색인은 운영에서 명시적으로 켰을 때만 연다. */
export const ALLOW_INDEXING = read("YCH_ENV") === "prod" && read("YCH_ALLOW_INDEXING").toLowerCase() === "true";
