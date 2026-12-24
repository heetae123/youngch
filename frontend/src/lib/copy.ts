/**
 * 마이크로카피 SSOT. 상태·권한·유형처럼 API 가 코드값으로 주는 것을 사람 말로 바꾼다.
 * 화면에 영어 raw 값(draft, restricted, post.edit …)을 그대로 보여 주지 않는다.
 */
import type { AccessLevel, AttachmentRole, BlockType, BoardType, ContentStatus, MenuPublicState, MenuTargetType } from "@/lib/api/types";

export const STATUS_LABEL: Record<ContentStatus, string> = {
  draft: "초안",
  published: "게시됨",
  hidden: "숨김",
};

export const ACCESS_LABEL: Record<AccessLevel, string> = {
  public: "공개",
  restricted: "제한(승인 전 비공개)",
};

export const BOARD_STATUS_LABEL: Record<string, string> = {
  active: "운영 중",
  hidden: "숨김",
  archived: "보관",
};

export const BOARD_TYPE_LABEL: Record<BoardType, string> = {
  general: "일반 게시판",
  video: "영상 게시판",
  document: "문서 게시판",
  gallery: "갤러리 게시판",
  department: "부서 게시판",
};

export const MENU_TARGET_LABEL: Record<MenuTargetType, string> = {
  container: "묶음(하위 메뉴만)",
  page: "페이지",
  board: "게시판",
  external: "외부 링크",
};

export const MENU_STATE_LABEL: Record<MenuPublicState, string> = {
  ok: "방문자에게 보임",
  restricted: "제한 안내로 연결",
  unpublished: "대상이 게시되지 않아 숨겨짐",
  no_route: "주소가 없어 숨겨짐",
  hidden: "메뉴 숨김",
};

export const ATTACHMENT_ROLE_LABEL: Record<AttachmentRole, string> = {
  file: "첨부 파일",
  image: "사진",
  cover: "대표 이미지",
  inline: "본문 이미지",
};

export const BLOCK_LABEL: Record<BlockType, string> = {
  hero: "배너",
  text: "글",
  image: "사진",
  image_list: "사진 목록",
  video: "영상",
  button: "버튼",
  board_latest: "게시판 최신 글",
  gallery: "갤러리",
  worship_schedule: "예배 안내",
  people: "섬기는 분",
  history: "연혁",
  map: "오시는 길",
  columns: "단 나누기",
  spacer: "여백",
};

/** 감사 기록의 action 코드 → 사람 말. 없는 코드는 그대로 보여 주되 목록에 추가한다. */
export const AUDIT_ACTION_LABEL: Record<string, string> = {
  "auth.login": "로그인",
  "auth.login_failed": "로그인 실패",
  "auth.logout": "로그아웃",
  "auth.password_changed": "비밀번호 변경",
  "user.create": "계정 생성",
  "user.update": "계정 수정",
  "user.set_password": "비밀번호 재설정",
  "role.create": "역할 생성",
  "role.update": "역할 수정",
  "role.delete": "역할 삭제",
  "site.update": "사이트 설정 변경",
  "theme.update": "테마 변경",
  "menu.create": "메뉴 추가",
  "menu.update": "메뉴 수정",
  "menu.delete": "메뉴 삭제",
  "menu.reorder": "메뉴 순서 변경",
  "page.create": "페이지 생성",
  "page.update": "페이지 정보 수정",
  "page.draft_saved": "페이지 초안 저장",
  "page.draft_discarded": "페이지 초안 폐기",
  "page.publish": "페이지 게시",
  "page.unpublish": "페이지 게시 취소",
  "page.restore": "페이지 이전 버전 복원",
  "page.delete": "페이지 삭제",
  "board.create": "게시판 생성",
  "board.update": "게시판 수정",
  "board.access_changed": "게시판 공개 범위 변경",
  "board.delete": "게시판 삭제",
  "post.create": "게시글 작성",
  "post.draft_saved": "게시글 초안 저장",
  "post.draft_discarded": "게시글 초안 폐기",
  "post.publish": "게시글 게시",
  "post.unpublish": "게시글 게시 취소",
  "post.pin": "상단 고정 변경",
  "post.restore": "게시글 이전 버전 복원",
  "post.delete": "게시글 삭제",
  "post.undelete": "게시글 복구",
  "media.upload": "파일 업로드",
  "media.update": "파일 정보 수정",
  "media.delete": "파일 삭제",
  "seo.update": "검색 노출 정보 수정",
  "route.set_primary": "주소 변경",
  "route.update": "주소 상태 변경",
  "route.delete": "옛 주소 삭제",
  "redirect.create": "주소 연결 추가",
  "redirect.update": "주소 연결 수정",
  "redirect.delete": "주소 연결 삭제",
};

export const COPY = {
  siteName: "영흥교회",
  loading: "불러오는 중입니다…",
  saving: "저장하는 중…",
  saved: "저장했습니다.",
  empty: {
    posts: "아직 등록된 글이 없습니다.",
    search: "검색 결과가 없습니다. 다른 낱말로 찾아보세요.",
    media: "올린 파일이 없습니다. 파일을 올려 주세요.",
  },
  restricted: {
    title: "준비 중인 메뉴입니다",
    body: "이 메뉴는 교회의 공개 범위 승인 절차가 끝난 뒤 열립니다. 필요한 내용은 교회 사무실로 문의해 주세요.",
  },
  notFound: {
    title: "페이지를 찾을 수 없습니다",
    body: "주소가 바뀌었거나 삭제된 페이지일 수 있습니다. 아래 메뉴에서 찾아보세요.",
  },
  gone: {
    title: "삭제된 페이지입니다",
    body: "이 주소의 내용은 더 이상 제공되지 않습니다.",
  },
  conflict: "다른 사람이 먼저 수정했습니다. 최신 내용을 다시 불러온 뒤 변경해 주세요.",
  unsavedLeave: "저장하지 않은 변경이 있습니다. 이 화면을 떠날까요?",
  draftNotice: "초안은 게시하기 전까지 방문자에게 보이지 않습니다.",
} as const;
