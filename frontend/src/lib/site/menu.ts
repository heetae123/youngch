import type { MenuNode } from "@/lib/api/types";

/** 메뉴 트리 탐색 도우미(서버·클라이언트 공용, 순수 함수). */

function safeDecode(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

export function samePath(a: string | null, b: string | null): boolean {
  if (!a || !b) return false;
  return safeDecode(a) === safeDecode(b);
}

/** 메뉴에서 찾을 주소. 게시글(/…/123)은 그 게시판의 메뉴로 본다. 숫자로만 끝나는 주소는 게시글뿐이다(서버 규칙). */
export function menuPath(path: string): string {
  return path.replace(/(.)\/\d+$/, "$1");
}

/** 대메뉴 → … → 현재 항목. 없으면 빈 배열. 잎을 컨테이너 랜딩보다 우선한다. */
export function findTrail(items: MenuNode[], path: string | null): MenuNode[] {
  for (const node of items) {
    const below = findTrail(node.children, path);
    if (below.length > 0) return [node, ...below];
    if (samePath(node.href, path)) return [node];
  }
  return [];
}

/** 대메뉴를 대표해 연결할 첫 주소(자신 → 제한되지 않은 첫 잎). */
export function firstHref(node: MenuNode): string | null {
  if (node.href && !node.restricted) return node.href;
  for (const child of node.children) {
    const href = firstHref(child);
    if (href) return href;
  }
  return node.href;
}
