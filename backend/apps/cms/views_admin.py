"""관리 API (계약 2.5·2.6·2.7). 권한을 확인한 뒤 services 를 호출한다."""

from __future__ import annotations

from typing import Any, cast

from django.conf import settings
from django.db.models import Q
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import (
    IsStaffForAccountRecovery,
    IsStaffUser,
    accessible_page_ids,
    can_page,
    has_cap,
    require,
)
from apps.core.exceptions import ConflictError
from apps.core.pagination import StandardPagination
from apps.media.models import MediaAsset
from apps.media.validation import MIME_TYPES, kind_of
from apps.seo.paths import RESERVED_PREFIXES
from apps.seo.services import page_paths

from . import presenters, services, site_schema
from .blocks import BLOCK_TYPES
from .models import Menu, Page, PageRevision, SiteSetting, ThemeSetting
from .serializers import (
    MenuReorderSerializer,
    MenuSerializer,
    PageCreateSerializer,
    PageDraftSerializer,
    PagePatchSerializer,
    SiteSettingPatchSerializer,
    ThemePatchSerializer,
)


def _actor(request: Request) -> User:
    return cast(User, request.user)


def _valid(serializer: serializers.Serializer[Any]) -> dict[str, Any]:
    serializer.is_valid(raise_exception=True)
    return cast(dict[str, Any], serializer.validated_data)


def _lock_version(request: Request) -> int:
    """API 쓰기는 lock_version 이 반드시 있어야 한다(서비스의 None=검사 생략은 내부 전용)."""
    body = request.data if isinstance(request.data, dict) else {}
    raw = body.get("lock_version", request.query_params.get("lock_version"))
    try:
        return int(str(raw))
    except ValueError:
        raise ConflictError(
            "lock_version 값이 필요합니다. 최신 내용을 다시 불러와 주세요.", code="lock_version_required"
        ) from None


def _get_page(page_id: int) -> Page:
    page = Page.objects.select_related("published_revision").filter(pk=page_id, deleted_at__isnull=True).first()
    if page is None:
        raise NotFound()
    return page


def _page_for(request: Request, page_id: int, *actions: str) -> Page:
    """actions 중 하나라도 이 페이지에 대해 가지고 있어야 한다."""
    page = _get_page(page_id)
    if not any(can_page(request.user, action, page) for action in actions):
        raise PermissionDenied()
    return page


_VIEW_ACTIONS = ("page.edit", "page.publish")


def _get_revision(page: Page, revision_id: int) -> PageRevision:
    revision = (
        PageRevision.objects.select_related("created_by", "restored_from").filter(pk=revision_id, page=page).first()
    )
    if revision is None:
        raise NotFound()
    return revision


class StaffView(APIView):
    permission_classes: list[type[BasePermission]] = [IsStaffUser]


# --- 화면 공통값 -------------------------------------------------------------


class ConfigView(APIView):
    """관리 화면이 따로 적어 두지 않고 받아 쓰는 한도·규칙(계약 2.13). 비밀번호 변경 화면에서도 필요하다."""

    permission_classes = [IsStaffForAccountRecovery]

    def get(self, request: Request) -> Response:
        identity = SiteSetting.objects.filter(key="identity").values_list("value", flat=True).first()
        return Response(
            {
                "site_name": site_schema.normalise_value("identity", identity)["name"],
                "upload": {
                    "max_bytes": settings.MEDIA_MAX_UPLOAD_BYTES,
                    "extensions": {
                        kind: [ext for ext in MIME_TYPES if kind_of(ext) == kind] for kind in MediaAsset.Kind.values
                    },
                },
                "menu_max_depth": Menu.MAX_DEPTH,
                "password_min_length": settings.PASSWORD_MIN_LENGTH,
                "reserved_prefixes": list(RESERVED_PREFIXES),
            }
        )


# --- 사이트·테마 -------------------------------------------------------------


def _setting_dict(key: str, row: SiteSetting | None) -> dict[str, Any]:
    return {
        "value": site_schema.normalise_value(key, row.value if row else None),
        "revision": row.revision if row else 0,
        "updated_at": row.updated_at.isoformat() if row else None,
    }


def _theme_dict(row: ThemeSetting | None) -> dict[str, Any]:
    return {
        "tokens": site_schema.theme_tokens(row.tokens if row else None),
        "defaults": site_schema.THEME_DEFAULTS,
        "revision": row.revision if row else 0,
        "updated_at": row.updated_at.isoformat() if row else None,
    }


class SiteView(APIView):
    permission_classes = [require("site.manage")]

    def get(self, request: Request) -> Response:
        rows = {row.key: row for row in SiteSetting.objects.filter(key__in=site_schema.SITE_SETTINGS)}
        return Response(
            {
                "settings": {key: _setting_dict(key, rows.get(key)) for key in site_schema.SITE_SETTINGS},
                "schemas": {key: spec.schema for key, spec in site_schema.SITE_SETTINGS.items()},
            }
        )


class SiteSettingView(APIView):
    permission_classes = [require("site.manage")]

    def patch(self, request: Request, key: str) -> Response:
        site_schema.get_spec(key)
        data = _valid(SiteSettingPatchSerializer(data=request.data))
        row = services.set_site_setting(key, data["value"], actor=_actor(request), revision=data["revision"])
        return Response(_setting_dict(key, row))


class ThemeView(APIView):
    permission_classes = [require("site.manage")]

    def get(self, request: Request) -> Response:
        return Response(_theme_dict(ThemeSetting.objects.filter(key="default").first()))

    def patch(self, request: Request) -> Response:
        data = _valid(ThemePatchSerializer(data=request.data))
        row = services.set_theme(data["tokens"], actor=_actor(request), revision=data["revision"])
        return Response(_theme_dict(row))


# --- 메뉴 --------------------------------------------------------------------


def _menu_node(menu_id: int) -> dict[str, Any] | None:
    return presenters.find_menu_node(presenters.admin_menu_tree(), menu_id)


def _get_menu(menu_id: int) -> Menu:
    menu = Menu.objects.filter(pk=menu_id).first()
    if menu is None:
        raise NotFound()
    return menu


class MenuListView(APIView):
    def get_permissions(self) -> list[BasePermission]:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [IsStaffUser()]
        return [require("menu.manage")()]

    def get(self, request: Request) -> Response:
        return Response({"items": presenters.admin_menu_tree()})

    def post(self, request: Request) -> Response:
        data = _valid(MenuSerializer(data=request.data))
        menu = services.create_menu(actor=_actor(request), **data)
        return Response(_menu_node(menu.pk), status=status.HTTP_201_CREATED)


class MenuDetailView(APIView):
    permission_classes = [require("menu.manage")]

    def patch(self, request: Request, menu_id: int) -> Response:
        menu = _get_menu(menu_id)
        data = _valid(MenuSerializer(data=request.data, partial=True))
        services.update_menu(menu, actor=_actor(request), **data)
        return Response(_menu_node(menu.pk))

    def delete(self, request: Request, menu_id: int) -> Response:
        services.delete_menu(_get_menu(menu_id), actor=_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class MenuReorderView(APIView):
    permission_classes = [require("menu.manage")]

    def post(self, request: Request) -> Response:
        data = _valid(MenuReorderSerializer(data=request.data))
        services.reorder_menus([dict(item) for item in data["items"]], actor=_actor(request))
        return Response({"items": presenters.admin_menu_tree()})


# --- 페이지 ------------------------------------------------------------------


class BlockTypesView(StaffView):
    def get(self, request: Request) -> Response:
        return Response(
            [
                {
                    "type": name,
                    "label": spec.label,
                    "description": spec.description,
                    "schema": spec.schema,
                    "default_config": spec.default_config,
                }
                for name, spec in BLOCK_TYPES.items()
            ]
        )


class PageListView(APIView):
    def get_permissions(self) -> list[BasePermission]:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [IsStaffUser()]
        return [require("page.edit")()]

    def get(self, request: Request) -> Response:
        user = _actor(request)
        queryset = Page.objects.filter(deleted_at__isnull=True).order_by("title", "id")
        allowed = accessible_page_ids(user)
        if allowed is not None:
            queryset = queryset.filter(pk__in=allowed)
        if q := request.query_params.get("q", "").strip():
            if "\x00" in q:
                raise ValidationError({"q": ["사용할 수 없는 문자가 들어 있습니다."]})
            queryset = queryset.filter(Q(title__icontains=q) | Q(slug__icontains=q))
        if state := request.query_params.get("status", ""):
            if state not in Page.Status.values:
                raise ValidationError({"status": ["draft, published, hidden 중 하나여야 합니다."]})
            queryset = queryset.filter(status=state)

        paginator = StandardPagination()
        pages = cast(list[Page], paginator.paginate_queryset(queryset, request, view=self))
        paths = page_paths([p.pk for p in pages])
        drafts = presenters.open_drafts(pages)
        home_id = presenters.home_page_id()
        return paginator.get_paginated_response(
            [
                presenters.page_summary(user, p, path=paths.get(p.pk), draft=drafts.get(p.pk), is_home=p.pk == home_id)
                for p in pages
            ]
        )

    def post(self, request: Request) -> Response:
        data = _valid(PageCreateSerializer(data=request.data))
        page = services.create_page(
            title=data["title"],
            slug=data["slug"],
            access=data.get("access", "public"),
            path=data.get("path") or None,
            actor=_actor(request),
        )
        return Response(presenters.page_detail(_actor(request), page), status=status.HTTP_201_CREATED)


class PageOptionsView(StaffView):
    """고르기 목록. 메뉴·홈 화면·역할에서 페이지를 고르는 사람은 그 페이지를 못 고쳐도 이름은 볼 수 있어야 한다."""

    def get(self, request: Request) -> Response:
        user = _actor(request)
        queryset = Page.objects.filter(deleted_at__isnull=True).order_by("title", "id")
        if not any(has_cap(user, capability) for capability in ("menu.manage", "site.manage", "user.manage")):
            allowed = accessible_page_ids(user)
            if allowed is not None:
                queryset = queryset.filter(pk__in=allowed)
        pages = list(queryset)
        paths = page_paths([page.pk for page in pages])
        home_id = presenters.home_page_id()
        return Response([presenters.page_option(p, path=paths.get(p.pk), is_home=p.pk == home_id) for p in pages])


class HomeNotSet(APIException):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "home_not_set"
    default_detail = "홈 화면으로 지정한 페이지가 없습니다."


class PageHomeView(StaffView):
    """홈으로 지정한 페이지. 아직 게시하지 않았어도 열 수 있다."""

    def get(self, request: Request) -> Response:
        home_id = presenters.home_page_id()
        if home_id is None or not Page.objects.filter(pk=home_id, deleted_at__isnull=True).exists():
            raise HomeNotSet()
        return Response(presenters.page_detail(_actor(request), _page_for(request, home_id, *_VIEW_ACTIONS)))


class PageDetailView(StaffView):
    def get(self, request: Request, page_id: int) -> Response:
        page = _page_for(request, page_id, *_VIEW_ACTIONS)
        return Response(presenters.page_detail(_actor(request), page))

    def patch(self, request: Request, page_id: int) -> Response:
        page = _page_for(request, page_id, *_VIEW_ACTIONS)
        data = _valid(PagePatchSerializer(data=request.data))
        can_edit = can_page(request.user, "page.edit", page)
        can_publish = can_page(request.user, "page.publish", page)
        access_changed = data.get("access", page.access) != page.access
        renamed = data.get("title", page.title) != page.title or data.get("slug", page.slug) != page.slug
        # 공개 범위는 게시 권한. 이름·slug 는 첫 게시 전에는 편집, 게시한 뒤에는 방문자에게 보이므로 게시 권한.
        if access_changed and not can_publish:
            raise PermissionDenied()
        if renamed and not (can_edit if page.published_revision_id is None else can_publish):
            raise PermissionDenied()
        if not access_changed and not renamed and not can_edit:
            raise PermissionDenied()
        services.update_page(
            page,
            actor=_actor(request),
            title=data.get("title") if data.get("title") != page.title else None,
            slug=data.get("slug"),
            access=data.get("access"),
            lock_version=_lock_version(request),
        )
        return Response(presenters.page_detail(_actor(request), _get_page(page_id)))

    def delete(self, request: Request, page_id: int) -> Response:
        # 삭제는 페이지 위임으로는 할 수 없다(전역 page.publish).
        if not require("page.publish")().has_permission(request, self):
            raise PermissionDenied()
        services.soft_delete_page(_get_page(page_id), actor=_actor(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class PageDraftView(StaffView):
    def put(self, request: Request, page_id: int) -> Response:
        page = _page_for(request, page_id, "page.edit")
        data = _valid(PageDraftSerializer(data=request.data))
        services.save_page_draft(
            page,
            title=data["title"],
            blocks=data["blocks"],
            change_note=data.get("change_note", ""),
            actor=_actor(request),
            lock_version=_lock_version(request),
        )
        return Response(presenters.page_detail(_actor(request), _get_page(page_id)))

    def delete(self, request: Request, page_id: int) -> Response:
        page = _page_for(request, page_id, "page.edit")
        services.discard_page_draft(page, actor=_actor(request), lock_version=_lock_version(request))
        return Response(presenters.page_detail(_actor(request), _get_page(page_id)))


class PagePublishView(StaffView):
    def post(self, request: Request, page_id: int) -> Response:
        page = _page_for(request, page_id, "page.publish")
        services.publish_page(page, actor=_actor(request), lock_version=_lock_version(request))
        return Response(presenters.page_detail(_actor(request), _get_page(page_id)))


class PageUnpublishView(StaffView):
    def post(self, request: Request, page_id: int) -> Response:
        page = _page_for(request, page_id, "page.publish")
        services.unpublish_page(page, actor=_actor(request), lock_version=_lock_version(request))
        return Response(presenters.page_detail(_actor(request), _get_page(page_id)))


class PageRevisionListView(StaffView):
    def get(self, request: Request, page_id: int) -> Response:
        page = _page_for(request, page_id, *_VIEW_ACTIONS)
        rows = page.revisions.select_related("created_by", "restored_from").order_by("-version")
        return Response([presenters.revision_summary(page, row) for row in rows])


class PageRevisionDetailView(StaffView):
    def get(self, request: Request, page_id: int, revision_id: int) -> Response:
        page = _page_for(request, page_id, *_VIEW_ACTIONS)
        revision = _get_revision(page, revision_id)
        data = presenters.revision_summary(page, revision)
        data["blocks"] = presenters.revision_blocks(revision)
        data["assets"] = presenters.admin_assets(revision)
        return Response(data)


class PageRestoreView(StaffView):
    def post(self, request: Request, page_id: int, revision_id: int) -> Response:
        page = _page_for(request, page_id, "page.publish")
        revision = _get_revision(page, revision_id)
        services.restore_page_revision(page, revision, actor=_actor(request), lock_version=_lock_version(request))
        return Response(presenters.page_detail(_actor(request), _get_page(page_id)))


class PagePreviewView(StaffView):
    def get(self, request: Request, page_id: int) -> Response:
        page = _page_for(request, page_id, *_VIEW_ACTIONS)
        raw = request.query_params.get("revision")
        revision: PageRevision | None
        if raw is not None:
            if not raw.isdecimal() or len(raw) > 18:
                raise NotFound()
            revision = _get_revision(page, int(raw))
        else:
            revision = page.revisions.filter(frozen_at__isnull=True).first() or page.published_revision
        if revision is None:
            raise NotFound()
        response = Response(presenters.render_page(page, revision, preview=True))
        response["X-Robots-Tag"] = "noindex"
        response["Cache-Control"] = "no-store"
        return response
