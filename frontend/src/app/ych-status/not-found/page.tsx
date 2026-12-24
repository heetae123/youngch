import type { Metadata } from "next";

import { StatusView } from "@/components/site/StatusView";
import { COPY } from "@/lib/copy";
import { getSite } from "@/lib/site/data";
import { withSuffix } from "@/lib/site/metadata";

export async function generateMetadata(): Promise<Metadata> {
  return { title: { absolute: withSuffix(COPY.notFound.title, await getSite()) } };
}

export default function MissingPage() {
  return <StatusView title={COPY.notFound.title} body={COPY.notFound.body} />;
}
