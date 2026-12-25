import { BACKEND_URL, SITE_URL } from "./env";

/**
 * 설정이 빠졌거나 어긋나면 서버를 켜지 않는다.
 * 그대로 켜지면 sitemap 에 localhost 주소가 나가거나 화면은 뜨는데 로그인만 안 되는 식으로 늦게 드러난다.
 */
export function checkEnv(): void {
  const problems: string[] = [];
  if (["staging", "prod"].includes(process.env.YCH_ENV?.trim() ?? "") && !process.env.YCH_PUBLIC_SITE_URL?.trim()) {
    problems.push("YCH_PUBLIC_SITE_URL 이 없습니다. 방문자가 쓰는 홈페이지 주소를 넣어 주세요. 예: https://www.example.org");
  } else if (!/^https?:\/\/[^/]+$/.test(SITE_URL)) {
    problems.push(`YCH_PUBLIC_SITE_URL 은 https://도메인 형식이어야 합니다. 현재 값: ${process.env.YCH_PUBLIC_SITE_URL}`);
  }
  // /api 전달 규칙은 빌드할 때 정해진다(next.config.ts).
  const built = process.env.YCH_BUILT_BACKEND_URL;
  if (built !== undefined && built !== BACKEND_URL) {
    problems.push(`BACKEND_INTERNAL_URL(${BACKEND_URL})이 빌드할 때 쓴 값(${built})과 다릅니다. 지금 값으로 다시 빌드해 주세요.`);
  }
  if (problems.length === 0) return;
  console.error(["[설정 오류] 홈페이지 서버를 켤 수 없습니다.", ...problems.map((problem) => `- ${problem}`)].join("\n"));
  process.exit(1);
}
