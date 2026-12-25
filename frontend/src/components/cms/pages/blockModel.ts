/**
 * 블록 편집 상태 ↔ API 설정(config) 변환과, 화면에 보여 줄 사람 말 요약·필수 항목 안내.
 * 최종 검증은 서버가 한다(backend/apps/cms/blocks.py). 여기 안내는 저장 전에 빠뜨린 것을 알려 주는 용도다.
 */
import type { AdminBlock, BlockType, BlockTypeDef } from "@/lib/api/types";
import { ApiError } from "@/lib/api/client";
import { limits, schemaAt } from "@/lib/cms/schema";
import { BLOCK_LABEL } from "@/lib/copy";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Config = Record<string, any>;

export interface EditorBlock {
  uid: string;
  type: BlockType;
  config: Config;
}

let sequence = 0;
export function newUid(): string {
  sequence += 1;
  return `b${sequence}-${Math.random().toString(36).slice(2, 7)}`;
}

export type BlockTypes = Map<BlockType, BlockTypeDef>;

/** 이 블록 종류의 서버 schema 에서 한도를 읽는다. 예: blockLimits(types, "people", "items.[].name").maxLength */
export const blockLimits = (types: BlockTypes, type: BlockType, path: string) => limits(types.get(type)?.schema, path);

/** 단 나누기 안에 넣을 수 있는 블록(서버 schema 의 종류 목록). */
export function childTypes(types: BlockTypes): BlockType[] {
  const listed = schemaAt(types.get("columns")?.schema, "columns.[].blocks.[].type")?.enum;
  return Array.isArray(listed) ? listed.filter((type): type is BlockType => types.has(type as BlockType)) : [];
}

export function toEditorBlock(block: AdminBlock): EditorBlock {
  const config = structuredClone(block.config) as Config;
  if (block.type === "columns" && Array.isArray(config.columns)) {
    config.columns = config.columns.map((column: { blocks?: AdminBlock[] }) => ({
      blocks: (column.blocks ?? []).map(toEditorBlock),
    }));
  }
  return { uid: newUid(), type: block.type, config };
}

/** 화면 전용 값(uid, 빈 선택 항목)을 걷어 내고 서버에 보낼 모양으로 만든다. */
export function toPayload(block: { type: BlockType; config: Config }): { type: BlockType; config: Config } {
  const config = structuredClone(block.config) as Config;
  if (block.type === "hero") {
    if (config.link && !config.link.label?.trim() && !config.link.href?.trim()) delete config.link;
    for (const key of ["starts_at", "ends_at"]) if (!config[key]) delete config[key];
  }
  if (block.type === "columns") {
    config.columns = (config.columns ?? []).map((column: { blocks: EditorBlock[] }) => ({
      blocks: column.blocks.map(toPayload),
    }));
  }
  for (const key of Object.keys(config)) if (config[key] === undefined || config[key] === null) delete config[key];
  if (Array.isArray(config.items)) {
    config.items = config.items.map((item: Config) =>
      Object.fromEntries(Object.entries(item).filter(([, value]) => value !== undefined && value !== null)),
    );
    if (block.type === "history") {
      config.items = config.items.map((item: Config) => {
        const next = { ...item };
        if (next.month === "") delete next.month;
        if (next.year === "") delete next.year;
        return next;
      });
    }
  }
  return { type: block.type, config };
}

export function videoIdFrom(input: string): string | null {
  const text = input.trim();
  if (/^[A-Za-z0-9_-]{11}$/.test(text)) return text;
  const match = text.match(
    /(?:youtu\.be\/|youtube(?:-nocookie)?\.com\/(?:watch\?(?:[^#]*&)?v=|embed\/|shorts\/|live\/|v\/))([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])/,
  );
  return match ? match[1] : null;
}

const KST_OFFSET = 9 * 60 * 60 * 1000;

/** ISO 시각 → datetime-local 입력값(한국 시간) */
export function toLocalInput(value: string | undefined): string {
  if (!value) return "";
  const time = new Date(value).getTime();
  return Number.isNaN(time) ? "" : new Date(time + KST_OFFSET).toISOString().slice(0, 16);
}

export function fromLocalInput(value: string): string | undefined {
  return value ? `${value}:00+09:00` : undefined;
}

export function heroWindowState(config: Config, now = Date.now()): "before" | "after" | null {
  if (config.starts_at && now < new Date(config.starts_at).getTime()) return "before";
  if (config.ends_at && now >= new Date(config.ends_at).getTime()) return "after";
  return null;
}

export function plainText(html: string): string {
  return (html ?? "").replace(/<[^>]*>/g, " ").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/\s+/g, " ").trim();
}

const clip = (text: string, max = 40) => (text.length > max ? `${text.slice(0, max)}…` : text);

/** 접힌 블록 카드에 보여 주는 한 줄 요약 */
export function summarize(block: { type: BlockType; config: Config }, boards: Map<number, string>): string {
  const c = block.config;
  const count = (list: unknown, unit: string) => {
    const size = Array.isArray(list) ? list.length : 0;
    return size ? `${size}${unit}` : "";
  };
  const join = (...parts: (string | undefined)[]) => parts.filter(Boolean).join(" · ");
  switch (block.type) {
    case "hero":
      return clip(c.title || "제목 없음");
    case "text":
      return clip(join(c.heading, plainText(c.html)) || "아직 내용 없음");
    case "image":
      return c.asset_id ? clip(c.caption || c.alt || "사진 1장") : "사진을 골라 주세요";
    case "image_list":
      return count(c.items, "장") || "아직 사진 없음";
    case "video":
      return c.video_id ? clip(c.title || "YouTube 영상") : "영상 주소를 넣어 주세요";
    case "button":
      return clip((c.items ?? []).map((item: Config) => item.label).filter(Boolean).join(", ") || "버튼 문구 없음");
    case "board_latest":
      {
        const board = c.board_id ? boards.get(c.board_id) : "게시판을 골라 주세요";
        return clip(join(c.heading === board ? undefined : c.heading, board, `${c.count ?? 0}건`));
      }
    case "gallery":
      if (c.source === "board") return c.board_id ? clip(`${boards.get(c.board_id) ?? "게시판"} 사진`) : "게시판을 골라 주세요";
      return count(c.asset_ids, "장") || "사진을 골라 주세요";
    case "worship_schedule":
    case "people":
    case "history":
      return clip(join(c.heading, count(c.items, "개 항목") || "아직 항목 없음"));
    case "map":
      return clip(c.address || "주소를 입력해 주세요");
    case "columns":
      return `${(c.columns ?? []).length}단 · 블록 ${(c.columns ?? []).reduce((sum: number, col: { blocks: unknown[] }) => sum + col.blocks.length, 0)}개`;
    case "spacer":
      return { sm: "좁게", md: "보통", lg: "넓게" }[c.size as "sm" | "md" | "lg"] ?? "";
    default:
      return "";
  }
}

/** 저장하면 서버가 거절할, 빠뜨린 항목을 사람 말로 */
export function problems(block: { type: BlockType; config: Config }, types: BlockTypes): string[] {
  const c = block.config;
  const out: string[] = [];
  const items: Config[] = Array.isArray(c.items) ? c.items : [];
  const blank = (value: unknown) => !String(value ?? "").trim();
  const each = (check: (item: Config) => string[]) =>
    items.forEach((item, index) => {
      const missing = check(item);
      if (missing.length) out.push(`${index + 1}번째 항목: ${missing.join(", ")}을(를) 입력해 주세요.`);
    });
  switch (block.type) {
    case "hero":
      if (blank(c.title)) out.push("배너 제목을 입력해 주세요.");
      if (c.link && (blank(c.link.label) !== blank(c.link.href))) out.push("배너 버튼은 문구와 연결 주소를 함께 입력해 주세요.");
      if (c.starts_at && c.ends_at && new Date(c.ends_at) <= new Date(c.starts_at)) out.push("노출 종료 시각은 시작 시각보다 뒤여야 합니다.");
      break;
    case "text":
      break;
    case "image":
      if (!c.asset_id) out.push("사진을 골라 주세요.");
      break;
    case "image_list":
      each((item) => (item.asset_id ? [] : ["사진"]));
      break;
    case "video":
      if (!videoIdFrom(c.video_id ?? "")) out.push("YouTube 영상 주소를 확인해 주세요.");
      break;
    case "button":
      {
        const least = blockLimits(types, "button", "items").minItems ?? 0;
        if (items.length < least) out.push(`버튼을 ${least}개 이상 추가해 주세요.`);
      }
      each((item) => [blank(item.label) ? "버튼 문구" : "", blank(item.href) ? "연결 주소" : ""].filter(Boolean));
      break;
    case "board_latest":
      if (!c.board_id) out.push("게시판을 골라 주세요.");
      break;
    case "gallery":
      if (c.source === "board" && !c.board_id) out.push("게시판을 골라 주세요.");
      if (c.source === "assets" && !c.asset_ids?.length) out.push("갤러리에 넣을 사진을 골라 주세요.");
      break;
    case "worship_schedule":
      each((item) => (blank(item.name) ? ["예배 이름"] : []));
      break;
    case "people":
      each((item) => (blank(item.name) ? ["이름"] : []));
      break;
    case "history":
      {
        const { min, max } = blockLimits(types, "history", "items.[].year");
        const yearOk = (value: unknown) => !blank(value) && Number(value) >= (min ?? -Infinity) && Number(value) <= (max ?? Infinity);
        const yearLabel = min !== undefined && max !== undefined ? `연도(${min}~${max})` : "연도";
        each((item) => [yearOk(item.year) ? "" : yearLabel, blank(item.text) ? "내용" : ""].filter(Boolean));
      }
      break;
    case "map":
      if (blank(c.address)) out.push("주소를 입력해 주세요.");
      if (c.map_url && !String(c.map_url).startsWith("https://")) out.push("지도 링크는 https:// 로 시작해야 합니다.");
      (c.transport ?? []).forEach((item: Config, index: number) => {
        if (blank(item.label) || blank(item.text)) out.push(`교통편 ${index + 1}번: 이름과 안내를 입력해 주세요.`);
      });
      break;
    case "columns":
      (c.columns ?? []).forEach((column: { blocks: EditorBlock[] }, columnIndex: number) =>
        column.blocks.forEach((child) =>
          problems(child, types).forEach((message) => out.push(`${columnIndex + 1}단 ${BLOCK_LABEL[child.type]}: ${message}`)),
        ),
      );
      break;
  }
  return out;
}

const FIELD_LABEL: Record<string, string> = {
  title: "제목", subtitle: "부제목", html: "본문", heading: "소제목", asset_id: "사진", asset_ids: "사진", items: "항목",
  label: "문구", href: "연결 주소", link: "버튼 링크", video_id: "영상 주소", board_id: "게시판", count: "개수", name: "이름",
  time: "시간", place: "장소", note: "비고", role: "직분", description: "설명", year: "연도", month: "월", text: "내용",
  address: "주소", map_url: "지도 링크", phone: "전화", transport: "교통편", columns: "단", blocks: "블록", caption: "사진 설명",
  alt: "대체 글", starts_at: "노출 시작", ends_at: "노출 종료", path: "페이지 주소", slug: "내부 이름", access: "공개 범위",
  change_note: "변경 메모",
};

/** 서버 문구 속 영문 항목 이름을 화면에서 쓰는 낱말로 바꾼다. */
export function humanize(message: string): string {
  return message
    .replace(/^블록 \d+번\([a-z_]+\):\s*/, "")
    .replace(/^(설정|[a-z_0-9.]+):\s*/, (_, where: string) => {
      const parts = where.split(".").map((part) => (/^\d+$/.test(part) ? `${Number(part) + 1}번째` : (FIELD_LABEL[part] ?? "")));
      const label = parts.filter(Boolean).join(" ");
      return label && where !== "설정" ? `${label}: ` : "";
    })
    .replace(/\(([a-z_, ]+)\)/g, (_, names: string) => `(${names.split(",").map((n) => FIELD_LABEL[n.trim()] ?? n.trim()).join(", ")})`)
    .replace(/slug/g, "내부 이름")
    .replace(/text, image, button, video/g, "글·사진·버튼·영상");
}

/** 검증 오류를 블록 위치별 메시지와 그 밖의 메시지로 나눈다. */
export function splitErrors(error: unknown): { blocks: Map<number, string[]>; others: string[] } {
  const blocks = new Map<number, string[]>();
  const others: string[] = [];
  if (!(error instanceof ApiError) || !error.fields) return { blocks, others };
  const walk = (value: unknown, path: string[]) => {
    if (Array.isArray(value)) value.forEach((item) => walk(item, path));
    else if (value && typeof value === "object") Object.entries(value).forEach(([key, child]) => walk(child, [...path, key]));
    else if (value !== null && value !== undefined) {
      const key = path.join(".");
      const match = key.match(/^blocks\.(\d+)/);
      if (match) {
        const index = Number(match[1]);
        blocks.set(index, [...(blocks.get(index) ?? []), humanize(String(value))]);
      } else {
        const label = FIELD_LABEL[path[0] ?? ""];
        others.push(label ? `${label}: ${humanize(String(value))}` : humanize(String(value)));
      }
    }
  };
  walk(error.fields, []);
  return { blocks, others };
}

export function friendlyError(error: unknown): string {
  if (!(error instanceof ApiError)) return "네트워크 오류가 발생했습니다. 연결 상태를 확인해 주세요.";
  const { blocks, others } = splitErrors(error);
  if (blocks.size) return "저장하지 못했습니다. 표시된 블록을 확인해 주세요.";
  return others.length ? others.slice(0, 3).join(" / ") : error.message;
}
