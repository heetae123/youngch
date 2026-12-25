# 운영·유지보수 안내 (P11 · P14 초안)

> 상태: 초안. 운영 호스팅, RPO/RTO, 백업 보관 기간은 교회 승인 전이다(D12).
> 아래 절차는 개발 환경에서 실제로 실행해 본 명령만 적었다. 운영 환경 값은 승인 뒤 채운다.

## 1. 환경과 비밀

| 항목 | DEV | STAGING / PROD |
|---|---|---|
| 설정 주입 | 코드 기본값 | 환경 변수(비밀 저장소). `.env.example` 참고 |
| `DJANGO_SECRET_KEY` | 개발용 기본값 | 필수. 없으면 기동하지 않는다 |
| DB | 로컬 PostgreSQL 17(직접 설치 또는 Docker) | 환경별 별도 DB·계정 |
| 검색 색인 | 차단 | PROD에서만 `NEXT_PUBLIC_ALLOW_INDEXING=true` |
| `/django-admin/` | 켜짐(최고 관리자만) | 꺼짐 |
| `YCH_NUM_PROXIES` | 0 | edge proxy 뒤에서 1 |

- 실제 비밀, 원본 DB, 개인정보는 Git에 넣지 않는다.
- 운영 계정은 2명 이상 지정한다(R12). 마지막 관리자 계정은 시스템이 비활성화를 막는다.

## 2. 배포 전 점검

```bash
cd backend
uv run python manage.py check --deploy       # 운영 설정 경고 확인
uv run python manage.py migrate --plan       # 적용될 DB 변경 확인
uv run pip-audit                             # 의존성 취약점
cd ../frontend
npm audit --audit-level=high
npm run lint && npm run typecheck && npm run build
```

- DB 변경이 포함된 배포는 **백업 → 복원 검증 → 배포** 순서로 한다.
- 배포 후 `/api/v1/health`(프로세스), `/api/v1/ready`(DB·저장소)와 CMS의 "운영·백업" 화면을 확인한다.

## 3. 백업과 복원

```bash
cd backend
uv run python manage.py backup_create --kind all     # DB + 파일
uv run python manage.py backup_verify <번호>          # 임시 DB에 복원해 검증
uv run python manage.py backup_restore <번호> --confirm
```

- 백업 목록과 마지막 검증 시각은 CMS "운영·백업" 화면에서 본다. 화면에서 백업을 시작하는 기능은 두지 않았다(명령줄 전용).
- `backup_verify`는 임시 DB를 만들므로 DB 계정에 CREATEDB 권한이 필요하다.
- 파일 백업은 서버 파일 저장소일 때만 동작한다. 외부 저장소(S3 호환)로 바꾸면 그 서비스의 버전 관리·복제 기능을 쓴다.
- 복원 검증을 하지 않은 백업은 백업으로 세지 않는다.

## 4. 정기 작업

| 주기 | 작업 | 명령 |
|---|---|---|
| 매일 | DB·파일 백업 | `backup_create --kind all` |
| 매주 | 만료 세션 정리 | `uv run python manage.py clearsessions` |
| 매주 | 최근 백업 복원 검증 | `backup_verify <번호>` |
| 매월 | 의존성 취약점 점검 | `uv run pip-audit`, `npm audit --audit-level=high` |
| 매월 | 주소·리디렉션 점검 | CMS "검색 노출·주소 → 점검" |
| 분기 | 관리 계정·역할 검토 | CMS "계정·권한", "변경 이력" |

## 5. 장애 대응 순서

1. `/api/v1/health`, `/api/v1/ready`로 프로세스·DB·저장소 중 어디가 문제인지 가른다.
2. 응답 본문의 `request_id`로 서버 로그를 찾는다. 모든 오류 응답과 감사 기록에 같은 값이 남는다.
3. 잘못 게시된 콘텐츠는 CMS의 "이력 → 이 버전으로 복원" 또는 "게시 취소"로 되돌린다. DB 복원은 마지막 수단이다.
4. 계정 탈취가 의심되면 해당 계정을 비활성화하고(즉시 모든 요청이 거부된다) "변경 이력"에서 그 계정의 동작을 확인한다.

## 6. 알려진 한계

- 로그인·검색 요청 제한 카운터는 프로세스 메모리에 있다. 프로세스를 여러 개 띄우면 공유 캐시(Redis 등)로 바꿔야 한다.
- 사이트 검색은 공개 페이지 전체를 읽어 비교한다. 페이지가 수백 개를 넘으면 PostgreSQL 전문 검색으로 바꾼다.
- 삭제한 페이지는 복구 화면이 없다(게시글은 "삭제된 글"에서 복구 가능).
- OpenAPI 문서(`/api/v1/schema`)는 일부 응답 형식이 비어 있다. 동작 기준은 `docs/03-api-contract.md`다.
- 영상은 YouTube 영상 ID만 지원한다. 원본 영상이 삭제·비공개가 되면 사이트에서도 재생되지 않는다.

## 7. 전환(cutover) 전 남은 일

상위기획서 G3~G5에 해당하며 이 저장소 밖의 승인·자료가 필요하다.

- 카야 원본 형식 확인 후 실제 어댑터 작성, dry-run과 대사 검증(P10)
- 운영 호스팅·도메인·TLS·백업 보관 정책 확정(P11, D12)
- 온라인요람·신앙상담·회원 기능 정책 승인(D01~D04) — 승인 전에는 제한 상태를 유지한다
- 옛 주소 목록 수집과 리디렉션 등록, 검색엔진 소유 확인(P09)
- 전환 리허설과 롤백 절차 점검(P13)
