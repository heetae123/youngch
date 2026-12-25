# 영흥교회 홈페이지 E2E

실제 화면과 실제 API 로 방문자·관리자 동선을 확인합니다. DB 를 직접 만지거나 응답을 흉내 내지 않습니다.

## 준비

- 백엔드(`http://127.0.0.1:8010`)와 프런트(`http://localhost:3000`)가 떠 있어야 합니다. 테스트는 서버를 켜거나 끄지 않습니다.
- 시드 데이터(`seed_demo`)가 들어 있어야 합니다. 계정: `admin`, `manager`, `youth`.
- `@playwright/test` 와 chromium 설치.

## 실행

```bash
cd tests
YCH_E2E_PASSWORD='<시드 계정 비밀번호>' npm run e2e          # 전체(데스크톱 + 모바일)
YCH_E2E_PASSWORD='<시드 계정 비밀번호>' npm run e2e:mobile   # 모바일(390px)만
npm run typecheck
```

| 환경 변수 | 뜻 | 기본값 |
|---|---|---|
| `YCH_E2E_PASSWORD` | 시드 계정 비밀번호(필수, 파일에 적지 않음) | 없음 |
| `YCH_E2E_BASE_URL` | 프런트 주소 | `http://localhost:3000` |
| `YCH_E2E_API_URL` | 백엔드 주소 | `http://127.0.0.1:8010` |

로그인 세션은 `tests/.auth/` 에 저장해 다음 실행에서 다시 씁니다(로그인은 IP 당 분당 10회 제한). 지우면 새로 로그인합니다.
제한에 걸리면 안내된 시간만큼 기다립니다. 첫 실패의 trace 는 `tests/test-results/` 에 남습니다.

## 스펙

| 파일 | 확인하는 것 |
|---|---|
| `e2e/public.spec.ts` | HTTP 상태(200·301·403·404·410), sitemap·robots, 메뉴 말단 41개, 초안·제한 글 비노출, 검색, 모바일 3탭·가로 스크롤(`@mobile`) |
| `e2e/cms-auth.spec.ts` | 로그인 전환·오류 문구·원래 화면 복귀, 부서 편집자의 메뉴·직접 접근·API 거부 |
| `e2e/cms-page-journey.spec.ts` | A01·A02·A03·A05: 페이지 만들기 → 모바일 미리보기 → 게시 → 메뉴 연결 → 수정 → 이전 버전 복원 → 정리 |
| `e2e/cms-post-journey.spec.ts` | 공지 첨부 게시·수정·게시 취소, 수정 충돌, 설교 영상 |
| `e2e/cms-keep-input.spec.ts` | 쓰던 내용 지키기: 뒤로 가기(다시 연 화면 포함)·새로 고침·창 바깥 누르기·로그인 끊김·게시 취소, 목록의 마지막 쪽 |
| `e2e/cms-abuse.spec.ts` | 권한 상승·자기 비활성화, 임시 비밀번호·비활성 세션, SEO 로 파일 공개 우회, 리디렉션, 재전송 |

`test.fail()` 로 표시한 테스트는 알려진 제품 결함입니다. 고쳐지면 "예상 밖 통과"로 실패하니 표시를 지워 주세요.

## 정리되지 않는 데이터

삭제는 소프트 삭제이고 계정은 지울 수 없어, 실행마다 다음이 남습니다.

- 삭제 상태의 `[E2E]` 글·페이지, 변경 기록(감사 로그)
- 공지에 첨부한 `e2e-*.pdf` 1개(삭제한 글이 참조해 미디어 삭제가 409), 삭제 상태의 `e2e-og-*.png`
- 비활성 계정 `e2e-pwchange`, `e2e-seo-nopublish`(다음 실행에서 다시 씀)
