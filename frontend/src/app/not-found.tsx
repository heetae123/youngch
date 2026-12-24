import type { Metadata } from "next";
import Link from "next/link";

import { COPY } from "@/lib/copy";
import { getSite } from "@/lib/site/data";
import { withSuffix } from "@/lib/site/metadata";

/** 사이트 틀 밖(예: 관리 화면의 없는 주소)에서 쓰는 마지막 안내. */
// 404 상태로 응답할 때는 Next 가 이 파일의 메타데이터를 쓴다(proxy rewrite 포함).
export async function generateMetadata(): Promise<Metadata> {
  return { title: { absolute: withSuffix(COPY.notFound.title, await getSite()) }, robots: { index: false } };
}

export default function RootNotFound() {
  return (
    <main className="container-page py-16 text-center">
      <h1 className="text-[1.75rem] font-bold text-primary">{COPY.notFound.title}</h1>
      <p className="mt-4">{COPY.notFound.body}</p>
      <Link href="/" className="tap mt-6 inline-flex min-h-12 items-center rounded-lg bg-primary px-6 font-semibold text-white">
        홈으로
      </Link>
    </main>
  );
}
