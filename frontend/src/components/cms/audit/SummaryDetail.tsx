import {
  ACCESS_LABEL,
  AUDIT_KEY_LABEL,
  BOARD_STATUS_LABEL,
  BOARD_TYPE_LABEL,
  GRANT_ACTION_LABEL,
  GRANT_SCOPE_LABEL,
  MENU_TARGET_LABEL,
  SITE_SETTING_LABEL,
  STATUS_LABEL,
  SYSTEM_ROLE_NAME,
} from "@/lib/copy";

export interface Lookup {
  boards: Map<number, string>;
  capabilities: Map<string, string>;
  roles: Map<string, string>;
}

const VALUE_MAP: Record<string, Record<string, string>> = {
  status: { ...STATUS_LABEL, ...BOARD_STATUS_LABEL, passed: "복원 확인 통과", failed: "실패", pending: "확인 전" },
  access: ACCESS_LABEL,
  type: { ...BOARD_TYPE_LABEL, ...MENU_TARGET_LABEL },
  target_type: { ...MENU_TARGET_LABEL, page: "페이지", board: "게시판" },
  action: GRANT_ACTION_LABEL,
  scope: GRANT_SCOPE_LABEL,
  key: SITE_SETTING_LABEL,
  kind: { db: "데이터베이스", media: "사진·파일" },
  visibility: { public: "공개", private: "비공개" },
  list_style: { list: "목록", card: "카드", gallery: "갤러리", video: "영상" },
  font_heading: { serif: "명조", sans: "고딕" },
  radius: { none: "각지게", sm: "조금 둥글게", md: "둥글게", lg: "많이 둥글게" },
};

/** 내부 관리용 값은 화면에서 뺀다. */
const HIDDEN_KEYS = new Set(["id", "created_at", "updated_at", "hit_count", "last_hit_at"]);

const KEY_ORDER = ["title", "name", "username", "board_id", "page_id", "action", "scope", "source_path", "source_query", "target_path", "status_code", "path", "capabilities", "board_permissions", "page_permissions"];
const rank = (key: string) => (KEY_ORDER.includes(key) ? KEY_ORDER.indexOf(key) : KEY_ORDER.length);

const keyLabel = (key: string) => AUDIT_KEY_LABEL[key] ?? `기타 항목(${key})`;

function scalar(key: string, value: unknown, lookup: Lookup): string {
  if (value === null || value === undefined || value === "") return "없음";
  if (typeof value === "boolean") return value ? "예" : "아니요";
  if (key === "board_id" && typeof value === "number") return lookup.boards.get(value) ?? `게시판 ${value}번`;
  if (key === "page_id") return `페이지 ${value}번`;
  if (key === "capabilities") return lookup.capabilities.get(String(value)) ?? String(value);
  if (key === "role_codes" || (key === "code" && typeof value === "string" && value in SYSTEM_ROLE_NAME)) {
    return lookup.roles.get(String(value)) ?? SYSTEM_ROLE_NAME[String(value)] ?? String(value);
  }
  if (key === "fields") return AUDIT_KEY_LABEL[String(value)] ?? String(value);
  if (key === "target" && typeof value === "string") {
    const [kind, id] = value.split(":");
    if (id) return kind === "board" ? (lookup.boards.get(Number(id)) ?? `게시판 ${id}번`) : `페이지 ${id}번`;
  }
  return VALUE_MAP[key]?.[String(value)] ?? String(value);
}

function Value({ name, value, lookup }: { name: string; value: unknown; lookup: Lookup }) {
  if (Array.isArray(value)) {
    if (value.length === 0) return <>없음</>;
    if (value.every((item) => item === null || typeof item !== "object")) return <>{value.map((item) => scalar(name, item, lookup)).join(", ")}</>;
    return (
      <ul className="flex flex-col gap-1">
        {value.map((item, index) => (
          <li key={index} className="rounded-lg bg-surface px-2 py-1">
            <Value name={name} value={item} lookup={lookup} />
          </li>
        ))}
      </ul>
    );
  }
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    if ("from" in record && "to" in record) {
      return (
        <span className="inline-flex flex-wrap items-center gap-1">
          <Value name={name} value={record.from} lookup={lookup} />
          <span aria-hidden>→</span>
          <span className="sr-only">에서 다음으로 바뀜:</span>
          <Value name={name} value={record.to} lookup={lookup} />
        </span>
      );
    }
    return <SummaryDetail summary={record} lookup={lookup} />;
  }
  return <>{scalar(name, value, lookup)}</>;
}

/** 감사 기록의 summary 를 "항목: 값" 목록으로 보여 준다. */
export function SummaryDetail({ summary, lookup }: { summary: Record<string, unknown>; lookup: Lookup }) {
  return (
    <dl className="flex flex-col gap-1">
      {Object.entries(summary)
        .filter(([key]) => !HIDDEN_KEYS.has(key))
        .sort(([a], [b]) => rank(a) - rank(b))
        .map(([key, value]) => (
        <div key={key} className="flex flex-col sm:flex-row sm:gap-3">
          <dt className="shrink-0 font-semibold text-muted sm:w-36">{keyLabel(key)}</dt>
          <dd className="min-w-0 flex-1 break-all">
            <Value name={key} value={value} lookup={lookup} />
          </dd>
        </div>
      ))}
    </dl>
  );
}
