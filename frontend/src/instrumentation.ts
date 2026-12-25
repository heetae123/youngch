/** 서버가 켜질 때 한 번 실행된다. */
export async function register() {
  if (process.env.NEXT_RUNTIME === "nodejs") (await import("@/lib/checkEnv")).checkEnv();
}
