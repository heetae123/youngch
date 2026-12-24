import type { AdminRole } from "@/lib/api/types";
import { CAPABILITY_HELP } from "@/lib/copy";

export interface Names {
  boards: Map<number, string>;
  pages: Map<number, string>;
}

const CAP_PHRASE: Record<string, string> = {
  "site.manage": "사이트 설정 변경",
  "menu.manage": "메뉴 관리",
  "page.edit": "모든 페이지 편집",
  "page.publish": "모든 페이지 게시",
  "board.manage": "게시판 설정",
  "post.edit": "모든 게시판 글쓰기",
  "post.publish": "모든 게시판 글 게시",
  "media.upload": "파일 올리기",
  "media.manage": "파일 관리",
  "seo.manage": "주소·검색 노출 관리",
  "user.manage": "계정·권한 관리",
  "audit.view": "변경 이력 보기",
  "ops.manage": "운영·백업 확인",
};

/** 역할이 할 수 있는 일을 문장으로. */
export function roleSummary(role: Pick<AdminRole, "capabilities" | "board_permissions" | "page_permissions">, names: Names): string[] {
  const sentences: string[] = [];
  const caps = role.capabilities.filter((code) => code in CAPABILITY_HELP);
  if (caps.length === Object.keys(CAPABILITY_HELP).length) return ["홈페이지 관리의 모든 일을 할 수 있습니다."];
  if (caps.length) sentences.push(`홈페이지 전체에서 ${caps.map((code) => CAP_PHRASE[code]).join(", ")} 권한이 있습니다.`);

  const boardIds = Array.from(new Set(role.board_permissions.map((row) => row.board_id)));
  for (const id of boardIds) {
    const rows = role.board_permissions.filter((row) => row.board_id === id);
    const name = names.boards.get(id) ?? `게시판 ${id}번`;
    const part = (action: string, verb: string) => {
      const row = rows.find((item) => item.action === action);
      return row ? `${row.scope === "own" ? "본인이 쓴 글" : "모든 글"}${verb}` : "";
    };
    const edit = part("post.edit", "의 초안을 작성·수정");
    const publish = part("post.publish", "을 게시");
    const can = [edit, publish].filter(Boolean).join("하고, ");
    const warn = edit && !publish && !caps.includes("post.publish") ? " 게시는 승인하는 사람이 합니다." : "";
    sentences.push(`'${name}' 게시판에서 ${can}할 수 있습니다.${warn}`);
  }

  const pageIds = Array.from(new Set(role.page_permissions.map((row) => row.page_id)));
  for (const id of pageIds) {
    const actions = role.page_permissions.filter((row) => row.page_id === id).map((row) => row.action);
    const name = names.pages.get(id) ?? `페이지 ${id}번`;
    const edit = actions.includes("page.edit");
    const publish = actions.includes("page.publish");
    const can = edit && publish ? "초안을 작성·수정하고 게시" : edit ? "초안을 작성·수정" : "내용을 게시";
    const warn = edit && !publish && !caps.includes("page.publish") ? " 게시는 승인하는 사람이 합니다." : "";
    sentences.push(`'${name}' 페이지의 ${can}할 수 있습니다.${warn}`);
  }

  return sentences.length ? sentences : ["아직 할 수 있는 일이 없습니다. 아래에서 권한이나 위임을 골라 주세요."];
}
