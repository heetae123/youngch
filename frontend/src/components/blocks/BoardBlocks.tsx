import { ChevronRight, Paperclip } from "lucide-react";

import { SiteLink } from "@/components/site/SiteLink";
import type { Asset, PostSummary } from "@/lib/api/types";
import { COPY } from "@/lib/copy";
import { formatDate, youtubeThumbnail } from "@/lib/format";
import { asset, BlockHeading, list, Picture, str, type BlockProps } from "./shared";

function More({ path, name }: { path: string | null | undefined; name: string }) {
  if (!path) return null;
  return (
    <SiteLink href={path} className="tap inline-flex items-center justify-end gap-0.5 rounded-lg pl-2 font-semibold text-primary hover:underline">
      더 보기<span className="sr-only">: {name}</span>
      <ChevronRight className="size-4" aria-hidden />
    </SiteLink>
  );
}

function thumbnail(post: PostSummary): string | null {
  return post.cover?.url ?? (post.sermon?.external_video_id ? youtubeThumbnail(post.sermon.external_video_id) : null);
}

function Tiles({ posts, columns }: { posts: PostSummary[]; columns: string }) {
  return (
    <ul className={`grid gap-4 ${columns}`}>
      {posts.map((post) => {
        const image = thumbnail(post);
        return (
          <li key={post.id} className="min-w-0">
            <SiteLink href={post.path ?? "#"} className="group block">
              <span className={`flex ${post.sermon ? "aspect-video" : "aspect-[4/3]"} items-center justify-center overflow-hidden rounded-card border border-line bg-soft text-base`}>
                {image ? (
                  <img src={image} alt={post.cover?.alt ?? ""} width={post.cover?.width ?? 480} height={post.cover?.height ?? 360} loading="lazy" className="size-full object-cover" />
                ) : (
                  "사진 없음"
                )}
              </span>
              <span className="mt-2 line-clamp-2 font-semibold leading-snug group-hover:underline">{post.title}</span>
              <span className="block text-[0.95rem] text-muted">{formatDate(post.published_at)}</span>
            </SiteLink>
          </li>
        );
      })}
    </ul>
  );
}

export function BoardLatestBlock({ block }: BlockProps) {
  const board = block.data?.board;
  if (!board) return null; // 공개되지 않은 게시판: 블록 전체를 조용히 생략
  const posts = block.data?.posts ?? [];
  const style = str(block.config.style) || "list";
  return (
    <div>
      <BlockHeading action={<More path={board.path} name={board.name} />}>{str(block.config.heading) || board.name}</BlockHeading>
      {posts.length === 0 ? (
        <p className="rounded-card border border-dashed border-line bg-surface px-4 py-8 text-center">{COPY.empty.posts}</p>
      ) : style === "list" ? (
        <ul>
          {posts.map((post) => (
            <li key={post.id} className="border-b border-line">
              <SiteLink href={post.path ?? "#"} className="group flex min-h-14 flex-col justify-center gap-x-4 px-1 py-2 hover:bg-soft @xl:flex-row @xl:items-center @xl:justify-between">
                <span className="line-clamp-2 min-w-0 font-medium group-hover:underline @xl:line-clamp-1">
                  {post.pinned && <span className="mr-2 inline-block rounded bg-primary px-2 text-sm font-bold text-white">공지</span>}
                  {post.title}
                  {post.attachment_count > 0 && <Paperclip className="ml-2 inline size-4 text-accent" aria-label="첨부 있음" />}
                </span>
                <span className="shrink-0 text-[0.95rem] text-muted">{formatDate(post.published_at)}</span>
              </SiteLink>
            </li>
          ))}
        </ul>
      ) : (
        <Tiles posts={posts} columns={style === "gallery" ? "grid-cols-2 @3xl:grid-cols-4" : "@lg:grid-cols-2 @3xl:grid-cols-3"} />
      )}
    </div>
  );
}

const COLUMNS: Record<number, string> = {
  2: "grid-cols-2",
  3: "grid-cols-2 @3xl:grid-cols-3",
  4: "grid-cols-2 @3xl:grid-cols-4",
};

export function GalleryBlock({ block }: BlockProps) {
  const columns = COLUMNS[Number(block.config.columns)] ?? COLUMNS[3];
  if (block.config.source === "board") {
    const board = block.data?.board;
    if (!board) return null;
    const posts = block.data?.posts ?? [];
    return (
      <div>
        <BlockHeading action={<More path={board.path} name={board.name} />}>{board.name}</BlockHeading>
        {posts.length === 0 ? <p className="rounded-card border border-dashed border-line bg-surface px-4 py-8 text-center">{COPY.empty.posts}</p> : <Tiles posts={posts} columns={columns} />}
      </div>
    );
  }
  const images = list<string>(block.config.asset_ids)
    .map((id) => asset(block, id))
    .filter((image): image is Asset => image !== null);
  if (images.length === 0) return null;
  return (
    <ul className={`grid gap-3 ${columns}`}>
      {images.map((image) => (
        <li key={image.id} className="min-w-0">
          <Picture image={image} ratio="4:3" />
        </li>
      ))}
    </ul>
  );
}
