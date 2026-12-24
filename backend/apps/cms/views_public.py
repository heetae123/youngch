"""공개 API. 세션이 있어도 결과가 달라지지 않는다(authentication_classes = [])."""

from __future__ import annotations

from typing import Any

from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from . import presenters
from .selectors import public_pages


class PublicView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list[Any] = []


class SiteView(PublicView):
    def get(self, request: Request) -> Response:
        return Response(presenters.public_site())


class MenusView(PublicView):
    def get(self, request: Request) -> Response:
        return Response({"items": presenters.public_menu_tree()})


def _public_page_response(**lookup: Any) -> Response:
    page = public_pages().filter(**lookup).first()
    if page is None or page.published_revision is None:
        raise NotFound()
    return Response(presenters.render_page(page, page.published_revision))


class PageView(PublicView):
    def get(self, request: Request, slug: str) -> Response:
        return _public_page_response(slug=slug)


class HomeView(PublicView):
    def get(self, request: Request) -> Response:
        page_id = presenters.home_page_id()
        if page_id is None:
            raise NotFound()
        return _public_page_response(pk=page_id)
