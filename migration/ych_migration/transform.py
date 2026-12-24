"""본문 HTML 의 파일 주소 변환(P08·P10-C).

여기서는 주소 치환과 정보 수집만 한다. 안전하지 않은 코드 제거(정제)는 게시판 서비스가 저장할 때 한다.
"""

from __future__ import annotations

import html
import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from apps.boards.youtube import extract_video_id

TEMP_PATH_MARKER = "/uploadfolder/temp/"
_TEXT_URL = re.compile(r"""https?://(?:www\.|m\.)?(?:youtube\.com|youtu\.be)/[^\s<>"']+""")

#: 원본 경로 → 새 공개 URL. 파일을 가져오지 못했으면 None.
Resolver = Callable[[str], "str | None"]


@dataclass
class TransformResult:
    html: str = ""
    #: 새 주소로 바꾸지 못해 제거한 원본 링크.
    broken_links: list[str] = field(default_factory=list)
    #: broken_links 중 원본 파일 목록에도 없던 것.
    unknown_links: list[str] = field(default_factory=list)
    #: 본문이 가리키는 원본 파일 경로(파일 목록에 있는 것).
    referenced_paths: list[str] = field(default_factory=list)
    temp_references: int = 0
    youtube_ids: list[str] = field(default_factory=list)


def legacy_path(url: str, hosts: tuple[str, ...] = ()) -> str | None:
    """원본 사이트 안의 주소면 정규화한 경로, 외부 주소·앵커·특수 스킴이면 None."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if parts.scheme not in {"", "http", "https"} or (parts.netloc and host not in hosts):
        return None
    if not parts.path:
        return None
    path = posixpath.normpath("/" + unquote(parts.path).replace("\\", "/").lstrip("/"))
    return None if path == "/" else path


class _Rewriter(HTMLParser):
    def __init__(self, known: set[str], resolve: Resolver, hosts: tuple[str, ...], prefixes: tuple[str, ...]) -> None:
        super().__init__(convert_charrefs=False)
        self.known, self.resolve, self.hosts, self.prefixes = known, resolve, hosts, prefixes
        self.out: list[str] = []
        self.result = TransformResult()
        self._replaced_iframes = 0

    def _video(self, url: str) -> str | None:
        video_id = extract_video_id(f"https:{url}" if url.startswith("//") else url)
        if video_id and video_id not in self.result.youtube_ids:
            self.result.youtube_ids.append(video_id)
        return video_id

    def _start(self, tag: str, attrs: list[tuple[str, str | None]], *, self_closing: bool) -> None:
        raw = self.get_starttag_text() or ""
        values = {name: value or "" for name, value in attrs}
        if tag == "iframe" and (video_id := self._video(values.get("src", ""))):
            # 정제 단계에서 iframe 은 사라지므로 링크로 바꿔 영상 정보를 남긴다.
            self.out.append(f'<a href="https://www.youtube.com/watch?v={video_id}">YouTube 영상</a>')
            self._replaced_iframes += 0 if self_closing else 1
            return
        attr = {"img": "src", "a": "href"}.get(tag)
        url = values.get(attr, "") if attr else ""
        if not url:
            self.out.append(raw)
            return
        if tag == "a":
            self._video(url)
        path = legacy_path(url, self.hosts)
        if path is None:
            self.out.append(raw)
            return
        if TEMP_PATH_MARKER in path:
            self.result.temp_references += 1
        is_upload = path in self.known or path.startswith(self.prefixes)
        relative_image = tag == "img" and not url.startswith("/")
        if not is_upload and not relative_image and tag == "a":
            self.out.append(raw)  # 원본의 일반 페이지 링크는 URL 리디렉션이 처리한다.
            return
        if not is_upload and tag == "img" and url.startswith(("http://", "https://")):
            self.out.append(raw)
            return
        new_url = None
        if path in self.known:
            self.result.referenced_paths.append(path)
            new_url = self.resolve(path)
        else:
            self.result.unknown_links.append(path)
        assert attr is not None
        if new_url is None:
            self.result.broken_links.append(path)
            if tag == "img":
                return
            del values[attr]  # 링크 글자는 남기고 주소만 뺀다.
        else:
            values[attr] = new_url
        rendered = "".join(f' {name}="{html.escape(value)}"' for name, value in values.items())
        self.out.append(f"<{tag}{rendered}>")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, self_closing=False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, self_closing=True)

    def handle_endtag(self, tag: str) -> None:
        if tag == "iframe" and self._replaced_iframes:
            self._replaced_iframes -= 1
            return
        self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        for match in _TEXT_URL.findall(data):
            self._video(match)
        self.out.append(data)

    def handle_entityref(self, name: str) -> None:
        self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.out.append(f"&#{name};")


def transform_html(
    body: str,
    *,
    known_paths: set[str],
    resolve: Resolver,
    legacy_hosts: tuple[str, ...] = (),
    upload_prefixes: tuple[str, ...] = ("/uploadfolder/",),
) -> TransformResult:
    parser = _Rewriter(known_paths, resolve, legacy_hosts, upload_prefixes)
    parser.feed(body)
    parser.close()
    parser.result.html = "".join(parser.out)
    return parser.result
