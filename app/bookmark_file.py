"""Reads the bookmarks file every browser exports (Chrome, Edge, Brave, Firefox, Safari): the old "Netscape bookmark file" HTML.

Its shape, loosely written (tags are rarely closed, so it is read with a forgiving parser, not as strict HTML):

    <H1>Bookmarks</H1>
    <DL><p>
        <DT><H3 ADD_DATE="1700000000" PERSONAL_TOOLBAR_FOLDER="true">Bookmarks bar</H3>
        <DL><p>
            <DT><A HREF="https://example.com/" ADD_DATE="1700000000" ICON="data:...">Example</A>
        </DL><p>
    </DL><p>

A folder is an <H3> followed by its own <DL>; ADD_DATE is seconds since 1970 (some browsers write microseconds); Firefox adds
TAGS="a,b". Only web links (http and https) are kept: browser-internal pages, `javascript:` bookmarklets and Firefox's
`place:` smart folders are counted as skipped. The ICON data is ignored."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import List, Optional
from urllib.parse import urlsplit, urlunsplit

FOLDER_SEPARATOR = " / "


@dataclass
class Link:
    url: str
    title: str
    folder: str  # "Bookmarks bar / Recipes", "" for the top level
    added_at: Optional[datetime]
    tags: List[str] = field(default_factory=list)


@dataclass
class Parsed:
    links: List[Link]
    skipped: int  # bookmarks that are not web links


def url_key(url: str) -> str:
    """The same address written two ways counts once: scheme and host are case-insensitive, and "https://a.com" is "https://a.com/"."""
    parts = urlsplit(url.strip())
    path = parts.path or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, parts.fragment))


def is_web_link(url: str) -> bool:
    parts = urlsplit(url.strip())
    return parts.scheme.lower() in ("http", "https") and bool(parts.netloc)


def _when(value: Optional[str]) -> Optional[datetime]:
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        return None
    if seconds > 10**14:  # microseconds (Chrome's own internal clock leaks into some exports)
        seconds //= 10**6
    elif seconds > 10**11:  # milliseconds
        seconds //= 1000
    if seconds <= 0:
        return None
    try:
        return datetime.fromtimestamp(seconds, tz=timezone.utc).replace(tzinfo=None)
    except (OverflowError, OSError, ValueError):
        return None


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.folders: List[Optional[str]] = []  # one entry per open <DL>: its folder name, None for the outermost
        self.pending_folder: Optional[str] = None  # the <H3> just read, waiting for its <DL>
        self.in_h3 = False
        self.h3_text: List[str] = []
        self.link: Optional[dict] = None
        self.link_text: List[str] = []
        self.links: List[Link] = []
        self.skipped = 0

    def _path(self) -> str:
        return FOLDER_SEPARATOR.join(name for name in self.folders if name)

    def handle_starttag(self, tag, attrs):
        attrs = {k.lower(): (v or "") for k, v in attrs}
        if tag == "dl":
            self.folders.append(self.pending_folder)
            self.pending_folder = None
        elif tag == "h3":
            self.in_h3, self.h3_text = True, []
        elif tag == "a":
            self.link, self.link_text = attrs, []

    def handle_endtag(self, tag):
        if tag == "dl" and self.folders:
            self.folders.pop()
        elif tag == "h3" and self.in_h3:
            self.in_h3 = False
            self.pending_folder = " ".join("".join(self.h3_text).split()) or "Untitled folder"
        elif tag == "a" and self.link is not None:
            self._finish_link()

    def handle_data(self, data):
        if self.in_h3:
            self.h3_text.append(data)
        elif self.link is not None:
            self.link_text.append(data)

    def _finish_link(self):
        attrs, self.link = self.link, None
        url = attrs.get("href", "").strip()
        if not is_web_link(url):
            self.skipped += 1
            return
        title = " ".join("".join(self.link_text).split())
        tags = [t.strip() for t in attrs.get("tags", "").split(",") if t.strip()]
        self.links.append(Link(url=url, title=title, folder=self._path(), added_at=_when(attrs.get("add_date")), tags=tags))


def parse(html: str) -> Parsed:
    reader = _Reader()
    reader.feed(html)
    reader.close()
    if reader.link is not None:  # a file cut off mid-link
        reader._finish_link()
    return Parsed(links=reader.links, skipped=reader.skipped)


def looks_like_bookmarks(html: str) -> bool:
    head = html[:2000].upper()
    return "NETSCAPE-BOOKMARK-FILE" in head or ("<DL" in html.upper() and "<A " in html.upper())
