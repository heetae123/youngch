/** 페이지 주소 입력 도우미. 최종 검증은 서버(apps/seo/paths.py)가 한다. */
export const PATH_HINT = "‘/’로 시작하고 영문 소문자·숫자·하이픈(-)을 씁니다. 예: /about/new-page";

const RESERVED = ["api", "cms", "board", "django-admin", "_next", "static", "search", "preview"];

export function cleanPath(input: string): string {
  return input.toLowerCase().replace(/\s+/g, "-");
}

export function pathProblem(path: string): string | null {
  if (!path.startsWith("/")) return "주소는 ‘/’로 시작해야 합니다.";
  if (path === "/") return "‘/’ 뒤에 주소를 이어서 입력해 주세요.";
  if (path.endsWith("/")) return "주소 끝의 ‘/’는 빼 주세요.";
  if (!/^(\/[a-z0-9][a-z0-9_-]*)+$/.test(path)) return "영문 소문자·숫자·하이픈(-)만 쓸 수 있습니다.";
  if (RESERVED.includes(path.split("/")[1])) return `‘/${path.split("/")[1]}’로 시작하는 주소는 쓸 수 없습니다.`;
  if (/^\d+$/.test(path.split("/").pop() ?? "")) return "마지막 부분을 숫자만으로 할 수 없습니다.";
  return null;
}

/** 주소(없으면 제목의 영문)에서 관리용 이름(slug)을 만든다. */
export function suggestSlug(path: string, title: string): string {
  const source = path.length > 1 ? path : title;
  return source.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
}
