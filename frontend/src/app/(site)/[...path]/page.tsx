import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { BlockRenderer } from "@/components/blocks/BlockRenderer";
import { BoardList } from "@/components/site/BoardList";
import { EmptyState } from "@/components/site/EmptyState";
import { PostView } from "@/components/site/PostView";
import { SearchForm } from "@/components/site/SearchForm";
import { SiteLink } from "@/components/site/SiteLink";
import { SubPage } from "@/components/site/SubPage";
import { Pagination } from "@/components/ui/Pagination";
import { publicApi } from "@/lib/api/server";
import { COPY } from "@/lib/copy";
import { SITE_URL } from "@/lib/env";
import { SEARCH_MAX } from "@/lib/limits";
import { getBoard, getMenus, getPage, getPost, getSite, resolvePath } from "@/lib/site/data";
import { relativeUrl, seoMetadata } from "@/lib/site/metadata";

interface Props {
  params: Promise<{ path: string[] }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

function one(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value) ?? "";
}

async function resolve(params: Props["params"]) {
  const { path } = await params;
  const decoded = path.map((segment) => {
    try {
      return decodeURIComponent(segment);
    } catch {
      return segment;
    }
  });
  return resolvePath(`/${decoded.join("/")}`);
}

async function query(searchParams: Props["searchParams"]) {
  const values = await searchParams;
  const page = Number.parseInt(one(values.page), 10);
  return { page: page > 0 ? page : 1, q: one(values.q).trim().slice(0, SEARCH_MAX) };
}

export async function generateMetadata({ params, searchParams }: Props): Promise<Metadata> {
  // 오류 화면은 본문(page)이 담당한다. 메타데이터는 실패해도 화면을 막지 않는다.
  try {
    const [target, site] = await Promise.all([resolve(params), getSite()]);
    if (target.kind === "page") {
      const page = await getPage(target.page_slug);
      return page ? seoMetadata(page.seo, site) : {};
    }
    if (target.kind === "board") {
      const board = await getBoard(target.board_slug);
      if (!board) return {};
      const { page, q } = await query(searchParams);
      const base = relativeUrl(board.seo.canonical) ?? target.canonical_path;
      return seoMetadata(board.seo, site, { canonical: page > 1 ? `${base}?page=${page}` : base, noindex: q !== "" });
    }
    if (target.kind === "post") {
      const post = await getPost(target.board_slug, target.post_id);
      return post ? seoMetadata(post.seo, site) : {};
    }
    return {};
  } catch {
    return {};
  }
}

export default async function CatchAllPage({ params, searchParams }: Props) {
  const target = await resolve(params);

  if (target.kind === "page") {
    const [page, menus] = await Promise.all([getPage(target.page_slug), getMenus()]);
    if (!page) notFound();
    return (
      <SubPage menus={menus} path={target.canonical_path} title={page.title}>
        <BlockRenderer blocks={page.blocks} />
      </SubPage>
    );
  }

  if (target.kind === "board") {
    const { page, q } = await query(searchParams);
    const [board, posts, menus] = await Promise.all([getBoard(target.board_slug), publicApi.posts(target.board_slug, { page, q }), getMenus()]);
    if (!board) notFound();
    const base = target.canonical_path;
    const hrefFor = (next: number) => {
      const search = new URLSearchParams();
      if (q) search.set("q", q);
      if (next > 1) search.set("page", String(next));
      return search.size ? `${base}?${search}` : base;
    };
    if (!posts) {
      // 글이 지워져 그 쪽이 없어졌으면 첫 쪽을 보여 준다.
      if (page > 1) {
        const first = new URL(hrefFor(1), SITE_URL);
        redirect(first.pathname + first.search);
      }
      notFound();
    }
    const allLink = (
      <SiteLink href={base} className="tap inline-flex items-center rounded-lg border border-primary bg-surface px-4 font-semibold text-primary hover:bg-soft">
        전체 목록 보기
      </SiteLink>
    );
    return (
      <SubPage menus={menus} path={base} title={board.name} description={board.description}>
        <div className="mb-5 space-y-3">
          <SearchForm key={q} action={base} defaultValue={q} label={`${board.name}에서 찾기`} />
          {q && posts.count > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p>
                ‘{q}’ 검색 결과 {posts.count}건
              </p>
              {allLink}
            </div>
          )}
        </div>
        {posts.results.length === 0 ? (
          q ? (
            <EmptyState message={`‘${q}’ ${COPY.empty.search}`}>{allLink}</EmptyState>
          ) : (
            <EmptyState message={COPY.empty.posts}>
              <p className="w-full">다른 메뉴를 둘러보시거나 처음 화면으로 가 보세요.</p>
              <SiteLink href="/" className="tap inline-flex items-center rounded-lg bg-primary px-5 font-semibold text-white">
                홈으로
              </SiteLink>
            </EmptyState>
          )
        ) : (
          <BoardList board={board} posts={posts.results} style={board.settings.list_style} startNumber={posts.count - (posts.page - 1) * posts.page_size} />
        )}
        <Pagination page={posts.page} totalPages={posts.total_pages} hrefFor={hrefFor} />
      </SubPage>
    );
  }

  if (target.kind === "post") {
    const [post, menus] = await Promise.all([getPost(target.board_slug, target.post_id), getMenus()]);
    if (!post) notFound();
    return (
      <SubPage menus={menus} path={post.board.path ?? target.canonical_path} title={post.board.name} headingAs="p">
        <PostView post={post} />
      </SubPage>
    );
  }

  notFound();
}
