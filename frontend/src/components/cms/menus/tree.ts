import type { AdminMenuNode } from "@/lib/api/types";

export function flatten(nodes: AdminMenuNode[], depth = 1, trail: string[] = []): { node: AdminMenuNode; depth: number; trail: string[] }[] {
  return nodes.flatMap((node) => [{ node, depth, trail: [...trail, node.label] }, ...flatten(node.children, depth + 1, [...trail, node.label])]);
}

/** 자기 자신을 포함한 하위 단계 수. */
export function height(node: AdminMenuNode): number {
  return 1 + Math.max(0, ...node.children.map(height));
}

/** 이 메뉴를 넣어도 최대 단계(maxDepth, 서버 설정 menu_max_depth)를 넘지 않는 상위 메뉴 후보. */
export function parentOptions(tree: AdminMenuNode[], moving: AdminMenuNode | null, maxDepth: number): { id: number; label: string }[] {
  const own = new Set(moving ? flatten([moving]).map((item) => item.node.id) : []);
  const size = moving ? height(moving) : 1;
  return flatten(tree)
    .filter((item) => !own.has(item.node.id) && item.depth + size <= maxDepth)
    .map((item) => ({ id: item.node.id, label: item.trail.join(" › ") }));
}

export function siblings(tree: AdminMenuNode[], parentId: number | null): AdminMenuNode[] {
  if (parentId === null) return tree;
  return flatten(tree).find((item) => item.node.id === parentId)?.node.children ?? [];
}

/** 한 묶음의 순서를 바꾼 새 트리(화면에 먼저 반영하기 위한 것). */
export function withOrder(tree: AdminMenuNode[], parentId: number | null, ordered: AdminMenuNode[]): AdminMenuNode[] {
  if (parentId === null) return ordered;
  return tree.map((node) => (node.id === parentId ? { ...node, children: ordered } : { ...node, children: withOrder(node.children, parentId, ordered) }));
}

export function targetPath(node: AdminMenuNode): string | null {
  if (node.target_type === "external") return node.external_url || null;
  return node.page?.path ?? node.board?.path ?? null;
}
