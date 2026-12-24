"use client";

import { PostView } from "@/components/site/PostView";
import { Spinner } from "@/components/ui/Feedback";
import type { PublicPost } from "@/lib/api/types";
import { usePublicTheme } from "@/lib/cms/usePublicTheme";
import { POST_COPY } from "@/lib/copy";
import { themeStyle } from "@/lib/site/theme";

import { LoadError, useGet } from "./shared";

/**
 * 저장된 초안을 방문자 화면 모습(PostView)으로 보여 준다.
 * CmsShell 이 /cms/preview/* 에서는 틀을 그리지 않으므로 화면 전체를 그대로 쓴다.
 */
export function PostPreview({ id }: { id: number }) {
  const preview = useGet<PublicPost>(`/posts/${id}/preview`);
  const theme = usePublicTheme();
  return (
    <div
      style={themeStyle(theme)}
      className="min-h-screen bg-paper text-ink"
      // 미리보기 안의 링크(목록으로 등)를 눌러도 다른 화면으로 가지 않는다. 파일 받기와 새 창 링크는 그대로 둔다.
      onClickCapture={(event) => {
        const anchor = (event.target as Element).closest("a[href]");
        if (anchor && anchor.closest("article") && !anchor.hasAttribute("download") && anchor.getAttribute("target") !== "_blank") {
          event.preventDefault();
          event.stopPropagation();
        }
      }}
    >
      {preview.error ? (
        <div className="p-4">
          <LoadError error={preview.error} onRetry={preview.reload} denied={POST_COPY.noPermissionPost} back={{ href: "/cms/posts", label: "게시글 목록" }} />
        </div>
      ) : !preview.data ? (
        <Spinner />
      ) : (
        <div className="mx-auto w-full max-w-content px-5 py-8">
          <p className="mb-4 rounded-lg bg-warn/10 px-3 py-2 text-center text-sm font-semibold text-warn">미리보기 · 방문자에게는 보이지 않는 화면입니다</p>
          <PostView post={preview.data} />
        </div>
      )}
    </div>
  );
}
