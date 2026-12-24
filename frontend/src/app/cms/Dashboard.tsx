"use client";

import { FilePlus2, FileText, FolderOpen, Home, Image as ImageIcon, MessagesSquare, Upload } from "lucide-react";
import Link from "next/link";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { Badge } from "@/components/ui/Badge";
import { buttonClass } from "@/components/ui/Button";
import { Card, Spinner } from "@/components/ui/Feedback";
import { adminApi } from "@/lib/api/client";
import type { AuditEntry, Dashboard as DashboardData } from "@/lib/api/types";
import { canSeePages, canSeePosts, canUseMedia, hasCap, useSession } from "@/lib/cms/session";
import { LoadError } from "@/lib/cms/states";
import { useResource } from "@/lib/cms/useResource";
import { AUDIT_ACTION_LABEL, SITE_SETTING_LABEL } from "@/lib/copy";
import { formatDateTime } from "@/lib/format";

const TYPE_LABEL = { page: "페이지", post: "게시글", board: "게시판" } as const;

/** 서버가 이름 없는 대상에 붙이는 내부 표기("ThemeSetting object (1)")는 보여 주지 않는다. */
function targetName(entry: AuditEntry): string {
  if (/object \(.+\)$/.test(entry.resource_label) || entry.action.startsWith("auth.")) return "";
  // 사이트 설정은 대상 이름이 내부 키(home, seo …)라서 화면 이름으로 바꿔 보여 준다.
  if (entry.action.startsWith("site.")) return SITE_SETTING_LABEL[entry.resource_label] ?? entry.resource_label;
  return entry.resource_label;
}

function Empty({ text }: { text: string }) {
  return <p className="py-2 text-muted">{text}</p>;
}

export function Dashboard() {
  const { me } = useSession();
  const { data, error, reload } = useResource(() => adminApi.get<DashboardData>("/dashboard"), "dashboard");

  const tiles = data
    ? [
        { show: canSeePages(me), href: "/cms/pages", label: "페이지", count: data.counts.pages, icon: FileText },
        { show: canSeePosts(me), href: "/cms/posts", label: "게시글", count: data.counts.posts, icon: MessagesSquare },
        { show: hasCap(me, "board.manage"), href: "/cms/boards", label: "게시판", count: data.counts.boards, icon: FolderOpen },
        { show: canUseMedia(me), href: "/cms/media", label: "사진·파일", count: data.counts.media, icon: ImageIcon },
      ].filter((tile) => tile.show)
    : [];

  return (
    <div className="mx-auto max-w-5xl">
      <CmsPageHeader title={`안녕하세요, ${me.display_name || me.username}님`} description="오늘 할 일을 골라 주세요." />

      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        {canSeePosts(me) ? (
          <Link href="/cms/posts/new" className={buttonClass("primary")}>
            <FilePlus2 className="size-5" aria-hidden />
            {hasCap(me, "post.edit", "post.publish") ? "새 공지 쓰기" : "새 글 쓰기"}
          </Link>
        ) : null}
        {hasCap(me, "page.edit", "page.publish") ? (
          <Link href="/cms/pages/home" className={buttonClass("secondary")}>
            <Home className="size-5" aria-hidden /> 홈페이지 편집
          </Link>
        ) : null}
        {canUseMedia(me) ? (
          <Link href="/cms/media" className={buttonClass("secondary")}>
            <Upload className="size-5" aria-hidden /> 사진·파일 올리기
          </Link>
        ) : null}
      </div>

      {error ? (
        <LoadError error={error} onRetry={reload} />
      ) : !data ? (
        <Spinner />
      ) : (
        <div className="flex flex-col gap-6">
          {tiles.length ? (
            <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {tiles.map((tile) => (
                <li key={tile.href}>
                  <Link href={tile.href} className="flex h-full flex-col gap-1 rounded-xl border border-line bg-surface p-4 hover:border-primary hover:bg-soft">
                    <span className="flex items-center gap-2 text-muted">
                      <tile.icon className="size-5" aria-hidden /> {tile.label}
                    </span>
                    <span className="text-3xl font-bold text-primary">{tile.count.toLocaleString("ko-KR")}<span className="ml-1 text-base font-medium text-muted">개</span></span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : null}

          <div className="grid items-start gap-6 xl:grid-cols-2">
            <Card title="게시를 기다리는 초안">
              {data.pending.length === 0 ? (
                <Empty text="게시를 기다리는 초안이 없습니다. 모두 반영되었습니다." />
              ) : (
                <ul className="-my-2 divide-y divide-line">
                  {data.pending.map((item) => (
                    <li key={`${item.type}-${item.id}`}>
                      <Link href={`/cms/${item.type === "page" ? "pages" : "posts"}/${item.id}`} className="tap flex flex-col gap-1 rounded-lg py-3 hover:bg-soft">
                        <span className="flex items-start gap-2">
                          <Badge tone="warn">{TYPE_LABEL[item.type]}</Badge>
                          <span className="min-w-0 font-semibold">{item.title || "(제목 없음)"}</span>
                        </span>
                        <span className="text-sm text-muted">
                          {item.updated_by ? `${item.updated_by.name} · ` : ""}
                          {formatDateTime(item.updated_at)}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card title="최근 활동">
              {data.recent_activity.length === 0 ? (
                <Empty text="아직 기록된 활동이 없습니다." />
              ) : (
                <ul className="-my-2 divide-y divide-line">
                  {data.recent_activity.map((entry) => (
                    <li key={entry.id} className="py-2.5">
                      <p>
                        <span className="font-semibold">{AUDIT_ACTION_LABEL[entry.action] ?? entry.action}</span>
                        {targetName(entry) ? <span> · {targetName(entry)}</span> : null}
                      </p>
                      <p className="text-sm text-muted">
                        {entry.actor?.name ?? "시스템"} · {formatDateTime(entry.created_at)}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          {data.restricted.length > 0 ? (
            <Card title="제한(승인 전 비공개) 중인 메뉴">
              <p className="mb-3 text-muted">
                교인의 개인정보 등이 담길 수 있어, 교회의 공개 범위 정책이 승인될 때까지 방문자에게는 ‘준비 중’ 안내만 보입니다(정책 승인 대기).
              </p>
              <ul className="flex flex-wrap gap-2">
                {data.restricted.map((item) => {
                  const href = item.type === "page" ? `/cms/pages/${item.id}` : hasCap(me, "board.manage") ? "/cms/boards" : null;
                  const body = (
                    <>
                      <span className="text-sm text-muted">{TYPE_LABEL[item.type]}</span> <span className="font-semibold">{item.title}</span>
                    </>
                  );
                  const className = "tap inline-flex items-center gap-2 rounded-lg border border-line px-3";
                  return (
                    <li key={`${item.type}-${item.id}`}>
                      {href ? (
                        <Link href={href} className={`${className} hover:bg-soft`}>
                          {body}
                        </Link>
                      ) : (
                        <span className={className}>{body}</span>
                      )}
                    </li>
                  );
                })}
              </ul>
            </Card>
          ) : null}
        </div>
      )}
    </div>
  );
}
