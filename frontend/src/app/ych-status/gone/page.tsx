import type { Metadata } from "next";

import { StatusView } from "@/components/site/StatusView";
import { COPY } from "@/lib/copy";
import { getSite } from "@/lib/site/data";
import { withSuffix } from "@/lib/site/metadata";

export async function generateMetadata(): Promise<Metadata> {
  return { title: { absolute: withSuffix(COPY.gone.title, await getSite()) } };
}

export default function GonePage() {
  return <StatusView title={COPY.gone.title} body={COPY.gone.body} />;
}
