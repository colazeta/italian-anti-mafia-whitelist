"""Private first observation for Salerno. Only section I (URL parameter settore=3)."""
from collections import Counter
from datetime import date, datetime
from hashlib import sha256
from html.parser import HTMLParser
import re
import unicodedata


URL = "https://www.utgsa.it/whitelist/elencoditteiscritte.php?action=getfirms&settore=3"
OBSERVED = date(2026, 12, 26)
_TITLE = "Sezione I: Estrazione, fornitura e trasporto di terra e materiali inerti"
_HEADER = ["Ragione sociale", "Sede legale", "Sede secondaria", "P.IVA o Cod. Fisc.",
           "Data iscrizione", "Data scadenza", "In Agg."]


def _check(ok):
    if not ok:
        raise ValueError()


class _Reader(HTMLParser):
    """Compare literal cells, including spaces, with a second DOM traversal."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.stack = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag != "table" and not self.stack:
            return
        _check(tag in {"table", "thead", "tbody", "tr", "th", "td"} and self.cell is None)
        _check((tag == "table") == (not self.stack))
        self.stack.append(tag)
        if tag == "tr":
            self.rows.append([])
        if tag in {"th", "td"}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        elif self.stack:
            _check(not data.strip())

    def handle_endtag(self, tag):
        if self.stack:
            _check(self.stack.pop() == tag)
            if tag in {"th", "td"}:
                self.rows[-1].append("".join(self.cell))
                self.cell = None

    def handle_comment(self, data):
        _check(not self.stack)


def _rows(raw):
    from lxml import html

    source = raw.decode("utf-8-sig")
    reader = _Reader()
    reader.feed(source)
    reader.close()
    root = html.fromstring(source, parser=html.HTMLParser(no_network=True))
    _check(not reader.stack and not root.xpath("//script|//style|//*[@hidden]"))
    _check(root.xpath("//title/text()") == ["Prefettura di Salerno - White List"])
    _check(root.xpath("//h4[normalize-space()]/text()") == ["Prefettura di Salerno"])
    heading, = root.xpath("//h5[strong]")
    _check(heading.text_content().strip() == _TITLE)
    form, = root.xpath("//form")
    _check(form.get("action") == "elencoditteiscritte.php"
           and form.xpath(".//input[@name='settore']/@value") == ["3"]
           and form.xpath(".//input[@name='query']/@value") == [""])
    label, = root.xpath("//p")
    total = re.fullmatch(r"L’elenco contiene ([1-9][0-9]{0,4}) righe", label.text_content().strip())
    table, = root.xpath("//table")
    _check(total and dict(table.attrib) == {"class": "table table-sm"}
           and [el.tag for el in table] == ["thead", "tbody"] and not any(el.attrib for el in table)
           and not any(el.get("style") for el in table.iterancestors()))
    header, = table.xpath("./thead/tr")
    rows = table.xpath("./tbody/tr")
    _check(len(table[0]) == 1 and len(table[1]) == len(rows) == int(total[1])
           and len(rows) + 1 == len(reader.rows))
    result = []
    for i, row in enumerate([header, *rows]):
        _check(not row.attrib and len(row) == len(_HEADER))
        for j, cell in enumerate(row):
            attrs = {"style": "width: 100px;"} if j in (4, 5) else {}
            _check(len(cell) == 0 and cell.tag == ("td" if i else "th")
                   and dict(cell.attrib) == (attrs if i else {"scope": "col"}))
        values = [cell.text_content() for cell in row]
        _check(values == reader.rows[i] and (values == _HEADER) == (i == 0))
        if i:
            result.append(values)
    return result


def _name(value):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", value).casefold())


def _keys(value):
    # A shortened, embedded or punctuated key can veto, never qualify, an entry.
    return {digits[i:i+11].lstrip("0") for digits in re.findall("[0-9]{9,}", _name(value))
            for i in range(max(1, len(digits) - 10))}


def _candidate(row):
    name, seat, _, key, start, end, update = row
    if (update or not all(sum(c.isalpha() for c in v) >= 2 for v in (name, seat))
            or not re.fullmatch("[0-9]{11}", key) or key[:7] == "0000000"
            or not all(re.fullmatch("[0-9]{2}-[0-9]{2}-[0-9]{4}", v) for v in (start, end))):
        return False
    digits = list(map(int, key))
    if (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10:
        return False
    try:
        start, end = (datetime.strptime(v, "%d-%m-%Y").date() for v in (start, end))
        return date(2012, 1, 1) <= start <= OBSERVED <= end == start.replace(year=start.year + 1)
    except ValueError:
        return False


def review(payloads: list[bytes]) -> dict:
    """The caller binds this one payload to its URL and protected readback."""
    try:
        raw, = payloads
        _check(type(raw) is bytes and 0 < len(raw) <= 8 * 1024 * 1024)
        rows = _rows(raw)
        names = Counter(_name(row[0]) for row in rows)
        keys = Counter(key for row in rows for key in _keys(row[3]))
        count = sum(1 for row in rows if _candidate(row) and names[_name(row[0])] == 1
                    and keys[row[3].lstrip("0")] == 1)
        _check(count >= 10)
        return {"count": count, "rows": len(rows), "sha256": sha256(raw).hexdigest()}
    except Exception:
        raise ValueError("Salerno section I verification failed") from None
