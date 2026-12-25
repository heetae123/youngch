/**
 * API 타입 (docs/03-api-contract.md 와 1:1).
 * 계약이 바뀌면 이 파일을 먼저 고친다. 화면 코드는 여기 타입만 쓴다.
 */

// ---- 공통 -------------------------------------------------------------
export interface Paginated<T> {
  count: number;
  page: number;
  page_size: number;
  total_pages: number;
  results: T[];
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    fields?: Record<string, unknown>;
    request_id?: string;
    current_lock_version?: number;
    current_revision?: number;
    retry_after?: number;
  };
}

export type AssetKind = "image" | "document" | "other";

export interface Asset {
  id: string;
  url: string;
  filename: string;
  mime: string;
  size: number;
  kind: AssetKind;
  width: number | null;
  height: number | null;
  alt: string;
  caption?: string;
}

export interface AdminAsset extends Asset {
  visibility: "public" | "private";
  sha256: string;
  created_at: string;
  created_by: { id: number; name: string } | null;
  admin_url: string;
  in_use: boolean;
  usage?: AssetUsage[];
}

export interface AssetUsage {
  type: "page" | "post" | "site" | "seo";
  id: number;
  title: string;
  published: boolean;
}

export interface Seo {
  title: string;
  description: string;
  canonical: string | null;
  og_image: string | null;
  noindex: boolean;
}

// ---- 공개: 사이트·메뉴 --------------------------------------------------
export interface ThemeTokens {
  color_primary?: string;
  color_accent?: string;
  color_bg?: string;
  color_surface?: string;
  color_text?: string;
  font_heading?: "serif" | "sans";
  radius?: "none" | "sm" | "md" | "lg";
}

export interface LinkItem {
  label: string;
  href: string;
}

export interface PublicSite {
  identity: { name: string; tagline: string; logo: Asset | null };
  contact: { address: string; phone: string; fax: string; email: string; office_hours: string };
  footer: { copyright: string; links: LinkItem[] };
  social: { youtube: string; instagram: string; blog: string };
  seo: { default_title: string; title_suffix: string; default_description: string; og_image: string | null };
  verification: { naver: string; google: string };
  theme: ThemeTokens;
  home_page_slug: string | null;
}

export type MenuTargetType = "container" | "page" | "board" | "external";

export interface MenuNode {
  id: number;
  label: string;
  type: MenuTargetType;
  href: string | null;
  new_tab: boolean;
  restricted: boolean;
  children: MenuNode[];
}

export type Resolved =
  | { kind: "home" }
  | { kind: "page"; canonical_path: string; page_slug: string }
  | { kind: "board"; canonical_path: string; board_slug: string }
  | { kind: "post"; canonical_path: string; board_slug: string; post_id: number }
  | { kind: "redirect"; location: string; status: 301 | 308 }
  | { kind: "gone" }
  | { kind: "restricted"; title: string }
  | { kind: "not_found" };

// ---- 공개: 페이지·블록 --------------------------------------------------
export type BlockType =
  | "hero"
  | "text"
  | "image"
  | "image_list"
  | "video"
  | "button"
  | "board_latest"
  | "gallery"
  | "worship_schedule"
  | "people"
  | "history"
  | "map"
  | "columns"
  | "spacer";

export interface BlockData {
  assets?: Record<string, Asset>;
  posts?: PostSummary[];
  board?: { slug: string; name: string; path: string | null } | null;
  /** 미리보기의 hero 블록에만 온다: 지금이 노출 기간 밖이면 true. */
  outside_window?: boolean;
}

/** config 의 모양은 type 별로 다르다(계약서 2.7 표). 렌더러에서 type 으로 좁혀 쓴다. */
export interface PublicBlock {
  id: number;
  type: BlockType;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  config: Record<string, any>;
  data?: BlockData;
}

export interface PublicPage {
  id: number;
  slug: string;
  title: string;
  path: string | null;
  updated_at: string;
  blocks: PublicBlock[];
  seo: Seo;
}

// ---- 공개: 게시판 -------------------------------------------------------
export type BoardType = "general" | "video" | "document" | "gallery" | "department";
export type BoardListStyle = "list" | "card" | "gallery" | "video";

export interface BoardSettings {
  page_size: number;
  list_style: BoardListStyle;
  show_author: boolean;
  show_view_count?: boolean;
}

export interface PublicBoard {
  id: number;
  slug: string;
  name: string;
  type: BoardType;
  description: string;
  path: string | null;
  settings: BoardSettings;
  seo: Seo;
}

export interface Sermon {
  preached_on: string | null;
  preacher: string;
  scripture: string;
  worship_type: string;
  video_provider: "youtube";
  external_video_id: string;
}

export interface PostSummary {
  id: number;
  title: string;
  path: string | null;
  author: string | null;
  published_at: string | null;
  pinned: boolean;
  excerpt: string;
  cover: Asset | null;
  attachment_count: number;
  /** 게시판 설정에서 조회수를 숨기면 null */
  view_count: number | null;
  sermon: Sermon | null;
}

export interface PostNeighbor {
  id: number;
  title: string;
  path: string | null;
}

export interface PublicPost extends PostSummary {
  body: string;
  images: Asset[];
  files: Asset[];
  prev: PostNeighbor | null;
  next: PostNeighbor | null;
  board: { slug: string; name: string; path: string | null; type: BoardType };
  seo: Seo;
}

export interface SearchResult {
  type: "page" | "post";
  title: string;
  path: string;
  excerpt: string;
  published_at: string | null;
  board_name: string | null;
}

export interface SitemapData {
  urls: { path: string; lastmod: string | null }[];
}

// ---- 관리: 화면 공통값 --------------------------------------------------
/** GET /admin/config. 서버가 정하는 한도·규칙. 화면에 같은 값을 따로 적지 않는다. */
export interface CmsConfig {
  /** 사이트 설정의 교회 이름 */
  site_name: string;
  upload: { max_bytes: number; extensions: Record<AssetKind, string[]> };
  menu_max_depth: number;
  password_min_length: number;
  /** 새 주소로 쓸 수 없는 앞부분. 예: /cms */
  reserved_prefixes: string[];
}

// ---- 관리: 인증·계정 ----------------------------------------------------
export interface Me {
  id: number;
  username: string;
  display_name: string;
  email: string;
  is_superuser: boolean;
  must_change_password: boolean;
  roles: { code: string; name: string }[];
  capabilities: string[];
  board_grants: { board_id: number; action: string; scope: "all" | "own" }[];
  page_grants: { page_id: number; action: string }[];
}

export interface AdminUser {
  id: number;
  username: string;
  display_name: string;
  email: string;
  is_active: boolean;
  is_superuser: boolean;
  must_change_password: boolean;
  roles: { code: string; name: string }[];
  last_login: string | null;
  date_joined: string;
}

export interface AdminRole {
  id: number;
  code: string;
  name: string;
  description: string;
  capabilities: string[];
  board_permissions: { board_id: number; action: "post.edit" | "post.publish"; scope: "all" | "own" }[];
  page_permissions: { page_id: number; action: "page.edit" | "page.publish" }[];
  is_system: boolean;
  user_count: number;
}

export interface CapabilityCatalog {
  capabilities: { code: string; label: string }[];
  board_actions: { code: string; label: string }[];
  page_actions: { code: string; label: string }[];
}

export interface AuditEntry {
  id: number;
  created_at: string;
  actor: { id: number; name: string } | null;
  action: string;
  resource_type: string;
  resource_id: string;
  resource_label: string;
  summary: Record<string, unknown>;
  request_id: string;
}

/** 변경 이력에 한 번이라도 나온 계정(GET /admin/audit/actors). */
export interface AuditActor {
  id: number;
  name: string;
  username: string;
}

export interface Dashboard {
  counts: { pages: number; boards: number; posts: number; media: number };
  pending: { type: "page" | "post"; id: number; title: string; updated_at: string; updated_by: { id: number; name: string } | null }[];
  recent_activity: AuditEntry[];
  restricted: { type: "page" | "board"; id: number; title: string; path: string | null }[];
}

// ---- 관리: 사이트·메뉴·페이지 -------------------------------------------
export interface SiteSettingEntry {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  value: Record<string, any>;
  revision: number;
  updated_at: string | null;
}

export interface AdminSite {
  settings: Record<string, SiteSettingEntry>;
  schemas: Record<string, unknown>;
}

export interface AdminTheme {
  tokens: ThemeTokens;
  /** 처음 디자인. 저장한 값이 없으면 tokens 와 같다. */
  defaults: Required<ThemeTokens>;
  revision: number;
}

export type ContentStatus = "draft" | "published" | "hidden";
export type AccessLevel = "public" | "restricted";
export type MenuPublicState = "ok" | "restricted" | "unpublished" | "no_route" | "hidden";

export interface AdminMenuNode {
  id: number;
  parent_id: number | null;
  label: string;
  target_type: MenuTargetType;
  page: { id: number; title: string; status: ContentStatus; access: AccessLevel; path: string | null } | null;
  board: { id: number; name: string; status: string; access: AccessLevel; path: string | null } | null;
  external_url: string;
  open_in_new_tab: boolean;
  sort_order: number;
  visible: boolean;
  requirement_id: string;
  public_state: MenuPublicState;
  children: AdminMenuNode[];
}

export interface AdminBlock {
  id?: number;
  type: BlockType;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  config: Record<string, any>;
}

export interface BlockTypeDef {
  type: BlockType;
  label: string;
  description: string;
  schema: Record<string, unknown>;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  default_config: Record<string, any>;
}

export interface AdminPageListItem {
  id: number;
  slug: string;
  title: string;
  status: ContentStatus;
  access: AccessLevel;
  path: string | null;
  lock_version: number;
  published_at: string | null;
  updated_at: string;
  has_unpublished_changes: boolean;
  can_edit: boolean;
  can_publish: boolean;
  /** 사이트 설정에서 홈 화면으로 지정한 페이지인가(게시 여부와 무관). 방문자는 / 로 연다. */
  is_home: boolean;
}

/** 고르기 목록용(GET /admin/pages/options). 연결할 페이지를 고르는 권한이 있으면 편집할 수 없는 페이지도 나온다. */
export interface PageOption {
  id: number;
  title: string;
  status: ContentStatus;
  access: AccessLevel;
  path: string | null;
  is_home: boolean;
}

export interface RouteItem {
  id: number;
  path: string;
  is_primary: boolean;
  is_active: boolean;
}

export interface AdminPageDetail extends AdminPageListItem {
  editing: {
    revision_id: number;
    version: number;
    is_draft: boolean;
    title: string;
    change_note: string;
    blocks: AdminBlock[];
    assets: Record<string, AdminAsset>;
    updated_at: string;
    updated_by: { id: number; name: string } | null;
  } | null;
  published: { revision_id: number; version: number; published_at: string | null } | null;
  routes: RouteItem[];
}

export interface RevisionItem {
  id: number;
  version: number;
  title: string;
  change_note: string;
  created_by: { id: number; name: string } | null;
  created_at: string;
  frozen_at: string | null;
  is_published: boolean;
  restored_from_version: number | null;
}

export interface RevisionDetail extends RevisionItem {
  blocks: AdminBlock[];
  assets: Record<string, AdminAsset>;
}

// ---- 관리: 게시판·게시글 ------------------------------------------------
export interface AdminBoard {
  id: number;
  slug: string;
  name: string;
  type: BoardType;
  description: string;
  status: "active" | "hidden" | "archived";
  access: AccessLevel;
  settings: BoardSettings;
  path: string | null;
  post_count: number;
  can_edit_posts: boolean;
  can_publish_posts: boolean;
  /** 공개 전환·운영 복귀를 할 수 있는가(board.manage + 전역 post.publish). */
  can_change_access: boolean;
  requirement_id: string;
}

/** 고르기 목록용(GET /admin/boards/options). */
export interface BoardOption {
  id: number;
  slug: string;
  name: string;
  type: BoardType;
  status: AdminBoard["status"];
  access: AccessLevel;
  path: string | null;
}

export type AttachmentRole = "file" | "image" | "cover" | "inline";

export interface AdminPostListItem {
  id: number;
  board: { id: number; slug: string; name: string };
  title: string;
  status: ContentStatus;
  pinned: boolean;
  author_display: string;
  published_at: string | null;
  updated_at: string;
  deleted_at?: string | null;
  has_unpublished_changes: boolean;
  lock_version: number;
  view_count: number;
  path: string | null;
  can_edit: boolean;
  can_publish: boolean;
}

export interface SermonDraft {
  preached_on?: string | null;
  preacher?: string;
  scripture?: string;
  worship_type?: string;
  video_provider?: "youtube";
  external_video_id?: string;
  video_url?: string;
}

export interface AdminAttachment {
  asset: AdminAsset;
  role: AttachmentRole;
  caption: string;
  position: number;
}

export interface PostAuthorRef {
  id: number;
  name: string;
}

export interface PostRevisionItem {
  id: number;
  version: number;
  title: string;
  change_note: string;
  created_by: PostAuthorRef | null;
  created_at: string;
  frozen_at: string | null;
  is_published: boolean;
  restored_from_version: number | null;
}

export interface PostRevisionDetail extends PostRevisionItem {
  body: string;
  metadata: { sermon?: SermonDraft };
  attachments: AdminAttachment[];
}

export interface AdminPostDetail extends Omit<AdminPostListItem, "board" | "title" | "view_count"> {
  deleted_at: string | null;
  board: { id: number; slug: string; name: string; type: BoardType; path: string | null };
  path: string | null;
  can_delete: boolean;
  editing: {
    revision_id: number;
    version: number;
    is_draft: boolean;
    title: string;
    body: string;
    metadata: { sermon?: SermonDraft };
    attachments: AdminAttachment[];
    change_note: string;
    updated_at: string;
    updated_by: PostAuthorRef | null;
  };
  published: { revision_id: number; version: number; published_at: string | null } | null;
  sermon: Sermon | null;
}

// ---- 관리: SEO·운영 -----------------------------------------------------
export interface SeoInput {
  title: string;
  description: string;
  og_asset_id: string | null;
  noindex: boolean;
}

export interface AdminRoute extends RouteItem {
  target_type: "page" | "board";
  target: { id: number; title: string };
}

export interface AdminRedirect {
  id: number;
  source_path: string;
  source_query: string;
  target_path: string;
  status_code: 301 | 308 | 410;
  is_active: boolean;
  note: string;
  hit_count: number;
  last_hit_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LegacyMapEntry {
  id: number;
  source_system: string;
  entity_type: string;
  legacy_id: string;
  target_type: string;
  target_id: string;
  locally_modified: boolean;
  run_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface MigrationRunItem {
  id: number;
  source_system: string;
  mode: "inspect" | "dry_run" | "import" | "verify";
  status: "running" | "succeeded" | "failed";
  source_fingerprint: string;
  stats: Record<string, unknown>;
  started_at: string;
  finished_at: string | null;
  error_count: number;
  warning_count: number;
}

export interface SeoCheck {
  summary: { routes: number; redirects: number; errors: number; warnings: number };
  issues: { severity: "error" | "warning"; code: string; message: string; path: string | null }[];
}

export interface OpsStatus {
  environment: string;
  db_ok: boolean;
  storage_ok: boolean;
  pending_migrations: boolean;
  media: { count: number; bytes: number };
  last_backup: { db: BackupEntry | null; media: BackupEntry | null };
}

export interface BackupEntry {
  id: number;
  kind: "db" | "media";
  path: string;
  size: number;
  sha256: string;
  verify_status: "pending" | "passed" | "failed";
  verified_at: string | null;
  note: string;
  created_at: string;
}
