// 저장소 맨 위의 .env 를 읽고 Next.js 를 실행한다. 백엔드와 설정 파일 하나를 함께 쓴다.
// 이미 정해진 환경 변수는 바꾸지 않는다. 파일이 없으면 개발 기본값으로 동작한다.
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { parseEnv } from "node:util";

const file = process.env.YCH_ENV_FILE ?? fileURLToPath(new URL("../../.env", import.meta.url));
if (file && existsSync(file)) {
  // 윈도우 프로그램이 파일 맨 앞에 붙이기도 하는 표시(BOM)를 뺀다. 남겨 두면 첫 줄의 이름을 못 읽는다.
  const values = parseEnv(readFileSync(file, "utf8").replace(/^\uFEFF/, ""));
  for (const [name, value] of Object.entries(values)) process.env[name] ??= value;
}

await import("next/dist/bin/next");
