"use client";

import { useEffect, useState } from "react";

import type { PublicSite } from "@/lib/api/types";

/** 미리보기에 방문자 화면과 같은 색·글꼴을 입히기 위해 공개 테마를 읽는다. 못 읽으면 기본 테마로 둔다. */
export function usePublicTheme(): PublicSite["theme"] | undefined {
  const [theme, setTheme] = useState<PublicSite["theme"]>();
  useEffect(() => {
    let cancelled = false;
    fetch("/api/v1/public/site", { cache: "no-store" })
      .then((response) => (response.ok ? (response.json() as Promise<PublicSite>) : null))
      .then((site) => {
        if (!cancelled) setTheme(site?.theme);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);
  return theme;
}
