"""Aggregate-only shape checks for captured public Salerno HTML.

The caller supplies the source bytes and exact retrieval scope. This module
does not fetch, authorise a host, construct capture URLs or classify records.
"""
from __future__ import annotations

import re
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

_HOST = "www.utgsa.it"
_SECTORS = "/whitelist/elencosettori.php"
_APPLICANTS = "/whitelist/elencorichiedenti.php"
_LISTED = "/whitelist/elencoditteiscritte.php"
_APPLICANT_HEADER = (
    "p.iva o cod. fisc.", "ragione sociale", "sede legale", "sede secondaria",
    "data prima istanza", "stato attuale", "attività",
)
_LISTED_HEADER = (
    "ragione sociale", "sede legale", "sede secondaria", "p.iva o cod. fisc.",
    "data iscrizione", "data scadenza", "in agg.",
)
_MAX_HTML_BYTES = 2_000_000


def _normalise(s: str) -> str:
    return " ".join(s.split()).casefold()


def _positive_number(s: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{0,5}", s):
        raise ValueError("Invalid collection coordinate")
    return int(s)


def _coordinates(url: str) -> tuple[str, int | None]:
    try:
        target = urlsplit(url)
        fields = parse_qs(target.query, keep_blank_values=True, strict_parsing=True, max_num_fields=4)
    except ValueError:
        raise ValueError("Malformed Salerno source locator") from None
    if target.scheme != "https" or target.netloc != _HOST or target.fragment:
        raise ValueError("Unexpected Salerno source origin")
    if target.path == _SECTORS and not fields:
        return "index", None
    if target.path == _APPLICANTS and not fields:
        return "applicant", 1
    if (
        target.path in {_APPLICANTS, _LISTED}
        and fields.get("action") == ["getfirms"]
    ):
        dimension = "page" if target.path == _APPLICANTS else "settore"
        values = fields.get(dimension, [])
        if set(fields) == {"action", dimension} and len(values) == 1:
            return ("applicant" if dimension == "page" else "listed",
                    _positive_number(values[0]))
    raise ValueError("Unexpected Salerno collection route")


class _SalernoHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.titles: list[str] = []
        self.counts: list[str] = []
        self.active_pages: list[str] = []
        self.anchors: list[tuple[str, str]] = []
        self.tables: list[list[list[tuple[str, str]]]] = []
        self._text: tuple[str, str, list[str]] | None = None
        self._table: list[list[tuple[str, str]]] | None = None
        self._row: list[tuple[str, str]] | None = None
        self._cell: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        if tag in {"title", "a"} or (
            tag == "p" and "card-text" in classes
        ) or (tag == "li" and {"page-item", "active"} <= classes):
            if self._text is not None:
                # The active paginator li wraps an anchor; the active marker
                # is more useful than that single link.
                if (self._text[0], tag) == ("li", "a"):
                    return
                raise ValueError("Unexpected nested structural element")
            self._text = tag, attributes.get("href") or "", []
        if tag == "table":
            if self._table is not None:
                raise ValueError("Nested table")
            self._table = []
        elif tag == "tr" and self._table is not None:
            if self._row is not None:
                raise ValueError("Nested table row")
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            if self._cell is not None or any(k in attributes for k in ("colspan", "rowspan")):
                raise ValueError("Ambiguous table columns")
            self._cell = tag, []
        elif tag == "br" and self._cell:
            self._cell[1].append(" ")

    def handle_data(self, data: str) -> None:
        if self._text is not None:
            self._text[2].append(data)
        if self._cell is not None:
            self._cell[1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._text is not None and tag == self._text[0]:
            _, href, parts = self._text
            value = _normalise("".join(parts))
            if tag == "title":
                self.titles.append(value)
            elif tag == "p":
                self.counts.append(value)
            elif tag == "li":
                self.active_pages.append(value)
            else:
                self.anchors.append((href, value))
            self._text = None
        if tag in {"td", "th"} and self._cell is not None:
            if self._row is None or self._cell[0] != tag:
                raise ValueError("Cell outside expected row")
            self._row.append((tag, _normalise("".join(self._cell[1]))))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._table is None or self._cell is not None:
                raise ValueError("Incomplete table row")
            self._table.append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            if self._row is not None or self._cell is not None:
                raise ValueError("Incomplete table")
            self.tables.append(self._table)
            self._table = None

    def require_complete(self) -> None:
        if any(x is not None for x in (self._table, self._row, self._cell, self._text)):
            raise ValueError("Unclosed source structure")
        if self.titles != ["prefettura di salerno - white list"]:
            raise ValueError("Unrecognised Salerno source title")


def _identifier_shape(value: str) -> str:
    if re.fullmatch(r"[0-9]{11}", value):
        return "digits11"
    if re.fullmatch(r"[a-z0-9]{16}", value):
        return "alnum16"
    return "unexpected" if value else "blank"


def _applicant_marker(value: str) -> str:
    if not value:
        return "blank"
    if value == "in aggiornamento":
        return "update_wording"
    if value == "iscritta in white list fino al 01-01-1970":
        return "listed_wording_epoch_date"
    if re.fullmatch(r"iscritta in white list fino al [0-9]{2}-[0-9]{2}-[0-9]{4}", value):
        return "listed_wording_with_date"
    return "unclassified_wording"


def preflight_salerno(raw: bytes, source_url: str) -> dict:
    """Return no names, identifiers, text, expiry values or implied legal status."""
    if not raw or len(raw) > _MAX_HTML_BYTES:
        raise ValueError("Empty or oversized Salerno HTML")
    role, coordinate = _coordinates(source_url)
    source = _SalernoHTML()
    try:
        source.feed(raw.decode("utf-8", errors="strict"))
        source.close()
    except UnicodeError:
        raise ValueError("Salerno HTML is not UTF-8") from None
    source.require_complete()
    if role == "index":
        sectors = [
            _positive_number(m[1])
            for href, _ in source.anchors
            if (m := re.fullmatch(r"elencoditteiscritte\.php\?action=getfirms&settore=([0-9]+)", href))
        ]
        if source.tables or not sectors or len(set(sectors)) != len(sectors):
            raise ValueError("Unrecognised or ambiguous sector index")
        return {"surface": role, "linked_sectors": sorted(sectors)}
    if len(source.tables) != 1 or not source.tables[0]:
        raise ValueError("Expected one Salerno population table")
    header, *rows = source.tables[0]
    expected = _APPLICANT_HEADER if role == "applicant" else _LISTED_HEADER
    if tuple(header) != tuple(("th", k) for k in expected):
        raise ValueError("Unexpected Salerno table headings")
    if any(len(row) != 7 or any(tag != "td" for tag, _ in row) for row in rows):
        raise ValueError("Salerno data row does not match the headings")
    if not rows:
        raise ValueError("Empty population page is not proof of no records")
    id_col, status_col = (0, 5) if role == "applicant" else (3, 6)
    marker = _applicant_marker if role == "applicant" else (
        lambda v: {"": "blank", "x": "x_marker"}.get(v, "unclassified_wording")
    )
    receipt = {
        "surface": role,
        "coordinate": coordinate,
        "physical_rows": len(rows),
        "identifier_shapes": dict(Counter(_identifier_shape(row[id_col][1]) for row in rows)),
        "marker_shapes": dict(Counter(marker(row[status_col][1]) for row in rows)),
    }
    counts = [
        _positive_number(m[1]) for text in source.counts
        if (m := re.fullmatch(r"l['’]elenco contiene ([0-9]+) righe", text))
    ]
    if len(counts) != 1:
        raise ValueError("Advertised Salerno row total is not verified")
    if role == "applicant":
        last = [
            _positive_number(m[1])
            for href, text in source.anchors
            if text == "ultima"
            and (m := re.fullmatch(r"\?action=getfirms&page=([0-9]+)", href))
        ]
        if len(last) != 1 or source.active_pages != [str(coordinate)]:
            raise ValueError("Applicant pagination or advertised total not verified")
        if coordinate is None or coordinate > last[0] or counts[0] < len(rows):
            raise ValueError("Applicant pagination contradicts page data")
        receipt.update({"advertised_rows": counts[0], "advertised_pages": last[0]})
    else:
        if counts[0] != len(rows) or source.active_pages or any(
            text in {"prima", "ultima"} and href.startswith("?action=getfirms&page=")
            for href, text in source.anchors
        ):
            raise ValueError("Listed sector total does not describe this single table")
        receipt["advertised_rows"] = counts[0]
    return receipt
