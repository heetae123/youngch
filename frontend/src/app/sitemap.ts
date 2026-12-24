import type { MetadataRoute } from "next";

import { publicApi } from "@/lib/api/server";

export const dynamic = "force-dynamic";

const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3010").replace(/\/$/, "");

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const { urls } = await publicApi.sitemap();
  return urls.map((item) => ({
    url: new URL(item.path, `${SITE_URL}/`).toString(),
    ...(item.lastmod ? { lastModified: item.lastmod } : {}),
  }));
}
