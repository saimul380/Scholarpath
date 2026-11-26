"""Read a downloaded document into text units that remember their page and heading."""
from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional


@dataclass
class Unit:
    text: str
    page: Optional[int] = None
    section: Optional[str] = None


_SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "form", "template"}
_BLOCK_TAGS = {"p", "div", "li", "tr", "br", "section", "article", "table", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6"}
_HEADINGS = {"h1", "h2", "h3", "h4"}


class _TextExtractor(HTMLParser):
    """Visible text, split into units at each heading. Skips navigation, scripts and footers."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.units: list[Unit] = []
        self._skip = 0
        self._buf: list[str] = []
        self._heading: Optional[str] = None
        self._in_heading: Optional[str] = None
        self._heading_buf: list[str] = []

    def _flush(self):
        text = _clean("".join(self._buf))
        if text:
            self.units.append(Unit(text=text, section=self._heading))
        self._buf = []

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _HEADINGS:
            self._flush()
            self._in_heading = tag
            self._heading_buf = []
        elif tag in _BLOCK_TAGS:
            self._buf.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag == self._in_heading:
            self._heading = _clean(" ".join(self._heading_buf)) or self._heading
            self._in_heading = None
        elif tag in _BLOCK_TAGS:
            self._buf.append("\n")

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_heading:
            self._heading_buf.append(data)
        self._buf.append(data)

    def close(self):
        super().close()
        self._flush()


def _clean(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def read_html(raw: str) -> list[Unit]:
    p = _TextExtractor()
    p.feed(raw)
    p.close()
    return p.units


def read_pdf(path: Path) -> list[Unit]:
    from pypdf import PdfReader
    units = []
    for i, page in enumerate(PdfReader(str(path)).pages, start=1):
        text = _clean(page.extract_text() or "")
        if text:
            units.append(Unit(text=text, page=i))
    return units


def read_file(path: Path) -> list[Unit]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return read_pdf(path)
    raw = path.read_text(encoding="utf-8", errors="replace")
    if suffix in (".html", ".htm"):
        return read_html(raw)
    text = _clean(raw)                       # .txt / .md
    return [Unit(text=text)] if text else []


_BLOCK_MARKERS = ("access temporarily restricted", "classified as potentially automated", "accesso temporaneamente limitato",
                  "incident id", "enable javascript and cookies", "just a moment", "checking your browser",
                  "are you a robot", "captcha", "attention required", "request blocked", "403 forbidden", "access denied")


def looks_blocked(text: str) -> bool:
    """True for a bot-check or error page saved instead of the real document (short text with a known marker)."""
    low = text.lower()
    return len(low) < 4000 and any(m in low for m in _BLOCK_MARKERS)
