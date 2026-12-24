import type { PublicBlock } from "@/lib/api/types";

/**
 * 블록 렌더러(공개 화면과 CMS 미리보기가 같이 쓴다 — ADR-002).
 * 서버·클라이언트 컴포넌트 양쪽에서 import 할 수 있어야 하므로
 * 이 파일과 하위 블록 컴포넌트는 async 함수·server-only 모듈·브라우저 전용 API 를 쓰지 않는다.
 */
export function BlockRenderer({ blocks }: { blocks: PublicBlock[]; preview?: boolean }) {
  return (
    <div data-block-count={blocks.length}>
      {blocks.map((block) => (
        <section key={block.id} data-block-type={block.type} />
      ))}
    </div>
  );
}
