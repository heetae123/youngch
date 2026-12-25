# 프런트엔드 설계

공개 홈페이지와 관리자 CMS가 어떤 구조와 흐름으로 움직이는지 그림으로 설명한다.
그림 속 이름은 실제 코드의 파일·컴포넌트·타입 이름이다. 코드가 바뀌면 이 문서도 함께 고친다.

| 알고 싶은 것 | 절 |
|---|---|
| 전체 그림, 폴더 구조 | [1. 한눈에 보기](#1-한눈에-보기) |
| 주소를 열면 무슨 일이 일어나는가 | [2. 방문자 요청 흐름](#2-방문자-요청-흐름) |
| 화면이 어떤 컴포넌트로 조립되는가 | [3. 공개 화면 구조](#3-공개-화면-구조) · [4. 블록](#4-블록-공개-화면과-미리보기가-같은-코드) |
| 관리자가 고치고 게시하는 과정 | [5. 관리자 CMS 구조](#5-관리자-cms-구조) · [6. 편집에서 게시까지](#6-편집에서-게시까지) |
| 타입과 데이터 모델 | [7. 클래스 다이어그램](#7-클래스-다이어그램) · [8. 콘텐츠 데이터 모델](#8-콘텐츠-데이터-모델) |
| 색·글꼴·접근성 기준 | [9. 디자인 토큰](#9-디자인-토큰) |

---

## 1. 한눈에 보기

Next.js 앱 하나에 성격이 다른 두 화면이 들어 있다.

| | 공개 홈페이지 `/` | 관리자 CMS `/cms` |
|---|---|---|
| 렌더링 | 서버에서 요청마다 그린다 | 브라우저에서 그린다 |
| 데이터 통로 | `lib/api/server.ts`의 `publicApi` | `lib/api/client.ts`의 `adminApi` |
| 쿠키 | 보내지 않는다 | 세션 쿠키 + CSRF 토큰 |
| 우선순위 | 게시 취소가 즉시 반영, 검색 노출 | 입력을 잃지 않는 편집 |

```mermaid
flowchart LR
  visitor([방문자])
  admin([관리자])

  subgraph next["Next.js · frontend/"]
    proxy["proxy.ts<br/>주소 판정 → HTTP 상태"]
    site["(site)<br/>서버 렌더링"]
    cms["/cms<br/>클라이언트 화면"]
    rewrite["/api/* rewrite"]
  end

  subgraph back["Django + DRF · backend/"]
    pub["/api/v1/public<br/>게시된 내용만"]
    adm["/api/v1/admin<br/>세션·권한 검사"]
  end

  db[(DB)]
  files[(파일 저장소)]

  visitor --> proxy --> site
  proxy -. "resolve" .-> pub
  site -- "publicApi · 쿠키 없음" --> pub
  admin --> cms -- "adminApi · 쿠키 + CSRF" --> rewrite --> adm
  pub --> db
  adm --> db
  pub --> files
  adm --> files
```

브라우저는 Django에 직접 닿지 않는다. 관리자 요청과 파일 다운로드도 Next.js의 `/api/*` rewrite를 거치므로 쿠키가 같은 출처(same-origin)에 머문다.
결정 배경은 [ADR-010, ADR-011](02-architecture-adr.md)에 있다.

### 폴더 구조

```text
frontend/src/
├─ proxy.ts              공개 주소의 HTTP 상태(301·308·403·404·410)
├─ app/
│  ├─ (site)/            공개 홈페이지: 홈, [...path], 검색
│  ├─ cms/               관리자 화면과 /cms/preview
│  ├─ ych-status/        없음·삭제·제한 안내 화면
│  └─ sitemap.ts · robots.ts
├─ components/
│  ├─ site/              머리글, 메뉴, 하위 화면 틀, 게시판
│  ├─ blocks/            블록 14종 (공개 화면과 미리보기가 공유)
│  └─ cms/               관리자 화면 조각
├─ lib/
│  ├─ api/               types.ts · server.ts · client.ts
│  ├─ site/              메뉴·테마·SEO 도우미
│  ├─ cms/               세션과 권한 판정, 입력 지키기
│  ├─ env.ts             서버를 켤 때 읽는 환경 값
│  ├─ limits.ts          입력 길이 한도
│  └─ copy.ts            화면 문구
└─ instrumentation.ts    설정이 틀리면 서버를 켜지 않는다
```

### 값은 어디에서 오나

| 값 | 정하는 곳 |
|---|---|
| 교회 이름·연락처·메뉴·색·글꼴 | 관리자가 CMS에서 정한다. 화면은 공개 API로 받아 쓴다 |
| 홈페이지 주소, 백엔드 주소, 검색 노출 | 저장소 맨 위의 `.env`. 백엔드와 같은 파일을 읽는다(`scripts/next.mjs`) |
| 업로드 한도·허용 확장자, 메뉴 깊이, 비밀번호 길이 | 서버가 정하고 CMS는 `GET /admin/config`로 받는다 |
| 블록·사이트 설정의 글자 수와 개수 한도 | 서버의 JSON Schema를 그대로 읽는다 |

백엔드가 멈춰도 화면은 떠야 해서 기본 색·교회 이름처럼 프런트에도 사본을 둔 값이 몇 개 있다. 사본이 서버 값과 달라지면 백엔드 테스트(`test_frontend_copies.py`)가 실패한다.

---

## 2. 방문자 요청 흐름

### 주소 하나가 화면이 되기까지

주소를 파일 경로로 고정하지 않는다. 관리자가 메뉴와 주소를 바꿀 수 있으므로 **주소의 뜻은 백엔드가 판정**하고, 프런트는 그 결과를 상태 코드와 화면으로 옮긴다.

```mermaid
sequenceDiagram
  autonumber
  actor V as 방문자
  participant P as proxy.ts
  participant S as [...path]/page.tsx
  participant B as Django public API
  participant D as DB

  V->>P: GET /news/notice
  P->>B: GET /public/resolve?path=/news/notice
  B->>D: route · 게시 상태 · 공개 범위 조회
  B-->>P: kind = board
  P->>S: 통과
  S->>B: resolve 후 board · posts 조회
  B-->>S: 공개된 글만
  par 공통 틀
    S->>B: site
    S->>B: menus
  end
  S-->>V: 200 완성된 HTML
```

### 판정 결과와 HTTP 상태

```mermaid
flowchart TD
  req["공개 주소 요청"] --> ask{"resolve 결과"}
  ask -- "home · page · board · post" --> ok["화면 렌더링<br/>200"]
  ask -- "redirect" --> origin{"같은 출처인가"}
  origin -- "예" --> move["301 또는 308 이동"]
  origin -- "아니요" --> nf
  ask -- "restricted" --> deny["준비 중 안내<br/>403"]
  ask -- "gone" --> gone["삭제 안내<br/>410"]
  ask -- "not_found" --> nf["없음 안내<br/>404"]
  ask -. "백엔드 응답 없음 · 3초 초과" .-> pass["통과시켜<br/>화면이 오류를 안내"]
```

백엔드의 판정 순서는 **콘텐츠 주소 → 등록된 리디렉션 → 옛 카야 주소 → 없음**이다. 없는 글이 200으로 보이는 soft 404를 만들지 않는다.

---

## 3. 공개 화면 구조

```mermaid
flowchart TD
  layout["(site)/layout.tsx"] --> shell["SiteShell<br/>사이트 정보 · 메뉴 · 테마"]
  shell --> dnav["DesktopNav"]
  shell --> mnav["MobileNav"]
  shell --> main{{"화면 본문"}}
  shell --> foot["SiteFooter"]

  main --> home["/ 홈"]
  main --> catchall["[...path]"]
  main --> search["/search"]

  home --> hb["HomeBlocks"] --> br["BlockRenderer"]
  catchall --> sub["SubPage<br/>현재 위치 · 이웃 메뉴"]
  sub -- "page" --> br
  sub -- "board" --> list["SearchForm · BoardList · Pagination"]
  sub -- "post" --> pv["PostView"]

  classDef shared fill:#22405f,color:#ffffff,stroke:#172d45
  class br,pv shared
```

진한 상자(`BlockRenderer`, `PostView`)는 관리자 미리보기에서도 똑같이 쓴다.

| 데스크톱 메뉴 | 모바일 메뉴 |
|---|---|
| ![펼쳐진 데스크톱 메뉴](images/site-menu.png) | <img src="images/mobile-menu.png" width="260" alt="아코디언으로 펼친 모바일 메뉴"> |

---

## 4. 블록: 공개 화면과 미리보기가 같은 코드

페이지 본문은 HTML 한 덩어리가 아니라 **블록의 순서 있는 목록**이다. `BlockRenderer`가 `type`을 보고 알맞은 컴포넌트를 고른다.

```mermaid
flowchart LR
  pub["공개 화면"] --> br
  prev["CMS 미리보기<br/>PreviewView"] --> br
  hist["변경 기록<br/>HistoryDialog"] --> br
  br{{"BlockRenderer<br/>type 으로 분기"}}

  br --> hero["HeroBlock<br/>hero"]
  br --> media["MediaBlocks<br/>text · image · image_list · video · button"]
  br --> board["BoardBlocks<br/>board_latest · gallery"]
  br --> info["InfoBlocks<br/>worship_schedule · people · history · map"]
  br --> layout["배치<br/>columns · spacer"]
  layout -. "단 안의 블록" .-> br
```

미리보기가 실제 화면과 어긋나지 않게 하는 규칙:

- 렌더러를 하나만 둔다. 미리보기 전용 화면을 따로 만들지 않는다.
- 블록 컴포넌트는 서버 전용·브라우저 전용 API를 쓰지 않는다. 그래서 양쪽에서 모두 그려진다.
- 미리보기는 폭 1280과 390의 `iframe` 안에서 그린다. 화면 폭에 따른 배치가 방문자 화면과 같다.

![블록 편집과 모바일 미리보기](images/cms-editor-mobile.png)

---

## 5. 관리자 CMS 구조

### 들어가기: 로그인과 메뉴 노출

```mermaid
flowchart TD
  open["/cms 화면 열기"] --> me["CmsShell: GET /admin/auth/me"]
  me -- "로그인 안 됨" --> login["/cms/login?next=원래 주소"]
  login --> me
  me -- "로그인됨" --> kind{"미리보기 주소인가"}
  kind -- "예" --> bare["메뉴 없이 내용만"]
  kind -- "아니요" --> nav["권한에 맞는 메뉴만 표시"]
  nav --> page["화면"]
  page -- "API 요청" --> guard{"서버 권한 검사"}
  guard -- "허용" --> done["처리"]
  guard -- "거부" --> no["403 안내"]
```

프런트가 메뉴를 숨기는 것은 **편의**일 뿐이다. 실제 차단은 항상 서버가 한다.

| 메뉴 | 보이는 조건 (`lib/cms/session.tsx`) |
|---|---|
| 홈페이지 편집 | 전역 `page.edit` 또는 `page.publish` |
| 일반 페이지 | 위 권한 또는 위임받은 페이지가 있음 |
| 게시글 | 전역 `post.edit`·`post.publish` 또는 위임받은 게시판이 있음 |
| 예배 영상 | 전역 `post.edit` 또는 `post.publish` |
| 사진·파일 | `media.upload`·`media.manage` 또는 편집을 위임받음 |
| 메뉴·게시판 설정·사이트 설정·검색 노출·계정·이력·운영 | 각각의 관리 권한 |

### 쓰던 내용 지키기

| 상황 | 동작 |
|---|---|
| 저장하지 않고 링크·뒤로 가기·새로 고침·창 닫기 | 떠날지 먼저 묻는다 (`useLeaveGuard.ts`) |
| 입력한 창의 바깥을 누르거나 Esc | 닫을지 먼저 묻는다 (`Dialog`) |
| 쓰는 동안 로그인이 끊김 | 그 자리에서 다시 로그인하고 이어서 저장한다 (`SignInAgain`) |
| 다른 사람이 먼저 저장함 | 덮어쓰지 않고 알려 준다. [아래 그림](#두-사람이-동시에-고쳤을-때) |

### 편집기 조립

**페이지 편집**

```mermaid
flowchart LR
  PageEditor --> BlockList --> BlockForms
  PageEditor --> PreviewFrame -- "iframe" --> PreviewView
  PageEditor --> HistoryDialog
  PageEditor --> SettingsPanel --> SeoPanel
  PageEditor -. "변환 · 오류 위치" .-> blockModel["blockModel.ts"]
```

**게시글 편집**

```mermaid
flowchart LR
  PostEditor --> PostFields
  PostFields --> RichTextEditor
  PostFields --> AttachmentsPanel
  PostFields --> SermonFields
  PostEditor --> PreviewDialog
  PostEditor --> PublishDialog
  PostEditor --> RevisionsDialog
  PostEditor --> SeoPanel
  PostEditor -. "입력 ↔ API 변환" .-> form["form.ts"]
```

---

## 6. 편집에서 게시까지

### 초안 → 미리보기 → 게시

초안을 저장해도 방문자 화면은 바뀌지 않는다. 게시를 눌러야 바뀐다.

```mermaid
sequenceDiagram
  autonumber
  actor E as 편집자
  participant UI as PageEditor
  participant A as Django admin API
  participant V as 방문자 화면

  E->>UI: 블록 수정
  Note over UI: 저장한 내용과 다르면<br/>창을 닫을 때 경고
  E->>UI: 초안 저장
  UI->>A: PUT /pages/{id}/draft (lock_version)
  alt 검증 실패
    A-->>UI: 블록 위치별 오류
    UI-->>E: 해당 블록을 펼쳐 표시
  else 저장 성공
    A-->>UI: 새 lock_version
    UI->>A: 미리보기 iframe 이 GET /pages/{id}/preview
    Note over V: 아직 이전 내용
  end
  E->>UI: 게시하기
  opt 저장하지 않은 변경이 있으면
    UI->>A: 초안부터 저장
  end
  UI->>A: POST /pages/{id}/publish (lock_version)
  A->>A: 초안을 동결하고 공개 버전으로 지정
  V->>A: 다음 요청부터 새 내용
```

### 두 사람이 동시에 고쳤을 때

```mermaid
sequenceDiagram
  actor A as 편집자 A
  actor B as 편집자 B
  participant S as 서버

  A->>S: 페이지 열기 (lock_version 7)
  B->>S: 페이지 열기 (lock_version 7)
  A->>S: 초안 저장 (7)
  S-->>A: 성공, 이제 8
  B->>S: 초안 저장 (7)
  S-->>B: 409 conflict
  Note over B: 입력한 내용은 화면에 그대로 두고<br/>"최신 내용 불러오기"와<br/>"내 내용 유지" 중에서 고른다
```

늦게 저장한 사람이 먼저 저장한 내용을 말없이 덮어쓰지 않는다. "내 내용 유지"를 고르면 글을 복사할 수 있도록 남겨 두되 저장은 막는다.

### 페이지의 상태

```mermaid
stateDiagram-v2
  direction LR
  state "초안" as draft
  state "게시됨" as published
  state "숨김" as hidden

  [*] --> draft: 새 페이지
  draft --> published: 게시
  published --> hidden: 게시 취소
  hidden --> published: 다시 게시
```

- 게시한 버전은 동결되어 바뀌지 않는다. 수정은 항상 새 초안에서 하고, 새 초안을 게시하면 "게시됨" 상태 그대로 내용만 바뀐다.
- **복원은 곧바로 게시된다.** 옛 버전을 되살리는 것이 아니라 같은 내용의 새 버전을 만들어 공개한다. 기록은 지워지지 않는다.
- 공개 범위(`public` / `restricted`)는 상태와 별개다. 게시됨이면서 제한이면 방문자는 403 안내를 본다.

---

## 7. 클래스 다이어그램

### API 통로와 오류

`publicApi`와 `adminApi`는 클래스가 아니라 함수 묶음 객체다. 역할을 비교하려고 함께 그렸다.

```mermaid
classDiagram
  direction LR
  class publicApi {
    <<server.ts>>
    +site() PublicSite
    +menus() MenuNode[]
    +resolve(path, query) Resolved
    +home() PublicPage
    +page(slug) PublicPage
    +board(slug) PublicBoard
    +posts(slug, params) Paginated
    +post(slug, id) PublicPost
    +search(q, page) Paginated
    +sitemap() SitemapData
  }
  class adminApi {
    <<client.ts>>
    +get(path, query)
    +post(path, body)
    +put(path, body)
    +patch(path, body)
    +delete(path)
    +upload(path, form)
  }
  class BackendError {
    +number status
    +string code
  }
  class ApiError {
    +number status
    +string code
    +Record fields
    +number currentLockVersion
    +number currentRevision
    +number retryAfter
    +isConflict() boolean
  }
  class Error
  Error <|-- BackendError
  Error <|-- ApiError
  publicApi ..> BackendError : 던짐
  adminApi ..> ApiError : 던짐
```

`home`·`page`·`board`·`posts`·`post`는 대상이 없으면(404) 오류 대신 `null`을 돌려준다.

### 공개 화면 타입

```mermaid
classDiagram
  class PublicSite {
    +identity
    +contact
    +footer
    +social
    +seo
    +string home_page_slug
  }
  class ThemeTokens {
    +string color_primary
    +string color_accent
    +string font_heading
    +string radius
  }
  class MenuNode {
    +number id
    +string label
    +MenuTargetType type
    +string href
    +boolean restricted
  }
  class PublicPage {
    +string slug
    +string title
    +string path
  }
  class PublicBlock {
    +number id
    +BlockType type
    +Record config
  }
  class BlockData {
    +boolean outside_window
  }
  class PublicBoard {
    +string slug
    +string name
    +BoardType type
  }
  class BoardSettings {
    +number page_size
    +BoardListStyle list_style
    +boolean show_author
  }
  class PostSummary {
    +number id
    +string title
    +boolean pinned
    +string excerpt
  }
  class PublicPost {
    +string body
    +Asset[] images
  }
  class Sermon {
    +string preacher
    +string scripture
    +string external_video_id
  }
  class Seo {
    +string title
    +string canonical
    +boolean noindex
  }
  class Asset {
    +string id
    +string url
    +AssetKind kind
    +string alt
  }

  PublicSite *-- ThemeTokens
  MenuNode o-- MenuNode : children
  PublicPage *-- "0..*" PublicBlock : blocks
  PublicPage *-- Seo
  PublicBlock *-- "0..1" BlockData : data
  BlockData o-- "0..*" Asset
  BlockData o-- "0..*" PostSummary
  PublicBoard *-- BoardSettings
  PublicBoard *-- Seo
  PostSummary <|-- PublicPost
  PostSummary o-- "0..1" Asset : cover
  PostSummary o-- "0..1" Sermon
```

### 관리자 편집 타입

목록용 타입을 상세 타입이 확장한다. 목록 API가 무거운 본문을 싣지 않게 하기 위해서다.

```mermaid
classDiagram
  class AdminPageListItem {
    +number id
    +ContentStatus status
    +AccessLevel access
    +number lock_version
    +boolean has_unpublished_changes
    +boolean can_edit
    +boolean can_publish
  }
  class AdminPageDetail {
    +editing
    +published
    +RouteItem[] routes
  }
  class AdminBlock {
    +BlockType type
    +Record config
  }
  class EditorBlock {
    +string uid
    +BlockType type
    +Config config
  }
  class BlockTypeDef {
    +BlockType type
    +string label
    +Record schema
    +Record default_config
  }
  class RevisionItem {
    +number version
    +string change_note
    +boolean is_published
    +number restored_from_version
  }
  class RevisionDetail {
    +AdminBlock[] blocks
  }
  class Asset
  class AdminAsset {
    +string visibility
    +boolean in_use
    +AssetUsage[] usage
  }

  AdminPageListItem <|-- AdminPageDetail
  RevisionItem <|-- RevisionDetail
  Asset <|-- AdminAsset
  AdminPageDetail *-- "0..*" AdminBlock : editing.blocks
  AdminPageDetail o-- "0..*" AdminAsset : editing.assets
  RevisionDetail *-- "0..*" AdminBlock
  AdminBlock <..> EditorBlock : toEditorBlock / toPayload
  BlockTypeDef ..> EditorBlock : 새 블록의 기본값
```

`EditorBlock.uid`는 끌어서 순서를 바꿀 때 쓰는 화면 전용 값이라 서버로 보내지 않는다.

---

## 8. 콘텐츠 데이터 모델

프런트가 다루는 콘텐츠의 백엔드 쪽 모양이다. 핵심은 **본체(`Page`·`Post`)와 내용(`…Revision`)의 분리**이고, 방문자는 본체가 `published_revision`으로 가리키는 버전만 본다.

```mermaid
erDiagram
  Page ||--o{ PageRevision : "버전 기록"
  Page |o--o| PageRevision : "published_revision"
  PageRevision ||--o{ PageBlock : "블록 순서"
  PageRevision ||--o{ PageAssetRef : "쓰는 파일"
  PageAssetRef }o--|| MediaAsset : ""

  Board ||--o{ Post : ""
  Post ||--o{ PostRevision : "버전 기록"
  Post |o--o| PostRevision : "published_revision"
  PostRevision ||--o{ PostAttachment : ""
  PostAttachment }o--|| MediaAsset : ""
  Post ||--o| Sermon : "영상 게시판"

  Page {
    string slug UK
    string status "draft, published, hidden"
    string access "public, restricted"
    int lock_version
  }
  PageRevision {
    int version
    string title
    datetime frozen_at "비어 있으면 초안"
  }
  PageBlock {
    string type
    json config
    int position
  }
  Board {
    string slug UK
    string type
    string access
  }
```

메뉴와 주소는 콘텐츠와 따로 관리한다. 메뉴 이름을 바꿔도 주소가 바뀌지 않는다. 메뉴는 최대 3단계이고, 주소 하나는 페이지나 게시판 중 하나만 가리킨다.

```mermaid
flowchart LR
  parent["Menu 상위"] -- "하위 메뉴" --> menu["Menu"]
  menu -- "연결" --> page["Page"]
  menu -- "연결" --> board["Board"]
  route["UrlRoute<br/>path · is_primary"] -- "주소" --> page
  route -- "주소" --> board
```

권한은 역할(`Role`)에 붙는다. 전역 권한 외에 게시판·페이지 하나만 맡기는 위임이 가능하다.

```mermaid
erDiagram
  User ||--o{ UserRole : ""
  Role ||--o{ UserRole : ""
  Role ||--o{ BoardPermission : "게시판 위임"
  Role ||--o{ ResourcePermission : "페이지 위임"
  BoardPermission }o--|| Board : ""
  ResourcePermission }o--o| Page : ""
  Role {
    string code
    json capabilities "전역 권한"
  }
  BoardPermission {
    string action "post.edit, post.publish"
    string scope "all, own"
  }
  ResourcePermission {
    string action "page.edit, page.publish"
  }
```

---

## 9. 디자인 토큰

`globals.css`의 `--ych-*` 변수가 기본값이고, 관리자가 "사이트 설정 → 테마"에서 바꾼 값은 `SiteShell`이 같은 변수에 덮어쓴다. 컴포넌트는 색 값을 직접 쓰지 않는다.

```mermaid
flowchart LR
  css["globals.css<br/>기본값"] --> vars["--ych-* 변수"]
  theme["CMS 테마 설정"] --> api["publicApi.site().theme"] --> fn["themeStyle()"] --> vars
  vars --> tw["Tailwind 클래스<br/>bg-primary · text-ink"] --> ui["모든 화면"]
```

| 토큰 | 기본값 | 쓰임 |
|---|---|---|
| primary | `#22405f` | 제목, 주요 버튼 |
| accent | `#96631a` | 현재 위치, 구분 강조 |
| bg / surface | `#faf8f3` / `#ffffff` | 바탕 / 카드 |
| text / muted | `#1c2430` / `#55606e` | 본문 / 보조 글 |
| danger / success / warn | `#b3261e` / `#1f6b45` / `#8a5a00` | 상태 표시 |

- 글꼴: 본문 Pretendard, 제목 Noto Serif KR. 본문은 17px, 줄 간격 1.75.
- 한글은 단어 중간에서 끊지 않는다(`word-break: keep-all`).
- 누르는 곳은 44px 이상으로 잡는다.
- 표는 모바일에서 가로로 밀지 않고 카드로 바뀐다.

화면별 사용자와 단계 예산은 [04-ux-goals.md](04-ux-goals.md)를 본다.
