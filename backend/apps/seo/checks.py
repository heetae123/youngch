"""SEO·주소 점검 (계약 2.11). 읽기 전용 — 리디렉션 적중 수도 올리지 않는다."""

from __future__ import annotations

from typing import Any

from apps.boards.selectors import public_boards
from apps.cms.models import Menu
from apps.cms.selectors import public_pages

from .models import SeoMetadata, UrlRedirect, UrlRoute
from .paths import is_safe_redirect_target, split_target
from .resolve import content_result, resolve_path
from .services import board_paths, home_page_id, page_paths, redirect_target_key

#: CMS 콘텐츠는 아니지만 프런트가 직접 제공하는 주소.
_FRONTEND_PATHS = frozenset({"/search", "/sitemap.xml"})


def _issue(severity: str, code: str, message: str, path: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message, "path": path}


def _source_label(entry: UrlRedirect) -> str:
    return f"{entry.source_path}?{entry.source_query}" if entry.source_query else entry.source_path


def _check_redirects(entries: list[UrlRedirect]) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    sources = {(e.source_path, e.source_query): e for e in entries}
    for entry in entries:
        label = _source_label(entry)
        shadow = content_result(entry.source_path)
        if shadow is not None:
            issues.append(
                _issue("warning", "redirect_shadowed", "같은 주소의 페이지·게시판이 있어 동작하지 않습니다.", label)
            )
        if entry.status_code == UrlRedirect.Status.GONE:
            continue
        if not is_safe_redirect_target(entry.target_path):
            issues.append(_issue("error", "redirect_target_invalid", "내부 경로가 아닌 대상입니다.", label))
            continue
        key = redirect_target_key(entry.target_path)
        if key in sources:
            seen = {(entry.source_path, entry.source_query)}
            current: tuple[str, str] | None = key
            while current in sources and current not in seen:
                seen.add(current)
                following = sources[current]
                current = redirect_target_key(following.target_path) if following.target_path else None
            if current in seen:
                issues.append(_issue("error", "redirect_loop", "리디렉션이 순환합니다.", label))
            else:
                issues.append(_issue("error", "redirect_chain", "리디렉션이 여러 번 이어집니다.", label))
            continue
        path, query = split_target(entry.target_path)
        if path in _FRONTEND_PATHS:
            continue
        kind = resolve_path(path, query, record_hit=False)["kind"]
        if kind in {"not_found", "gone"}:
            issues.append(
                _issue("error", "redirect_target_not_found", f"대상이 없거나 비공개입니다: {entry.target_path}", label)
            )
        elif kind == "restricted":
            issues.append(
                _issue("warning", "redirect_target_restricted", f"대상이 접근 제한 상태입니다: {path}", label)
            )
        elif kind == "redirect":
            issues.append(
                _issue("warning", "redirect_target_redirects", f"대상이 다시 이동합니다: {entry.target_path}", label)
            )
    return issues


def _check_missing_routes() -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    pages = list(public_pages())
    page_map = page_paths(page.pk for page in pages)
    home_id = home_page_id()
    for page in pages:
        if page.pk not in page_map and page.pk != home_id:
            issues.append(_issue("warning", "page_without_route", f"'{page.title}' 페이지에 대표 주소가 없습니다.", ""))
    boards = list(public_boards())
    board_map = board_paths(board.pk for board in boards)
    for board in boards:
        if board.pk not in board_map:
            issues.append(
                _issue("warning", "board_without_route", f"'{board.name}' 게시판에 대표 주소가 없습니다.", "")
            )

    described = set(SeoMetadata.objects.exclude(page=None).exclude(description="").values_list("page_id", flat=True))
    for page in pages:
        if page.pk not in described:
            path = page_map.get(page.pk) or ("/" if page.pk == home_id else "")
            issues.append(
                _issue("warning", "page_missing_description", f"'{page.title}' 페이지에 설명이 없습니다.", path)
            )
    return issues


def _check_menus() -> list[dict[str, str]]:
    menus = {menu.pk: menu for menu in Menu.objects.select_related("page", "board")}
    public_page_ids = set(public_pages().values_list("pk", flat=True))
    public_board_ids = set(public_boards().values_list("pk", flat=True))

    def shown(menu: Menu) -> bool:
        node: Menu | None = menu
        visited: set[int] = set()
        while node is not None and node.pk not in visited:
            if not node.visible:
                return False
            visited.add(node.pk)
            node = menus.get(node.parent_id) if node.parent_id else None
        return True

    issues: list[dict[str, str]] = []
    for menu in menus.values():
        if not shown(menu):
            continue
        if menu.page is not None and menu.page.pk not in public_page_ids:
            restricted = menu.page.access == "restricted"
            path = page_paths([menu.page.pk]).get(menu.page.pk, "")
        elif menu.board is not None and menu.board.pk not in public_board_ids:
            restricted = menu.board.access == "restricted" and menu.board.status == "active"
            path = board_paths([menu.board.pk]).get(menu.board.pk, "")
        else:
            continue
        issues.append(
            _issue(
                "warning" if restricted else "error",
                "menu_target_restricted" if restricted else "menu_target_not_public",
                f"'{menu.label}' 메뉴가 비공개 대상을 가리킵니다.",
                path,
            )
        )
    return issues


def run_seo_check() -> dict[str, Any]:
    entries = list(UrlRedirect.objects.filter(is_active=True))
    issues = _check_redirects(entries) + _check_missing_routes() + _check_menus()
    return {
        "summary": {
            "routes": UrlRoute.objects.filter(is_active=True).count(),
            "redirects": len(entries),
            "errors": sum(1 for i in issues if i["severity"] == "error"),
            "warnings": sum(1 for i in issues if i["severity"] == "warning"),
        },
        "issues": issues,
    }
