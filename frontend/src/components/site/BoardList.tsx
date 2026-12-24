import { Paperclip } from "lucide-react";

import type { BoardListStyle, PostSummary, PublicBoard } from "@/lib/api/types";
import { formatDate, youtubeThumbnail } from "@/lib/format";
import { SiteLink } from "./SiteLink";

function Pinned() {
  return <span className="mr-2 inline-block rounded bg-primary px-2 text-sm font-bold text-white">공지</span>;
}

function Attachment({ count }: { count: number }) {
  if (count <= 0) return null;
  return (
    <span className="ml-2 inline-flex items-center align-middle text-accent">
      <Paperclip className="size-4" aria-hidden />
      <span className="sr-only">첨부 {count}개</span>
    </span>
  );
}

function meta(parts: (string | null | undefined)[]): string {
  return parts.filter(Boolean).join(" · ");
}

function Rows({ posts, showAuthor, showViews, startNumber }: { posts: PostSummary[]; showAuthor: boolean; showViews: boolean; startNumber: number }) {
  // Tailwind 는 완성된 클래스만 찾으므로 조합을 명시한다.
  const grid =
    showAuthor && showViews
      ? "@2xl:grid-cols-[3.5rem_minmax(0,1fr)_8rem_6.5rem_3.5rem]"
      : showAuthor
        ? "@2xl:grid-cols-[3.5rem_minmax(0,1fr)_8rem_6.5rem]"
        : showViews
          ? "@2xl:grid-cols-[3.5rem_minmax(0,1fr)_6.5rem_3.5rem]"
          : "@2xl:grid-cols-[3.5rem_minmax(0,1fr)_6.5rem]";
  return (
    <div className="@container">
      <div aria-hidden className={`hidden gap-3 border-y border-primary bg-soft px-3 py-2 text-center text-base font-semibold @2xl:grid ${grid}`}>
        <span>번호</span>
        <span>제목</span>
        {showAuthor && <span>작성자</span>}
        <span>날짜</span>
        {showViews && <span>조회</span>}
      </div>
      <ul className="border-t border-primary @2xl:border-t-0">
        {posts.map((post, index) => (
          <li key={post.id} className={`border-b border-line ${post.pinned ? "bg-soft/60" : ""}`}>
            <SiteLink href={post.path ?? "#"} className={`group flex min-h-14 flex-col justify-center px-2 py-3 hover:bg-soft @2xl:grid @2xl:items-center @2xl:gap-3 @2xl:px-3 ${grid}`}>
              <span className="hidden text-center text-base @2xl:block">{post.pinned ? <span className="font-bold text-primary">공지</span> : startNumber - index}</span>
              <span className="min-w-0 font-semibold group-hover:underline @2xl:font-medium">
                {post.pinned && (
                  <span className="@2xl:hidden">
                    <Pinned />
                  </span>
                )}
                {post.title}
                <Attachment count={post.attachment_count} />
              </span>
              <span className="mt-1 text-[0.95rem] @2xl:hidden">{meta([showAuthor ? post.author : null, formatDate(post.published_at), showViews ? `조회 ${post.view_count}` : null])}</span>
              {showAuthor && <span className="hidden text-center text-base @2xl:block">{post.author}</span>}
              <span className="hidden text-center text-base @2xl:block">{formatDate(post.published_at)}</span>
              {showViews && <span className="hidden text-center text-base @2xl:block">{post.view_count}</span>}
            </SiteLink>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Cards({ posts, showAuthor }: { posts: PostSummary[]; showAuthor: boolean }) {
  return (
    <div className="@container">
      <ul className="grid gap-4 @lg:grid-cols-2 @3xl:grid-cols-3">
        {posts.map((post) => (
          <li key={post.id} className="min-w-0">
            <SiteLink href={post.path ?? "#"} className="group flex h-full flex-col overflow-hidden rounded-card border border-line bg-surface hover:border-primary">
              {post.cover && (
                <img src={post.cover.url} alt={post.cover.alt} width={post.cover.width ?? undefined} height={post.cover.height ?? undefined} loading="lazy" className="aspect-video w-full object-cover" />
              )}
              <span className="flex flex-1 flex-col gap-1 p-4">
                <span className="font-heading text-lg font-bold leading-snug group-hover:underline">
                  {post.pinned && <Pinned />}
                  {post.title}
                  <Attachment count={post.attachment_count} />
                </span>
                {post.excerpt && <span className="line-clamp-2 text-base">{post.excerpt}</span>}
                <span className="mt-auto pt-2 text-[0.95rem] text-muted">{meta([formatDate(post.published_at), showAuthor ? post.author : null])}</span>
              </span>
            </SiteLink>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Gallery({ posts }: { posts: PostSummary[] }) {
  return (
    <div className="@container">
      <ul className="grid grid-cols-2 gap-3 @2xl:grid-cols-3 @2xl:gap-4">
        {posts.map((post) => (
          <li key={post.id} className="min-w-0">
            <SiteLink href={post.path ?? "#"} className="group block">
              <span className="block aspect-[4/3] overflow-hidden rounded-card border border-line bg-soft">
                {post.cover ? (
                  <img src={post.cover.url} alt={post.cover.alt} width={post.cover.width ?? undefined} height={post.cover.height ?? undefined} loading="lazy" className="size-full object-cover" />
                ) : (
                  <span className="flex size-full items-center justify-center text-base">사진 없음</span>
                )}
              </span>
              <span className="mt-2 block font-semibold leading-snug group-hover:underline">
                {post.pinned && <Pinned />}
                <span className="line-clamp-2">{post.title}</span>
              </span>
              <span className="block text-[0.95rem] text-muted">{formatDate(post.published_at)}</span>
            </SiteLink>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Videos({ posts }: { posts: PostSummary[] }) {
  return (
    <div className="@container">
      <ul className="grid gap-5 @lg:grid-cols-2 @3xl:grid-cols-3">
        {posts.map((post) => {
          const sermon = post.sermon;
          const thumbnail = post.cover?.url ?? (sermon?.external_video_id ? youtubeThumbnail(sermon.external_video_id) : null);
          return (
            <li key={post.id} className="min-w-0">
              <SiteLink href={post.path ?? "#"} className="group block">
                <span className="block aspect-video overflow-hidden rounded-card border border-line bg-soft">
                  {thumbnail && (
                    <img src={thumbnail} alt="" loading="lazy" width={480} height={270} className="size-full object-cover" />
                  )}
                </span>
                <span className="mt-2 block font-heading text-lg font-bold leading-snug group-hover:underline">
                  {post.pinned && <Pinned />}
                  {post.title}
                </span>
                <span className="mt-1 block text-base">{meta([sermon?.preacher, sermon?.scripture])}</span>
                <span className="block text-[0.95rem] text-muted">{formatDate(sermon?.preached_on ?? post.published_at)}</span>
              </SiteLink>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function BoardList({ board, posts, style, startNumber }: { board: PublicBoard; posts: PostSummary[]; style: BoardListStyle; startNumber: number }) {
  const showAuthor = board.settings.show_author;
  if (style === "card") return <Cards posts={posts} showAuthor={showAuthor} />;
  if (style === "gallery") return <Gallery posts={posts} />;
  if (style === "video") return <Videos posts={posts} />;
  return <Rows posts={posts} showAuthor={showAuthor} showViews={board.settings.show_view_count !== false} startNumber={startNumber} />;
}
