"""업로드 검증 (P08). 확장자 허용 목록 + 실제 내용 검사. 클라이언트가 보낸 MIME 은 절대 쓰지 않는다."""

from __future__ import annotations

import codecs
import re
import unicodedata
from dataclasses import dataclass

from django.conf import settings
from django.core.files.base import File
from PIL import Image
from rest_framework.exceptions import ValidationError

from .models import MediaAsset

#: 5천만 픽셀을 넘는 이미지는 디코드하지 않는다(압축 폭탄 방지).
MAX_IMAGE_PIXELS = 50_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

MAX_FILENAME_LENGTH = 255

#: 확장자 → Pillow 형식. MPO 는 휴대폰이 만드는 다중 프레임 JPEG.
IMAGE_FORMATS: dict[str, tuple[str, ...]] = {
    "jpg": ("JPEG", "MPO"),
    "jpeg": ("JPEG", "MPO"),
    "png": ("PNG",),
    "gif": ("GIF",),
    "webp": ("WEBP",),
}

_OLE2 = b"\xd0\xcf\x11\xe0"
_ZIP = b"PK\x03\x04"
DOCUMENT_MAGIC: dict[str, bytes] = {
    "pdf": b"%PDF-",
    "doc": _OLE2,
    "xls": _OLE2,
    "ppt": _OLE2,
    "hwp": _OLE2,
    "docx": _ZIP,
    "xlsx": _ZIP,
    "pptx": _ZIP,
    "hwpx": _ZIP,
    "zip": _ZIP,
}

_OOXML = "application/vnd.openxmlformats-officedocument"
MIME_TYPES: dict[str, str] = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "pdf": "application/pdf",
    "hwp": "application/x-hwp",
    "hwpx": "application/hwp+zip",
    "doc": "application/msword",
    "docx": f"{_OOXML}.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": f"{_OOXML}.spreadsheetml.sheet",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": f"{_OOXML}.presentationml.presentation",
    "txt": "text/plain",
    "zip": "application/zip",
}


def kind_of(ext: str) -> MediaAsset.Kind:
    """허용 확장자의 분류. 사진은 글에 보이고, 문서는 첨부로 고를 수 있고, 기타(zip)는 보관만 한다."""
    if ext in IMAGE_FORMATS:
        return MediaAsset.Kind.IMAGE
    return MediaAsset.Kind.OTHER if ext == "zip" else MediaAsset.Kind.DOCUMENT


_RESERVED_CHARS = re.compile(r'[<>:"|?*]')


@dataclass(frozen=True)
class ValidatedUpload:
    ext: str  # 점을 포함한 소문자 확장자. 예: ".jpg"
    mime: str
    kind: str
    width: int | None
    height: int | None
    safe_filename: str


def split_extension(name: str) -> tuple[str, str]:
    """('보고서', 'pdf') 형태. 확장자가 없으면 ('name', '')."""
    stem, dot, ext = name.rpartition(".")
    return (stem, ext) if dot else (name, "")


def clean_filename(raw: str) -> str:
    """경로 구분자·제어문자를 제거한 마지막 이름 조각(NFC). 앞의 점은 남겨 둔다."""
    name = unicodedata.normalize("NFC", raw or "")
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    # C* = 제어·서식(방향 뒤집기 문자 포함)·서로게이트 등
    name = "".join(ch for ch in name if not unicodedata.category(ch).startswith("C"))
    return _RESERVED_CHARS.sub("_", name).strip().rstrip(". ")


def sanitize_filename(raw: str, fallback_ext: str = "") -> str:
    """표시용 파일명. 저장 경로에는 절대 쓰지 않는다."""
    stem, ext = split_extension(clean_filename(raw))
    stem = stem.lstrip(". ")
    if not stem:
        stem = "file"
    ext = ext or fallback_ext
    if not ext:
        return stem[:MAX_FILENAME_LENGTH]
    suffix = f".{ext[:20]}"
    return stem[: MAX_FILENAME_LENGTH - len(suffix)] + suffix


def _fail(message: str) -> ValidationError:
    return ValidationError({"file": [message]})


def _inspect_image(file: File, ext: str) -> tuple[int, int]:
    mismatch = _fail("이미지 파일이 손상되었거나 내용이 확장자와 다릅니다.")
    too_large = _fail("이미지 해상도가 너무 큽니다(최대 5천만 픽셀).")
    formats = ("JPEG", "PNG", "GIF", "WEBP")
    try:
        file.seek(0)
        with Image.open(file, formats=formats) as image:
            if image.format not in IMAGE_FORMATS[ext]:
                raise mismatch
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS:
                raise too_large
            image.verify()
        # verify() 뒤에는 객체를 재사용할 수 없다. 다시 열어 실제로 디코드해 본다.
        file.seek(0)
        with Image.open(file, formats=formats) as image:
            image.load()
    except ValidationError:
        raise
    except Image.DecompressionBombError:
        raise too_large from None
    except Exception:  # Pillow 는 손상 파일에 여러 종류의 예외를 낸다.
        raise mismatch from None
    return width, height


def _decodes(data: bytes, encoding: str) -> bool:
    try:
        codecs.decode(data, encoding)
    except UnicodeDecodeError:
        return False
    return True


def validate_upload(uploaded_file: File) -> ValidatedUpload:
    """계약 2.10 '업로드 검증' 전체. 실패하면 DRF ValidationError({"file": [...]})."""
    limit = settings.MEDIA_MAX_UPLOAD_BYTES
    size = uploaded_file.size
    if not size:
        raise _fail("빈 파일은 올릴 수 없습니다.")
    if size > limit:
        raise _fail(f"파일이 너무 큽니다(최대 {limit // (1024 * 1024)}MB).")

    cleaned = clean_filename(uploaded_file.name or "")
    ext = split_extension(cleaned)[1].lower()
    if ext not in MIME_TYPES:
        raise _fail("허용되지 않는 파일 형식입니다.")

    width: int | None = None
    height: int | None = None
    if ext in IMAGE_FORMATS:
        width, height = _inspect_image(uploaded_file, ext)
    else:
        uploaded_file.seek(0)
        if ext == "txt":
            data = uploaded_file.read()
            if b"\x00" in data or not (_decodes(data, "utf-8") or _decodes(data, "cp949")):
                raise _fail("텍스트 파일(UTF-8 또는 CP949)이 아닙니다.")
        elif not uploaded_file.read(8).startswith(DOCUMENT_MAGIC[ext]):
            raise _fail("파일 내용이 확장자와 다릅니다.")
    uploaded_file.seek(0)

    return ValidatedUpload(
        ext=f".{ext}",
        mime=MIME_TYPES[ext],
        kind=str(kind_of(ext)),
        width=width,
        height=height,
        safe_filename=sanitize_filename(cleaned),
    )
