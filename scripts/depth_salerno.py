"""Salerno, 26 December 2026. Private replay of the exact paired HTML collection.

The caller authenticates URLs, receipts, lengths and digests before each replay.
These two groups are documentary observations, never a current-status determination.
"""
from collections import Counter, defaultdict
from datetime import date, datetime
import re

from review_salerno import OBSERVED, _HEADER, _Reader, _candidate, _check, _keys, _name


_SECTIONS = (
    "Estrazione, fornitura e trasporto di terra e materiali inerti",
    "Confezionamento, fornitura e trasporto di calcestruzzo e bitume",
    "Noli a freddo di macchinari",
    "Fornitura di ferro lavorato",
    "Noli a caldo",
    "Autotrasporti per conto di terzi",
    "Guardiania nei cantieri",
    "Servizi funerari e cimiteriali",
    "Ristorazione, gestione delle mense e catering",
    "Servizi ambientali, comprese le attivita' di raccolta, di trasporto nazionale e transfrontaliero, "
    "anche per conto di terzi, di trattamento e di smaltimento dei rifiuti, nonche' le attivita' di "
    "risanamento e di bonifica e gli altri servizi connessi alla gestione dei rifiuti",
)
_NUMERALS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")
_APPLICANT_TITLE = [
    "ELENCO DELLE IMPRESE RICHIEDENTI L'ISCRIZIONE NELL'ELENCO DEI FORNITORI, PRESTATORI DI",
    "SERVIZI ED ESECUTORI DI LAVORI NON SOGGETTI A TENTATIVI DI INFILTRAZIONE MAFIOSA",
]
_APPLICANT_HEADER = [_HEADER[3], *_HEADER[:3], "Data prima istanza", "Stato attuale", "Attività"]
_SECTOR_ROWS = (490, 241, 790, 220, 788, 583, 14, 23, 127, 385)
_APPLICATIONS = 2119
_PAGES = 53


def _space(text):
    return " ".join(text.split())


def _table(raw, number, *, applicants):
    """Match the physical grid in two HTML readers, even on excluded rows."""
    from lxml import html

    source = raw.decode("utf-8-sig")
    reader = _Reader()
    reader.feed(source)
    reader.close()
    root = html.fromstring(source, parser=html.HTMLParser(no_network=True))
    _check(not reader.stack and not root.xpath("//script|//style|//*[@hidden]"))
    _check(root.xpath("//title/text()") == ["Prefettura di Salerno - White List"])
    _check(root.xpath("//h4[normalize-space()]/text()") == ["Prefettura di Salerno"])
    form, = root.xpath("//form")
    inputs = [(v.get("name"), v.get("value")) for v in form.xpath(".//input")]
    if applicants:
        _check(form.get("action") == "elencorichiedenti.php" and inputs == [("action", "search"), ("query", "")])
        _check([_space(h.text_content()) for h in root.xpath("//h5")] == _APPLICANT_TITLE)
        links = root.xpath('//a[contains(@href,"page=")]')
        expected = [1, *range(1, _PAGES + 1), _PAGES]
        _check([v.get("href") for v in links] == [f"?action=getfirms&page={i}" for i in expected])
        _check([v.text_content().strip() for v in links] ==
               ["Prima", *[str(i) for i in range(1, _PAGES + 1)], "Ultima"])
        _check([i for i, v in enumerate(links) if "active" in v.getparent().get("class", "").split()] == [number])
        header, total, dates = _APPLICANT_HEADER, _APPLICATIONS, (4,)
        expected_rows = min(40, total - (number - 1) * 40)
    else:
        _check(form.get("action") == "elencoditteiscritte.php"
               and inputs == [("action", "search"), ("settore", str(number)), ("query", "")])
        title, = root.xpath("//h5[strong]")
        index = number - 3
        _check(_space(title.text_content()) == f"Sezione {_NUMERALS[index]}: {_SECTIONS[index]}")
        _check(not root.xpath('//a[contains(@href,"page=")]'))
        header, total, dates = _HEADER, _SECTOR_ROWS[index], (4, 5)
        expected_rows = total
    label, = root.xpath("//p")
    _check(label.text_content().strip() == f"L’elenco contiene {total} righe")
    table, = root.xpath("//table")
    _check(dict(table.attrib) == {"class": "table table-sm"}
           and [el.tag for el in table] == ["thead", "tbody"] and not any(el.attrib for el in table)
           and not any(el.get("style") for el in table.iterancestors()))
    th, = table.xpath("./thead/tr")
    body = table.xpath("./tbody/tr")
    _check(len(table[0]) == 1 and len(table[1]) == len(body) == expected_rows
           and len(body) + 1 == len(reader.rows))
    result = []
    for i, row in enumerate([th, *body]):
        _check(not row.attrib and len(row) == len(header))
        for j, cell in enumerate(row):
            attrs = {"style": "width: 100px;"} if j in dates else {}
            _check(len(cell) == 0 and cell.tag == ("td" if i else "th")
                   and dict(cell.attrib) == (attrs if i else {"scope": "col"}))
        values = [cell.text_content() for cell in row]
        _check(values == reader.rows[i] and (values == header) == (i == 0))
        if i:
            result.append(tuple(values))
    return tuple(result)


def _first(row):
    """Return a literal first application date and the declared set of sections."""
    key, name, seat, _, stamp, _, activity = row
    if (not all(sum(c.isalpha() for c in value) >= 2 for value in (name, seat))
            or not re.fullmatch("[0-9]{11}", key) or key[:7] == "0000000"
            or not re.fullmatch("[0-9]{2}-[0-9]{2}-[0-9]{4}", stamp)):
        return None
    digits = list(map(int, key))
    if (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10:
        return None
    try:
        day = datetime.strptime(stamp, "%d-%m-%Y").date()
        labels = _space(activity).split(". ")
        sectors = {_SECTIONS.index(label) + 3 for label in labels}
    except ValueError:
        return None
    if not date(2012, 1, 1) <= day <= OBSERVED or len(labels) != len(sectors):
        return None
    return day, sectors


def _documented_period(record, day):
    # Called only after exact identity, validated key, sectors and literal
    # status/expiry agreement. Do not assign a duration or infer a renewal.
    if record[6] or not all(re.fullmatch(r"[0-9]{2}-[0-9]{2}-[0-9]{4}", s)
                            for s in record[4:6]):
        return None
    try:
        start, end = (datetime.strptime(s, "%d-%m-%Y").date() for s in record[4:6])
    except ValueError:
        return None
    if not day <= start <= OBSERVED or end <= start:
        return None
    return "documented" if OBSERVED <= end else "historical"


def _reconcile(sectors, applications, audit=None):
    # Index every occurrence before screening. Malformed keys and discordant
    # names can veto a candidate but cannot be used to merge two identities.
    listed_by_key = defaultdict(list)
    names = defaultdict(set)
    requests = Counter()
    physical = 0
    for number, rows in enumerate(sectors, 3):
        for row in rows:
            physical += 1
            names[_name(row[0])].add(row[3])
            for key in _keys(row[3]):
                listed_by_key[key].append((number, row))
    for row in applications:
        names[_name(row[1])].add(row[0])
        requests.update(_keys(row[0]))
    outcomes = {}
    rejected = Counter()
    recovered = Counter()

    def hold(raw, reason):
        rejected[reason] += 1
        outcomes[raw] = reason

    listed = first = included_rows = prior = 0
    for row in applications:
        facts = _first(row)
        key = row[0].lstrip("0")
        if facts is None:
            hold(row[0], "invalid_first")
            continue
        if requests[key] != 1 or names[_name(row[1])] != {row[0]}:
            hold(row[0], "ambiguous")
            continue
        day, declared = facts
        group = listed_by_key.get(key, [])
        if not group:
            # Empty status is not a statement of pendency or a decision.
            if row[5] == "":
                first += 1
            else:
                hold(row[0], "status_only")
            continue
        covered = {number for number, _ in group}
        if (len(group) != len(covered) or covered != declared
                or len({record for _, record in group}) != 1):
            hold(row[0], "sector_conflict")
            continue
        record = group[0][1]
        if row[0] != record[3] or row[1:4] != record[:3]:
            hold(row[0], "identity")
            continue
        if row[5] != "Iscritta in White List fino al " + record[5]:
            hold(row[0], "status")
            continue
        if not _candidate(record):
            period = _documented_period(record, day)
            if period:
                recovered["request_" + period] += 1
                recovered["sector_" + period] += len(group)
            hold(row[0], "update" if record[6] else "dates")
            continue
        if day > datetime.strptime(record[4], "%d-%m-%Y").date():
            hold(row[0], "chronology")
            continue
        outcomes[row[0]] = "accepted"
        # The same registration appears in several sectors and in the original
        # application view. Count it once, only in the listing group.
        listed += 1
        included_rows += len(group)
        prior += int(3 in covered)
    if audit is not None:
        excluded = Counter(outcomes.get(row[3], 'unmatched') for rows in sectors for row in rows)
        _check(excluded.pop('accepted', 0) == included_rows)
        _check(sum(excluded.values()) == physical - included_rows)
        _check(sum(rejected.values()) == len(applications) - listed - first)
        # Separate documentary cohort within legacy date failures. Keep
        # the signed edition and its historical accounting reproducible.
        audit.update(recovered)
        audit.update({'sector_' + k: v for k, v in excluded.items()})
        audit.update({'request_' + k: v for k, v in rejected.items()})
    return dict(listed=listed, applicant=first, listed_rows=physical, applicant_rows=len(applications),
                listed_repetitions=included_rows - listed, listed_excluded_rows=physical - included_rows,
                section_i=prior, applicant_excluded_rows=len(applications) - listed - first)


def review(sectors: list[bytes], applicants: list[bytes], *, audit=None) -> dict:
    """Input sector parameters 3–12, then application pages 1–53 in order."""
    try:
        _check(len(sectors) == 10 and len(applicants) == _PAGES)
        inputs = [*sectors, *applicants]
        _check(all(type(raw) is bytes and 0 < len(raw) <= 8 * 1024 * 1024 for raw in inputs)
               and sum(map(len, inputs)) <= 128 * 1024 * 1024)
        listed = [_table(raw, i, applicants=False) for i, raw in enumerate(sectors, 3)]
        pages = [_table(raw, i, applicants=True) for i, raw in enumerate(applicants, 1)]
        _check(len(set(pages)) == _PAGES and sum(map(len, pages)) == _APPLICATIONS)
        result = _reconcile(listed, [row for page in pages for row in page], audit)
        _check(result["listed"] >= 10 and result["applicant"] >= 10)
        return result
    except Exception:
        raise ValueError("Salerno collection verification failed") from None
