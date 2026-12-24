"""합성 파일. 이미지는 Pillow 로 그린 추상 도형(글자 없음), 문서는 최소 PDF."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageDraw

_NAVY = "#22405f"
_BRONZE = "#96631a"
_IVORY = "#faf8f3"
_SAND = "#e4ddd0"
_SLATE = "#55606e"

#: 주보 날짜(고정값: 다시 실행해도 같은 제목·파일명이 나와야 한다).
BULLETIN_DATES: tuple[str, ...] = (
    "2026-12-20",
    "2026-12-13",
    "2026-12-06",
    "2026-11-29",
    "2026-11-22",
    "2026-11-15",
)


@dataclass(frozen=True)
class ImageSpec:
    filename: str
    alt: str
    size: tuple[int, int]
    top: str
    bottom: str
    accent: str
    diagonal: bool = False
    variant: int = 0


@dataclass(frozen=True)
class PdfSpec:
    filename: str


_WIDE, _PHOTO, _SQUARE = (1600, 900), (1200, 800), (600, 600)

IMAGES: dict[str, ImageSpec] = {
    "hero": ImageSpec("sample-hero.jpg", "샘플 이미지: 예배당 전경 자리", _WIDE, _NAVY, _SLATE, _SAND),
    "cover-worship": ImageSpec(
        "sample-cover-worship.jpg", "샘플 이미지: 예배 사진 자리", _WIDE, _SLATE, _NAVY, _BRONZE, True, 1
    ),
    "cover-news": ImageSpec(
        "sample-cover-news.jpg", "샘플 이미지: 교회 소식 자리", _WIDE, _SAND, _IVORY, _BRONZE, True, 2
    ),
    "gallery-1": ImageSpec("sample-gallery-1.jpg", "샘플 이미지: 행사 사진 자리 1", _PHOTO, _IVORY, _SAND, _NAVY),
    "gallery-2": ImageSpec(
        "sample-gallery-2.jpg", "샘플 이미지: 행사 사진 자리 2", _PHOTO, _BRONZE, _SAND, _IVORY, True, 1
    ),
    "gallery-3": ImageSpec(
        "sample-gallery-3.jpg", "샘플 이미지: 행사 사진 자리 3", _PHOTO, _NAVY, _SAND, _IVORY, False, 2
    ),
    "gallery-4": ImageSpec(
        "sample-gallery-4.jpg", "샘플 이미지: 행사 사진 자리 4", _PHOTO, _SAND, _SLATE, _BRONZE, True, 3
    ),
    "gallery-5": ImageSpec(
        "sample-gallery-5.jpg", "샘플 이미지: 행사 사진 자리 5", _PHOTO, _SLATE, _IVORY, _NAVY, False, 4
    ),
    "person-1": ImageSpec("sample-person-1.jpg", "샘플 이미지: 인물 사진 자리 1", _SQUARE, _SAND, _IVORY, _SLATE),
    "person-2": ImageSpec(
        "sample-person-2.jpg", "샘플 이미지: 인물 사진 자리 2", _SQUARE, _IVORY, _SAND, _NAVY, True, 1
    ),
}

PDFS: dict[str, PdfSpec] = {
    **{f"bulletin-{d}": PdfSpec(f"샘플-주보-{d}.pdf") for d in BULLETIN_DATES},
    "archive-1": PdfSpec("샘플-자료-행정서식.pdf"),
    "archive-2a": PdfSpec("샘플-자료-교육안내-1.pdf"),
    "archive-2b": PdfSpec("샘플-자료-교육안내-2.pdf"),
    "archive-3": PdfSpec("샘플-자료-신청서.pdf"),
    "free-1": PdfSpec("샘플-자유게시판-첨부-1.pdf"),
    "free-2": PdfSpec("샘플-자유게시판-첨부-2.pdf"),
}


def filenames() -> list[str]:
    return [spec.filename for spec in IMAGES.values()] + [spec.filename for spec in PDFS.values()]


def render_image(spec: ImageSpec) -> bytes:
    width, height = spec.size
    gradient = Image.linear_gradient("L")
    if spec.diagonal:
        gradient = gradient.resize((512, 512)).rotate(35, resample=Image.Resampling.BICUBIC).crop((106, 106, 406, 406))
    mask = gradient.resize(spec.size)
    image = Image.composite(Image.new("RGB", spec.size, spec.bottom), Image.new("RGB", spec.size, spec.top), mask)

    overlay = Image.new("RGBA", spec.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    rgb = tuple(int(spec.accent[i : i + 2], 16) for i in (1, 3, 5))
    step = spec.variant
    for index in range(3):
        cx = width * ((index * 3 + step * 2) % 7 + 1) // 8
        cy = height * ((index * 2 + step) % 5 + 1) // 6
        radius = height // (4 + index * 2)
        box = (cx - radius, cy - radius, cx + radius, cy + radius)
        draw.ellipse(box, fill=(*rgb, 70 + index * 25))
    base = height * (4 + step % 3) // 6
    draw.polygon([(0, height), (width * (2 + step) // 8, base), (width * 3 // 4, height)], fill=(*rgb, 110))
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def render_pdf(marker: str) -> bytes:
    """한 쪽짜리 최소 PDF. marker(ASCII)는 파일마다 바이트가 다르도록 본문에 적는다."""
    stream = f"BT /F1 18 Tf 72 760 Td (SAMPLE DOCUMENT {marker}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)
