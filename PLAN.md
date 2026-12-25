# PLAN — 영흥교회 홈페이지 리뉴얼 구현

- 기준 문서: `docs/00-상위기획서_v1.0.md`, `docs/01-하위계획서_v1.0.md`
- 기준일: 2026-12-25

## 목표

카야솔루션에 묶여 있던 교회 홈페이지를 교회가 직접 운영하는 서비스로 옮길 수 있도록,
공개 홈페이지·관리자 CMS·공통 백엔드·이관 도구를 한 저장소에서 동작하는 상태로 만든다.

## 범위

| 포함 (이번 구현) | 제외 (승인·자료 대기) |
|---|---|
| 백엔드 B01~B13: 인증·권한, 사이트 설정, 메뉴, 페이지·블록, 게시판·게시글, 파일, SEO·주소, 감사, 운영·백업, 이관 명령 | 실제 카야 데이터 이관(P10) — 원본 형식 미확정(D07) |
| 공개 홈페이지: 41개 메뉴, 블록 14종, 게시판 4종 목록, 검색, 301/403/404/410 | 운영 호스팅·도메인·TLS(P11), 전환(P13) — D12 |
| 관리자 CMS(`/cms`): 15개 화면 | 온라인요람·신앙상담·회원 기능(D01~D04) — 제한 상태 유지 |
| 합성 seed, 이관 도구 골격 + 합성 샘플 어댑터 | 댓글 API(D03), 계정 이전(D11) |

기술 선택은 하위계획서 P03의 A안(Django + DRF / Next.js)이다. DB는 PostgreSQL 대신 SQLite를 기본으로 쓴다(ADR-012). 결정 근거는 `docs/02-architecture-adr.md`.

## 단계

| 단계 | 내용 | 주요 위치 |
|---|---|---|
| 1 | 기반: 저장소, ADR, API 계약, UX 목표, 모델·마이그레이션, 공통 계층 | `docs/02~04`, `backend/apps/*/models.py`, `backend/apps/core` |
| 2 | 백엔드 API: 계정·감사·운영 / CMS / 게시판 / 파일·SEO | `backend/apps/{accounts,audit,ops,cms,boards,media,seo}` |
| 3 | 합성 seed, 이관 도구 골격 | `backend/apps/core/seed`, `migration/`, `backend/apps/legacy` |
| 4 | adversarial 리뷰 → 지적 수정 → 회귀·여정 테스트 | `backend/apps/core/tests/test_security_fixes.py`, `test_journeys.py` |
| 5 | 공개 홈페이지 | `frontend/src/app/(site)`, `frontend/src/proxy.ts`, `frontend/src/components/{site,blocks}` |
| 6 | 관리자 CMS | `frontend/src/app/cms`, `frontend/src/components/cms` |
| 7 | 통합 검증: 전체 테스트, 빌드, 화면(1280·390), E2E, 의존성 점검 | `tests/e2e`, `Test Report/` |

## 검증 항목

| ID | 검증 | 기준 |
|---|---|---|
| TS-01 | 백엔드 전체 테스트(`pytest`, 새 테스트 DB) | 실패 0 |
| TS-02 | 백엔드 정적 검사(`ruff`, `mypy`, `makemigrations --check`) | 오류 0, 누락 마이그레이션 없음 |
| TS-03 | 프런트 `lint`, `typecheck`, `build` | 오류 0 |
| TS-04 | 공개 주소의 HTTP 상태: 200 / 301 / 403 / 404 / 410 | 계약 1.3과 일치 |
| TS-05 | 초안·제한·숨김 콘텐츠가 방문자 화면·검색·sitemap·파일 주소에 나오지 않음(A03·A04) | 노출 0 |
| TS-06 | 페이지: 생성 → 초안 → 미리보기 → 게시 → 메뉴 연결 → 방문자 확인(A01·A02) | 실제 화면으로 통과 |
| TS-07 | 게시글: 작성 → 첨부 → 게시 → 방문자 목록·다운로드, 4클릭 이내 | 실제 화면으로 통과 |
| TS-08 | 이력 복원(A05), 동시 수정 충돌 안내(R08) | 실제 화면으로 통과 |
| TS-09 | 권한 음성 케이스: 위임 편집자의 게시, 남의 글 수정, 권한 상승, 임시 비밀번호, 비활성 계정, 낡은 `lock_version` | 모두 거부 |
| TS-10 | 리뷰 지적 회귀: SEO 이미지 우회, 게시판 공개 전환, 세션 쿠키, XFF, 삭제 페이지 주소 | 모두 차단·수정 |
| TS-11 | 화면 검증: 데스크톱 1280, 모바일 390 — 가로 넘침, 콘솔 오류, 터치 영역 | 넘침 0px, 오류 0 |
| TS-12 | 의존성 취약점(`pip-audit`, `npm audit --audit-level=high`) | high 이상 미해결 0 |
| TS-13 | seed 멱등성: 두 번 실행해도 추가 생성 0, 말단 메뉴 41개 | 통과 |
| TS-14 | 이관 도구: inspect → dry-run → import → verify, 재실행 멱등, 비공개 자료 비노출 | 통과 |

결과는 `Test Report/build-log-2026-12-25.md`(원시 결과)와 `Test Report/2026-12-25-review.md`(검토)에 적는다.

## 후속 작업: Docker 없이 실행, 동작 점검, 하드코딩 제거 (2026-12-25)

- **목표**: Docker와 DB 서버 없이 설치·운영한다. 있는 기능이 실제 화면에서 제대로 동작하는지 확인하고, 코드에 박힌 값을 설정이나 서버 응답으로 옮긴다.
- **결정**: DB는 SQLite를 기본으로 하고 PostgreSQL은 `DATABASE_URL`로 고른다(ADR-012). 설정은 저장소 맨 위의 `.env` 하나로 한다(ADR-009).

| ID | 검증 | 기준 |
|---|---|---|
| N-01 | 백엔드 전체 테스트를 SQLite와 PostgreSQL에서 각각 실행 | 실패 0 |
| N-02 | 빈 DB에서 시작: 첫 관리자 → 비밀번호 변경 → 게시판·글·메뉴 → 방문자 확인 | 실제 화면으로 통과 |
| N-03 | 사이트를 켜고 글을 쓰는 동안 백업 → 검증 → 복원 | 저장 실패 0, 복원 뒤 내용 일치 |
| N-04 | 쓰던 내용 지키기: 뒤로 가기, 링크, 새로 고침, 로그인 끊김, 동시 수정 | 묻지 않고 사라지는 경우 0 |
| N-05 | 잘못된 설정 값으로 서버 시작 | 이유를 알려 주고 시작하지 않음 |
| N-06 | SQLite 자료를 PostgreSQL로 옮기기 | 앞뒤 내용 일치 |
| N-07 | README의 개발용·서버용 순서를 깨끗한 사본에서 실행 | 두 순서 모두 로그인까지 통과 |

결과는 `Test Report/build-log-2026-12-25-2.md`(원시 결과)와 `Test Report/2026-12-25-review-2.md`(검토)에 적는다.
