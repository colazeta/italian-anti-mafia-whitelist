"""Private HTML drift diagnostics only. No source binding or edition decision."""
from __future__ import annotations

from html.parser import HTMLParser
import re

from .capture_bindings import _role
from .dec03_landing_review import MAX_HTML

_VOID = set("area base br col embed hr img input link meta param source track wbr".split())
_IGNORED = {"head", "script", "style", "noscript", "template", "title", "textarea"}
_SECTIONS = {"thead", "tbody", "tfoot"}
_CELLS = {"td", "th"}
_CHILDREN = {"table": _SECTIONS | {"caption", "colgroup", "tr"},
             "colgroup": {"col"}, "tr": _CELLS, **{section: {"tr"} for section in _SECTIONS}}
_TABLE_PARTS = _SECTIONS | _CELLS | {"caption", "colgroup", "col", "tr"}
_STRUCTURAL = _TABLE_PARTS - {"col"} | {"table", "h1"}
_CLOSING = re.compile(r"</([a-z0-9]+)\s*>", re.I)
_INVALID = "Invalid HTML for population comparison"


class _Document(HTMLParser):
    """Keep ordered literal table slices, without serialising or repairing markup."""

    def __init__(self, source):
        super().__init__()
        self.source = source
        self.lines = [0] + [m.end() for m in re.finditer("\n", source)]
        self.stack = []
        self.hidden = 0
        self.title = None
        self.text = []
        self.tables = []
        self.start = None
        self.rows = 0
        self.cells = 0

    def _offset(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        parent = self.stack[-1][0] if self.stack else None
        if len(self.stack) >= 128 or len(attrs) > 256:
            raise ValueError(_INVALID)
        if parent in _CHILDREN and tag not in _CHILDREN[parent]:
            raise ValueError(_INVALID)
        if tag in _TABLE_PARTS and parent not in _CHILDREN:
            raise ValueError(_INVALID)
        if tag == "meta" and any(k == "charset" and (v or "").lower() not in ("utf-8", "utf8")
                                 for k, v in attrs):
            raise ValueError(_INVALID)
        if tag in _VOID:
            return
        hidden = tag in _IGNORED or any(k == "hidden" for k, _ in attrs)
        self.hidden += hidden
        self.stack.append((tag, hidden))
        if tag == "h1":
            if self.hidden or self.title is not None or self.start is not None:
                raise ValueError(_INVALID)
            self.title = []
        elif tag == "table":
            if self.hidden or self.start is not None or len(self.tables) >= 64 or self._in_heading():
                raise ValueError(_INVALID)
            self.start = self._offset()
            self.previous_rows = self.rows
            self.cell_text = False
        elif tag == "tr":
            self.previous_cells = self.cells
            self.rows += 1
        elif tag in _CELLS:
            self.cells += 1
        if self.rows > 5000 or self.cells > 25000:
            raise ValueError(_INVALID)

    def handle_startendtag(self, tag, attrs):
        if tag in _STRUCTURAL:
            raise ValueError(_INVALID)
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            raise ValueError(_INVALID)
        _, hidden = self.stack.pop()
        self.hidden -= hidden
        if tag in _STRUCTURAL:
            closing = _CLOSING.match(self.source, self._offset())
            if not closing or closing[1].lower() != tag:
                raise ValueError(_INVALID)
        if tag == "tr" and self.previous_cells == self.cells:
            raise ValueError(_INVALID)
        if tag == "table":
            if self.previous_rows == self.rows or not self.cell_text:
                raise ValueError(_INVALID)
            self.tables.append(self.source[self.start:closing.end()])
            self.start = None

    def _in_heading(self):
        return any(tag == "h1" for tag, _ in self.stack)

    def handle_data(self, data):
        if self.hidden:
            return
        if not data.strip():
            return
        if self.source.startswith("<", self._offset()) or (self.stack and self.stack[-1][0] in _CHILDREN):
            raise ValueError(_INVALID)
        value = re.sub(r"\s+", " ", data)
        self.text.append(value)
        if self.start is not None and any(tag in _CELLS for tag, _ in self.stack):
            self.cell_text = True
        if self._in_heading():
            self.title.append(value.strip())


def _read(raw, scope):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_HTML or b"\0" in raw:
        raise ValueError(_INVALID)
    try:
        page = _Document(raw.decode("utf-8-sig"))
        page.feed(page.source)
        # HTMLParser.close may silently discard an incomplete final token.
        if page._offset() != len(page.source):
            raise ValueError(_INVALID)
        page.close()
    except (ValueError, AssertionError):
        raise ValueError(_INVALID) from None
    if (page.stack or not page.tables or not page.title
            or _role(" ".join(page.title).casefold()) != scope):
        raise ValueError(_INVALID)
    return page


def compare(before: bytes, after: bytes, scope: str) -> dict:
    """Compare exact tables and whitespace-normalised text nodes, without rendering CSS or JS."""
    if scope not in ("listed", "applicant"):
        raise ValueError(_INVALID)
    old, new = _read(before, scope), _read(after, scope)
    return {"tables_equal": old.tables == new.tables,
            "h1_equal": old.title == new.title,
            "visible_text_equal": old.text == new.text,
            "before_tables": len(old.tables), "after_tables": len(new.tables),
            "before_rows": old.rows, "after_rows": new.rows}
