"""메뉴 트리·주소·접근 범위(상위기획서 §3, 하위계획서 P01-1 F01~F41)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

PUBLIC = "public"
RESTRICTED = "restricted"


@dataclass(frozen=True)
class Leaf:
    rid: str
    label: str
    slug: str
    path: str
    #: "page" 또는 게시판 유형(general·video·document·gallery·department)
    kind: str
    access: str = PUBLIC
    #: 페이지 제목·게시판 이름. 비면 label.
    name: str = ""

    @property
    def title(self) -> str:
        return self.name or self.label

    @property
    def is_page(self) -> bool:
        return self.kind == "page"


@dataclass(frozen=True)
class Group:
    label: str
    children: tuple[Group | Leaf, ...]


def _dept(rid: int, label: str, slug: str) -> Leaf:
    return Leaf(f"F{rid:02d}", label, f"dept-{slug}", f"/about/departments/{slug}", "page")


def _ministry(rid: int, label: str, key: str, slug: str, status_label: str, access: str = PUBLIC) -> Group:
    return Group(
        label,
        (
            Leaf(f"F{rid:02d}", "소개", slug, f"/ministry/{key}/intro", "page", name=f"{label} 소개"),
            Leaf(
                f"F{rid + 1:02d}",
                status_label,
                f"{key}-status",
                f"/ministry/{key}/status",
                "general",
                access,
                name=f"{label} {status_label}",
            ),
        ),
    )


def _nextgen(rid: int, label: str, slug: str, access: str) -> Group:
    return Group(
        label,
        (
            Leaf(f"F{rid:02d}", "소개", slug, f"/nextgen/{slug}/intro", "page", name=f"{label} 소개"),
            Leaf(
                f"F{rid + 1:02d}",
                "게시판",
                f"{slug}-board",
                f"/nextgen/{slug}/board",
                "department",
                access,
                name=f"{label} 게시판",
            ),
        ),
    )


MENU: tuple[Group, ...] = (
    Group(
        "교회소개",
        (
            Leaf("F01", "인사말", "greeting", "/about/greeting", "page"),
            Leaf("F02", "교회비전", "vision", "/about/vision", "page"),
            Leaf("F03", "교회연혁", "history", "/about/history", "page"),
            Leaf("F04", "섬기는분", "staff", "/about/staff", "page"),
            Group(
                "교회부서",
                (
                    _dept(5, "기관", "organizations"),
                    _dept(6, "남선교회", "men-mission"),
                    _dept(7, "여선교회", "women-mission"),
                    _dept(8, "남자교구", "men-parish"),
                    _dept(9, "여자교구", "women-parish"),
                    _dept(10, "성가대", "choir"),
                    _dept(11, "찬양단", "praise-team"),
                ),
            ),
            Leaf("F12", "성전건축자료실", "building-archive", "/about/building-archive", "document", RESTRICTED),
            Leaf("F13", "오시는길", "location", "/about/location", "page"),
            Leaf("F14", "온라인요람", "directory", "/about/directory", "page", RESTRICTED),
        ),
    ),
    Group(
        "예배와말씀",
        (
            Leaf("F15", "예배안내", "worship-guide", "/worship/guide", "page"),
            Leaf("F16", "예배영상", "sermons", "/worship/sermons", "video"),
            Leaf("F17", "목회칼럼", "column", "/worship/column", "general"),
            Leaf("F18", "신앙상담", "counseling", "/worship/counseling", "page", RESTRICTED),
        ),
    ),
    Group(
        "양육과사역",
        (
            _ministry(19, "제자훈련", "discipleship", "discipleship", "훈련현황"),
            _ministry(21, "해외선교", "overseas", "overseas-mission", "선교현황", RESTRICTED),
            _ministry(23, "국내선교", "domestic", "domestic-mission", "선교현황"),
            _ministry(25, "지역전도", "evangelism", "evangelism", "전도현황"),
        ),
    ),
    Group(
        "다음세대",
        (
            _nextgen(27, "유치부", "kindergarten", RESTRICTED),
            _nextgen(29, "유초등부", "elementary", RESTRICTED),
            _nextgen(31, "중고등부", "youth", RESTRICTED),
            _nextgen(33, "청년부", "young-adults", PUBLIC),
        ),
    ),
    Group(
        "소식과나눔",
        (
            Leaf("F35", "공지사항", "notice", "/news/notice", "general"),
            Leaf("F36", "주보", "bulletin", "/news/bulletin", "document"),
            Leaf("F37", "자유게시판", "free", "/news/free", "general", RESTRICTED),
            Leaf("F38", "새가족소개", "new-family", "/news/new-family", "gallery", RESTRICTED),
            Leaf("F39", "기도나눔", "prayer", "/news/prayer", "general", RESTRICTED),
            Leaf("F40", "행사갤러리", "gallery", "/news/gallery", "gallery"),
            Leaf("F41", "자료실", "archive", "/news/archive", "document"),
        ),
    ),
)


def iter_leaves(nodes: tuple[Group | Leaf, ...] = MENU) -> Iterator[Leaf]:
    for node in nodes:
        if isinstance(node, Leaf):
            yield node
        else:
            yield from iter_leaves(node.children)


PAGE_LEAVES: tuple[Leaf, ...] = tuple(leaf for leaf in iter_leaves() if leaf.is_page)
BOARD_LEAVES: tuple[Leaf, ...] = tuple(leaf for leaf in iter_leaves() if not leaf.is_page)
