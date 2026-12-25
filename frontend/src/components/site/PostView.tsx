import { ChevronDown, ChevronUp, Download, List } from "lucide-react";

import type { PostNeighbor, PublicPost } from "@/lib/api/types";
import { formatBytes, formatDate, youtubeEmbedUrl } from "@/lib/format";
import { SiteLink } from "./SiteLink";

function Neighbor({ label, post, icon }: { label: string; post: PostNeighbor | null; icon: React.ReactNode }) {
  if (!post?.path) return null;
  return (
    <li className="border-b border-line">
      <SiteLink href={post.path} className="group flex min-h-14 items-center gap-3 px-2 py-3 hover:bg-soft">
        <span className="flex w-20 shrink-0 items-center gap-1 text-base font-semibold text-accent">
          {icon}
          {label}
        </span>
        <span className="line-clamp-2 min-w-0 group-hover:underline">{post.title}</span>
      </SiteLink>
    </li>
  );
}

/** 게시글 본문. 표시만 담당하며 CMS 미리보기도 같이 쓴다. */
export function PostView({ post }: { post: PublicPost }) {
  const sermon = post.sermon;
  const facts: [string, string | null | undefined][] = sermon
    ? [
        ["설교자", sermon.preacher],
        ["본문", sermon.scripture],
        ["예배", sermon.worship_type],
        ["날짜", formatDate(sermon.preached_on)],
      ]
    : [];
  const images = post.images ?? [];
  const files = post.files ?? [];
  return (
    <article className="min-w-0">
      <header className="border-b-2 border-primary pb-4">
        <h1 className="font-heading text-[1.6rem] font-bold leading-snug md:text-3xl">{post.title}</h1>
        <p className="mt-2 flex flex-wrap gap-x-3 text-base text-muted">
          {post.author && <span>{post.author}</span>}
          {post.published_at && <time dateTime={post.published_at}>{formatDate(post.published_at)}</time>}
          {post.view_count !== null && <span>조회 {post.view_count}</span>}
        </p>
      </header>

      <div className="space-y-8 py-6">
        {sermon && (
          <section aria-label="설교 영상">
            {sermon.external_video_id && (
              <div className="aspect-video overflow-hidden rounded-card bg-soft">
                <iframe
                  src={youtubeEmbedUrl(sermon.external_video_id)}
                  title={`${post.title} 영상`}
                  loading="lazy"
                  allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                  referrerPolicy="strict-origin-when-cross-origin"
                  allowFullScreen
                  className="size-full border-0"
                />
              </div>
            )}
            {facts.some(([, value]) => value) && (
              <dl className="mt-3 grid gap-x-6 gap-y-1 rounded-card bg-soft p-4 sm:grid-cols-2">
                {facts
                  .filter(([, value]) => value)
                  .map(([label, value]) => (
                    <div key={label} className="flex gap-3">
                      <dt className="w-14 shrink-0 font-semibold">{label}</dt>
                      <dd className="min-w-0">{value}</dd>
                    </div>
                  ))}
              </dl>
            )}
          </section>
        )}

        {post.body && <div className="rich-text" dangerouslySetInnerHTML={{ __html: post.body }} />}

        {images.length > 0 && (
          <ul aria-label="사진" className={`grid gap-3 ${images.length > 1 ? "sm:grid-cols-2" : ""}`}>
            {images.map((image) => (
              <li key={image.id} className="min-w-0">
                <figure>
                  <a href={image.url} target="_blank" rel="noopener noreferrer" className="block">
                    <img
                      src={image.url}
                      alt={image.alt}
                      width={image.width ?? undefined}
                      height={image.height ?? undefined}
                      loading="lazy"
                      className={`h-auto w-full rounded-card border border-line ${images.length > 1 ? "aspect-[4/3] object-cover" : ""}`}
                    />
                    <span className="sr-only">크게 보기 (새 창)</span>
                  </a>
                  {image.caption && <figcaption className="mt-1 text-base text-muted">{image.caption}</figcaption>}
                </figure>
              </li>
            ))}
          </ul>
        )}

        {files.length > 0 && (
          <section className="rounded-card border border-line bg-surface p-4">
            <h2 className="text-lg font-bold">첨부 파일 {files.length}개</h2>
            <ul className="mt-2 space-y-2">
              {files.map((file) => (
                <li key={file.id}>
                  <a href={file.url} download={file.filename} className="flex min-h-14 items-center gap-3 rounded-lg border border-line px-3 py-2 hover:bg-soft">
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium leading-snug">{file.filename}</span>
                      <span className="block text-[0.95rem] text-muted">{formatBytes(file.size)}</span>
                    </span>
                    <span className="inline-flex shrink-0 items-center gap-1 font-semibold text-primary">
                      <Download className="size-5" aria-hidden />
                      받기
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>

      {(post.prev?.path || post.next?.path) && (
        <nav aria-label="이전 글과 다음 글">
          <ul className="border-t border-line">
            <Neighbor label="다음 글" post={post.next} icon={<ChevronUp className="size-4" aria-hidden />} />
            <Neighbor label="이전 글" post={post.prev} icon={<ChevronDown className="size-4" aria-hidden />} />
          </ul>
        </nav>
      )}
      {post.board.path && (
        <div className="mt-6 text-center">
          <SiteLink href={post.board.path} className="tap inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-8 font-semibold text-white hover:bg-primary-strong">
            <List className="size-5" aria-hidden />
            목록으로
          </SiteLink>
        </div>
      )}
    </article>
  );
}
