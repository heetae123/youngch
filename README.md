<div align="center">

# 영흥교회 홈페이지 리뉴얼

교회가 직접 운영하는 **공개 홈페이지**와, 개발자 없이 고칠 수 있는 **관리자 CMS**

![Next.js 16](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-20232a?logo=react)
![TypeScript](https://img.shields.io/badge/TypeScript-3178c6?logo=typescript&logoColor=white)
![Tailwind CSS 4](https://img.shields.io/badge/Tailwind_CSS-4-0f172a?logo=tailwindcss)
![Django 5.2](https://img.shields.io/badge/Django-5.2-092e20?logo=django)
![SQLite](https://img.shields.io/badge/SQLite-003b57?logo=sqlite&logoColor=white)

[프런트엔드 설계](docs/06-frontend-design.md) · [기술 결정](docs/02-architecture-adr.md) · [API 계약](docs/03-api-contract.md) · [실행 방법](#실행)

<img src="docs/images/site-home.png" width="820" alt="공개 홈페이지 첫 화면">

</div>

> **개발 단계(DEV)** 입니다. 운영 도메인과 카야솔루션 원본 데이터에는 아무 변경도 가하지 않았습니다.
> 화면과 저장소의 콘텐츠는 모두 합성(샘플) 데이터입니다.

## 화면

| 홈페이지 편집: 블록을 고치고 휴대폰 화면으로 미리보기 | 게시글 편집 |
|---|---|
| ![블록 편집기와 모바일 미리보기](docs/images/cms-editor-mobile.png) | ![게시글 편집기](docs/images/cms-post.png) |
| **관리자 대시보드** | **예배영상 게시판** |
| ![관리자 대시보드](docs/images/cms-dashboard.png) | ![예배영상 게시판](docs/images/site-sermons.png) |

<div align="center">
<img src="docs/images/mobile-home.png" width="240" alt="모바일 홈">
<img src="docs/images/mobile-menu.png" width="240" alt="모바일 메뉴">
<img src="docs/images/mobile-notice.png" width="240" alt="모바일 공지사항">
</div>

## 어떻게 설계했나

Next.js 앱 하나에 **서버에서 그리는 공개 화면**과 **브라우저에서 그리는 관리자 화면**이 함께 있고, 두 화면은 서로 다른 API 통로를 쓴다.

```mermaid
flowchart LR
  visitor([방문자])
  admin([관리자])

  subgraph next["Next.js"]
    proxy["proxy.ts<br/>주소 판정"]
    site["공개 홈페이지<br/>서버 렌더링"]
    cms["관리자 CMS<br/>클라이언트 화면"]
  end

  subgraph back["Django + DRF"]
    pub["공개 API<br/>게시된 내용만"]
    adm["관리 API<br/>세션 · 권한 검사"]
  end

  db[("SQLite<br/>파일 하나")]

  visitor --> proxy --> site -- "쿠키 없음" --> pub --> db
  admin --> cms -- "쿠키 + CSRF" --> adm --> db
```

### 고친 내용이 방문자에게 보이기까지

```mermaid
sequenceDiagram
  actor E as 편집자
  participant C as 관리자 CMS
  participant A as Django
  actor V as 방문자

  E->>C: 블록 수정 후 초안 저장
  C->>A: 초안 저장
  Note over V: 아직 이전 내용이 보인다
  C->>A: 미리보기 (PC · 휴대폰)
  E->>C: 게시하기
  C->>A: 초안을 동결하고 공개 버전으로 지정
  V->>A: 다음 요청부터 새 내용
```

### 화면을 이루는 타입

페이지 본문은 HTML 한 덩어리가 아니라 블록 14종의 목록이다. 공개 화면과 관리자 미리보기가 같은 `BlockRenderer`를 쓰므로 미리본 모습 그대로 게시된다.

```mermaid
classDiagram
  direction LR
  class PublicPage {
    +string slug
    +string title
    +string path
  }
  class PublicBlock {
    +BlockType type
    +Record config
  }
  class BlockData
  class PostSummary {
    +string title
    +boolean pinned
  }
  class PublicPost {
    +string body
  }
  class Asset {
    +string url
    +string alt
  }
  PublicPage *-- "0..*" PublicBlock : blocks
  PublicBlock *-- "0..1" BlockData : data
  BlockData o-- "0..*" PostSummary
  BlockData o-- "0..*" Asset
  PostSummary <|-- PublicPost
```

**더 자세한 그림은 [프런트엔드 설계 문서](docs/06-frontend-design.md)에 있다:** 주소 판정과 HTTP 상태, 컴포넌트 구조, 권한과 메뉴 노출, 동시 편집 충돌, 게시 상태도, 전체 클래스 다이어그램, 데이터 모델, 디자인 토큰.

## 지금 되는 것

| 영역 | 내용 |
|---|---|
| 공개 홈페이지 | 대메뉴 5개·말단 메뉴 41개, 블록 14종으로 만든 페이지, 게시판 목록 4종(목록·카드·갤러리·영상), 글 상세·첨부, 검색, sitemap, 옛 주소 301·삭제 410·제한 403·없음 404 |
| 관리자 CMS (`/cms`) | 대시보드, 홈·일반 페이지 블록 편집(미리보기·이력·복원), 메뉴, 게시판·게시글, 예배 영상, 사진·파일, 사이트 설정·테마, 검색 노출·주소, 계정·역할, 변경 이력, 운영·백업 |
| 백엔드 | 세션 인증, 기본 차단 권한(전역·게시판별·페이지별 위임), 초안/게시 분리와 리비전, 파일 검증, 주소·리디렉션, 감사 기록, 백업·복원 명령 |
| 이관 도구 | 형식 무관 파이프라인(inspect → dry-run → import → verify)과 합성 샘플 어댑터 |

아직 안 되는 것(승인·자료 대기): 실제 카야 데이터 이관, 운영 호스팅·전환, 온라인요람·신앙상담·회원 기능, 댓글.
해당 메뉴는 방문자에게 "준비 중" 안내만 보인다. 자세한 기본값은 [ADR 문서](docs/02-architecture-adr.md)의 "미결정 사항" 표를 본다.

## 실행

필요한 것은 Python 3.12 + [uv](https://docs.astral.sh/uv/)와 Node.js 22뿐이다. **Docker도, DB 설치도 필요 없다.** 자료는 `backend/var/` 폴더의 파일에 저장된다.

### 내 컴퓨터에서

```bash
# 터미널 1: 백엔드 (http://127.0.0.1:8010)
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py seed_demo          # 샘플: 메뉴 41개, 페이지·게시글, 관리 계정
uv run python manage.py runserver 8010

# 터미널 2: 프런트 (http://localhost:3000, 관리자 CMS 는 /cms)
cd frontend
npm ci
npm run dev
```

`seed_demo`는 관리 계정 `admin`·`manager`·`youth`를 만들고 무작위 비밀번호를 한 번 보여 준다. 원하는 값이 있으면 `--password`나 환경 변수 `YCH_SEED_PASSWORD`로 정한다. 비밀번호를 잊었으면 `seed_demo --reset-users --yes`로 계정을 다시 만든다. 운영 환경에서는 실행되지 않는다.

### 서버에서

`.env.example`을 `.env`로 복사해 주소와 비밀 값을 채운 뒤 실행한다. 자세한 순서는 [운영 안내](docs/05-operations-runbook.md)에 있다.

```bash
# 터미널 1: 백엔드
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py create_admin <아이디>     # 첫 관리자. 임시 비밀번호를 한 번 보여 준다
uv run python manage.py serve

# 터미널 2: 프런트
cd frontend
npm ci
npm run build
npm start
```

### DB를 바꾸고 싶다면

기본은 SQLite다. 관리자 몇 명이 글을 쓰고 방문자는 읽는 이 사이트에는 이것으로 충분하다. 서버를 여러 대로 늘리거나 방문자가 글을 쓰는 기능이 생기면 `.env`의 `DATABASE_URL`에 PostgreSQL 주소를 적는다. [이유와 기준](docs/02-architecture-adr.md#adr-012-db-기본은-sqlite-postgresql은-설정으로-선택) · [옮기는 방법](docs/05-operations-runbook.md#postgresql로-옮기기)

## 검증

```bash
cd backend && uv run ruff check . && uv run mypy . && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm run build

# E2E: 백엔드(8010)와 프런트(3000)를 띄우고 seed 를 넣은 상태에서. 비밀번호는 seed 때 정한 값.
cd tests && npm ci && npx playwright install chromium
YCH_E2E_PASSWORD='<seed 비밀번호>' npm run e2e
```

최근 결과는 [Test Report/](Test%20Report/)에 있다.

## 저장소 구조

```text
docs/        요구사항, 설계, ADR, API 계약, 운영 문서
backend/     Django + DRF: 인증·권한, CMS, 게시판, 파일, SEO, 감사, 운영
frontend/    Next.js: 공개 홈페이지(서버 렌더링) + 관리자 CMS(/cms)
migration/   이관 도구: 원본 어댑터, 매핑, ETL, 대사 검증
tests/       E2E(Playwright)
.env.example 설정 값 견본과 설명
```

## 문서

| 문서 | 내용 |
|---|---|
| [00 상위기획서](docs/00-상위기획서_v1.0.md) · [01 하위계획서](docs/01-하위계획서_v1.0.md) | 목표·범위·승인 게이트, P01~P14 설계·수용 기준 |
| [02 기술 결정(ADR)](docs/02-architecture-adr.md) | 결정과 이유, 미결정 사항의 기본값 |
| [03 API 계약](docs/03-api-contract.md) | API 동작 규칙 |
| [04 화면 목표](docs/04-ux-goals.md) | 사용자, 단계 예산, 상태 목록, 문구, 접근성 |
| [05 운영 안내](docs/05-operations-runbook.md) | 서버에 올리기, 백업·복원, 장애 대응(초안) |
| [06 프런트엔드 설계](docs/06-frontend-design.md) | 흐름도, 클래스 다이어그램, 상태도, 데이터 모델 |
| [이관 도구](migration/README.md) | 사용법 |
| [PLAN.md](PLAN.md) · [Test Report/](Test%20Report/) | 구현 계획, 검증 결과 |
