import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { EmptyState } from "@/components/site/EmptyState";
import { SearchForm } from "@/components/site/SearchForm";
import { SiteLink } from "@/components/site/SiteLink";
import { Pagination } from "@/components/ui/Pagination";
import { BackendError, publicApi } from "@/lib/api/server";
import type { Paginated, SearchResult } from "@/lib/api/types";
import { COPY } from "@/lib/copy";
import { formatDate } from "@/lib/format";
import { SEARCH_MAX, SEARCH_MIN } from "@/lib/limits";
import { getSite } from "@/lib/site/data";
import { withSuffix } from "@/lib/site/metadata";

interface Props {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

function one(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value) ?? "";
}

export async function generateMetadata(): Promise<Metadata> {
  return { title: { absolute: withSuffix("검색", await getSite()) }, robots: { index: false } };
}

export default async function SearchPage({ searchParams }: Props) {
  const params = await searchParams;
  const q = one(params.q).trim().slice(0, SEARCH_MAX);
  const page = Math.max(1, Number.parseInt(one(params.page), 10) || 1);

  let results: Paginated<SearchResult> | null = null;
  const tooShort = `${SEARCH_MIN}글자 이상 입력해 주세요.`;
  let notice = "";
  let outOfRange = false;
  if (q && q.length < SEARCH_MIN) notice = tooShort;
  else if (q) {
    try {
      results = await publicApi.search(q, page);
    } catch (error) {
      if (error instanceof BackendError && error.status === 429) notice = "검색 요청이 많습니다. 잠시 뒤에 다시 시도해 주세요.";
      else if (error instanceof BackendError && error.status === 400) notice = `검색어를 확인해 주세요. ${tooShort}`;
      else if (error instanceof BackendError && error.status === 404 && page > 1) outOfRange = true;
      else throw error;
    }
  }

  if (outOfRange) redirect(`/search?${new URLSearchParams({ q })}`);

  return (
    <div className="container-page py-8 md:py-12">
      <div className="mx-auto max-w-content">
        <h1 className="mb-4 font-heading text-[1.75rem] font-bold text-primary md:text-4xl">검색</h1>
        <SearchForm key={q} action="/search" defaultValue={q} label="검색어를 입력하세요" />
        <div className="mt-6">
          {notice ? (
            <p className="rounded-card bg-soft px-4 py-4">{notice}</p>
          ) : !results ? (
            <p>페이지와 게시글의 제목·내용에서 찾습니다. 예: 예배, 주보</p>
          ) : results.count === 0 ? (
            <EmptyState message={COPY.empty.search} />
          ) : (
            <>
              <p className="mb-2">
                ‘{q}’ 검색 결과 <strong>{results.count}</strong>건
              </p>
              <ul className="border-t border-primary">
                {results.results.map((result, index) => (
                  <li key={`${result.path}-${index}`} className="border-b border-line">
                    <SiteLink href={result.path} className="group block px-1 py-4 hover:bg-soft">
                      <span className="block text-[0.95rem] font-semibold text-accent">{result.type === "page" ? "페이지" : `게시글 · ${result.board_name ?? ""}`}</span>
                      <span className="block font-heading text-lg font-bold leading-snug group-hover:underline">{result.title}</span>
                      {result.excerpt && <span className="mt-1 line-clamp-2 text-base">{result.excerpt}</span>}
                      {result.type === "post" && result.published_at && <span className="block text-[0.95rem] text-muted">{formatDate(result.published_at)}</span>}
                    </SiteLink>
                  </li>
                ))}
              </ul>
              <Pagination page={results.page} totalPages={results.total_pages} hrefFor={(next) => `/search?${new URLSearchParams({ q, page: String(next) })}`} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
