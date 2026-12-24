import { NextResponse, type NextRequest } from "next/server";

/**
 * 공개 주소의 HTTP 상태를 만든다(P07·P09): 301/308 이동, 403 제한, 404 없음, 410 삭제.
 * 판정은 백엔드 /public/resolve 가 하고, 여기서는 상태 코드로 옮기기만 한다.
 */
const BACKEND = (process.env.BACKEND_INTERNAL_URL ?? "http://127.0.0.1:8010").replace(/\/$/, "");

type Resolved =
  | { kind: "home" | "page" | "board" | "post" | "gone" | "not_found" }
  | { kind: "redirect"; location: string; status: number }
  | { kind: "restricted"; title: string };

function decode(pathname: string): string {
  try {
    return decodeURIComponent(pathname);
  } catch {
    return pathname;
  }
}

export async function proxy(request: NextRequest) {
  if (request.method !== "GET" && request.method !== "HEAD") return NextResponse.next();

  let target: Resolved;
  try {
    const url = new URL(`${BACKEND}/api/v1/public/resolve`);
    url.searchParams.set("path", decode(request.nextUrl.pathname));
    url.searchParams.set("query", request.nextUrl.search.slice(1));
    const response = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(3000) });
    if (!response.ok) return NextResponse.next();
    target = (await response.json()) as Resolved;
  } catch {
    // 백엔드에 닿지 않으면 그대로 통과시켜 화면이 오류 상태를 보여 주게 한다.
    return NextResponse.next();
  }

  const show = (page: string, status: number) => NextResponse.rewrite(new URL(`/ych-status/${page}`, request.url), { status });

  switch (target.kind) {
    case "redirect": {
      const destination = new URL(target.location, request.url);
      // 다른 출처로는 절대 보내지 않는다.
      if (destination.origin !== new URL(request.url).origin) return show("not-found", 404);
      return NextResponse.redirect(destination, target.status === 308 ? 308 : 301);
    }
    case "gone":
      return show("gone", 410);
    case "restricted":
      return show(`restricted?${new URLSearchParams({ title: target.title })}`, 403);
    case "not_found":
      return show("not-found", 404);
    default:
      return NextResponse.next();
  }
}

export const config = {
  // 정적 파일은 확장자로 거른다. 구형 주소(/board/list.do 등)는 통과시켜야 하므로 '점 포함' 전체를 빼지 않는다.
  matcher: [
    "/((?!api(?:/|$)|cms(?:/|$)|_next/|ych-status(?:/|$)|search(?:/|$)|sitemap\\.xml$|robots\\.txt$|.*\\.(?:ico|png|jpe?g|gif|svg|webp|avif|css|js|map|woff2?|webmanifest)$).*)",
  ],
};
