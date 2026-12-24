# 영흥교회 홈페이지 리뉴얼 (youngch)

카야솔루션에서 운영하던 교회 홈페이지를 교회가 직접 운영하는 독립 서비스로 전환하기 위한 저장소입니다.
공개 홈페이지, 관리자 CMS, 공통 백엔드, 데이터 이관 도구를 한곳에서 관리합니다.

> 상태: **개발 단계(DEV)**. 운영 도메인·카야 원본 데이터에는 아무 변경도 가하지 않았습니다.
> 저장소의 콘텐츠는 모두 합성(seed) 데이터입니다.

## 지금 되는 것

| 영역 | 내용 |
|---|---|
| 공개 홈페이지 | 대메뉴 5개·말단 메뉴 41개, 블록 14종으로 만든 페이지, 게시판 목록 4종(목록·카드·갤러리·영상), 글 상세·첨부, 검색, sitemap, 옛 주소 301·삭제 410·제한 403·없음 404 |
| 관리자 CMS (`/cms`) | 대시보드, 홈·일반 페이지 블록 편집(미리보기·이력·복원), 메뉴, 게시판·게시글, 예배 영상, 사진·파일, 사이트 설정·테마, 검색 노출·주소, 계정·역할, 변경 이력, 운영·백업 |
| 백엔드 | 세션 인증, 기본 차단 권한(전역·게시판별·페이지별 위임), 초안/게시 분리와 리비전, 파일 검증, 주소·리디렉션, 감사 기록, 백업·복원 명령 |
| 이관 도구 | 형식 무관 파이프라인(inspect → dry-run → import → verify)과 합성 샘플 어댑터 |

아직 안 되는 것(승인·자료 대기): 실제 카야 데이터 이관, 운영 호스팅·전환, 온라인요람·신앙상담·회원 기능, 댓글.
해당 메뉴는 방문자에게 "준비 중" 안내만 보인다. 자세한 기본값은 [ADR 문서](docs/02-architecture-adr.md)의 "미결정 사항" 표를 본다.

## 문서
| 문서 | 내용 |
|---|---|
| [docs/00-상위기획서_v1.0.md](docs/00-상위기획서_v1.0.md) | 목표·범위·승인 게이트 |
| [docs/01-하위계획서_v1.0.md](docs/01-하위계획서_v1.0.md) | P01~P14 설계·수용 기준 |
| [docs/02-architecture-adr.md](docs/02-architecture-adr.md) | 기술 결정(ADR)과 미결정 사항의 기본값 |
| [docs/03-api-contract.md](docs/03-api-contract.md) | API 동작 규칙 |
| [docs/04-ux-goals.md](docs/04-ux-goals.md) | 화면 목표: 사용자, 단계 예산, 상태 목록, 문구, 접근성 |
| [docs/05-operations-runbook.md](docs/05-operations-runbook.md) | 운영·백업·장애 대응 안내(초안) |
| [migration/README.md](migration/README.md) | 이관 도구 사용법 |
| [PLAN.md](PLAN.md) · [Test Report/](Test%20Report/) | 구현 계획, 검증 결과 |

## 구조
```text
docs/        요구사항, ADR, API 계약, 운영 문서
backend/     Django + DRF: 인증·권한, CMS, 게시판, 파일, SEO, 감사, 운영
frontend/    Next.js: 공개 홈페이지(서버 렌더링) + 관리자 CMS(/cms)
migration/   이관 도구: 원본 어댑터, 매핑, ETL, 대사 검증
infra/       개발용 Docker 구성
tests/       E2E(Playwright)
```

## 개발 환경 실행

필요: Docker, Python 3.12 + [uv](https://docs.astral.sh/uv/), Node.js 22.

```bash
# 1) 개발용 PostgreSQL (127.0.0.1:54329)
docker compose -f infra/docker-compose.dev.yml up -d

# 2) 백엔드 (http://127.0.0.1:8010)
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py seed_demo          # 합성 데이터: 메뉴 41개, 샘플 페이지·게시글, 관리 계정
uv run python manage.py runserver 8010

# 3) 프런트 (http://localhost:3010, 관리자 CMS 는 /cms)
cd frontend
npm ci
npm run dev
```

## 검증

```bash
cd backend && uv run ruff check . && uv run mypy . && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm run build

# E2E: 백엔드(8010)·프런트(3010)를 띄우고 seed 를 넣은 상태에서. 비밀번호는 seed 때 정한 값.
cd tests && npm ci && npx playwright install chromium
YCH_E2E_PASSWORD='<seed 비밀번호>' npm run e2e
```

`seed_demo`는 관리 계정 `admin`·`manager`·`youth`를 만든다. 비밀번호는 `YCH_SEED_PASSWORD` 환경 변수나 `--password`로 정하고,
정하지 않으면 무작위 값을 한 번 출력한다. 운영 환경에서는 실행되지 않는다.
