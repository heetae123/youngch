"""페이지 블록 데이터. 모든 문구는 샘플이며, 14개 블록 유형이 한 번 이상 쓰인다."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .menu import PAGE_LEAVES

HOME_SLUG = "home"
HOME_TITLE = "홈"
SAMPLE_VIDEO_ID = "M7lc1UVf-VE"

Block = dict[str, Any]


@dataclass(frozen=True)
class Refs:
    """블록이 참조하는 실제 ID 를 돌려주는 조회 함수."""

    asset: Callable[[str], str]
    board: Callable[[str], int]


def block(type_: str, **config: Any) -> Block:
    return {"type": type_, "config": config}


def text(html: str, heading: str = "", align: str = "left") -> Block:
    config: dict[str, Any] = {"html": html, "align": align}
    if heading:
        config["heading"] = heading
    return block("text", **config)


def buttons(*items: tuple[str, str, str], align: str = "left") -> Block:
    return block("button", items=[{"label": a, "href": b, "style": c} for a, b, c in items], align=align)


def _image(refs: Refs, key: str, caption: str = "(샘플) 사진 설명") -> Block:
    return block("image", asset_id=refs.asset(key), caption=caption, ratio="16:9", width="wide")


def _intro(subject: str) -> Block:
    return text(
        f"<p>{subject} 소개 글이 들어갈 자리입니다. (샘플)</p>"
        "<ul><li>모임 시간: 00:00 (샘플)</li><li>모임 장소: (장소를 입력해 주세요)</li></ul>",
        heading=f"{subject} 안내",
    )


def _schedule(heading: str) -> Block:
    return block(
        "worship_schedule",
        heading=heading,
        items=[
            {"name": "주일 1부 예배 (샘플)", "time": "00:00 (샘플 시간)", "place": "본당 (샘플)"},
            {"name": "주일 2부 예배 (샘플)", "time": "00:00 (샘플 시간)", "place": "본당 (샘플)"},
            {"name": "수요 예배 (샘플)", "time": "00:00 (샘플 시간)", "place": "소예배실 (샘플)", "note": "샘플 비고"},
        ],
    )


def _map() -> Block:
    return block(
        "map",
        address="주소를 입력해 주세요",
        phone="000-0000-0000",
        transport=[
            {"label": "버스", "text": "(샘플) 버스 노선을 입력해 주세요."},
            {"label": "주차", "text": "(샘플) 주차 안내를 입력해 주세요."},
        ],
    )


def _dept(subject: str) -> Callable[[Refs], list[Block]]:
    return lambda refs: [
        _intro(subject),
        block(
            "people",
            heading="섬기는 분 (샘플)",
            items=[{"name": "○○○ (샘플)", "role": "회장 (샘플)"}, {"name": "○○○ (샘플)", "role": "총무 (샘플)"}],
        ),
        buttons(("공지사항 보기", "/news/notice", "secondary")),
    ]


def _ministry(subject: str, status_path: str) -> Callable[[Refs], list[Block]]:
    return lambda refs: [
        _image(refs, "cover-news"),
        _intro(subject),
        buttons((f"{subject} 현황", status_path, "primary")),
    ]


def _nextgen(subject: str, key: str) -> Callable[[Refs], list[Block]]:
    return lambda refs: [
        _intro(subject),
        block(
            "columns",
            gap="md",
            columns=[
                {"blocks": [text("<h3>예배</h3><p>00:00 (샘플 시간) · (장소 입력)</p>")]},
                {"blocks": [_image(refs, key, caption="(샘플) 활동 사진 자리")]},
            ],
        ),
    ]


def _greeting(refs: Refs) -> list[Block]:
    return [
        _image(refs, "hero", caption="(샘플) 교회 사진 자리"),
        text(
            "<p>영흥교회 홈페이지를 방문해 주셔서 감사합니다. (샘플 인사말)</p>"
            "<p>담임목사 인사말을 이곳에 입력해 주세요.</p>",
            heading="환영합니다",
        ),
        text("<p><strong>담임목사 (이름 입력)</strong></p>", align="center"),
    ]


def _vision(refs: Refs) -> list[Block]:
    return [
        text("<p>(샘플) 교회의 비전 문장을 입력해 주세요.</p>", heading="교회 비전", align="center"),
        block(
            "columns",
            gap="lg",
            columns=[
                {"blocks": [text("<h3>예배</h3><p>(샘플 설명)</p>")]},
                {"blocks": [text("<h3>교육</h3><p>(샘플 설명)</p>")]},
                {"blocks": [text("<h3>섬김</h3><p>(샘플 설명)</p>")]},
            ],
        ),
    ]


def _history(refs: Refs) -> list[Block]:
    return [
        block(
            "history",
            heading="교회 연혁 (샘플)",
            order="asc",
            items=[
                {"year": 2001, "month": 1, "text": "(샘플 연도) 설립 내용을 입력해 주세요."},
                {"year": 2002, "month": 3, "text": "(샘플 연도) 주요 사건을 입력해 주세요."},
                {"year": 2003, "text": "(샘플 연도) 주요 사건을 입력해 주세요."},
            ],
        ),
        block("spacer", size="md"),
        text("<p>실제 연혁은 교회의 확인을 거쳐 입력합니다. (샘플)</p>"),
    ]


def _staff(refs: Refs) -> list[Block]:
    return [
        text("<p>교회를 섬기는 분들을 소개합니다. (샘플)</p>"),
        block(
            "people",
            heading="교역자·장로 (샘플)",
            items=[
                {"name": "담임목사 (이름 입력)", "role": "담임목사", "asset_id": refs.asset("person-1")},
                {"name": "○○○ 전도사", "role": "교육 담당 (샘플)", "asset_id": refs.asset("person-2")},
                {"name": "○○○ 장로", "role": "장로", "description": "(샘플) 소개 글"},
            ],
        ),
    ]


def _choir(refs: Refs) -> list[Block]:
    return [
        _intro("성가대"),
        block(
            "image_list",
            columns=3,
            ratio="4:3",
            items=[{"asset_id": refs.asset(f"gallery-{n}"), "caption": "(샘플) 활동 사진"} for n in (1, 2, 3)],
        ),
    ]


def _praise(refs: Refs) -> list[Block]:
    return [_intro("찬양단"), block("video", provider="youtube", video_id=SAMPLE_VIDEO_ID, title="(샘플) 찬양 영상")]


def _location(refs: Refs) -> list[Block]:
    return [text("<p>교회로 오시는 길을 안내합니다. (샘플)</p>", heading="오시는 길"), _map()]


def _worship_guide(refs: Refs) -> list[Block]:
    return [
        text("<p>예배 시간과 장소를 안내합니다. 아래는 샘플 값입니다.</p>"),
        _schedule("예배 시간표 (샘플)"),
        buttons(("예배영상 보기", "/worship/sermons", "primary"), ("오시는 길", "/about/location", "secondary")),
    ]


def _restricted(subject: str) -> Callable[[Refs], list[Block]]:
    return lambda refs: [text(f"<p>{subject}는 공개 정책이 확정되기 전까지 준비 중입니다. (샘플)</p>")]


def _home(refs: Refs) -> list[Block]:
    return [
        block(
            "hero",
            asset_id=refs.asset("hero"),
            title="영흥교회에 오신 것을 환영합니다",
            subtitle="말씀과 기도로 세워지는 교회 (샘플 문구)",
            link={"label": "예배안내", "href": "/worship/guide"},
            align="center",
            height="lg",
            overlay="dark",
        ),
        buttons(
            ("예배안내", "/worship/guide", "primary"),
            ("오시는 길", "/about/location", "secondary"),
            ("주보", "/news/bulletin", "secondary"),
            ("예배영상", "/worship/sermons", "secondary"),
            align="center",
        ),
        _schedule("예배 안내 (샘플)"),
        block("board_latest", board_id=refs.board("notice"), count=5, style="list", heading="공지사항"),
        block("board_latest", board_id=refs.board("sermons"), count=3, style="card", heading="예배영상"),
        block("gallery", source="board", board_id=refs.board("gallery"), columns=3, count=6),
        _map(),
    ]


def _young_adults(refs: Refs) -> list[Block]:
    return [
        _intro("청년부"),
        block("gallery", source="assets", asset_ids=[refs.asset("gallery-4"), refs.asset("gallery-5")], columns=2),
        buttons(("청년부 게시판", "/nextgen/young-adults/board", "primary")),
    ]


BUILDERS: dict[str, Callable[[Refs], list[Block]]] = {
    HOME_SLUG: _home,
    "greeting": _greeting,
    "vision": _vision,
    "history": _history,
    "staff": _staff,
    "dept-organizations": _dept("기관"),
    "dept-men-mission": _dept("남선교회"),
    "dept-women-mission": _dept("여선교회"),
    "dept-men-parish": _dept("남자교구"),
    "dept-women-parish": _dept("여자교구"),
    "dept-choir": _choir,
    "dept-praise-team": _praise,
    "location": _location,
    "directory": _restricted("온라인요람"),
    "worship-guide": _worship_guide,
    "counseling": _restricted("신앙상담"),
    "discipleship": _ministry("제자훈련", "/ministry/discipleship/status"),
    "overseas-mission": _ministry("해외선교", "/ministry/overseas/status"),
    "domestic-mission": _ministry("국내선교", "/ministry/domestic/status"),
    "evangelism": _ministry("지역전도", "/ministry/evangelism/status"),
    "kindergarten": _nextgen("유치부", "gallery-1"),
    "elementary": _nextgen("유초등부", "gallery-2"),
    "youth": _nextgen("중고등부", "gallery-3"),
    "young-adults": _young_adults,
}

PAGE_SLUGS: tuple[str, ...] = (HOME_SLUG, *(leaf.slug for leaf in PAGE_LEAVES))
