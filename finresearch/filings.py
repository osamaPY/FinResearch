"""Convert filing HTML to plain text and split it into Item sections."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser

_SKIP_TAGS = frozenset({"script", "style"})
_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "div",
        "dl",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "tr",
        "ul",
    }
)
_CELL_TAGS = frozenset({"td", "th"})

_ITEM_HEADING = re.compile(
    r"^\s*item\s+(\d{1,2}[a-z]?)\s*[.:]\s*(\S.*?)\s*$", re.IGNORECASE
)


@dataclass(frozen=True)
class Section:
    """One Item section of a filing.

    ``item`` is the upper-cased item number (for example ``"1A"``), ``title``
    is the heading title with whitespace collapsed, and ``text`` is the body
    after the heading line with leading and trailing whitespace removed.
    """

    item: str
    title: str
    text: str


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth:
            return
        elif tag == "br" or tag in _BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in _CELL_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif not self._skip_depth and tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    """Convert filing HTML to plain text.

    Block tags start a new line, ``<br>`` ends a line, table cells are
    separated by a space, and script/style contents are dropped. Whitespace
    runs collapse to one space, and runs of blank lines collapse to one.
    """
    if not isinstance(html, str) or not html.strip():
        raise ValueError("html: expected a non-empty string")
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()

    lines: list[str] = []
    for raw in "".join(parser.parts).splitlines():
        line = " ".join(raw.split())
        if line:
            lines.append(line)
        elif lines and lines[-1] != "":
            lines.append("")
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def split_sections(text: str) -> list[Section]:
    """Split filing text into Item sections in document order.

    A heading is a line that starts with ``Item <number>`` followed by ``.``
    or ``:`` and a title on the same line, in any letter case. Text before the
    first heading is ignored, and each section runs until the next heading.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text: expected a non-empty string")

    sections: list[Section] = []
    item: str | None = None
    title = ""
    body: list[str] = []
    for line in text.splitlines():
        match = _ITEM_HEADING.match(line)
        if match:
            if item is not None:
                sections.append(Section(item, title, "\n".join(body).strip()))
            item = match.group(1).upper()
            title = " ".join(match.group(2).split())
            body = []
        elif item is not None:
            body.append(line)
    if item is not None:
        sections.append(Section(item, title, "\n".join(body).strip()))
    return sections
