"""합성 데이터 생성. 콘텐츠는 API 와 같은 서비스 함수로만 만든다(생성 → 초안 → 게시).

모든 단계는 안정적인 키(slug·역할 코드·아이디·requirement_id·제목)로 먼저 찾고, 있으면 건드리지 않는다.
호출자(관리 명령)가 전체를 한 트랜잭션으로 감싼다.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.accounts.defaults import DEFAULT_ROLES, ensure_default_roles
from apps.accounts.models import Role, User
from apps.accounts.services import authority_of_roles, create_role, create_user, update_role
from apps.boards.models import Board, Post
from apps.boards.services import create_board, create_post, publish_post, save_post_draft, set_post_pinned
from apps.cms.models import Menu, Page, SiteSetting, ThemeSetting
from apps.cms.services import create_menu, create_page, publish_page, save_page_draft, set_site_setting, set_theme
from apps.legacy.models import LegacyIdMap
from apps.media.models import MediaAsset
from apps.media.services import store_upload
from apps.seo.models import SeoMetadata, UrlRedirect
from apps.seo.services import save_redirect, save_seo_metadata

from . import assets, site
from .boards import BOARD_SETTINGS, description
from .menu import BOARD_LEAVES, MENU, PAGE_LEAVES, Group, Leaf
from .pages import BUILDERS, HOME_SLUG, HOME_TITLE, SAMPLE_VIDEO_ID, Refs
from .posts import POSTS, PostSpec

YOUTH_ROLE = "youth-editor"
YOUTH_BOARD = "young-adults-board"
YOUTH_PAGE = "young-adults"
#: (아이디, 표시 이름, 역할 코드)
ACCOUNTS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("admin", "샘플 관리자", ("sysadmin",)),
    ("manager", "샘플 콘텐츠 담당", ("content-manager", "publisher")),
    ("youth", "샘플 청년부 편집자", (YOUTH_ROLE,)),
)
AUTHOR_DISPLAY = "관리자 (샘플)"


class SeedError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 실패 사유."""


class Seeder:
    def __init__(self, *, password: str, with_accounts: bool) -> None:
        self.password = password
        self.with_accounts = with_accounts
        self.created: Counter[str] = Counter()
        self.existing: Counter[str] = Counter()
        self.now = timezone.now()
        self._assets: dict[str, MediaAsset] = {}
        self._boards: dict[str, Board] = {}
        self._pages: dict[str, Page] = {}
        self._posts: dict[tuple[str, str], Post] = {}
        self.actor: User

    def _count(self, category: str, *, created: bool) -> None:
        (self.created if created else self.existing)[category] += 1

    def run(self) -> None:
        self._accounts_before_content()
        self._seed_assets()
        self._seed_boards()
        self._seed_posts()
        self._seed_pages()
        self._youth_role_and_account()
        self._seed_menus(MENU, None)
        self._seed_settings()
        self._seed_redirects()
        self._seed_legacy_map()
        self._seed_seo()

    # --- 계정 ----------------------------------------------------------------

    def _account(self, username: str, display_name: str, role_codes: tuple[str, ...]) -> None:
        if User.objects.filter(username__iexact=username).exists():
            self._count("계정", created=False)
            return
        create_user(
            actor=None, username=username, password=self.password, display_name=display_name, role_codes=role_codes
        )
        self._count("계정", created=True)

    def _accounts_before_content(self) -> None:
        if self.with_accounts:
            codes = [spec["code"] for spec in DEFAULT_ROLES]
            if Role.objects.filter(code__in=codes).count() != len(codes):
                ensure_default_roles()
            for username, display_name, role_codes in ACCOUNTS:
                if YOUTH_ROLE not in role_codes:
                    self._account(username, display_name, role_codes)
        actor = User.objects.filter(username="admin", is_active=True, is_staff=True).first()
        if actor is None:
            raise SeedError("콘텐츠를 만들 'admin' 관리 계정이 없습니다. 먼저 계정을 만들어 주세요.")
        self.actor = actor

    def _youth_role_and_account(self) -> None:
        """게시판·페이지가 만들어진 뒤에 위임 역할을 만든다."""
        if not self.with_accounts:
            return
        board_grant = (self._boards[YOUTH_BOARD].pk, "post.edit", "all")
        page_grant = (self._pages[YOUTH_PAGE].pk, "page.edit")
        role = Role.objects.filter(code=YOUTH_ROLE).first()
        if role is None:
            create_role(
                actor=None,
                code=YOUTH_ROLE,
                name="청년부 편집자",
                description="청년부 게시판·소개 페이지만 편집(샘플)",
                board_permissions=[dict(zip(("board_id", "action", "scope"), board_grant, strict=True))],
                page_permissions=[dict(zip(("page_id", "action"), page_grant, strict=True))],
            )
            self._count("역할", created=True)
        else:
            # --reset 으로 게시판·페이지가 새로 생기면 위임이 사라지므로 빠진 것만 다시 붙인다.
            current = authority_of_roles([role])
            board_keys = {(b, a) for b, a, _ in current.board_grants}
            if board_grant[:2] not in board_keys or page_grant not in current.page_grants:
                boards = set(current.board_grants)
                if board_grant[:2] not in board_keys:
                    boards.add(board_grant)
                update_role(
                    actor=None,
                    role=role,
                    board_permissions=[{"board_id": b, "action": a, "scope": s} for b, a, s in boards],
                    page_permissions=[{"page_id": p, "action": a} for p, a in current.page_grants | {page_grant}],
                )
            self._count("역할", created=False)
        for username, display_name, role_codes in ACCOUNTS:
            if YOUTH_ROLE in role_codes:
                self._account(username, display_name, role_codes)

    # --- 파일 ----------------------------------------------------------------

    def _store(self, key: str, filename: str, data: bytes, alt: str) -> None:
        found = MediaAsset.objects.filter(original_filename=filename, deleted_at__isnull=True).first()
        self._count("파일", created=found is None)
        self._assets[key] = found or store_upload(SimpleUploadedFile(filename, data), actor=self.actor, alt_text=alt)

    def _seed_assets(self) -> None:
        for key, image in assets.IMAGES.items():
            self._store(key, image.filename, assets.render_image(image), image.alt)
        for key, pdf in assets.PDFS.items():
            self._store(key, pdf.filename, assets.render_pdf(key), "")

    # --- 게시판·게시글 -------------------------------------------------------

    def _seed_boards(self) -> None:
        for leaf in BOARD_LEAVES:
            board = Board.objects.filter(slug=leaf.slug).first()
            self._count("게시판", created=board is None)
            if board is None:
                board = create_board(
                    slug=leaf.slug,
                    name=leaf.title,
                    type=leaf.kind,
                    actor=self.actor,
                    description=description(leaf.title),
                    access=leaf.access,
                    settings=BOARD_SETTINGS.get(leaf.slug),
                    path=leaf.path,
                    requirement_id=leaf.rid,
                )
            self._boards[leaf.slug] = board

    def _published_at(self, spec: PostSpec) -> datetime:
        return self.now - timedelta(days=spec.days_ago, minutes=10)

    def _metadata(self, spec: PostSpec) -> dict[str, object]:
        if not spec.sermon_worship:
            return {}
        day = timezone.localtime(self._published_at(spec)).date()
        sunday = day - timedelta(days=(day.weekday() + 1) % 7)
        return {
            "sermon": {
                "preached_on": sunday.isoformat(),
                "preacher": "담임목사 (샘플)",
                "scripture": "요한복음 3:16",
                "worship_type": spec.sermon_worship,
                "video_provider": "youtube",
                "external_video_id": SAMPLE_VIDEO_ID,
            }
        }

    def _seed_posts(self) -> None:
        for spec in POSTS:
            board = self._boards[spec.board]
            post = Post.objects.filter(board=board, revisions__title=spec.title).order_by("id").first()
            self._count("게시글", created=post is None)
            if post is None:
                post = self._create_post(board, spec)
            self._posts[(spec.board, spec.title)] = post

    def _create_post(self, board: Board, spec: PostSpec) -> Post:
        post = create_post(
            board,
            title=spec.title,
            actor=self.actor,
            body=spec.body,
            metadata=self._metadata(spec),
            attachments=[{"asset_id": str(self._assets[key].id), "role": role} for key, role in spec.files],
            author_display=AUTHOR_DISPLAY,
        )
        if not spec.publish:
            return post
        publish_post(post, actor=self.actor, published_at=self._published_at(spec))
        if spec.pinned:
            set_post_pinned(post, True, actor=self.actor)
        if spec.pending_title:
            save_post_draft(
                post,
                title=spec.pending_title,
                body=spec.body,
                actor=self.actor,
                change_note="게시 전 수정 중 (샘플)",
            )
        return post

    # --- 페이지·메뉴 ---------------------------------------------------------

    def _seed_pages(self) -> None:
        refs = Refs(
            asset=lambda key: str(self._assets[key].id),
            board=lambda slug: self._boards[slug].pk,
        )
        specs: list[tuple[str, str, str, str | None]] = [(HOME_SLUG, HOME_TITLE, "public", None)]
        specs += [(leaf.slug, leaf.title, leaf.access, leaf.path) for leaf in PAGE_LEAVES]
        for slug, title, access, path in specs:
            page = Page.objects.filter(slug=slug).first()
            if page is not None and page.deleted_at is not None:
                raise SeedError(f"삭제된 페이지가 slug '{slug}' 를 쓰고 있습니다. --reset --yes 로 다시 만들어 주세요.")
            self._count("페이지", created=page is None)
            if page is None:
                page = create_page(title=title, slug=slug, actor=self.actor, access=access, path=path)
                save_page_draft(page, title=title, blocks=BUILDERS[slug](refs), actor=self.actor)
                publish_page(page, actor=self.actor)
            self._pages[slug] = page

    def _seed_menus(self, nodes: tuple[Group | Leaf, ...], parent_id: int | None) -> None:
        for node in nodes:
            if isinstance(node, Group):
                menu = Menu.objects.filter(label=node.label, parent_id=parent_id, target_type="container").first()
                self._count("메뉴", created=menu is None)
                menu = menu or create_menu(label=node.label, actor=self.actor, parent_id=parent_id)
                self._seed_menus(node.children, menu.pk)
                continue
            found = Menu.objects.filter(requirement_id=node.rid).exists()
            self._count("메뉴", created=not found)
            if found:
                continue
            create_menu(
                label=node.label,
                actor=self.actor,
                parent_id=parent_id,
                target_type="page" if node.is_page else "board",
                page_id=self._pages[node.slug].pk if node.is_page else None,
                board_id=None if node.is_page else self._boards[node.slug].pk,
                requirement_id=node.rid,
            )

    # --- 사이트 설정·주소·SEO ------------------------------------------------

    def _seed_settings(self) -> None:
        # 관리자가 고친 값은 덮어쓰지 않는다.
        for key, value in site.SITE_SETTINGS.items():
            found = SiteSetting.objects.filter(key=key).exists()
            self._count("사이트 설정", created=not found)
            if not found:
                set_site_setting(key, value, actor=self.actor)
        home = SiteSetting.objects.filter(key="home").values_list("value", flat=True).first()
        current = (home or {}).get("page_id")
        has_home = isinstance(current, int) and Page.objects.filter(pk=current, deleted_at__isnull=True).exists()
        self._count("사이트 설정", created=not has_home)
        if not has_home:
            set_site_setting("home", {"page_id": self._pages[HOME_SLUG].pk}, actor=self.actor)
        has_theme = ThemeSetting.objects.filter(key="default").exists()
        self._count("사이트 설정", created=not has_theme)
        if not has_theme:
            set_theme(site.THEME, actor=self.actor)

    def _seed_redirects(self) -> None:
        for data in site.REDIRECTS:
            found = UrlRedirect.objects.filter(
                source_path=data["source_path"], source_query=data["source_query"]
            ).exists()
            self._count("리디렉션", created=not found)
            if not found:
                save_redirect(dict(data), actor=self.actor)

    def _seed_legacy_map(self) -> None:
        first_notice = next(spec for spec in POSTS if spec.board == "notice" and spec.publish)
        rows = (
            ("post", site.LEGACY_POST_ID, self._posts[("notice", first_notice.title)].pk),
            ("board", site.LEGACY_BOARD_ID, self._boards["notice"].pk),
        )
        for entity_type, legacy_id, target_id in rows:
            _, created = LegacyIdMap.objects.get_or_create(
                source_system=site.LEGACY_SOURCE,
                entity_type=entity_type,
                legacy_id=legacy_id,
                defaults={"target_type": entity_type, "target_id": str(target_id)},
            )
            self._count("구형 ID 매핑", created=created)

    def _seed_seo(self) -> None:
        for slug, data in site.SEO.items():
            page = self._pages[slug]
            found = SeoMetadata.objects.filter(page=page).exists()
            self._count("SEO", created=not found)
            if not found:
                save_seo_metadata(page, data)
