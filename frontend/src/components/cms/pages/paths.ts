/**
 * 페이지·게시판 주소 입력 도우미. 규칙은 서버(apps/seo/paths.py)와 같게 맞춘다. 최종 검증은 서버가 한다.
 * 시스템이 쓰는 주소(reserved)는 서버가 알려 준 값(useSession().config.reserved_prefixes)을 넘긴다.
 */
export const PATH_HINT = "‘/’로 시작하고 영문 소문자·숫자·한글·하이픈(-)을 씁니다. 예: /about/new-page";

const MAX_LENGTH = 255;
const PATTERN = /^(\/[a-z0-9가-힣][a-z0-9가-힣_-]*)+$/;

export function cleanPath(input: string): string {
  return input.toLowerCase().replace(/\s+/g, "-");
}

export function pathProblem(path: string, reserved: readonly string[]): string | null {
  if (!path.startsWith("/")) return "주소는 ‘/’로 시작해야 합니다.";
  if (path === "/") return "‘/’ 하나만 있는 주소는 홈 화면 전용입니다. ‘/’ 뒤에 주소를 이어서 입력해 주세요.";
  if (path.endsWith("/")) return "주소 끝의 ‘/’는 빼 주세요.";
  if (path.length > MAX_LENGTH) return `주소가 너무 깁니다. ${MAX_LENGTH}자 안으로 줄여 주세요.`;
  if (/[A-Z]/.test(path)) return "영문은 소문자만 쓸 수 있습니다.";
  if (!PATTERN.test(path)) return "영문 소문자·숫자·한글·하이픈(-)·밑줄(_)만 쓸 수 있습니다. 띄어쓰기는 하이픈(-)으로 바꿔 주세요.";
  const taken = reserved.find((prefix) => path === prefix || path.startsWith(`${prefix}/`));
  if (taken) return `‘${taken}’(으)로 시작하는 주소는 홈페이지 시스템이 사용합니다. 다른 주소를 골라 주세요.`;
  if (/^\d+$/.test(path.split("/").pop() ?? "")) return "마지막 부분을 숫자만으로 할 수 없습니다(게시글 주소와 겹칩니다).";
  return null;
}

/** 주소(없으면 제목의 영문)에서 관리용 이름(slug)을 만든다. */
export function suggestSlug(path: string, title: string): string {
  const source = path.length > 1 ? path : title;
  return source.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
}
