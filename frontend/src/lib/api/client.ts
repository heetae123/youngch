"use client";

import type { ApiErrorBody } from "./types";

/**
 * 브라우저에서 관리 API 를 호출한다(관리자 CMS 전용).
 * 같은 출처의 /api 프록시를 거치므로 세션 쿠키가 자동으로 실린다.
 * 변경 요청에는 csrftoken 쿠키 값을 X-CSRFToken 헤더로 보낸다.
 */
export class ApiError extends Error {
  status: number;
  code: string;
  fields?: Record<string, unknown>;
  currentLockVersion?: number;
  currentRevision?: number;
  retryAfter?: number;

  constructor(status: number, body: ApiErrorBody["error"] | null) {
    super(body?.message ?? "요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.");
    this.status = status;
    this.code = body?.code ?? "unknown";
    this.fields = body?.fields;
    this.currentLockVersion = body?.current_lock_version;
    this.currentRevision = body?.current_revision;
    this.retryAfter = body?.retry_after;
  }

  get isConflict(): boolean {
    return this.status === 409 && this.code === "conflict";
  }
}

const ADMIN_BASE = "/api/v1/admin";
const SIGNED_OUT = "ych:signed-out";

/** 로그인이 끊긴 채로 요청하면(401) 알려 준다. 관리 화면 틀이 다시 로그인하는 창을 띄운다. */
export function onSignedOut(listener: () => void): () => void {
  window.addEventListener(SIGNED_OUT, listener);
  return () => window.removeEventListener(SIGNED_OUT, listener);
}

function readCookie(name: string): string | null {
  const match = document.cookie.split("; ").find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

async function ensureCsrf(): Promise<string> {
  const existing = readCookie("csrftoken");
  if (existing) return existing;
  await fetch(`${ADMIN_BASE}/auth/csrf`, { credentials: "same-origin" });
  return readCookie("csrftoken") ?? "";
}

type Query = Record<string, string | number | boolean | undefined | null>;

function withQuery(path: string, query?: Query): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `${path}?${text}` : path;
}

async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (method !== "GET") headers["X-CSRFToken"] = await ensureCsrf();

  const response = await fetch(withQuery(`${ADMIN_BASE}${path}`, query), {
    method,
    headers,
    body: payload,
    credentials: "same-origin",
    cache: "no-store",
  });
  if (response.status === 204) return undefined as T;
  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    /* 본문 없음 */
  }
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event(SIGNED_OUT));
    throw new ApiError(response.status, (data as ApiErrorBody | null)?.error ?? null);
  }
  return data as T;
}

export const adminApi = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, undefined, query),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body ?? {}),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body ?? {}),
  delete: <T = void>(path: string) => request<T>("DELETE", path),
  upload: <T>(path: string, form: FormData) => request<T>("POST", path, form),
};

/** 검증 오류의 필드별 메시지를 한 줄 문자열 목록으로 편다. */
export function fieldErrors(error: unknown): string[] {
  if (!(error instanceof ApiError) || !error.fields) return [];
  const lines: string[] = [];
  const walk = (value: unknown, prefix: string) => {
    if (Array.isArray(value)) value.forEach((item) => walk(item, prefix));
    else if (value && typeof value === "object")
      Object.entries(value).forEach(([key, child]) => walk(child, prefix ? `${prefix}.${key}` : key));
    else if (value !== null && value !== undefined) lines.push(prefix && prefix !== "non_field_errors" ? `${prefix}: ${value}` : String(value));
  };
  walk(error.fields, "");
  return lines;
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const details = fieldErrors(error);
    return details.length ? `${error.message} (${details.slice(0, 3).join(" / ")})` : error.message;
  }
  return "네트워크 오류가 발생했습니다. 연결 상태를 확인해 주세요.";
}
