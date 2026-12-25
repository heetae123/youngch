import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import type { Me } from "@/lib/api/types";

export function signIn(username: string, password: string): Promise<Me> {
  return adminApi.post<Me>("/auth/login", { username, password });
}

export function signInError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "invalid_credentials") return "아이디 또는 비밀번호가 올바르지 않습니다.";
    if (error.status === 429) return `시도가 너무 많습니다. ${error.retryAfter ?? 60}초 뒤에 다시 해 주세요.`;
  }
  return errorMessage(error);
}
