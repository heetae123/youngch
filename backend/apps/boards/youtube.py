"""YouTube 주소에서 영상 ID 추출. 허용한 호스트·형태 외에는 모두 거부한다."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")
_LONG_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com"})
_SHORT_HOSTS = frozenset({"youtu.be", "www.youtu.be", "m.youtu.be"})
_PATH_PREFIXES = frozenset({"embed", "live", "shorts"})


def is_video_id(value: str) -> bool:
    return VIDEO_ID_RE.fullmatch(value) is not None


def extract_video_id(url: str) -> str | None:
    """지원: watch?v=, youtu.be/<id>, /embed/<id>, /live/<id>, /shorts/<id>. 실패하면 None."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"} or "@" in parts.netloc or port is not None:
        return None
    segments = [segment for segment in parts.path.split("/") if segment]
    candidate = ""
    if host in _SHORT_HOSTS:
        if len(segments) == 1:
            candidate = segments[0]
    elif host in _LONG_HOSTS:
        if segments == ["watch"]:
            candidate = parse_qs(parts.query).get("v", [""])[0]
        elif len(segments) == 2 and segments[0] in _PATH_PREFIXES:
            candidate = segments[1]
    return candidate if is_video_id(candidate) else None
