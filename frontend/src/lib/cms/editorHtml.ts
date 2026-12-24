/** 본문 편집기의 값 변환 규칙. */

const PUBLIC_FILE = /^\/api\/v1\/public\/files\/([0-9a-fA-F-]{36})\//;

/** 편집 화면에서 보여 줄 주소. 저장 값에는 쓰지 않는다. */
export function displaySrc(src: string): string {
  const match = PUBLIC_FILE.exec(src);
  return match ? `/api/v1/admin/media/${match[1]}/download` : src;
}

/** 내용이 없으면 "" 로, 끝에 자동으로 붙는 빈 문단은 떼고 내보낸다. */
export function toHtml(editor: { isEmpty: boolean; getHTML: () => string }): string {
  if (editor.isEmpty) return "";
  return editor.getHTML().replace(/(?:<p><\/p>)+$/, "");
}

/** 서버(is_safe_link)와 같은 규칙: 사이트 안 경로 또는 http(s)/mailto/tel. */
export function isAllowedHref(value: string): boolean {
  if (!value || /[\s\\]/.test(value)) return false;
  if (value.startsWith("/")) return !value.startsWith("//");
  return /^(https?:\/\/[^/]+|mailto:.+|tel:.+)/i.test(value);
}
