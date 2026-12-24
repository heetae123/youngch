# 영흥교회 홈페이지 리뉴얼 (youngch)

카야솔루션에서 운영하던 교회 홈페이지를 교회가 직접 운영하는 독립 서비스로 전환하기 위한 저장소입니다.
공개 홈페이지, 관리자 CMS, 공통 백엔드, 데이터 이관 도구를 한곳에서 관리합니다.

> 상태: **개발 단계(DEV)**. 운영 도메인·카야 원본 데이터에는 아무 변경도 가하지 않았습니다.
> 저장소의 콘텐츠는 모두 합성(seed) 데이터입니다.

## 문서
| 문서 | 내용 |
|---|---|
| [docs/00-상위기획서_v1.0.md](docs/00-상위기획서_v1.0.md) | 목표·범위·승인 게이트 |
| [docs/01-하위계획서_v1.0.md](docs/01-하위계획서_v1.0.md) | P01~P14 설계·수용 기준 |
| [docs/02-architecture-adr.md](docs/02-architecture-adr.md) | 기술 결정(ADR)과 미결정 사항의 기본값 |
| [docs/03-api-contract.md](docs/03-api-contract.md) | API 동작 규칙 |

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
```
