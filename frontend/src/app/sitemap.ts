import type { MetadataRoute } from "next";

import { publicApi } from "@/lib/api/server";
import { SITE_URL } from "@/lib/env";

export const dynamic = "force-dynamic";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const { urls } = await publicApi.sitemap();
  return urls.map((item) => ({
    url: new URL(item.path, `${SITE_URL}/`).toString(),
    ...(item.lastmod ? { lastModified: item.lastmod } : {}),
  }));
}
