import { ApiError } from "@/lib/api/client";
import type { AdminAsset, AdminAttachment, BoardType, SermonDraft } from "@/lib/api/types";

export interface FormAttachment {
  asset: AdminAsset;
  caption: string;
}

export interface SermonForm {
  video: string;
  preached_on: string;
  preacher: string;
  scripture: string;
  worship_type: string;
}

export interface PostForm {
  title: string;
  body: string;
  cover: FormAttachment | null;
  images: FormAttachment[];
  files: FormAttachment[];
  sermon: SermonForm;
}

export const EMPTY_SERMON: SermonForm = { video: "", preached_on: "", preacher: "", scripture: "", worship_type: "" };

export const EMPTY_FORM: PostForm = { title: "", body: "", cover: null, images: [], files: [], sermon: EMPTY_SERMON };

export function formFrom(source: { title: string; body: string; metadata: { sermon?: SermonDraft }; attachments: AdminAttachment[] }): PostForm {
  const rows = [...source.attachments].sort((a, b) => a.position - b.position);
  const pick = (role: string) => rows.filter((row) => row.role === role).map((row) => ({ asset: row.asset, caption: row.caption }));
  const sermon = source.metadata?.sermon;
  return {
    title: source.title,
    body: source.body,
    cover: pick("cover")[0] ?? null,
    images: pick("image"),
    files: pick("file"),
    sermon: sermon
      ? {
          video: sermon.external_video_id ?? sermon.video_url ?? "",
          preached_on: sermon.preached_on ?? "",
          preacher: sermon.preacher ?? "",
          scripture: sermon.scripture ?? "",
          worship_type: sermon.worship_type ?? "",
        }
      : EMPTY_SERMON,
  };
}

const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;

/** "youtu.be/…" 처럼 앞의 https:// 를 빼고 붙여넣은 주소를 받아 준다. */
function withScheme(value: string): string {
  return /^(www\.|m\.)?(youtube\.com|youtu\.be)\//i.test(value) ? `https://${value}` : value;
}

/** 서버(apps/boards/youtube.py)와 같은 규칙. 화면에서 미리 보여 주기 위한 것이고 최종 판정은 서버가 한다. */
export function parseVideoId(input: string): string | null {
  const value = input.trim();
  if (VIDEO_ID.test(value)) return value;
  let url: URL;
  try {
    url = new URL(withScheme(value));
  } catch {
    return null;
  }
  const host = url.hostname.toLowerCase();
  const segments = url.pathname.split("/").filter(Boolean);
  let candidate = "";
  if (/^(www\.|m\.)?youtu\.be$/.test(host)) {
    if (segments.length === 1) candidate = segments[0];
  } else if (/^(www\.|m\.)?youtube\.com$/.test(host)) {
    if (segments.length === 1 && segments[0] === "watch") candidate = url.searchParams.get("v") ?? "";
    else if (segments.length === 2 && ["embed", "live", "shorts"].includes(segments[0])) candidate = segments[1];
  }
  return VIDEO_ID.test(candidate) ? candidate : null;
}

function metadataOf(sermon: SermonForm): { sermon?: SermonDraft } {
  if (Object.values(sermon).every((value) => !value.trim())) return {};
  const video = sermon.video.trim();
  return {
    sermon: {
      preached_on: sermon.preached_on || null,
      preacher: sermon.preacher.trim(),
      scripture: sermon.scripture.trim(),
      worship_type: sermon.worship_type.trim(),
      video_provider: "youtube",
      ...(VIDEO_ID.test(video) ? { external_video_id: video } : video ? { video_url: withScheme(video) } : {}),
    },
  };
}

/** 초안 저장·새 글 요청 본문. inline 첨부는 서버가 본문에서 다시 만들기 때문에 보내지 않는다. */
export function payloadOf(form: PostForm, boardType: BoardType) {
  const rows = [
    ...(form.cover ? [{ ...form.cover, role: "cover" as const }] : []),
    ...form.images.map((row) => ({ ...row, role: "image" as const })),
    ...form.files.map((row) => ({ ...row, role: "file" as const })),
  ];
  return {
    title: form.title.trim(),
    body: form.body,
    attachments: rows.map((row) => ({ asset_id: row.asset.id, role: row.role, caption: row.caption.trim() })),
    ...(boardType === "video" ? { metadata: metadataOf(form.sermon) } : {}),
  };
}

export type FormErrors = Partial<Record<"title" | "body" | "attachments" | "metadata" | "published_at" | "board_id", string>>;

/** 서버 검증 오류(fields)를 입력란별 한 줄 메시지로 바꾼다. */
export function formErrors(error: unknown): FormErrors {
  if (!(error instanceof ApiError) || !error.fields) return {};
  const flatten = (value: unknown): string[] =>
    typeof value === "string" ? [value] : value && typeof value === "object" ? Object.values(value).flatMap(flatten) : [];
  const result: FormErrors = {};
  for (const [key, value] of Object.entries(error.fields)) {
    const text = [...new Set(flatten(value))].join(" ");
    if (!text) continue;
    const field = (["title", "body", "attachments", "metadata", "published_at", "board_id"] as const).find((name) => name === key);
    if (!field) continue;
    // 서버 문구에 섞인 내부 이름은 화면 낱말로 바꾼다.
    result[field] = text
      .replace("이 필드는 blank일 수 없습니다.", "이 칸을 입력해 주세요.")
      .replace("preached_on 은 YYYY-MM-DD 형식이어야 합니다.", "설교 날짜를 확인해 주세요.")
      .replace("asset_id 형식이 올바르지 않습니다.", "첨부 파일을 다시 골라 주세요.");
  }
  return result;
}

export function hasText(html: string): boolean {
  return html.replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").trim().length > 0 || /<img\b/i.test(html);
}

/** 게시 전(초안 전용) 파일은 공개 주소로는 열리지 않으므로 관리 화면에서는 관리 주소로 바꿔 보여 준다. */
export function withAdminFileUrls(html: string): string {
  return html.replace(/\/api\/v1\/public\/files\/([0-9a-fA-F-]{36})(\/[^"'\s<>?#]*)?/g, "/api/v1/admin/media/$1/download");
}
