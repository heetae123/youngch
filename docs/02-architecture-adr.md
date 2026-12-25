# 아키텍처 결정 기록 (ADR) — P03

- 문서 ID: YCH-ADR · 기준일: 2026-12-25
- 상태 표기: **채택(개발 기준)** = 이 저장소의 구현이 따르는 결정. 교회 최종 승인 전이므로 "철회 조건"을 함께 적는다.

## ADR-001 스택: Django + DRF + PostgreSQL / Next.js (하위계획서 P03 A안)

| 항목 | 내용 |
|---|---|
| 결정 | 백엔드 Django 5.2 LTS + Django REST Framework, DB PostgreSQL 17, 공개 프런트·관리자 CMS는 Next.js(App Router) + TypeScript |
| 근거 | 검증된 인증·ORM·마이그레이션(이관 대사에 필요한 참조 무결성·트랜잭션), 서버 렌더링으로 초기 HTML에 본문·메타 포함(G06), OpenAPI로 프런트·백 병렬 개발 |
| 단점 | 프로세스가 둘(Django, Next.js)이라 단일 서버 렌더링(B안)보다 배포·운영 부담이 크다 |
| 대안 | B안(단일 Django 서버 렌더링): 운영 단순, 편집 UI 제약 / C안(헤드리스 CMS): CRUD 속도, 스키마·권한·이관·벤더 종속 |
| 철회 조건 | 교회 운영 인력이 두 프로세스 운영을 감당하기 어렵다고 판단되면 B안으로 전환한다. 데이터 모델·API가 UI와 분리돼 있어 DB·백엔드는 그대로 쓰고 화면 계층만 바꾼다 |

버전 잠금: `backend/uv.lock`, `frontend/package-lock.json`.

## ADR-002 관리자 CMS는 Next.js 앱에 통합 (`/cms`)

- 결정: 별도 `admin/` 앱을 두지 않고 `frontend/`의 `/cms/*` 경로로 통합한다(하위계획서 P03 "또는 frontend와 통합").
- 근거: 미리보기가 공개 화면과 **같은 블록 렌더러**를 쓰므로 "미리보기 ≠ 실제" 차이가 생기지 않는다. 배포 단위가 하나 줄어든다.
- 경계: `/cms/*`와 `/api/v1/admin/*`는 `noindex` + 인증 필수. 공개 화면 번들은 관리 API를 호출하지 않는다.
- Django 기본 관리 도구는 `/django-admin/`에 두고 시스템 관리자 보조용으로만 쓴다.

## ADR-003 인증: 세션 쿠키 + CSRF (JWT 미사용)

- 결정: 관리 API는 Django 세션 인증. 브라우저는 Next.js의 `/api/*` 프록시(rewrites)를 통해 같은 출처로 호출한다.
- 근거: 토큰을 브라우저 저장소에 두지 않는다(HttpOnly 쿠키). 세션 만료·강제 로그아웃이 단순하다. CORS 설정이 필요 없다.
- 보안 기본값: 세션 8시간, `SameSite=Lax`, 운영 환경에서 Secure 쿠키·HSTS, 로그인 시도 제한(기본 10회/분), 비밀번호 최소 10자 + 흔한 비밀번호 차단.
- 일반 교인 로그인(D01)은 정책 승인 전이라 만들지 않는다. 현재 계정은 전부 관리 계정이다.

## ADR-004 권한 모델: 기본 차단 + 3층 위임

1. `roles.capabilities` — 전역 권한(예: `menu.manage`, `page.publish`).
2. `board_permissions` — 역할 × 게시판 × 동작(`post.edit`/`post.publish`) × 범위(`all`/`own`).
3. `resource_permissions` — 역할 × 페이지 × 동작(`page.edit`/`page.publish`).

- 판정 지점은 `backend/apps/accounts/permissions.py` 한 곳. UI 숨김은 편의일 뿐 보안 경계가 아니다.
- 편집(`*.edit`)과 게시(`*.publish`)는 다른 권한이다. 기본 역할 "콘텐츠 관리자"는 게시할 수 없고 "게시 승인자"가 게시한다. 소규모 운영에서는 한 계정에 두 역할을 함께 부여한다(D06 승인 전 기본값).

## ADR-005 콘텐츠 모델: 불변 ID + 리비전 + 공개 포인터

- 콘텐츠(페이지·게시글) ID는 불변. 메뉴·주소와 분리한다(메뉴 이동·삭제가 콘텐츠·URL 손실로 이어지지 않는다).
- 방문자는 `published_revision` 포인터가 가리키는 **동결된 리비전**만 본다. 초안 저장은 이 포인터를 건드리지 않는다.
- 게시·복원은 한 트랜잭션. DB 제약으로 "게시 상태인데 게시 리비전 없음", "콘텐츠당 작업 초안 2개"를 막는다.
- 게시판은 `boards`/`posts` 한 벌(게시판별 테이블 없음). 유형별 차이는 설정·구조화 메타(`sermons`)로 표현한다.

## ADR-006 공개 조회 불변식

방문자에게 나가는 모든 데이터는 아래 선택자만 거친다.
- 페이지: `apps.cms.selectors.public_pages()`
- 게시글: `apps.boards.selectors.public_posts()` — 게시판 공개 조건까지 함께 건다.
- 파일: `apps.media.services.is_publicly_reachable()` — "게시된 공개 콘텐츠가 참조하는 공개 파일"만. 초안 전용 첨부·제한 게시판 첨부는 URL을 알아도 404.

새 게시판의 기본 접근 값은 `restricted`다. 온라인요람·신앙상담·기도나눔·자유게시판·새가족소개는 정책(D02~D04) 승인 전까지 `restricted`로 둔다.

## ADR-007 주소·SEO

- 신규 주소는 `url_routes`(대상당 대표 1개). 주소를 바꾸면 옛 주소가 alias로 남아 대표 주소로 301.
- 구형 주소는 `url_redirects`(경로+정규화 쿼리 정확 일치)와 `legacy_id_map`(관찰된 카야 패턴 `/board/<id>`, `/board/list.do?…iboardmanagerseq=N`)만으로 연결한다. 추측 매핑 금지.
- `/board/*`는 구형 주소 공간으로 예약(신규 route로 쓸 수 없음).
- HTTP 상태(301/308/404/410/403)는 Next.js 프록시가 `GET /public/resolve` 결과로 만든다. 영구 리디렉션 코드는 301을 기본으로 하고 검색 테스트 후 확정(P09).
- 신규 경로는 영문 slug를 기본으로 한다(예: `/about/greeting`). 한글 경로도 허용되며 관리자가 바꿀 수 있다.

## ADR-008 파일 저장

- Django `STORAGES['default']` 어댑터. 기본은 서버 파일 저장소, S3 호환 저장소는 백엔드 클래스 교체로 전환.
- 저장 키는 서버가 생성(`YYYY/MM/<uuid><ext>`). 원본 파일명은 표시용 메타데이터일 뿐 경로에 쓰지 않는다.
- 웹 서버가 저장 디렉터리를 직접 노출하지 않는다. 다운로드는 전부 권한 검사 API를 거친다.

## ADR-009 환경 경계

| 환경 | DB | 데이터 | 색인 |
|---|---|---|---|
| DEV | 로컬 PostgreSQL 17(직접 설치 또는 `infra/docker-compose.dev.yml`) | 합성 seed만 | 차단 |
| STAGING | 별도 DB·저장소 | 승인된 경우에만 최소한의 실제 자료 | 인증 + 차단 |
| PROD | 별도 DB·비밀·저장소 | 운영 데이터 | 허용(공개 콘텐츠만) |

환경 구분은 환경 변수(`YCH_ENV` 등)로만 한다. `dev` 외 환경에서는 `DJANGO_SECRET_KEY` 미설정 시 기동하지 않는다. 운영 호스팅·RPO/RTO는 P11 승인 대기(D12).

Docker는 필수가 아니다. 애플리케이션은 `DATABASE_URL`로 PostgreSQL에 접속할 뿐이고, 저장소의 Docker 파일은 개발용 DB를 쉽게 띄우는 용도 하나다. 운영은 Docker 없이 Django·Next.js·PostgreSQL을 서버에 직접 설치하는 구성을 기본 후보로 둔다. 최종 선택은 P11에서 한다.

## ADR-010 공개 화면은 요청마다 서버 렌더링 (캐시 없음)

- Next.js의 `cacheComponents`·부분 사전 렌더링을 쓰지 않고, 공개 페이지는 요청마다 백엔드를 `cache: "no-store"`로 조회해 렌더링한다.
- 이유: "게시 취소·제한 전환이 즉시 방문자 화면에 반영된다"는 불변식(ADR-006)을 캐시 무효화 로직 없이 보장하기 위해서다. 교회 사이트 규모에서는 요청당 렌더링 비용이 문제 되지 않는다.
- 주소 판정(301/308/403/404/410)은 `frontend/src/proxy.ts`가 `GET /public/resolve` 결과로 만든다. 화면만 바뀌고 상태 코드는 200인 "soft 404"를 두지 않는다.
- 성능이 필요해지면 CDN의 짧은 TTL부터 검토하고, 그 경우에도 `Set-Cookie`가 붙은 응답은 캐시하지 않는다(ADR-011).

## ADR-011 배포 토폴로지와 신뢰 경계

```text
방문자 ──HTTPS──> edge proxy(TLS 종료, X-Forwarded-For 덮어쓰기) ──> Next.js ──/api/*──> Django ──> PostgreSQL / 파일 저장소
```

- Django는 외부에 직접 노출하지 않는다. 브라우저는 Next.js의 `/api/*` rewrite를 통해서만 API에 닿는다(same-origin 쿠키).
- 클라이언트 IP는 edge proxy가 넣은 `X-Forwarded-For`만 신뢰한다. Next.js 서버는 이 헤더를 만들지 않으므로 proxy 단계로 세지 않는다. `YCH_NUM_PROXIES` 기본값은 0(헤더 불신)이고, 운영에서는 edge proxy를 둔 뒤 1로 설정한다. 0인 채로 운영하면 모든 방문자가 한 IP로 보여 로그인 요청 제한이 전체 관리자에게 걸린다.
- 세션은 관리자 API를 쓸 때만 갱신한다. 공개 API·health 응답에는 `Set-Cookie`를 싣지 않는다.
- Django 기본 관리자(`/django-admin/`)는 개발 환경에서만 켠다. 운영 관리 화면은 `/cms` 하나다.
- 공개 여부를 바꾸는 쓰기는 모두 게시 권한을 요구한다: 콘텐츠 게시, 페이지 공개 범위, 게시판 공개 전환, SEO 대표 이미지 지정. "편집 권한 + 다른 권한의 조합"으로 비공개 자료를 공개로 만들 수 있는 경로를 두지 않는다.

## 미결정 사항과 현재 구현의 기본값

| 결정 | 현재 구현의 기본값 |
|---|---|
| D01 회원 기능 | 미구현. 관리 계정만 존재 |
| D02 온라인요람 | 메뉴만 존재, 대상 페이지 `restricted` → 방문자에게 "준비 중·접근 제한" 안내 |
| D03 상담·기도나눔·자유게시판 권한 | 게시판 `restricted`, 댓글 API 없음(모델만) |
| D04 신앙상담 형태 | 안내 페이지(`restricted`)만. 접수·답변 시스템 없음 |
| D05 예배영상 범위 | YouTube 영상 ID만 허용. 자체 영상 파일 업로드 없음 |
| D06 블록·승인 절차 | 등록된 블록만, 편집·게시 권한 분리 |
| D07 원본 형식 | 형식 무관 이관 골격 + 합성 샘플 어댑터만 |
| D11 계정 이전 | 미구현 |
