"""미디어 공통 규칙. 공개 전달 판정은 반드시 여기(is_publicly_reachable)를 거친다.

공개 전달 불변식 (P08 "비공개 첨부는 공개 URL로 직접 접근할 수 없다"):
  asset.visibility == public AND asset.deleted_at IS NULL
  AND 아래 중 하나 이상이 참조
    - 공개 상태 페이지의 **게시된 리비전**
    - 공개 게시판(active+public)의 게시된 글의 **게시된 리비전**
    - 사이트 설정(로고·기본 OG 이미지)
    - 공개 상태 콘텐츠의 SEO 메타(OG 이미지)
초안에만 붙은 파일, 비공개 게시판의 첨부는 URL 을 알아도 404 다.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from collections.abc import Iterable
from typing import Any
from urllib.parse import quote

from django.core.files.base import File
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.core.sanitize import INTERNAL_FILE_PREFIX

from . import scanning
from .models import MediaAsset
from .validation import validate_upload

_FILE_URL_RE = re.compile(re.escape(INTERNAL_FILE_PREFIX) + r"([0-9a-fA-F-]{36})")
#: 사이트 설정에서 에셋을 가리키는 (설정 key, 값 필드) 목록.
SITE_SETTING_ASSET_FIELDS: tuple[tuple[str, str], ...] = (("identity", "logo_asset_id"), ("seo", "og_asset_id"))


def public_url(asset: MediaAsset) -> str:
    return f"{INTERNAL_FILE_PREFIX}{asset.id}/{quote(asset.original_filename, safe='')}"


def asset_public_dict(asset: MediaAsset, *, caption: str | None = None) -> dict[str, Any]:
    """공개 API 에 싣는 에셋 표현. 저장 경로·체크섬·업로더는 노출하지 않는다."""
    data: dict[str, Any] = {
        "id": str(asset.id),
        "url": public_url(asset),
        "filename": asset.original_filename,
        "mime": asset.mime,
        "size": asset.size,
        "kind": asset.kind,
        "width": asset.width,
        "height": asset.height,
        "alt": asset.alt_text,
    }
    if caption is not None:
        data["caption"] = caption
    return data


def _to_uuid(value: Any) -> uuid.UUID | None:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        return None


def extract_asset_ids(value: Any) -> set[uuid.UUID]:
    """블록 설정/본문 등 임의 JSON·문자열에서 참조된 에셋 id 를 모은다.

    - 키 이름이 asset_id / *_asset_id (단일), asset_ids / *_asset_ids (목록)
    - 문자열 안의 내부 파일 URL(/api/v1/public/files/<uuid>/...)
    """
    found: set[uuid.UUID] = set()

    def walk(node: Any, key: str = "") -> None:
        if isinstance(node, dict):
            for child_key, child in node.items():
                walk(child, str(child_key))
        elif isinstance(node, list):
            if key.endswith("asset_ids"):
                found.update(u for u in (_to_uuid(item) for item in node) if u)
            for item in node:
                walk(item, "")
        elif isinstance(node, str):
            if key.endswith("asset_id"):
                parsed = _to_uuid(node)
                if parsed:
                    found.add(parsed)
            for match in _FILE_URL_RE.findall(node):
                parsed = _to_uuid(match)
                if parsed:
                    found.add(parsed)

    walk(value)
    return found


def public_asset_map(asset_ids: Iterable[Any]) -> dict[str, dict[str, Any]]:
    """공개 응답 hydrate 용: {asset_id: asset_public_dict}. 삭제·비공개 에셋은 빠진다."""
    ids = [u for u in (_to_uuid(item) for item in asset_ids) if u]
    if not ids:
        return {}
    assets = MediaAsset.objects.filter(id__in=ids, deleted_at__isnull=True, visibility=MediaAsset.Visibility.PUBLIC)
    return {str(asset.id): asset_public_dict(asset) for asset in assets}


def _site_setting_asset_ids() -> set[str]:
    from apps.cms.models import SiteSetting

    keys = {key for key, _ in SITE_SETTING_ASSET_FIELDS}
    values = dict(SiteSetting.objects.filter(key__in=keys).values_list("key", "value"))
    found: set[str] = set()
    for key, field in SITE_SETTING_ASSET_FIELDS:
        raw = (values.get(key) or {}).get(field)
        if raw:
            found.add(str(raw))
    return found


def _public_page_ref_q() -> Q:
    return Q(
        revision__page__published_revision=F("revision"),
        revision__page__status="published",
        revision__page__access="public",
        revision__page__deleted_at__isnull=True,
    )


def _public_post_ref_q() -> Q:
    return Q(
        revision__post__published_revision=F("revision"),
        revision__post__status="published",
        revision__post__deleted_at__isnull=True,
        revision__post__board__status="active",
        revision__post__board__access="public",
    )


def is_publicly_reachable(asset: MediaAsset) -> bool:
    """방문자에게 이 파일을 내보내도 되는가. 공개 파일 다운로드의 유일한 판정 지점."""
    from apps.boards.models import PostAttachment
    from apps.cms.models import PageAssetRef
    from apps.seo.models import SeoMetadata

    if asset.deleted_at is not None or asset.visibility != MediaAsset.Visibility.PUBLIC:
        return False
    if PageAssetRef.objects.filter(_public_page_ref_q(), asset=asset).exists():
        return True
    if PostAttachment.objects.filter(_public_post_ref_q(), asset=asset).exists():
        return True
    if str(asset.id) in _site_setting_asset_ids():
        return True
    return SeoMetadata.objects.filter(
        Q(page__status="published", page__access="public", page__deleted_at__isnull=True)
        | Q(board__status="active", board__access="public")
        | Q(
            post__status="published",
            post__deleted_at__isnull=True,
            post__board__status="active",
            post__board__access="public",
        ),
        og_asset=asset,
    ).exists()


def usage(asset: MediaAsset) -> list[dict[str, Any]]:
    """사용처 목록(관리 화면·삭제 제한용). 모든 리비전(과거 포함)의 참조를 센다."""
    from apps.boards.models import PostAttachment
    from apps.cms.models import PageAssetRef
    from apps.seo.models import SeoMetadata

    items: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    page_refs = PageAssetRef.objects.filter(asset=asset).select_related("revision__page")
    for ref in page_refs:
        page = ref.revision.page
        if ("page", page.pk) in seen:
            continue
        seen.add(("page", page.pk))
        live = page.published_revision_id == ref.revision_id and page.is_publicly_visible
        items.append({"type": "page", "id": page.pk, "title": page.title, "published": live})

    post_refs = PostAttachment.objects.filter(asset=asset).select_related("revision__post__board")
    for att in post_refs:
        post = att.revision.post
        if ("post", post.pk) in seen:
            continue
        seen.add(("post", post.pk))
        live = (
            post.published_revision_id == att.revision_id
            and post.status == "published"
            and post.deleted_at is None
            and post.board.is_publicly_visible
        )
        items.append({"type": "post", "id": post.pk, "title": att.revision.title, "published": live})

    if str(asset.id) in _site_setting_asset_ids():
        items.append({"type": "site", "id": 0, "title": "사이트 설정", "published": True})
    for seo in SeoMetadata.objects.filter(og_asset=asset):
        target_id = seo.page_id or seo.board_id or seo.post_id or 0
        items.append({"type": "seo", "id": target_id, "title": seo.title or "SEO 대표 이미지", "published": True})
    return items


def is_in_use(asset: MediaAsset) -> bool:
    return bool(usage(asset))


def admin_asset_dict(asset: MediaAsset, *, with_usage: bool = False) -> dict[str, Any]:
    """관리 API 에 싣는 에셋 표현(AdminAsset). 저장 키는 노출하지 않는다."""
    data = asset_public_dict(asset)
    creator = asset.created_by
    data.update(
        {
            "visibility": asset.visibility,
            "sha256": asset.sha256,
            "created_at": asset.created_at.isoformat(),
            "created_by": {"id": creator.pk, "name": creator.label} if creator else None,
            "admin_url": f"/api/v1/admin/media/{asset.id}/download",
            "in_use": is_in_use(asset),
        }
    )
    if with_usage:
        data["usage"] = usage(asset)
    return data


def visible_assets_for(user: Any) -> Any:
    """관리 화면에서 이 계정이 볼(첨부로 쓸) 수 있는 에셋 queryset.

    전역 media.manage / media.upload → 전체, 그 외(부서 편집자) → 본인 업로드만.
    """
    from apps.accounts.permissions import can_upload_media, has_cap

    queryset = MediaAsset.objects.filter(deleted_at__isnull=True).select_related("created_by")
    if has_cap(user, "media.manage") or has_cap(user, "media.upload"):
        return queryset
    if can_upload_media(user):
        return queryset.filter(created_by=user)
    return queryset.none()


def store_upload(uploaded_file: File, *, actor: Any, alt_text: str = "", visibility: str = "public") -> MediaAsset:
    """검증 → 악성 코드 검사 훅 → 해시 → 저장 → 행 생성. DB 저장에 실패하면 파일을 지운다."""
    validated = validate_upload(uploaded_file)
    scanning.scan_upload(uploaded_file, validated)

    digest = hashlib.sha256()
    size = 0
    for chunk in uploaded_file.chunks():
        digest.update(chunk)
        size += len(chunk)
    uploaded_file.seek(0)

    # 저장 키는 서버가 만든다. 사용자가 준 이름은 어떤 부분도 들어가지 않는다(확장자는 허용 목록 값).
    key = f"{timezone.localdate():%Y/%m}/{uuid.uuid4()}{validated.ext}"
    storage_key = default_storage.save(key, uploaded_file)
    try:
        with transaction.atomic():
            return MediaAsset.objects.create(
                storage_key=storage_key,
                original_filename=validated.safe_filename,
                mime=validated.mime,
                size=size,
                sha256=digest.hexdigest(),
                kind=validated.kind,
                visibility=visibility,
                width=validated.width,
                height=validated.height,
                alt_text=alt_text,
                created_by=actor,
            )
    except Exception:
        default_storage.delete(storage_key)
        raise


def open_asset(asset: MediaAsset) -> File:
    """저장소에서 바이트를 연다. 파일이 없으면 FileNotFoundError."""
    if not default_storage.exists(asset.storage_key):
        raise FileNotFoundError(f"asset {asset.id} 의 저장 파일이 없습니다.")
    return default_storage.open(asset.storage_key, "rb")


def can_download_asset(user: Any, asset: MediaAsset) -> bool:
    """관리 다운로드: media.manage, 업로더, 또는 이 파일을 참조하는 콘텐츠의 편집·게시 권한자."""
    from apps.accounts.permissions import can_page, can_post, has_cap, is_staff_user
    from apps.boards.models import PostAttachment
    from apps.cms.models import PageAssetRef

    if not is_staff_user(user):
        return False
    if has_cap(user, "media.manage") or asset.created_by_id == user.pk:
        return True
    page_ids = set(PageAssetRef.objects.filter(asset=asset).values_list("revision__page_id", flat=True))
    if any(can_page(user, action, page_id) for page_id in page_ids for action in ("page.edit", "page.publish")):
        return True
    refs = PostAttachment.objects.filter(asset=asset).select_related("revision__post")
    return any(can_post(user, action, ref.revision.post) for ref in refs for action in ("post.edit", "post.publish"))
