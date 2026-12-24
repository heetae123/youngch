"use client";

/** 백엔드에 연결하지 못했을 때 등. 원인 코드나 영문 메시지는 보여 주지 않는다. */
export default function SiteError({ reset, retry }: { error: Error & { digest?: string }; reset: () => void; retry?: () => void }) {
  return (
    <div className="container-page py-16 text-center">
      <h1 className="font-heading text-[1.75rem] font-bold text-primary">화면을 불러오지 못했습니다</h1>
      <p className="mt-4">잠시 뒤에 다시 시도해 주세요. 계속되면 교회 사무실로 알려 주세요.</p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <button type="button" onClick={() => (retry ?? reset)()} className="tap min-h-12 cursor-pointer rounded-lg bg-primary px-6 font-semibold text-white">
          다시 시도
        </button>
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages -- 오류 상태를 벗어나려면 문서를 새로 받는다 */}
        <a href="/" className="tap inline-flex min-h-12 items-center rounded-lg border border-primary px-6 font-semibold text-primary">
          홈으로
        </a>
      </div>
    </div>
  );
}
