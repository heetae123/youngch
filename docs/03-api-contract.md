# API 계약서 (P05 · B01~B13)

- 문서 ID: YCH-API · 상태: 구현 기준(v1). 실행 중인 서버의 OpenAPI(`/api/v1/schema/`, 관리 계정 로그인 필요)가 필드 단위 정본이고, 이 문서는 **동작 규칙**의 정본이다.
- 기준 경로: `/api/v1`. 본문은 JSON(UTF-8). 시각은 ISO 8601(+09:00 오프셋 포함).

## 0. 공통 규칙

### 0.1 두 개의 경계
| 경계 | 경로 | 인증 | 반환 범위 |
|---|---|---|---|
| 공개 API | `/api/v1/public/*` | 없음(AllowAny). 세션이 있어도 결과가 달라지지 않는다 | 게시·공개 승인된 데이터만 |
| 관리 API | `/api/v1/admin/*` | 세션 쿠키 + CSRF(`X-CSRFToken`), `is_staff` 계정만 | 동작별 서버측 권한 검사 |

- 공개 API에서 "없음"과 "비공개"는 구분하지 않는다. 둘 다 404(`not_found`).
- 관리 API: 미로그인 401, 권한 없음 403. **직접 ID 호출도 같은 검사를 거친다**(A04).

### 0.2 오류 형식
```json
{"error": {"code": "validation_error", "message": "입력값을 확인해 주세요.",
           "fields": {"title": ["이 필드는 필수 항목입니다."]}, "request_id": "…"}}
```
| HTTP | code | 의미 |
|---|---|---|
| 400 | `validation_error` | 입력 검증 실패. `fields` 포함 |
| 401 | `not_authenticated` | 로그인 필요 |
| 403 | `permission_denied` | 권한 없음 |
| 404 | `not_found` | 없음 또는 비공개 |
| 409 | `conflict` | 낙관적 잠금 충돌. `current_lock_version` 포함 |
| 409 | `in_use` | 다른 곳에서 사용 중이라 삭제 불가 |
| 409 | 기타 상태 충돌 코드 | 예: `nothing_to_publish`, `has_children` |
| 429 | `throttled` | 요청 과다. `retry_after` 포함 |

### 0.3 페이지네이션
`?page=1&page_size=20`(최대 100) → `{"count","page","page_size","total_pages","results":[…]}`

### 0.4 수정 충돌 방지(R08)
페이지·게시글은 `lock_version`(정수)을 가진다. 읽을 때 받은 값을 쓰기 요청 본문에 그대로 보낸다. 서버 값과 다르면 409 `conflict`. 쓰기 성공 응답에는 새 `lock_version`이 들어 있다. 사이트 설정·테마는 같은 방식으로 `revision`을 쓴다.

### 0.5 게시 모델(페이지·게시글 공통)
```
(없음) ──생성──▶ draft ──publish──▶ published ──unpublish──▶ hidden ──publish──▶ published
                   ▲                    │
                   └── PUT draft(새 작업 초안 리비전) ──publish──▶ 새 게시 리비전
```
- 리비전은 `frozen_at`이 비어 있는 동안만 수정 가능한 **작업 초안**이다(콘텐츠당 최대 1개).
- `publish`는 한 트랜잭션에서 초안을 동결하고 `published_revision`을 바꾼다. 방문자는 `published_revision`만 본다.
- 게시된 글을 고치면 새 작업 초안이 생긴다. 게시 전까지 방문자 화면은 그대로다(A03).
- `restore`는 과거 리비전을 **복사한 새 리비전**을 만들어 곧바로 게시한다(이력 보존, A05).

### 0.6 공용 객체
**Asset(공개 표현)**
```json
{"id":"uuid","url":"/api/v1/public/files/{id}/{filename}","filename":"…","mime":"image/jpeg",
 "size":12345,"kind":"image|document|other","width":1200,"height":800,"alt":"…","caption":"…(있을 때만)"}
```
**Seo**
```json
{"title":"…","description":"…","canonical":"https://…/about/greeting","og_image":"https://…|null","noindex":false}
```

---
## 1. 공개 API

### 1.1 `GET /public/site`
```json
{"identity":{"name":"영흥교회","tagline":"…","logo":Asset|null},
 "contact":{"address":"…","phone":"…","fax":"…","email":"…","office_hours":"…"},
 "footer":{"copyright":"…","links":[{"label":"…","href":"/…"}]},
 "social":{"youtube":"https://…","instagram":"","blog":""},
 "seo":{"default_title":"…","title_suffix":" | 영흥교회","default_description":"…","og_image":"https://…|null"},
 "verification":{"naver":"","google":""},
 "theme":{"color_primary":"#1f2a44", …},
 "home_page_slug":"home"|null}
```
등록되지 않은 key·내부 값은 내보내지 않는다.

### 1.2 `GET /public/menus`
```json
{"items":[{"id":1,"label":"교회소개","type":"container","href":null,"new_tab":false,"restricted":false,
           "children":[{"id":2,"label":"인사말","type":"page","href":"/about/greeting", …,"children":[]}]}]}
```
- `visible=false` 메뉴와 그 하위는 제외.
- 대상(페이지·게시판)이 **제한(access=restricted)** 이면 `restricted:true`와 함께 내보낸다(프런트가 "준비 중·접근 제한" 안내로 연결). 그 외 비공개 사유(초안·숨김·삭제·보관·주소 없음)면 그 메뉴 항목을 제외한다.
- 컨테이너의 `href`는 랜딩 페이지가 공개 상태일 때만 그 경로, 아니면 `null`. 표시할 자식이 하나도 없고 href도 없는 컨테이너는 제외.
- 정렬: `sort_order, id`.

### 1.3 `GET /public/resolve?path=/…&query=a=1&b=2`
항상 200. `kind`로 분기한다(프런트 프록시가 HTTP 상태를 만든다).
```json
{"kind":"home"}
{"kind":"page","canonical_path":"/about/greeting","page_slug":"greeting"}
{"kind":"board","canonical_path":"/news/notice","board_slug":"notice"}
{"kind":"post","canonical_path":"/news/notice/12","board_slug":"notice","post_id":12}
{"kind":"redirect","location":"/news/notice/12","status":301}
{"kind":"gone"}
{"kind":"restricted","title":"온라인요람"}
{"kind":"not_found"}
```
판정 순서:
1. `path`를 `apps.seo.paths.normalize_path`로 정규화. `/` → `home`.
2. 활성 `UrlRoute` 정확 일치. 비대표(alias)면 같은 대상의 대표 경로로 `redirect 301`. 대표면 대상이 공개 상태 → `page`/`board`, 제한(restricted)이고 그 외 조건은 충족 → `restricted`, 아니면 `not_found`.
3. `<게시판 대표 경로>/<숫자>` → 공개 게시글이면 `post`, 게시판이 제한이면 `restricted`, 아니면 `not_found`. (alias 게시판 경로 아래면 대표 경로로 301)
4. `UrlRedirect`: 추적용 쿼리(`utm_*`, `fbclid`, `gclid`, `NaPm`, `n_*`)를 뺀 뒤 `(source_path, 정규화 쿼리)` 정확 일치 → 없으면, 요청 쿼리가 비었을 때만 `(source_path, "")`. 410이면 `gone`, 아니면 `redirect`. 적중 시 `hit_count`·`last_hit_at` 갱신.
5. 구형 ID 매핑(관찰된 카야 주소 형태만): `/board/<숫자>` → `LegacyIdMap(kaya, post, <숫자>)`, `/board/list.do?…iboardmanagerseq=N` → `LegacyIdMap(kaya, board, N)`. 대상이 **공개 상태일 때만** 그 대표 경로로 `redirect 301`.
6. 그 외 `not_found`.

비공개 대상의 존재를 리디렉션으로 드러내지 않는다. 글 번호만 뽑아 다른 게시판 글로 보내는 식의 추측 매핑을 하지 않는다(P09).

### 1.4 `GET /public/pages/{slug}` · `GET /public/home`
```json
{"id":3,"slug":"greeting","title":"인사말","path":"/about/greeting","updated_at":"…",
 "blocks":[{"id":10,"type":"text","config":{…},"data":{"assets":{"<uuid>":Asset},"posts":[PostSummary]}}],
 "seo":Seo}
```
- 게시 리비전의 블록만. `data.assets`: 그 블록 config가 참조하는 공개 에셋. `data.posts`: `board_latest`·`gallery(board)` 블록용, **그 게시판이 공개 상태일 때만** 채운다(아니면 `[]`) — 블록이 게시판 권한을 우회할 수 없다. `data.board`: `{slug,name,path}` 또는 `null`.
- `/public/home`: `site_settings.home.page_id`가 가리키는 페이지. 없거나 비공개면 404.

### 1.5 게시판
- `GET /public/boards/{slug}` → `{"id","slug","name","type","description","path","settings":{"list_style","page_size","show_author"},"seo":Seo}`
- `GET /public/boards/{slug}/posts?page=&page_size=&q=` → 페이지네이션된 **PostSummary**. 상단 고정 우선, 게시일 내림차순. `q`는 제목·본문 평문 부분 일치.
```json
{"id":12,"title":"…","path":"/news/notice/12","author":"…|null(show_author=false)","published_at":"…","pinned":false,
 "excerpt":"본문 평문 앞 140자","cover":Asset|null,"attachment_count":2,"view_count":"10|null(show_view_count=false)","sermon":Sermon|null}
```
- `GET /public/boards/{slug}/posts/{id}` → PostSummary + `{"body":"정제된 HTML","images":[Asset],"files":[Asset],"prev":{"id","title","path"}|null,"next":…,"board":{"slug","name","path","type"},"seo":Seo}`. 조회 시 `view_count` +1.
- **Sermon**: `{"preached_on":"2026-12-20","preacher":"…","scripture":"…","worship_type":"주일예배","video_provider":"youtube","external_video_id":"…"}`
- `cover`: 역할 `cover` 첨부 → 없으면 첫 `image` 첨부 → 없으면 `null`.

### 1.6 `GET /public/search?q=&page=`
`q` 2자 미만이면 400. 공개 페이지(제목·텍스트 블록)와 공개 게시글만. 결과: `{"type":"page|post","title","path","excerpt","published_at","board_name"}`. throttle scope `public_search`.

### 1.7 `GET /public/files/{asset_id}/{filename?}`
`apps.media.services.is_publicly_reachable(asset)`가 참일 때만 바이트를 보낸다. 아니면 404. 헤더: 저장된 `Content-Type`, `X-Content-Type-Options: nosniff`, 이미지·PDF는 `Content-Disposition: inline`, 그 외는 `attachment`(RFC 5987 파일명), `Cache-Control: public, max-age=300`. `filename` 조각은 표시용이며 검증에 쓰지 않는다.

### 1.8 `GET /public/sitemap`
`{"urls":[{"path":"/about/greeting","lastmod":"…"}]}` — 홈, 공개 페이지(대표 route 있음, noindex 아님), 공개 게시판, 공개 게시글(noindex 아님)만. 홈으로 지정한 페이지는 자기 주소가 있어도 `/` 하나로만 나온다(검색 결과도 같다). 제한·초안·리디렉션 주소는 넣지 않는다.

---
## 2. 관리 API

권한 표기: `[cap]` = 전역 권한 필요, `[cap@대상]` = 전역 권한 또는 그 대상에 대한 위임(게시판: `BoardPermission`, 페이지: `ResourcePermission`). 판정은 `apps.accounts.permissions`의 `has_cap / can_board / can_post / can_page`만 사용한다. 모든 변경 동작은 `apps.audit.services.record(...)`로 감사 기록을 남긴다.

### 2.1 인증 (B09)
| 메서드·경로 | 설명 |
|---|---|
| `GET /admin/auth/csrf` | AllowAny. `csrftoken` 쿠키 발급. `{"csrfToken":"…"}` |
| `POST /admin/auth/login` | AllowAny + CSRF 필수 + throttle(`login`: 접속 주소마다 기본 분당 10회, 계정마다 그 5배. 주소 제한에 걸린 요청은 계정 횟수에 넣지 않는다). `{username,password}` → **Me**. 실패는 계정 존재 여부와 무관하게 400 `invalid_credentials`(같은 문구). 비활성·비관리 계정도 같은 응답. 성공·실패 모두 감사 기록(`auth.login`, `auth.login_failed`) |
| `POST /admin/auth/logout` | 204 |
| `GET /admin/auth/me` | **Me** |
| `POST /admin/auth/password` | `{old_password,new_password}` → 204. 비밀번호 검증기 적용, 세션 유지, `must_change_password=false` |

`must_change_password=true` 인 계정은 `auth/{csrf,me,logout,password}` 와 `GET config`(비밀번호 변경 화면이 쓰는 공통값)를 뺀 모든 관리 API 에서 403 `password_change_required` 를 받는다. 새 비밀번호는 지금 것과 달라야 한다.

**Me**: `{"id","username","display_name","email","is_superuser","must_change_password","roles":[{"code","name"}],"capabilities":["page.edit",…],"board_grants":[{"board_id","action","scope"}],"page_grants":[{"page_id","action"}]}`

### 2.2 계정·역할 `[user.manage]`
- `GET /admin/users?q=` · `POST /admin/users` `{username,display_name,email,password,role_codes:[…]}`(→ `must_change_password=true`) · `GET|PATCH /admin/users/{id}` (`display_name,email,is_active,role_codes`) · `POST /admin/users/{id}/set-password` `{new_password}`(→ `must_change_password=true`). 계정 삭제는 없다(비활성화).
- 응답에 비밀번호·해시를 싣지 않는다.
- 권한 상승 방지(음성 케이스 필수):
  - 자기 자신의 `role_codes`·`is_active`는 바꿀 수 없다(403).
  - 자신이 갖지 않은 전역 권한이 든 역할은 부여할 수 없다(403).
  - 슈퍼유저가 아닌 계정은 슈퍼유저 계정을 수정할 수 없다(403).
  - `user.manage`를 가진 활성 계정이 0명이 되는 변경은 거부(409 `last_admin`).
- `GET /admin/roles` · `POST /admin/roles` · `GET|PATCH|DELETE /admin/roles/{id}`
  `{"code","name","description","capabilities":[…],"board_permissions":[{"board_id","action":"post.edit|post.publish","scope":"all|own"}],"page_permissions":[{"page_id","action":"page.edit|page.publish"}],"is_system","user_count"}`
  - `sysadmin` 역할의 capabilities는 수정 불가. `is_system` 역할은 삭제 불가. 사용자에게 부여된 역할은 삭제 불가(409 `in_use`).
  - 자신이 갖지 않은 전역 권한을 역할에 넣을 수 없다(403).
- `GET /admin/capabilities` (관리 계정 누구나) → `{"capabilities":[{"code","label"}],"board_actions":[…],"page_actions":[…]}`

### 2.3 감사 기록 `[audit.view]`
`GET /admin/audit?action=&resource_type=&resource_id=&actor=&date_from=&date_to=` → `{"id","created_at","actor":{"id","name"}|null,"action","resource_type","resource_id","resource_label","summary","request_id"}`. 읽기 전용.
- `GET /admin/audit/actors` → `[{"id","name","username"}]`(이름순, 페이지네이션 없음). 감사 기록에 한 번이라도 나온 계정. "사람" 필터의 선택 목록에 쓴다.

### 2.4 대시보드 (관리 계정 누구나, 본인 권한 범위로 필터)
`GET /admin/dashboard` → `{"counts":{"pages","boards","posts","media"},"pending":[{"type":"page|post","id","title","updated_at","updated_by"}],"recent_activity":[감사 항목 최대 10],"restricted":[{"type":"page|board","id","title","path"}]}`
- `pending`: 게시되지 않은 작업 초안이 있는 콘텐츠(본인이 볼 수 있는 범위). `recent_activity`: `audit.view`가 없으면 본인 것만.

### 2.5 사이트 설정·테마 `[site.manage]` (B01)
- `GET /admin/site` → `{"settings":{"identity":{"value":{…},"revision":3,"updated_at":"…"},…},"schemas":{"identity":JSONSchema,…}}`
- `PATCH /admin/site/{key}` `{value,revision}` → `{"value","revision","updated_at"}`. key별 JSON Schema 검증, 미등록 key는 404, `revision` 불일치 409.
- 등록 key: `identity{name,tagline,logo_asset_id}` · `contact{address,phone,fax,email,office_hours}` · `footer{copyright,links[{label,href}]}` · `social{youtube,instagram,blog}` · `seo{default_title,title_suffix,default_description,og_asset_id}` · `verification{naver,google}` · `home{page_id}`
  - `*_asset_id`는 존재하는 공개 가능 이미지여야 한다. `home.page_id`는 존재하는 페이지. 링크는 `is_safe_link`.
- `GET /admin/theme` → `{"tokens":{…},"defaults":{…},"revision","updated_at"}` · `PATCH /admin/theme` `{tokens,revision}`. `defaults` 는 처음 디자인(정본: `apps/cms/site_schema.py` 의 `THEME_DEFAULTS`). 허용 토큰만: `color_primary,color_accent,color_bg,color_surface,color_text`(`#rrggbb`), `font_heading`(`serif|sans`), `radius`(`none|sm|md|lg`). 그 외 키·값은 400.

### 2.6 메뉴 (B02) — 조회는 관리 계정 누구나, 변경은 `[menu.manage]`
- `GET /admin/menus` → `{"items":[AdminMenuNode]}` (숨김 포함 전체 트리)
  `{"id","parent_id","label","target_type","page":{"id","title","status","access","path"}|null,"board":{"id","name","status","access","path"}|null,"external_url","open_in_new_tab","sort_order","visible","requirement_id","public_state":"ok|restricted|unpublished|no_route|hidden","children":[…]}`
- `POST /admin/menus` `{parent_id,label,target_type,page_id,board_id,external_url,open_in_new_tab,visible}` → 같은 부모의 맨 뒤에 추가.
- `PATCH /admin/menus/{id}` · `DELETE /admin/menus/{id}`(자식이 있으면 409 `has_children`). **메뉴 삭제는 페이지·게시판을 지우지 않는다.**
- `POST /admin/menus/reorder` `{"items":[{"id","parent_id","sort_order"}]}` — 한 트랜잭션. 검증: 모든 id 존재, 순환 금지, 깊이 ≤ 3(대/중/말단), 자기 자신을 부모로 금지.
- 대상 검증: `page`=페이지 필수, `board`=게시판 필수, `external`=http(s) URL 필수, `container`=게시판 없음(랜딩 페이지 선택 가능).

### 2.7 페이지 (B03·B04)
| 메서드·경로 | 권한 | 설명 |
|---|---|---|
| `GET /admin/pages?q=&status=` | 관리 계정 | 볼 수 있는 페이지만(전역 page.edit/page.publish → 전체, 아니면 위임받은 페이지) |
| `GET /admin/pages/options` | 관리 계정 | 고르기 목록(페이지네이션 없음): `[{"id","title","status","access","path","is_home"}]`. `menu.manage`·`site.manage`·`user.manage` 가 있으면 전체, 아니면 위 목록과 같은 범위 |
| `GET /admin/pages/home` | `[page.edit|page.publish@page]` | 홈으로 지정된 페이지의 **PageDetail**(게시 여부와 무관). 지정이 없으면 404 `home_not_set` |
| `POST /admin/pages` | `[page.edit]` | `{title,slug,access?,path?}` → 201 **PageDetail**. 빈 리비전 v1 생성, `path`가 있으면 대표 route 생성 |
| `GET /admin/pages/{id}` | `[page.edit|page.publish@page]` | **PageDetail** |
| `PATCH /admin/pages/{id}` | `[page.edit@page]`; `access` 변경은 `[page.publish@page]` | `{title?,slug?,access?,lock_version}` |
| `PUT /admin/pages/{id}/draft` | `[page.edit@page]` | `{title,blocks:[{type,config}],change_note?,lock_version}` — 작업 초안이 없으면 만들고(버전 = 최대+1) 블록 전체 교체, `PageAssetRef` 재계산 |
| `DELETE /admin/pages/{id}/draft` | `[page.edit@page]` | 작업 초안 폐기(게시 리비전이 있을 때만. 없으면 409) |
| `POST /admin/pages/{id}/publish` | `[page.publish@page]` | `{lock_version}`. 작업 초안이 있으면 게시, 없고 `hidden`이면 재공개, 둘 다 아니면 409 `nothing_to_publish` |
| `POST /admin/pages/{id}/unpublish` | `[page.publish@page]` | `{lock_version}` → `hidden` |
| `GET /admin/pages/{id}/revisions` | 조회 권한 | `[{"id","version","title","change_note","created_by","created_at","frozen_at","is_published","restored_from_version"}]` |
| `GET /admin/pages/{id}/revisions/{rev_id}` | 조회 권한 | 블록 포함 |
| `POST /admin/pages/{id}/revisions/{rev_id}/restore` | `[page.publish@page]` | `{lock_version}` → 새 리비전으로 복사·게시 |
| `GET /admin/pages/{id}/preview?revision=` | 조회 권한 | 공개 페이지와 **같은 형태**(1.4)로 작업 초안(또는 지정 리비전)을 렌더. 응답 헤더 `X-Robots-Tag: noindex` |
| `DELETE /admin/pages/{id}` | `[page.publish]`(전역) | 소프트 삭제. 메뉴가 연결했거나 홈으로 지정돼 있으면 409 `in_use` |
| `GET /admin/block-types` | 관리 계정 | `[{"type","label","description","schema":JSONSchema,"default_config":{…}}]` |

**PageDetail**
```json
{"id","slug","title","status","access","path","lock_version","published_at","updated_at",
 "has_unpublished_changes":true,"can_edit":true,"can_publish":false,"is_home":false,
 "editing":{"revision_id","version","is_draft":true,"title","change_note","blocks":[{"id","type","config"}],
            "assets":{"<uuid>":AdminAsset},"updated_at","updated_by"},
 "published":{"revision_id","version","published_at"}|null,
 "routes":[{"id","path","is_primary","is_active"}]}
```
`editing`은 작업 초안이 있으면 그것, 없으면 게시 리비전(`is_draft:false`).

**블록 유형**(`apps/cms/blocks.py` 레지스트리, JSON Schema로 검증, 등록되지 않은 type·추가 속성 거부):
| type | config |
|---|---|
| `hero` | `{asset_id?,title,subtitle?,link?:{label,href},align:"left|center",height:"sm|md|lg",overlay:"none|light|dark",starts_at?,ends_at?}` |
| `text` | `{heading?,html,align:"left|center"}` — `html`은 저장 시 `sanitize_html` |
| `image` | `{asset_id,alt?,caption?,ratio:"auto|16:9|4:3|1:1",width:"content|wide|full"}` |
| `image_list` | `{items:[{asset_id,alt?,caption?}](≤24),columns:2|3|4,ratio}` |
| `video` | `{provider:"youtube",video_id,title?}` — `video_id`는 `^[A-Za-z0-9_-]{11}$` |
| `button` | `{items:[{label,href,style:"primary|secondary|link"}](1~4),align}` |
| `board_latest` | `{board_id,count:1~12,style:"list|card|gallery",heading?}` |
| `gallery` | `{source:"board|assets",board_id?,asset_ids?,columns:2|3|4,count?}` |
| `worship_schedule` | `{heading?,items:[{name,time,place,note?}]}` |
| `people` | `{heading?,items:[{name,role,asset_id?,description?}]}` |
| `history` | `{heading?,items:[{year,month?,text}]}` — 렌더 시 연·월 오름/내림은 `order:"asc|desc"` |
| `map` | `{address,map_url?,phone?,transport?:[{label,text}]}` — `map_url`은 https만 |
| `columns` | `{columns:[{blocks:[{type,config}]}](1~3),gap:"sm|md|lg"}` — 자식은 `text|image|button|video`만, 중첩 금지 |
| `spacer` | `{size:"sm|md|lg"}` |
모든 링크 값은 `apps.core.sanitize.is_safe_link`를 통과해야 한다. `asset_id`는 존재하는(삭제되지 않은) 에셋이어야 한다.

### 2.8 게시판 (B05) — 조회는 볼 수 있는 범위, 변경은 `[board.manage]`
- `GET /admin/boards` → `[{"id","slug","name","type","description","status","access","settings","path","post_count","can_edit_posts","can_publish_posts","can_change_access","requirement_id"}]`(페이지네이션 없음)
- `GET /admin/boards/options` → `[{"id","slug","name","type","status","access","path"}]`. 고르기 목록. `menu.manage`·`user.manage`·`page.edit`(위임 포함)가 있으면 전체, 아니면 위 목록과 같은 범위
- 글이 하나라도 있는 게시판(삭제한 글 포함)의 `type` 은 바꿀 수 없다(400).
- `POST /admin/boards` `{slug,name,type,description?,access?,settings?,path?}` · `GET|PATCH /admin/boards/{id}` · `DELETE`(게시글이 있거나 메뉴가 연결했으면 409 `in_use`)
- `settings` 스키마: `{page_size:5~50(기본 20),list_style:"list|card|gallery|video",show_author:bool(기본 true),show_view_count:bool}`
- 새 게시판의 `access` 기본값은 `restricted`(기본 차단). `public` 전환은 감사 기록에 남긴다.
- `access=public` 으로 만들기·바꾸기, `status` 를 `active` 로 되돌리기는 `[board.manage]` + 전역 `[post.publish]`(없으면 403). 게시판 표현의 `can_change_access` 가 이 권한 여부다.

### 2.9 게시글 (B06·B08)
| 메서드·경로 | 권한 | 설명 |
|---|---|---|
| `GET /admin/posts?board=&status=&q=&has_draft=` | 관리 계정 | 볼 수 있는 범위만. 위임 scope가 `own`이면 본인 글만 |
| `POST /admin/posts` | `[post.edit@board]` | `{board_id,title,body?,metadata?,attachments?,author_display?}` → 201 **PostDetail**(초안 v1). `author`=요청자 |
| `GET /admin/posts/{id}` | `[post.edit|post.publish@post]` | **PostDetail** |
| `PUT /admin/posts/{id}/draft` | `[post.edit@post]` | `{title,body,metadata?,attachments:[{asset_id,role,caption?}],change_note?,lock_version}` |
| `DELETE /admin/posts/{id}/draft` | `[post.edit@post]` | 작업 초안 폐기(게시 리비전이 있을 때만) |
| `POST /admin/posts/{id}/publish` | `[post.publish@post]` | `{lock_version,published_at?}` — 최초 게시 시 `published_at` 기본값은 현재 시각. video 게시판이면 `metadata.sermon`을 `Sermon` 행으로 확정 |
| `POST /admin/posts/{id}/unpublish` | `[post.publish@post]` | → `hidden` |
| `POST /admin/posts/{id}/pin` | `[post.publish@post]` | `{pinned,lock_version}` |
| `DELETE /admin/posts/{id}` | `[post.publish@post]`, 또는 한 번도 게시되지 않은 본인 초안은 `[post.edit@post]` | 소프트 삭제 |
| `POST /admin/posts/{id}/undelete` | `[post.publish@post]` | `hidden` 상태로 복구 |
| `GET /admin/posts/{id}/revisions` · `…/revisions/{rev_id}` · `POST …/restore` | 페이지와 동일 규칙 | |
| `GET /admin/posts/{id}/preview` | 조회 권한 | 공개 글 상세(1.5)와 같은 형태로 작업 초안 렌더 |

**PostDetail**: `{"id","board":{"id","slug","name","type","path"},"status","pinned","author_display","published_at","updated_at","deleted_at","lock_version","path","has_unpublished_changes","can_edit","can_publish","can_delete","editing":{"revision_id","version","is_draft","title","body","metadata","attachments":[{"asset":AdminAsset,"role","caption","position"}],"change_note","updated_at","updated_by"},"published":{…}|null,"sermon":Sermon|null}`

규칙:
- `body`는 저장 시 `sanitize_html`, `body_text`는 평문. 본문 속 내부 파일 URL은 자동으로 `inline` 역할 첨부로 등록한다(공개 전달 판정에 필요).
- 첨부로 쓸 수 있는 에셋: 삭제되지 않았고, 요청자가 미디어 목록에서 볼 수 있는 것(2.10).
- `metadata.sermon`(video 게시판만 허용): `{preached_on?,preacher?,scripture?,worship_type?,video_provider:"youtube",external_video_id?|video_url?}`. `video_url`이 오면 서버가 YouTube ID를 추출한다(youtube.com/watch?v=, youtu.be/, /embed/, /live/, /shorts/). 추출 실패는 400.
- 게시판 이동(`board_id` 변경)은 지원하지 않는다(주소·권한 영향 — 추후 승인 후).

### 2.10 미디어 (B07)
| 메서드·경로 | 권한 | 설명 |
|---|---|---|
| `POST /admin/media` | `can_upload_media` | multipart `file`, `alt_text?`, `visibility?` → 201 **AdminAsset** |
| `GET /admin/media?q=&kind=&mine=1` | 업로드 가능 계정 | 전역 `media.manage`/`media.upload` → 전체, 아니면 본인 업로드만 |
| `GET /admin/media/{id}` | 목록에서 볼 수 있는 것 | AdminAsset + `"usage":[{"type","id","title","published"}]` |
| `PATCH /admin/media/{id}` | `[media.manage]` 또는 업로더 | `{alt_text?,visibility?,original_filename?}` |
| `DELETE /admin/media/{id}` | `[media.manage]` 또는 업로더 | 참조가 하나라도 있으면 409 `in_use`. 소프트 삭제(바이트는 보존 정책에 따라 유지) |
| `GET /admin/media/{id}/download` | `[media.manage]`, 업로더, 또는 그 파일을 참조하는 콘텐츠의 편집·게시 권한자 | 원본 바이트 |

**AdminAsset**: 공개 Asset 필드 + `{"visibility","sha256","created_at","created_by":{"id","name"}|null,"admin_url":"/api/v1/admin/media/{id}/download","in_use":bool}`

업로드 검증(P08):
- 크기 ≤ `MEDIA_MAX_UPLOAD_BYTES`. 빈 파일 거부.
- 허용 확장자만: 이미지 `jpg,jpeg,png,gif,webp` / 문서 `pdf,hwp,hwpx,doc,docx,xls,xlsx,ppt,pptx,txt,zip`.
- **내용 검사**: 이미지는 Pillow로 실제 디코드해 형식이 확장자와 맞는지 확인(가로·세로 저장, 5천만 픽셀 초과 거부). PDF는 `%PDF-`, OLE2 계열(doc/xls/ppt/hwp)은 `D0CF11E0`, ZIP 계열(docx/xlsx/pptx/hwpx/zip)은 `PK\x03\x04`. `txt`는 NUL 바이트 없음.
- SVG·HTML·JS·실행 파일 등 실행성 형식은 거부. `mime`은 클라이언트 값이 아니라 서버가 확장자·내용으로 정한다.
- 원본 파일명은 표시용으로만 저장(경로 구분자·제어문자 제거, 255자). 저장 키는 서버가 만든다: `YYYY/MM/<uuid><ext>`.
- `sha256` 계산·저장. 악성 코드 검사는 `apps/media/scanning.py`의 훅(`scan_upload`)으로 분리(기본 no-op, 운영 정책 확정 후 연결).

### 2.11 SEO·주소 `[seo.manage]` (B10)
- `GET|PUT /admin/seo/{page|board|post}/{id}` `{title,description,og_asset_id,noindex}`
  - `og_asset_id` 를 새 값으로 바꾸려면: 본인이 볼 수 있는 이미지(아니면 400)이고 대상의 게시 권한(page→`page.publish@page`, post→`post.publish@post`, board→전역 `post.publish`; 아니면 403)이 있어야 한다. 유지·해제는 `seo.manage` 만으로 된다. 사이트 설정의 이미지도 새로 넣는 값은 본인이 볼 수 있는 이미지여야 한다(400).
- `GET /admin/routes?q=&target_type=` → `[{"id","path","target_type","target":{"id","title"},"is_primary","is_active"}]`(페이지네이션)
- `PUT /admin/routes/target/{page|board}/{id}` `{path}` → 대표 주소 지정·변경(`apps.seo.services.set_primary_route`). 옛 주소는 alias로 남는다.
- `PATCH /admin/routes/{id}` `{is_active}` · `DELETE /admin/routes/{id}`(비대표 alias만)
- `GET|POST /admin/redirects` · `GET|PATCH|DELETE /admin/redirects/{id}` `{source_path,source_query,target_path,status_code:301|308|410,is_active,note}`
  - 저장 시 `normalize_path`/`normalize_query` 적용. `target_path`는 내부 경로(`is_internal_path`)만, 410이면 비움.
  - 거부: 출발=도착(루프), 도착 경로가 다른 활성 리디렉션의 출발(체인), 쿼리 없는 출발 경로가 활성 route와 같음(route에 가려짐).
- `GET /admin/seo/check` → `{"summary":{"routes","redirects","errors","warnings"},"issues":[{"severity":"error|warning","code","message","path"}]}`
  점검: 리디렉션 대상이 `not_found`/비공개, 체인·루프, route에 가려진 리디렉션, 대표 주소 없는 공개 페이지·게시판, 공개 메뉴가 가리키는 비공개 대상, 설명(description) 없는 공개 페이지.
- `GET /admin/legacy-map?entity_type=&q=` (읽기 전용) · `GET /admin/migration-runs` `[ops.manage]`

### 2.12 운영 (B12)
- `GET /api/v1/health` (AllowAny) → `{"status":"ok"}` — 프로세스 생존만.
- `GET /api/v1/ready` (AllowAny) → DB·저장소 확인. 정상 200 `{"status":"ready"}`, 아니면 503 `{"status":"unavailable"}`. 상세 원인은 응답에 싣지 않고 로그에만.
- `GET /admin/ops/status` `[ops.manage]` → `{"environment","db_ok","storage_ok","pending_migrations":bool,"media":{"count","bytes"},"last_backup":{"db":…,"media":…}}`
- `GET /admin/ops/backups` `[ops.manage]`
- CLI(`manage.py`): `backup_create [--kind db|media|all]`, `backup_verify <id>`(임시 DB에 복원해 테이블 건수 대조), `backup_restore <id> --confirm`.

### 2.13 관리 화면 공통값
`GET /admin/config` (관리 계정 누구나, 임시 비밀번호 상태 포함) →
```json
{"site_name":"…","upload":{"max_bytes":52428800,"extensions":{"image":["jpg",…],"document":["pdf",…],"other":["zip"]}},
 "menu_max_depth":3,"password_min_length":10,"reserved_prefixes":["/api","/cms",…]}
```
서버가 정하는 한도·규칙이다. 화면은 같은 값을 따로 적지 않고 이 응답을 쓴다. 블록·사이트 설정의 길이·개수 한도는 `GET /admin/block-types` 의 `schema`, `GET /admin/site` 의 `schemas` 가 정본이다.

### 2.14 이관 도구 (B13) — CLI만, API 없음
`manage.py legacy_inspect|legacy_dryrun|legacy_import|legacy_verify --source <번들 경로> [--adapter sample_json]`. 상세는 `migration/README.md`. 실제 카야 어댑터는 원본 형식 확인 후 추가한다.

## 3. 구현 반영 사항 (본문과 다르면 이 절이 우선)

구현·리뷰 과정에서 확정된 규칙이다. 테스트가 이 동작을 고정한다(`backend/apps/*/tests`, `backend/apps/core/tests/test_journeys.py`, `test_security_fixes.py`).

### 3.1 공통
- 목록 응답은 모두 0.3의 페이지네이션 형식이다: 계정, 역할, 감사 기록, 백업, 주소, 주소 연결 포함.
- 사람을 가리키는 값(`updated_by`, 리비전의 `created_by`, 대시보드 `pending[].updated_by`)은 `{id, name} | null`이다.
- `lock_version`이 필요한 쓰기에 값을 빼면 409 `lock_version_required`, 값이 낡았으면 409 `conflict`(+`current_lock_version`).
  - 페이지: 초안 저장·초안 버리기(`?lock_version=`)·게시·게시 취소·복원.
  - 게시글: 초안 저장·게시·게시 취소·상단 고정·복원. 초안 버리기는 선택, 삭제·복구는 받지 않는다.
- 사이트 설정·테마의 `revision`은 0에서 시작하고 `PATCH`는 기존 값에 병합한다. `revision`이 없으면 400, 낡았으면 409(+`current_revision`).
- 그 밖의 409 코드: `in_use`, `has_children`, `system_role`, `last_admin`, `primary_route`, `post_deleted`, `not_deleted`, `not_published`, `no_draft`, `no_published_revision`, `not_restorable`, `revision_not_frozen`.
- `must_change_password`인 계정은 `auth/{csrf,me,logout,password}`와 `GET config`를 뺀 모든 관리 API에서 403 `password_change_required`를 받는다.
- 공개 API·`/health`·`/ready` 응답에는 `Set-Cookie`가 없다. 관리 세션 만료는 관리 API 사용 시 최대 5분에 한 번 연장된다.

### 3.2 권한 (공개 여부를 바꾸는 쓰기는 게시 권한이 필요하다)
| 동작 | 필요한 권한 |
|---|---|
| 페이지 `access` 변경 | 그 페이지의 `page.publish` |
| 페이지 이름·slug 변경 | 첫 게시 전 `page.edit`, 게시 후 `page.publish` |
| 게시판을 `public`으로 생성·전환, `active`로 복귀 | `board.manage` + 전역 `post.publish` (응답의 `can_change_access`) |
| SEO `og_asset_id`를 새 값으로 지정 | `seo.manage` + 대상의 게시 권한. 본인이 볼 수 있는 이미지만(아니면 400) |
| 사이트 설정에 새 로고·대표 이미지 지정 | `site.manage`. 본인이 볼 수 있는 이미지만(아니면 400) |
| 게시글 내용 읽기 | `board.manage`만으로는 읽을 수 없다. `post.edit`/`post.publish`가 필요 |
| 계정·역할 수정 | 자기 역할·활성 상태는 못 바꾼다. 자신에게 없는 권한(게시판·페이지 위임 포함)을 가진 계정·역할은 최고 관리자만 수정. 자기 자신에게 `set-password` 불가 |

### 3.3 페이지·블록
- 블록 검증 오류는 `fields.blocks.{index}`에 담긴다.
- 미리보기 응답의 파일 주소는 `/api/v1/admin/media/{id}/download`로 바뀌어 나온다. 노출 기간 밖의 배너에는 `data.outside_window`가 붙는다.
- 공개 응답의 `updated_at`은 마지막 게시 시각이다. 홈의 canonical은 `/`다.
- 페이지를 삭제하면 그 페이지의 주소(대표·옛 주소)를 모두 지우고 slug를 `…--deleted-{id}`로 바꾼다. 같은 주소·slug로 새 페이지를 만들 수 있다. 페이지 복구 기능은 없다.
- 메뉴는 대상이 게시·운영 중이고 주소가 있을 때만 `restricted` 표시와 함께 방문자 메뉴에 나온다. 대상이 초안·숨김이면 메뉴에서 빠진다.
- 제한 페이지의 안내(`resolve`의 `title`)에는 게시된 리비전의 제목만 나간다.

### 3.4 게시판·게시글
- `GET /admin/posts?deleted=true`로 삭제된 글을 본다. 목록 항목에 `view_count`, `path`, `deleted_at`이 있다.
- 게시판 설정에 `show_view_count`가 있다. `PATCH /admin/boards/{id}`는 `settings`를 병합한다.
- 이전 글은 더 오래된 글, 다음 글은 더 새 글이다.
- 첨부는 리비전당 100개까지. `image`·`cover` 역할은 이미지 파일만. `inline` 행은 서버가 본문에서 다시 만든다(보내도 무시).
- 삭제한 글을 복구하면 숨김 상태로 돌아온다.
- 영상 게시판은 YouTube 주소 또는 11자 영상 ID만 받는다.

### 3.5 파일·주소
- `GET /public/files/{id}`는 파일명·끝 슬래시 유무와 관계없이 같은 응답이다. PDF는 inline, CSP `default-src 'none'`(그 밖의 형식은 `sandbox` 포함).
- `resolve`의 `path`는 디코딩된 경로, `query`는 URL 인코딩된 문자열이다. 광고 추적 매개변수(`utm_*`, `fbclid` 등)는 비교 전에 뺀다.
- 운영 중인 제한 게시판 아래의 `/<번호>` 주소는 글이 있든 없든 `restricted`다(존재 여부를 알리지 않는다).
- 주소 연결은 외부 주소, 자기 자신, 연쇄(연결의 연결), 이미 쓰는 주소를 가리는 등록을 400으로 거부한다.
- 옛 사이트 번호 연결(`legacy_id_map`): `source_system="kaya"`, 종류는 `post`·`board`, `target_id`는 숫자 문자열.
- sitemap에는 `/`와 공개된 페이지·게시판·게시글만 들어간다.

### 3.6 알려진 차이
- OpenAPI 문서(`/api/v1/schema`)는 일부 응답 형식이 비어 있다. 이 문서와 테스트가 기준이다.
- 댓글 API는 없다(모델만 있음, D03 승인 대기).
