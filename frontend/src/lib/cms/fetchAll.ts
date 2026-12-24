"use client";

import { adminApi } from "@/lib/api/client";
import type { Paginated } from "@/lib/api/types";

/** 선택 목록(select)용: 모든 쪽을 이어 붙인다. */
export async function fetchAll<T>(path: string): Promise<T[]> {
  const first = await adminApi.get<Paginated<T>>(path, { page_size: 100 });
  const results = [...first.results];
  for (let page = 2; page <= first.total_pages; page += 1) {
    results.push(...(await adminApi.get<Paginated<T>>(path, { page_size: 100, page })).results);
  }
  return results;
}
