import { mkdirSync, existsSync } from "node:fs";
import { dirname } from "node:path";

import { request } from "@playwright/test";

import { authFile, BASE_URL, password, ROLES, type Role } from "./env";
import { Admin, apiLogin } from "./helpers";

async function stillValid(role: Role): Promise<boolean> {
  if (!existsSync(authFile(role))) return false;
  const admin = await Admin.as(role);
  try {
    const reply = await admin.get("/auth/me");
    return reply.status === 200 && reply.body.username === role;
  } finally {
    await admin.dispose();
  }
}

/** 역할마다 한 번만 로그인해 storageState 를 저장한다. 아직 유효한 세션은 그대로 쓴다(로그인 횟수 제한). */
export default async function globalSetup(): Promise<void> {
  const secret = password();
  mkdirSync(dirname(authFile("admin")), { recursive: true });
  for (const role of ROLES) {
    if (await stillValid(role)) continue;
    const context = await request.newContext({ baseURL: BASE_URL });
    await apiLogin(context, role, secret);
    await context.storageState({ path: authFile(role) });
    await context.dispose();
  }
}
