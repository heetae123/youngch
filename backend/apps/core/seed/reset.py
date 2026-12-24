"""DEV 전용: seed 가 만든 콘텐츠 삭제. 안정적인 키로 찾은 것만 지운다.

PROTECT 외래키 때문에 순서가 중요하다: 메뉴 → 게시글 → 페이지 → 게시판 → 주소·설정 → 파일.
감사 기록은 남긴다.
"""

from __future__ import annotations

from functools import partial

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q

from apps.accounts.models import Role, User
from apps.boards.models import Board, Post
from apps.cms.models import Menu, Page, SiteSetting, ThemeSetting
from apps.legacy.models import LegacyIdMap
from apps.media.models import MediaAsset
from apps.seo.models import UrlRedirect

from . import assets, site
from .boards import BOARD_SLUGS
from .menu import MENU, Group, Leaf, iter_leaves
from .pages import PAGE_SLUGS
from .runner import ACCOUNTS, YOUTH_ROLE


def _group_ids(nodes: tuple[Group | Leaf, ...], parent_id: int | None) -> set[int]:
    found: set[int] = set()
    for node in nodes:
        if isinstance(node, Group):
            for menu in Menu.objects.filter(label=node.label, parent_id=parent_id, target_type="container"):
                found.add(menu.pk)
                found |= _group_ids(node.children, menu.pk)
    return found


def _delete_menus(pages: list[int], boards: list[int]) -> None:
    rids = [leaf.rid for leaf in iter_leaves()]
    ids = _group_ids(MENU, None)
    ids |= set(
        Menu.objects.filter(Q(requirement_id__in=rids) | Q(page_id__in=pages) | Q(board_id__in=boards)).values_list(
            "pk", flat=True
        )
    )
    # seed 메뉴 아래에 손으로 추가한 하위 메뉴도 함께 지운다(부모 FK 가 PROTECT).
    while extra := set(Menu.objects.filter(parent_id__in=ids).values_list("pk", flat=True)) - ids:
        ids |= extra
    while ids:
        parents = set(Menu.objects.filter(parent_id__in=ids).values_list("parent_id", flat=True))
        leaves = ids - parents
        Menu.objects.filter(pk__in=leaves).delete()
        ids -= leaves


def _delete_assets() -> None:
    queryset = MediaAsset.objects.filter(
        original_filename__in=assets.filenames(),
        page_refs__isnull=True,
        post_refs__isnull=True,
        seo_refs__isnull=True,
    )
    rows = list(queryset.values_list("pk", "storage_key"))
    MediaAsset.objects.filter(pk__in=[pk for pk, _ in rows]).delete()
    # 트랜잭션이 확정된 뒤에만 실제 파일을 지운다.
    for _, key in rows:
        transaction.on_commit(partial(default_storage.delete, key))


@transaction.atomic
def reset_content() -> None:
    pages = list(Page.objects.filter(slug__in=PAGE_SLUGS).values_list("pk", flat=True))
    boards = list(Board.objects.filter(slug__in=BOARD_SLUGS).values_list("pk", flat=True))
    posts = list(Post.objects.filter(board_id__in=boards).values_list("pk", flat=True))

    _delete_menus(pages, boards)
    LegacyIdMap.objects.filter(
        Q(entity_type="post", legacy_id=site.LEGACY_POST_ID, target_id__in=[str(pk) for pk in posts])
        | Q(entity_type="board", legacy_id=site.LEGACY_BOARD_ID, target_id__in=[str(pk) for pk in boards]),
        source_system=site.LEGACY_SOURCE,
    ).delete()
    # 게시 리비전 FK(PROTECT)를 먼저 끊는다. 상태도 함께 바꿔야 체크 제약을 지킨다.
    Post.objects.filter(pk__in=posts).update(status=Post.Status.DRAFT, published_revision=None)
    Post.objects.filter(pk__in=posts).delete()
    Page.objects.filter(pk__in=pages).update(status=Page.Status.DRAFT, published_revision=None)
    Page.objects.filter(pk__in=pages).delete()
    Board.objects.filter(pk__in=boards).delete()
    for data in site.REDIRECTS:
        UrlRedirect.objects.filter(source_path=data["source_path"], source_query=data["source_query"]).delete()
    SiteSetting.objects.filter(key__in=site.SETTING_KEYS).delete()
    ThemeSetting.objects.filter(key="default").delete()
    _delete_assets()


@transaction.atomic
def reset_accounts() -> None:
    User.objects.filter(username__in=[username for username, _, _ in ACCOUNTS]).delete()
    Role.objects.filter(code=YOUTH_ROLE).delete()
