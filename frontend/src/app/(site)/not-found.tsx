import { StatusView } from "@/components/site/StatusView";
import { COPY } from "@/lib/copy";

export default function NotFound() {
  return <StatusView title={COPY.notFound.title} body={COPY.notFound.body} />;
}
