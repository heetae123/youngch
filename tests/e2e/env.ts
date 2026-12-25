import { fileURLToPath } from "node:url";

export const BASE_URL = (process.env.YCH_E2E_BASE_URL ?? "http://localhost:3000").replace(/\/$/, "");
export const API_URL = (process.env.YCH_E2E_API_URL ?? "http://127.0.0.1:8010").replace(/\/$/, "");

export type Role = "admin" | "manager" | "youth";
export const ROLES: Role[] = ["admin", "manager", "youth"];

export const authFile = (role: Role): string => fileURLToPath(new URL(`../.auth/${role}.json`, import.meta.url));

/** 시드 계정의 비밀번호. 파일에 적지 않고 환경 변수로만 받는다. */
export function password(): string {
  const value = process.env.YCH_E2E_PASSWORD;
  if (!value) {
    throw new Error("환경 변수 YCH_E2E_PASSWORD 가 없습니다. 시드 계정 비밀번호를 지정해 실행하세요 (tests/README.md).");
  }
  return value;
}
