import type { Metadata } from "next";

import { StatusView } from "@/components/site/StatusView";
import { COPY } from "@/lib/copy";
import { getSite } from "@/lib/site/data";
import { withSuffix } from "@/lib/site/metadata";

export async function generateMetadata(): Promise<Metadata> {
  return { title: { absolute: withSuffix(COPY.restricted.title, await getSite()) } };
}

export default async function RestrictedPage({ searchParams }: { searchParams: Promise<{ title?: string | string[] }> }) {
  const { title } = await searchParams;
  const subject = typeof title === "string" ? title.slice(0, 40) : undefined;
  return <StatusView title={COPY.restricted.title} body={COPY.restricted.body} subject={subject} />;
}
