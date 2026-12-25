/**
 * 서버가 준 JSON Schema(블록 종류의 `schema`, 사이트 설정의 `schemas`)에서 길이·개수 한도를 읽는다.
 * 화면이 같은 숫자를 따로 적어 두지 않게 하려는 것이다. 스키마에 값이 없으면 undefined(화면에서는 한도 없음)이고,
 * 그때도 최종 검증은 서버가 한다.
 */
type Node = Record<string, unknown>;

const isNode = (value: unknown): value is Node => typeof value === "object" && value !== null && !Array.isArray(value);
const num = (value: unknown) => (typeof value === "number" ? value : undefined);

/** 점으로 이은 경로의 스키마 조각. 목록의 항목은 "[]" 로 내려간다. 예: schemaAt(schema, "items.[].label") */
export function schemaAt(schema: unknown, path: string): Node | undefined {
  let node: unknown = schema;
  for (const part of path ? path.split(".") : []) {
    if (!isNode(node)) return undefined;
    node = part === "[]" ? node.items : isNode(node.properties) ? node.properties[part] : undefined;
  }
  return isNode(node) ? node : undefined;
}

export interface Limits {
  /** 글자 수 */
  maxLength?: number;
  /** 목록의 항목 수 */
  minItems?: number;
  maxItems?: number;
  /** 숫자 범위 */
  min?: number;
  max?: number;
}

export function limits(schema: unknown, path: string): Limits {
  const node = schemaAt(schema, path);
  return { maxLength: num(node?.maxLength), minItems: num(node?.minItems), maxItems: num(node?.maxItems), min: num(node?.minimum), max: num(node?.maximum) };
}

/** min~max 의 정수 목록(고르기 목록용). */
export function range(min: number, max: number): number[] {
  return Array.from({ length: Math.max(0, max - min + 1) }, (_, index) => min + index);
}
