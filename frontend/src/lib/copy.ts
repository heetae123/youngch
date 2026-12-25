/**
 * 마이크로카피 SSOT. 상태·권한·유형처럼 API 가 코드값으로 주는 것을 사람 말로 바꾼다.
 * 화면에 영어 raw 값(draft, restricted, post.edit …)을 그대로 보여 주지 않는다.
 */
import type { AccessLevel, AssetKind, AttachmentRole, BlockType, BoardType, ContentStatus, MenuPublicState, MenuTargetType } from "@/lib/api/types";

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
  "backup.create": "백업 만들기",
  "backup.verify": "백업 복원 검증",
  "backup.restore": "백업 복원",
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
    body: "주소가 바뀌었거나 삭제된 페이지일 수 있습니다. 아래에서 찾아보세요.",
  },
  gone: {
    title: "삭제된 페이지입니다",
    body: "이 주소의 내용은 더 이상 제공되지 않습니다.",
  },
  conflict: "다른 사람이 먼저 수정했습니다. 최신 내용을 다시 불러온 뒤 변경해 주세요.",
  unsavedLeave: "저장하지 않은 변경이 있습니다. 이 화면을 떠날까요?",
  unsavedClose: "입력한 내용이 저장되지 않았습니다. 이 창을 닫을까요?",
  draftNotice: "초안은 게시하기 전까지 방문자에게 보이지 않습니다.",
  noPermission: {
    title: "이 화면을 볼 권한이 없습니다",
    body: "필요한 작업이라면 시스템 관리자에게 권한을 요청해 주세요.",
  },
  altHint: "사진을 볼 수 없는 방문자에게 소리 내어 읽어 주는 설명입니다. 예) 부활절 예배에서 찬양하는 성가대",
  privateAssetWarning: "‘관리자만’으로 설정된 파일입니다. 글에 넣어도 방문자에게는 보이지 않습니다.",
} as const;

// ---- 게시판·게시글 관리 화면 ----------------------------------------------
export const LIST_STYLE_LABEL: Record<string, string> = {
  list: "목록형(제목을 한 줄씩)",
  card: "카드형(제목과 대표 이미지)",
  gallery: "사진형(큰 사진 위주)",
  video: "영상형(영상 미리보기)",
};

export const BOARD_STATUS_HINT: Record<string, string> = {
  active: "글을 쓸 수 있고, 공개 게시판이면 방문자에게 보입니다.",
  hidden: "방문자에게는 보이지 않습니다. 관리 화면에서는 계속 쓸 수 있습니다.",
  archived: "더 이상 쓰지 않는 게시판입니다. 방문자에게 보이지 않고 글은 보관됩니다.",
};

export const WORSHIP_TYPES = ["주일예배", "수요예배", "금요기도회", "새벽기도회", "특별집회"] as const;

export const POST_COPY = {
  restrictedBoard: "제한 게시판 — 게시해도 방문자에게는 보이지 않습니다",
  noPublish: "게시 권한이 없습니다. 초안을 저장한 뒤 게시 승인자에게 알려 주세요.",
  noEdit: "이 글을 고칠 권한이 없습니다. 내용을 볼 수만 있습니다.",
  noPermissionPost: "이 글을 볼 권한이 없습니다. 담당하는 게시판의 글만 열 수 있습니다.",
  previewSaved: "미리보기는 마지막으로 저장한 초안을 보여 줍니다.",
} as const;

/** 페이지 편집기 문구. */
export const PAGE_COPY = {
  noPublish: "게시 권한이 없습니다. 게시 승인자에게 요청해 주세요.",
  noEdit: "이 페이지를 고칠 권한이 없습니다.",
  noAccess: "이 페이지를 볼 권한이 없습니다. 담당자로 지정된 페이지만 열 수 있습니다.",
  publishConfirm: "방문자 화면에 바로 반영됩니다. 게시할까요?",
  unpublishConfirm: "방문자는 이 페이지를 더 이상 볼 수 없게 됩니다. 내용은 지워지지 않으며 언제든 다시 게시할 수 있습니다.",
  discardConfirm: "저장해 둔 초안과 화면의 수정 내용이 모두 사라지고, 지금 게시 중인 내용으로 돌아갑니다. 되돌릴 수 없습니다.",
  restoreConfirm: "이 버전의 내용으로 방문자 화면이 바로 바뀝니다. 지금 편집 중인 초안은 그대로 남습니다.",
  previewNotice: "미리보기는 저장한 초안 기준입니다.",
  pageInUse: "메뉴에 연결돼 있거나 홈 화면으로 지정된 페이지는 지울 수 없습니다. 먼저 메뉴에서 연결을 해제해 주세요.",
  restrictedBoard: "제한 게시판 — 방문자에게는 글이 보이지 않습니다",
  restrictedPage: "방문자에게는 내용 대신 “준비 중” 안내가 보입니다.",
  linkHint: "사이트 안 주소는 /로 시작합니다. 예: /worship/guide (바깥 주소는 https://…)",
  explain: "페이지는 배너·글·사진 같은 ‘블록’을 위에서 아래로 쌓아 만듭니다. 만든 페이지는 메뉴 관리에서 메뉴에 연결해야 방문자가 메뉴로 찾아올 수 있습니다.",
} as const;

// ---- 관리: 변경 이력 ----------------------------------------------------
export const AUDIT_RESOURCE_LABEL: Record<string, string> = {
  user: "계정",
  role: "역할",
  page: "페이지",
  post: "게시글",
  board: "게시판",
  menu: "메뉴",
  mediaasset: "사진·파일",
  sitesetting: "사이트 설정",
  themesetting: "테마(색·글꼴)",
  urlroute: "주소",
  urlredirect: "주소 연결",
  backupcatalog: "백업",
};

export const SITE_SETTING_LABEL: Record<string, string> = {
  identity: "교회 이름·로고",
  contact: "연락처",
  footer: "바닥글",
  social: "소셜 링크",
  seo: "검색 노출 기본값",
  verification: "검색 사이트 소유 확인",
  home: "홈 화면 지정",
};

/** 감사 기록 summary 의 key → 사람 말. */
export const AUDIT_KEY_LABEL: Record<string, string> = {
  title: "제목",
  name: "이름",
  label: "이름",
  description: "설명",
  status: "상태",
  status_code: "방식",
  access: "공개 범위",
  version: "버전",
  from_version: "복원한 버전",
  change_note: "변경 메모",
  blocks: "블록 수",
  board_id: "게시판",
  page_id: "페이지",
  parent_id: "상위 메뉴 번호",
  pinned: "상단 고정",
  path: "주소",
  slug: "영문 이름",
  type: "종류",
  target: "대상",
  target_type: "연결 종류",
  target_path: "새 주소",
  source_path: "옛 주소",
  source_query: "옛 주소 뒤의 조건(? 뒤)",
  is_active: "사용 여부",
  note: "메모",
  hit_count: "사용 횟수",
  last_hit_at: "마지막 사용",
  created_at: "만든 시각",
  updated_at: "수정 시각",
  id: "번호",
  username: "아이디",
  role_codes: "역할",
  code: "역할 코드",
  fields: "바꾼 항목",
  capabilities: "전체 권한",
  board_permissions: "게시판별 위임",
  page_permissions: "페이지별 위임",
  action: "허용 동작",
  scope: "범위",
  must_change_password: "다음 로그인 때 비밀번호 변경",
  visible: "메뉴에 보이기",
  external_url: "외부 주소",
  open_in_new_tab: "새 창으로 열기",
  requirement_id: "요구사항 번호",
  revision: "저장 횟수",
  key: "설정 항목",
  tokens: "색·모양 값",
  color_primary: "대표 색",
  color_accent: "강조 색",
  color_bg: "바탕 색",
  color_surface: "카드 색",
  color_text: "글자 색",
  font_heading: "제목 글꼴",
  radius: "모서리 둥글기",
  settings: "게시판 설정",
  page_size: "한 화면 글 수",
  list_style: "목록 모양",
  show_author: "작성자 표시",
  show_view_count: "조회수 표시",
  size: "크기",
  mime: "파일 형식",
  visibility: "파일 공개",
  noindex: "검색에서 숨기기",
  og_asset_id: "공유 대표 사진",
  kind: "백업 종류",
  email: "이메일",
  display_name: "이름",
  restored: "복원",
  before: "이전",
  after: "이후",
  from: "이전",
  to: "이후",
  items: "항목",
  order: "순서",
  count: "개수",
  sort_order: "순서",
  id_list: "대상 번호",
};

// ---- 관리: 역할·권한 ----------------------------------------------------
export const CAPABILITY_GROUPS: { title: string; note?: string; codes: string[] }[] = [
  { title: "화면 구성", note: "'편집'은 초안을 만들고 고치는 일, '게시'는 방문자에게 보이게 하는 일입니다.", codes: ["menu.manage", "page.edit", "page.publish"] },
  { title: "게시판", note: "'편집'만 있는 사람은 글을 쓸 수 있지만 게시는 승인하는 사람이 해야 합니다.", codes: ["board.manage", "post.edit", "post.publish"] },
  { title: "파일", codes: ["media.upload", "media.manage"] },
  { title: "사이트", codes: ["site.manage", "seo.manage"] },
  { title: "관리", note: "민감한 권한입니다. 꼭 필요한 사람에게만 주세요.", codes: ["user.manage", "audit.view", "ops.manage"] },
];

export const CAPABILITY_HELP: Record<string, string> = {
  "site.manage": "교회 이름·연락처·색상 같은 사이트 전체 설정을 바꿉니다.",
  "menu.manage": "홈페이지 위쪽 메뉴를 추가·이동·숨깁니다.",
  "page.edit": "모든 페이지의 초안을 만들고 고칩니다. 방문자에게는 아직 안 보입니다.",
  "page.publish": "모든 페이지를 방문자에게 보이게 하거나 내리고, 이전 버전으로 되돌립니다.",
  "board.manage": "게시판을 새로 만들고 설정을 바꿉니다.",
  "post.edit": "모든 게시판에서 글 초안을 쓰고 고칩니다. 방문자에게는 아직 안 보입니다.",
  "post.publish": "모든 게시판의 글을 방문자에게 보이게 하거나 내립니다.",
  "media.upload": "사진·파일을 올립니다.",
  "media.manage": "올라온 모든 사진·파일을 고치고 지우며 공개 범위를 정합니다.",
  "seo.manage": "페이지 주소, 옛 주소 연결, 검색 노출 정보를 관리합니다.",
  "user.manage": "계정을 만들고 역할과 권한을 정합니다.",
  "audit.view": "누가 무엇을 바꿨는지 기록을 봅니다.",
  "ops.manage": "서버 상태와 백업 현황을 봅니다.",
};

export const GRANT_ACTION_LABEL: Record<string, string> = {
  "post.edit": "초안 작성·수정",
  "post.publish": "게시·복원",
  "page.edit": "초안 작성·수정",
  "page.publish": "게시·복원",
};

export const GRANT_SCOPE_LABEL: Record<string, string> = {
  all: "게시판 전체 글",
  own: "본인이 쓴 글만",
};

export const SYSTEM_ROLE_NAME: Record<string, string> = {
  sysadmin: "시스템 관리자",
  publisher: "게시 승인자",
  "content-manager": "콘텐츠 관리자",
  "dept-editor": "부서 편집자",
};

// ---- 관리: 주소·SEO -----------------------------------------------------
export const REDIRECT_STATUS_LABEL: Record<301 | 308 | 410, { short: string; help: string }> = {
  301: { short: "301 영구 이동", help: "주소가 완전히 바뀌었다고 알려 주고 새 주소로 보냅니다. 대부분은 이것을 고르세요." },
  308: { short: "308 영구 이동(방식 유지)", help: "301과 같지만 입력 양식 전송 같은 요청 방식까지 그대로 넘깁니다. 특별한 이유가 있을 때만 씁니다." },
  410: { short: "410 삭제됨", help: "이 주소의 내용은 없앴다고 알려 줍니다. 새 주소로 보내지 않습니다." },
};

export const SEO_ISSUE_GUIDE: Record<string, { title: string; fix: string }> = {
  redirect_shadowed: { title: "주소 연결이 동작하지 않습니다", fix: "같은 주소를 쓰는 페이지·게시판이 있습니다. 주소 연결을 끄거나 지우고, 페이지 주소를 확인해 주세요." },
  redirect_target_invalid: { title: "새 주소가 우리 홈페이지 주소가 아닙니다", fix: "새 주소를 / 로 시작하는 홈페이지 안의 주소로 고쳐 주세요." },
  redirect_loop: { title: "주소가 서로를 가리키며 맴돕니다", fix: "연결 중 하나를 고쳐 마지막 도착 주소가 실제 페이지가 되게 해 주세요." },
  redirect_chain: { title: "주소가 여러 번 옮겨 갑니다", fix: "새 주소를 중간 주소가 아니라 마지막 도착 주소로 바꿔 주세요." },
  redirect_target_not_found: { title: "새 주소에 보여 줄 내용이 없습니다", fix: "대상 페이지를 게시하거나, 새 주소를 있는 페이지로 바꿔 주세요." },
  redirect_target_restricted: { title: "새 주소가 '준비 중' 안내로 연결됩니다", fix: "공개 승인 전이면 그대로 두어도 됩니다. 아니면 공개된 주소로 바꿔 주세요." },
  redirect_target_redirects: { title: "새 주소가 또 다른 주소로 옮겨 갑니다", fix: "새 주소를 '대표 주소'로 바꾸면 한 번에 도착합니다." },
  page_without_route: { title: "주소가 없는 게시된 페이지", fix: "페이지 편집 화면에서 주소를 정해 주세요. 주소가 없으면 방문자가 들어올 수 없습니다." },
  board_without_route: { title: "주소가 없는 게시판", fix: "게시판 설정에서 주소를 정해 주세요." },
  page_missing_description: { title: "검색 결과에 보일 설명이 없는 페이지", fix: "페이지 편집 화면의 '검색 노출' 칸에 한두 문장 설명을 적어 주세요. 없어도 열리지만, 검색 결과가 덜 친절해집니다." },
  menu_target_restricted: { title: "메뉴가 '준비 중' 안내로 연결됩니다", fix: "공개 승인 전이면 정상입니다. 숨기려면 메뉴 관리에서 '메뉴에 보이기'를 꺼 주세요." },
  menu_target_not_public: { title: "메뉴가 게시되지 않은 내용을 가리킵니다", fix: "대상을 게시하거나, 메뉴 관리에서 연결을 바꾸거나 메뉴를 숨겨 주세요." },
};

export const LEGACY_ENTITY_LABEL: Record<string, string> = {
  post: "게시글",
  board: "게시판",
  page: "페이지",
  asset: "사진·파일",
  menu: "메뉴",
};

export const LEGACY_SOURCE_LABEL: Record<string, string> = {
  kaya: "기존 홈페이지(카야)",
  sample_json: "연습용 샘플 자료",
};

export const MIGRATION_MODE_LABEL: Record<string, string> = {
  inspect: "원본 조사",
  dry_run: "모의 실행",
  import: "이관",
  verify: "대조 확인",
};

export const MIGRATION_STATUS_LABEL: Record<string, string> = {
  running: "실행 중",
  succeeded: "성공",
  failed: "실패",
};

// ---- 관리: 운영 ---------------------------------------------------------
export const ENVIRONMENT_LABEL: Record<string, string> = {
  dev: "개발(시험용)",
  development: "개발(시험용)",
  local: "개발(시험용)",
  test: "검증",
  staging: "검증",
  prod: "운영(실제 홈페이지)",
  production: "운영(실제 홈페이지)",
};

export const BACKUP_KIND_LABEL: Record<string, string> = { db: "데이터베이스", media: "사진·파일" };
export const BACKUP_VERIFY_LABEL: Record<string, string> = {
  pending: "복원 확인 안 함",
  passed: "복원 확인 통과",
  failed: "복원 확인 실패",
};

export const ASSET_KIND_LABEL: Record<AssetKind, string> = {
  image: "사진",
  document: "문서",
  other: "기타 파일",
};

export const ASSET_VISIBILITY_LABEL: Record<"public" | "private", string> = {
  public: "공개 글에 쓰이면 방문자에게 보임",
  private: "관리자만",
};

export const ASSET_USAGE_LABEL: Record<"page" | "post" | "site" | "seo", string> = {
  page: "페이지",
  post: "게시글",
  site: "사이트 설정",
  seo: "검색 노출 이미지",
};
