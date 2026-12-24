# 레거시 이관 도구 (P10, B13)

## 무엇이 있나

| 위치 | 내용 |
|---|---|
| `ych_migration/adapters/` | 어댑터 인터페이스(`base.py`), 합성 샘플 어댑터(`sample_json.py`), 이름 등록(`__init__.py`) |
| `ych_migration/planning.py` | 원본 → 적재 계획(매핑·파일 검증·체크섬). DB·저장소에 쓰지 않음 |
| `ych_migration/transform.py` | 본문 HTML의 파일 주소 변환, YouTube ID 추출 |
| `ych_migration/pipeline.py`, `verify.py` | inspect / dry-run / import / verify |
| `ych_migration/reports.py` | JSON + Markdown 보고서 |
| `sample/` | 합성 번들 `kaya_like_bundle`과 생성 스크립트 |
| `backend/apps/legacy/management/commands/` | 관리 명령 4개 |

**`sample_json`은 실제 카야 스키마가 아니다.** 번들의 파일 구성과 필드 이름은 파이프라인을 시험하려고 지어낸 것이다.
실제 원본 형식을 확인한 뒤 `SourceAdapter`를 구현한 별도 어댑터를 추가한다.

## 아직 정하지 않은 것 (의도적으로 만들지 않음)

- 실제 카야 어댑터: DB 종류·스키마·인코딩·파일 구조를 모른다.
- 회원·관리자 계정 이관: 결정 D01/D11 대기. 회원 가져오기 코드는 없다.
- 상담 데이터: 범위·보관 정책 결정 전에는 다루지 않는다. 샘플에도 회원·계정·상담 데이터는 없다.
- 댓글·페이지·메뉴·배너 이관, 게시판 그룹(`group_id`) 의미.
- 구형 `/board/view.do`, 모바일·파일 직접 주소의 리디렉션(실제 주소 인벤토리 필요).

## 실행

`backend/`에서 실행한다. `--source`는 필수, `--adapter` 기본값은 `sample_json`, 보고서 기본 위치는 `migration/reports/<run id>/`(git 제외).

```bash
# 1) 원본 조사: inventory.json/.md
uv run python manage.py legacy_inspect --source ../migration/source/<번들>

# 2) 모의 실행: dry_run.json/.md (콘텐츠·파일을 쓰지 않음)
uv run python manage.py legacy_dryrun --source ../migration/source/<번들> [--mapping mapping.json]

# 3) 이관: --confirm 필수, 운영(prod)은 --i-have-approval 추가
uv run python manage.py legacy_import --source ../migration/source/<번들> --confirm

# 4) 대사 검증: reconciliation.json/.md, 미해결 오류가 있으면 종료 코드 1
uv run python manage.py legacy_verify --source ../migration/source/<번들> [--exceptions exceptions.json]
```

실행 이력은 `MigrationRun`, 오류는 `MigrationError`에 남는다(dry-run도 실행 기록은 남긴다).

> 샘플 번들은 구형 주소 연결을 시험하려고 `source_system="kaya"`를 쓴다(`apps.seo.resolve`가 이 값만 조회).
> **실제 데이터를 받을 DB에는 샘플을 import 하지 말 것.** 원본 ID가 겹친다.

샘플 다시 만들기: `uv run python ../migration/sample/build_sample_bundle.py`
테스트: `uv run pytest ../migration/tests`

## 승인 파일

`mapping.json` — 원본 게시판 ID별 대상 slug 또는 제외 사유. 대상 게시판은 신규 사이트에 **미리** 있어야 한다.
이름으로 추측하지 않으며, 매핑이 없으면 `unmapped_board` 오류로 남기고 이관하지 않는다.

```json
{"boards": {"10": {"slug": "notice"}, "40": {"skip": "폐쇄 게시판(담당자 확인)"}}}
```

`exceptions.json` — verify에서만 쓴다. 네 항목(`entity_type`, `legacy_id`, `reason`, `approved_by`)은 필수, `code`는 선택.
승인 예외는 보고서에 따로 싣고 오류에서 뺀다. 비공개 노출(`private_exposed`, `private_file_reachable`)은 예외로 넘길 수 없다.

```json
{"exceptions": [{"entity_type": "post", "legacy_id": "1004", "code": "file_missing",
                 "reason": "원본 분실", "approved_by": "인수 담당자"}]}
```

## 멱등성과 충돌 규칙

키는 `(source_system, entity_type, legacy_id)` (`LegacyIdMap`), 순서는 게시판 매핑 → 파일 → 게시글.

| 상태 | 처리 |
|---|---|
| 처음 보는 글 | 게시판 서비스로 생성. 공개 글만 원본 작성일로 게시, 나머지는 초안 |
| 체크섬 같음 | 건너뜀(조회수만 더 큰 값 반영) |
| 체크섬 다름 | 초안 저장 후 게시(비공개로 바뀌었으면 게시 중단) |
| 체크섬 다름 + 신규 사이트에서 수정 | 덮어쓰지 않고 `conflict_local_edit` 경고 |
| 원본 삭제 목록에 있음 | 게시 중단 + 소프트 삭제(신규에서 고친 글은 그대로 두고 경고) |
| 게시판 매핑이 바뀜 | 옮기지 않고 `board_mapping_changed` 오류 |

- 체크섬: 게시판, 제목, 본문, 작성자 표시, 작성·수정일, 공개 상태, 고정, 파일 해시·검증 결과. 조회수는 제외.
- "신규 사이트에서 수정": `LegacyIdMap.locally_modified` 또는 사람이 남긴 감사 기록.
  CMS는 이관 글을 고칠 때 `ych_migration.pipeline.mark_locally_modified(post)`를 호출하는 것이 원칙이다(아직 연결되지 않음).
- 공개 판정: 원본 글과 원본 게시판이 **둘 다** 공개일 때만 게시한다. 비공개 글만 쓰는 파일은 `private`으로 저장한다.
- 대상 게시판의 `access`는 바꾸지 않는다. 제한 게시판에 게시한 글은 방문자에게 보이지 않는다.
- 원본 ID가 중복되면 어느 것도 가져오지 않는다. 작성일에 시간대가 없으면 가져오지 않는다.
- 파일: 서버 업로드 검증을 그대로 거친다. `file_missing`, `file_checksum_mismatch`, `file_rejected`는 첨부하지 않고 매 실행 보고한다.
- 게시글 하나가 실패하면 그 글만 롤백하고 계속한다. 파일은 별도 트랜잭션이라 먼저 저장된 파일이 남을 수 있다(다음 실행에서 재사용).

## 원본 보존과 개인정보

- 어댑터는 읽기만 한다. 보고서 폴더는 원본 폴더 안에 둘 수 없다.
- 공개 글의 원본 HTML은 `originals/<id>.html`에 그대로 보존한다. **비공개 글 본문은 보고서에 복제하지 않고**
  `originals/index.json`에 SHA-256만 남긴다(원본은 읽기 전용 번들에 있다).
- 보고서·로그에는 원본 ID, 코드, 건수만 싣는다. 비공개 글의 깨진 링크 주소도 싣지 않는다.

## 대사 검증 (P10-D)

| 검증 | `legacy_verify`가 확인하는 것 |
|---|---|
| 게시판/게시글 건수·ID | 게시판별 원본/승인/이관 표, 승인 대상마다 매핑과 대상 글 존재(`missing_target`) |
| 댓글·메뉴 | **확인 안 함**(이관 대상 아님) |
| 날짜/필드·공개 상태 | 제목, 게시판, 작성자 표시, 작성일, 게시일, 고정, 공개 상태(`field_mismatch`). 로컬 수정 글은 생략 |
| 파일 | 저장 바이트의 해시·크기와 원본 비교, 첨부 관계, 누락·손상 |
| 영상 | 영상 게시판 글의 YouTube ID 일치(영상이 실제 재생되는지는 확인 안 함) |
| 중복/고아 | 원본 ID 중복, 없는 대상을 가리키는 매핑, 한 대상에 두 ID |
| URL | 공개 글 `/board/<id>` → 301 대표 주소, 비공개는 `not_found`. 구형 목록 주소도 확인 |
| 접근 권한 | 비공개 원본 글이 공개 목록에 없음, 비공개 파일이 공개 주소로 안 열림 |
| 반복 실행·변경분 | 삭제 반영 확인. 재실행 결과는 `legacy_dryrun`의 create/update/delete = 0 으로 확인 |
| 예외 | `exceptions.json`의 사유·승인자 |

## 인수 자료 요청 목록 (P10-A)

- [ ] DB 백업(SQL dump 또는 CSV/JSON), DB 종류·버전·인코딩·스키마·관계, 추출 기준 일시
- [ ] 메뉴·페이지·게시판·게시글·댓글, 조회수·작성일·공개 상태·첨부 참조·게시글 고유 ID
- [ ] 이미지·주보·문서·배너·동영상 원본 목록과 실제 파일, 원래 경로와 첨부 관계
- [ ] 원본 건수와 파일 총 용량, export manifest, 최종 변경분·삭제분 제공 방식
- [ ] 교회가 승인한 범위의 회원·관리자·비공개 데이터 이전 방식, 기존 해시 호환 여부(비밀번호 평문 요청 금지)
- [ ] 카야 계약상 데이터 제공 범위·비용·종료/유예 절차, 디자인·폰트 사용권
- [ ] 도메인 관리 권한, 등록기관, DNS 레코드, 웹메일·외부 연동, 검색 도구 계정·검증·사이트맵

계약·권한 확인 전에는 원본 DB 접근과 실제 데이터 추출을 하지 않는다.
