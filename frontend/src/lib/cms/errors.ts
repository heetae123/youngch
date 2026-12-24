import { ApiError, errorMessage } from "@/lib/api/client";

/** 화면에 보일 오류 문장. 필드 이름(parent_id 같은 코드)은 빼고 서버의 한국어 설명만 남긴다. */
export function friendlyError(error: unknown): string {
  if (!(error instanceof ApiError) || !error.fields) return errorMessage(error);
  const lines: string[] = [];
  const walk = (value: unknown) => {
    if (typeof value === "string") lines.push(value);
    else if (value && typeof value === "object") Object.values(value).forEach(walk);
  };
  walk(error.fields);
  return lines.length ? [...new Set(lines)].slice(0, 3).join(" ") : error.message;
}
