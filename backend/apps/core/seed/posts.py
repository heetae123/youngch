"""게시글 데이터. 제목은 게시판 안에서 유일해야 한다(재실행 시 중복 판정 기준)."""

from __future__ import annotations

from dataclasses import dataclass

from .assets import BULLETIN_DATES


@dataclass(frozen=True)
class PostSpec:
    board: str
    title: str
    body: str
    days_ago: int
    #: (자산 key, 첨부 역할)
    files: tuple[tuple[str, str], ...] = ()
    publish: bool = True
    pinned: bool = False
    sermon_worship: str = ""
    #: 게시 후 아직 게시하지 않은 새 초안의 제목(공개 화면에는 보이면 안 된다).
    pending_title: str = ""


def _p(topic: str) -> str:
    return f"<p>{topic} 내용이 들어갈 자리입니다. 이 글은 개발용 샘플입니다.</p>"


_LONG_BODY = (
    "<h2>샘플 안내</h2><p>긴 본문의 화면 표시를 확인하기 위한 샘플 글입니다.</p>"
    "<h3>준비물</h3><ul><li>(샘플) 항목 하나</li><li>(샘플) 항목 둘</li><li>(샘플) 항목 셋</li></ul>"
    "<h3>일정표</h3><table><thead><tr><th>구분</th><th>시간</th><th>장소</th></tr></thead>"
    "<tbody><tr><td>(샘플) 1부</td><td>00:00</td><td>(장소 입력)</td></tr>"
    "<tr><td>(샘플) 2부</td><td>00:00</td><td>(장소 입력)</td></tr></tbody></table>"
    '<p>예배 시간은 <a href="/worship/guide">예배안내</a>에서 확인해 주세요.</p>'
    + "<p>여러 문단이 이어질 때의 줄 간격을 확인하는 샘플 문장입니다.</p>"
    * 6
)

NOTICE_PENDING_PUBLISHED_TITLE = "[샘플] 차량 운행 안내"
NOTICE_PENDING_TITLE = "[샘플] 수정 중인 제목 (게시 전)"
NOTICE_DRAFT_TITLE = "[샘플] 작성 중인 공지 (초안)"

_NOTICE_TITLES: tuple[str, ...] = (
    "[샘플] 새해 예배 시간 안내",
    "[샘플] 교회 시설 이용 안내",
    "[샘플] 아주 긴 제목이 목록과 상세 화면에서 어떻게 줄바꿈되는지 확인하기 위한 공지사항 예시 글입니다 (화면 점검용)",
    "[샘플] 여름 행사 준비 모임 안내",
    NOTICE_PENDING_PUBLISHED_TITLE,
    "[샘플] 새가족 환영 모임",
    "[샘플] 성경 읽기 모임 모집",
    "[샘플] 봉사자 모집 안내",
    "[샘플] 주차장 이용 협조 요청",
    "[샘플] 절기 예배 안내",
    "[샘플] 교육관 정리 일정",
    "[샘플] 홈페이지 개편 안내",
    "[샘플] 도서 나눔 안내",
    "[샘플] 다음 달 일정 안내",
)

_NOTICES = tuple(
    PostSpec(
        "notice",
        title,
        _LONG_BODY if index == 1 else _p("공지"),
        days_ago=index * 3 + 1,
        pinned=index < 2,
        pending_title=NOTICE_PENDING_TITLE if title == NOTICE_PENDING_PUBLISHED_TITLE else "",
    )
    for index, title in enumerate(_NOTICE_TITLES)
)


def _bulletin_title(day: str) -> str:
    year, month, date_ = day.split("-")
    return f"[샘플] {year}년 {int(month)}월 {int(date_)}일 주보"


_BULLETINS = tuple(
    PostSpec(
        "bulletin",
        _bulletin_title(day),
        _p("주보"),
        days_ago=index * 7 + 2,
        files=((f"bulletin-{day}", "file"), ("cover-news", "cover")),
    )
    for index, day in enumerate(BULLETIN_DATES)
)

_SERMONS = tuple(
    PostSpec(
        "sermons",
        f"[샘플] 설교 영상 {index + 1}",
        _p("설교 요약"),
        days_ago=index * 7 + 1,
        files=(("cover-worship" if index % 2 == 0 else "hero", "cover"),),
        sermon_worship="주일예배 (샘플)" if index % 3 else "수요예배 (샘플)",
    )
    for index in range(6)
)

_COLUMNS = tuple(
    PostSpec("column", f"[샘플] 목회칼럼 {index + 1}", _p("칼럼"), days_ago=index * 7 + 3) for index in range(4)
)


def _gallery_post(number: int, count: int) -> PostSpec:
    keys = [f"gallery-{(number + offset) % 5 + 1}" for offset in range(min(count, 5))]
    files = [(key, "image") for key in keys]
    if count == 6:
        files.append(("cover-news", "image"))
    return PostSpec(
        "gallery",
        f"[샘플] 행사 사진 {number + 1}",
        _p("행사"),
        days_ago=number * 9 + 2,
        files=(*files, (keys[0], "cover")),
    )


_GALLERY = tuple(_gallery_post(number, count) for number, count in enumerate((3, 4, 5, 6, 3)))

_ARCHIVE = (
    PostSpec("archive", "[샘플] 행정 서식", _p("자료"), days_ago=4, files=(("archive-1", "file"),)),
    PostSpec(
        "archive",
        "[샘플] 교육 안내 자료",
        _p("자료"),
        days_ago=11,
        files=(("archive-2a", "file"), ("archive-2b", "file")),
    ),
    PostSpec("archive", "[샘플] 신청서 양식", _p("자료"), days_ago=18, files=(("archive-3", "file"),)),
)


def _simple(board: str, subject: str, count: int) -> tuple[PostSpec, ...]:
    return tuple(
        PostSpec(board, f"[샘플] {subject} {index + 1}", _p(subject), days_ago=index * 8 + 5) for index in range(count)
    )


_FREE = tuple(
    PostSpec(
        "free",
        f"[샘플] 자유게시판 글 {index + 1}",
        _p("제한 게시판"),
        days_ago=index * 6 + 2,
        files=((f"free-{index + 1}", "file"),),
    )
    for index in range(2)
)

# domestic-status 는 빈 상태, evangelism-status 는 글 1건(희박 상태) 화면 확인용이다.
POSTS: tuple[PostSpec, ...] = (
    *_NOTICES,
    PostSpec("notice", NOTICE_DRAFT_TITLE, _p("작성 중"), days_ago=0, publish=False),
    *_BULLETINS,
    *_SERMONS,
    *_COLUMNS,
    *_GALLERY,
    *_ARCHIVE,
    *_simple("young-adults-board", "청년부 소식", 3),
    *_simple("discipleship-status", "훈련 현황", 2),
    *_simple("evangelism-status", "전도 현황", 1),
    *_FREE,
)
