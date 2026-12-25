# 운영·유지보수 안내 (P11 · P14 초안)

> 상태: 초안. 운영 호스팅, RPO/RTO, 백업 보관 기간은 교회 승인 전이다(D12).
> 아래 절차는 개발 환경에서 실제로 실행해 본 명령만 적었다. 운영 환경 값은 승인 뒤 채운다.

## 1. 서버에 올리기

Docker도, 따로 설치하는 DB 서버도 필요 없다. 서버 한 대에 Python 3.12([uv](https://docs.astral.sh/uv/) 포함)와 Node.js 22를 두고 프로세스 두 개를 띄운다. 메모리는 2GB면 된다. 실행 중에는 둘을 합쳐 약 400MB, 프런트를 빌드할 때는 약 1.3GB를 썼다(개발 PC에서 측정, 2026-12-25).

```text
방문자 ──HTTPS──> 앞단 프록시(Nginx, Caddy 등) ──> Next.js :3000 ──/api/*──> Django :8010 ──> SQLite 파일 · 올린 파일
```

### 1.1 설정 파일

저장소 맨 위의 `.env.example`을 `.env`로 복사해 채운다. 두 서버가 이 파일 하나를 함께 읽는다. 각 값의 뜻은 파일 안에 적혀 있다.

| 항목 | 개발 | 검수 · 운영 |
|---|---|---|
| `YCH_ENV` | 비움(`dev`) | `staging` · `prod` |
| `DJANGO_SECRET_KEY` | 비움 | **필수.** 환경마다 다르게 |
| `YCH_PUBLIC_SITE_URL` | 비움(`http://localhost:3000`) | **필수.** 방문자가 여는 `https://` 주소 |
| `YCH_NUM_PROXIES` | 비움(0) | 앞단 프록시 뒤에서 1 |
| `DATABASE_URL` · `YCH_MEDIA_ROOT` · `YCH_BACKUP_ROOT` | 비움 | 코드 폴더 밖의 경로. 새 버전을 올릴 때 자료가 함께 지워지지 않게 한다 |
| `YCH_ALLOW_INDEXING` | 비움(차단) | 공개할 때 `prod`에서만 `true` |

- 필수 값이 빠졌거나 틀리면 서버가 이유를 알려 주고 시작하지 않는다.
- 실제 비밀, 원본 DB, 개인정보는 Git에 넣지 않는다.
- 운영 계정은 2명 이상 지정한다(R12). 마지막 관리자 계정은 시스템이 비활성화를 막는다.

### 1.2 처음 설치

`DATABASE_URL`에 적은 폴더를 먼저 만든다. 서비스를 실행하는 계정이 그 폴더에 쓸 수 있어야 한다. 나머지 폴더는 저절로 생긴다.

```bash
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py create_admin <아이디> --name <이름>    # 임시 비밀번호를 한 번만 보여 준다

cd ../frontend
npm ci
npm run build
```

첫 로그인 때 새 비밀번호를 정해야 다른 관리 기능이 열린다. 사이트는 빈 상태로 시작한다. CMS에서 게시판과 페이지를 만들고 메뉴에 연결한 뒤, "사이트 설정 → 홈 화면"에서 홈으로 쓸 페이지를 고른다.

### 1.3 실행

```bash
cd backend && uv run python manage.py serve     # http://127.0.0.1:8010
cd frontend && npm start                        # http://localhost:3000 (.env 의 PORT)
```

- 서버가 다시 켜졌을 때 두 명령이 저절로 실행되도록 운영체제 서비스(systemd 등)로 등록한다. 등록 파일은 호스팅이 정해지면 추가한다(D12).
- `serve`는 **하나만** 띄운다. 로그인·검색 횟수를 메모리에서 세기 때문이다. 한 프로세스가 요청 8개를 동시에 처리하고 `--threads`로 늘릴 수 있다.
- `BACKEND_INTERNAL_URL`은 빌드에 들어간다. 바꾸면 `npm run build`를 다시 한다. 어긋난 채로는 프런트가 시작하지 않는다.

앞단 프록시가 해야 할 일:

- HTTPS를 받고 모든 요청을 Next.js로 보낸다. `http://`로 온 방문자는 `https://`로 넘긴다. Django(8010)는 외부에 열지 않는다.
- `X-Forwarded-For`를 방문자 주소로 **덮어쓰고**, `X-Forwarded-Proto: https`를 붙인다.
- 업로드 한도(`YCH_MEDIA_MAX_UPLOAD_MB`, 기본 50MB)보다 큰 본문을 허용한다. Nginx의 기본값은 1MB다.

## 2. 새 버전 올리기

개발 PC에서 먼저 점검한다.

```bash
cd backend
uv run ruff check . && uv run mypy . && uv run pytest
uv run pip-audit                             # 의존성 취약점
cd ../frontend
npm audit --audit-level=high
npm run lint && npm run typecheck && npm run build
```

서버에서는 **백업부터** 한다. 새 코드를 받은 뒤에는 DB 구조가 코드와 달라 백업이 안 될 수 있다.

```bash
# 1) 사이트를 켜 둔 채로
cd backend
uv run python manage.py backup_create --kind all
uv run python manage.py backup_verify <번호>

# 2) 두 서버를 멈추고
git pull
uv sync                                      # PostgreSQL 을 쓰면 uv sync --extra postgres
uv run python manage.py migrate --plan       # 적용될 DB 변경 확인
uv run python manage.py migrate
uv run python manage.py check --deploy       # 운영 설정 경고 확인
cd ../frontend && npm ci && npm run build

# 3) 두 서버를 다시 켠다
```

켠 뒤에는 `/api/v1/health`(프로세스), `/api/v1/ready`(DB·저장소)와 CMS의 "운영·백업" 화면을 확인한다.

## 3. 백업과 복원

```bash
cd backend
uv run python manage.py backup_create --kind all      # DB + 올린 파일
uv run python manage.py backup_verify <번호>          # 임시로 되살려 검증
uv run python manage.py backup_restore <번호> --confirm
```

- **사이트를 켜 둔 채로** 실행해도 된다. 누가 저장하는 중이면 최대 30초 기다린다.
- DB 파일을 손으로 복사하지 않는다. 켜져 있는 동안에는 최근 내용이 옆의 `-wal` 파일에 있어 사본이 불완전할 수 있다.
- 백업은 같은 서버의 `YCH_BACKUP_ROOT`에 생긴다. 서버가 고장 나면 함께 사라지므로 **다른 곳에 사본을 둔다.**
- 복원하면 지금 자료를 덮어쓴다. 되돌리기 직전의 DB는 자동으로 백업해 둔다. 운영(`prod`)에서는 `--i-understand-this-overwrites-prod`를 더 붙여야 실행된다.
- 백업 목록과 마지막 검증 시각은 CMS "운영·백업" 화면에서 본다. 화면에서 백업을 시작하는 기능은 두지 않았다(명령줄 전용).
- 파일 백업은 서버 파일 저장소일 때만 동작한다. 외부 저장소(S3 호환)로 바꾸면 그 서비스의 버전 관리·복제 기능을 쓴다.
- 복원 검증을 하지 않은 백업은 백업으로 세지 않는다.

### PostgreSQL로 옮기기

SQLite로 충분하지 않게 되면 옮긴다(언제 옮길지는 [ADR-012](02-architecture-adr.md#adr-012-db-기본은-sqlite-postgresql은-설정으로-선택)).

1. PostgreSQL 17에 빈 DB와 전용 계정을 만든다. 계정에는 `CREATEDB` 권한을 준다(테스트와 백업 검증이 임시 DB를 만든다).
2. 사이트를 멈추고 지금 자료를 파일로 뽑는다.

   ```bash
   cd backend
   uv run python manage.py backup_create --kind all
   uv sync --extra postgres
   uv run python -X utf8 manage.py dumpdata --natural-foreign --exclude contenttypes --exclude auth.permission --exclude sessions --output move.json
   ```

3. `.env`의 `DATABASE_URL`을 `postgres://계정:비밀번호@호스트:5432/이름`으로 바꾸고 넣는다. 비밀번호의 특수 문자는 바꿔 적는다(`.env.example` 참고). `?sslmode=require` 같은 접속 옵션도 뒤에 붙일 수 있다.

   ```bash
   uv run python manage.py migrate
   uv run python manage.py shell -c "User.objects.exists() or Role.objects.all().delete()"   # 빈 DB의 기본 역할을 비운다
   uv run python -X utf8 manage.py loaddata move.json
   ```

4. 사이트를 켜서 확인하고 `move.json`을 지운다. 계정 정보가 들어 있다. 로그인은 모두 다시 해야 한다.
5. 백업을 새로 만든다. SQLite에서 만든 백업은 PostgreSQL에 복원할 수 없다. 이때부터 서버에 PostgreSQL 17의 `pg_dump`·`pg_restore`가 있어야 한다.

샘플 자료 1,737건으로 이 순서를 실행해 앞뒤 내용이 같고 브라우저 시험이 통과하는 것을 확인했다(2026-12-25).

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

- 로그인·검색 요청 제한 횟수는 프로세스 메모리에 있다. Django 프로세스를 여러 개 띄우려면 공유 캐시(Redis 등)로 바꿔야 한다. 서버를 여러 대로 늘리면 PostgreSQL도 필요하다.
- 사이트 검색은 공개 페이지 전체를 읽어 비교한다. 페이지가 수백 개를 넘으면 DB의 전문 검색 기능으로 바꾼다.
- 삭제한 페이지는 복구 화면이 없다(게시글은 "삭제된 글"에서 복구 가능).
- OpenAPI 문서(`/api/v1/schema`)는 일부 응답 형식이 비어 있다. 동작 기준은 `docs/03-api-contract.md`다.
- 영상은 YouTube 영상 ID만 지원한다. 원본 영상이 삭제·비공개가 되면 사이트에서도 재생되지 않는다.
- `pip-audit`가 Pillow 13.0.0의 `CVE-2026-137940`을 보고한다. 고친 버전이 아직 없다(2026-12-25 확인). `ImageMath`로 나눗셈을 할 때만 생기는 문제이고 이 프로젝트는 그 기능을 쓰지 않는다. 새 버전이 나오면 올린다.

## 7. 전환(cutover) 전 남은 일

상위기획서 G3~G5에 해당하며 이 저장소 밖의 승인·자료가 필요하다.

- 카야 원본 형식 확인 후 실제 어댑터 작성, dry-run과 대사 검증(P10)
- 운영 호스팅·도메인·TLS·백업 보관 정책 확정(P11, D12)
- 온라인요람·신앙상담·회원 기능 정책 승인(D01~D04) — 승인 전에는 제한 상태를 유지한다
- 옛 주소 목록 수집과 리디렉션 등록, 검색엔진 소유 확인(P09)
- 전환 리허설과 롤백 절차 점검(P13)
