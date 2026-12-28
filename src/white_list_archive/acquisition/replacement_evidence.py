"""Read two verified originals in a short-lived process. Report only documentary clues.

A change in numeric tokens is a reason to compare the actual tables. It cannot
establish an enterprise, a change of legal status or an edition date.
"""
from collections import Counter
from datetime import date
from io import BytesIO
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from zipfile import ZipFile

MAX_BYTES = 2_500_000
MAX_TEXT = 5_000_000
MONTHS = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
DAY = re.compile(r"(?<!\w)(?:([0-9]{1,2})\s*[./-]\s*([0-9]{1,2})\s*[./-]\s*([0-9]{4})|"
                 r"([0-9]{1,2})\s+(" + "|".join(MONTHS) + r")\s+([0-9]{4})|"
                 r"([0-9]{4})-([0-9]{2})-([0-9]{2}))(?!\w)")
UPDATE = re.compile(r"\b(?:aggiornat[oaie]\s+(?:al\b|all['’]|alla data del\b)|"
                    r"(?:ultimo\s+)?aggiornamento(?:\s+(?:al|del)\b)?|edizione\s+del\b|"
                    r"(?:elenco|situazione|iscritt[ei]|richiedent[ie])\s+al\b)\s*[:\-]?\s*")
TOKEN = re.compile(r"(?<!\w)[0-9]{11}(?!\w)")
FORMATS = {"pdf", "xlsx", "docx", "doc"}
COMPARISONS = {"different_tokens", "same_tokens", "different_frequency", "insufficient_tokens",
               "text_unavailable", "unverified"}


def _day(match):
    d, m, y, day, named, year, iso_y, iso_m, iso_d = match.groups()
    month = MONTHS.index(named) + 1 if named else int(m or iso_m)
    return date(int(y or year or iso_y), month, int(d or day or iso_d)).isoformat()


def labelled(text):
    """Only a single calendar date adjacent to an explicit update cue, never a row date."""
    line = " ".join(text.casefold().split())
    if not line or len(line) > 400 or re.search(r"\.(?:pdf|docx?|xlsx?|ods|zip)\b", line):
        return None
    cues = list(UPDATE.finditer(line))
    if not cues:
        return None
    days = list(DAY.finditer(line))
    if len(days) != 1 or len(cues) != 1 or days[0].start() != cues[0].end():
        return "ambiguous"
    try:
        return _day(days[0])
    except ValueError:
        return "ambiguous"


# The large-format diagnostic is available to this exact verified original only.
# Keep the normal cap for replacements, approvals and every unrecognised PDF.
_MONZA_SECTIONS = "6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090"


def _section_limit(raw):
    return 540 if sha256(raw).hexdigest() == _MONZA_SECTIONS else 180


def _sheet_line(row):
    """Preserve exact quoted numeric constants without evaluating spreadsheet formulas."""
    words = []
    for cell in row:
        value = cell.value
        if value is None:
            continue
        if cell.data_type == "f":
            literal = re.fullmatch(r'="([0-9]{11})"', value) if isinstance(value, str) else None
            if literal:
                words.append(literal[1])
        elif not str(value).startswith("="):
            words.append(str(value))
    return " ".join(words)


def _pages(raw, kind, *, max_pages=180):
    if kind == "pdf" and raw.startswith(b"%PDF-"):
        import pypdfium2 as pdf
        with pdf.PdfDocument(raw) as document:
            if not 0 < len(document) <= max_pages:
                raise ValueError
            for page in document:
                try:
                    text = page.get_textpage()
                    try:
                        if text.count_chars() > 150_000:
                            raise ValueError
                        yield text.get_text_bounded().splitlines()
                    finally:
                        text.close()
                finally:
                    page.close()
    elif kind in ("xlsx", "docx"):
        with ZipFile(BytesIO(raw)) as archive:
            members = archive.infolist()
            if (not 0 < len(members) <= 300 or len({m.filename for m in members}) != len(members)
                    or sum(m.file_size for m in members) > 20_000_000
                    or any(m.flag_bits & 1 or (m.filename.casefold().endswith(".bin")
                           and not re.fullmatch(r"xl/printerSettings/printerSettings[0-9]{1,3}\.bin", m.filename))
                           for m in members)):
                raise ValueError
        if kind == "xlsx":
            from openpyxl import load_workbook
            book = load_workbook(BytesIO(raw), read_only=True, keep_links=False, data_only=False)
            try:
                if not 0 < len(book.worksheets) <= 18:
                    raise ValueError
                for ws in book.worksheets:
                    if ws.sheet_state != "visible":
                        continue
                    ws.reset_dimensions()
                    rows = []
                    for row in ws.iter_rows():
                        if len(row) > 100 or len(rows) >= 12000:
                            raise ValueError
                        rows.append(_sheet_line(row))
                    yield rows
            finally:
                book.close()
        else:
            from docx import Document
            doc = Document(BytesIO(raw))
            yield [p.text for p in doc.paragraphs]
            for table in doc.tables:
                # Read each physical XML cell once, including merged cells.
                yield [" ".join(row.xpath(".//w:t/text()")) for row in table._tbl.tr_lst]
    elif kind == "doc" and raw.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        data = subprocess.run(["antiword", "-"], input=raw, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True, timeout=3).stdout
        yield data.decode("utf-8").splitlines()
    else:
        raise ValueError


def _scan(pages):
    tokens, days = Counter(), set()
    length = 0
    for page in pages:
        lines = [line.strip() for line in page if line.strip()]
        length += sum(map(len, lines))
        if length > MAX_TEXT:
            raise ValueError
        for line in lines:
            tokens.update(TOKEN.findall(line))
        # A standalone edition heading and its date may occupy two PDF lines.
        # Never join across pages, across the centre or into a data row.
        for margin in (lines[:6], lines[-4:]):
            for heading, value in zip(margin, margin[1:]):
                cue = " ".join(heading.casefold().split())
                if (len(cue) <= 80 and len(value) <= 40 and UPDATE.fullmatch(cue)
                        and cue.rstrip(' :-') != 'aggiornamento'
                        and DAY.fullmatch(value.casefold())):
                    clue = labelled(heading + " " + value)
                    if clue:
                        days.add(clue)
        for line in lines[:6] + lines[-4:]:
            # Restrict the margin to non-record lines, including a separate update line.
            if TOKEN.search(line) or "|" in line or not re.search(r"[0-9]", line):
                continue
            clue = labelled(line)
            if clue:
                days.add(clue)
    day = "ambiguous" if len(days) > 1 else next(iter(days), None)
    return tokens, day, length


def _compare(before, after):
    old, _, prior_size = before
    new, day, size = after
    if not size or not prior_size:
        status = "text_unavailable"
    elif min(len(old), len(new)) < 10:
        status = "insufficient_tokens"
    elif old.keys() != new.keys():
        status = "different_tokens"
    elif old != new:
        status = "different_frequency"
    else:
        status = "same_tokens"
    return dict(comparison=status, margin=day)


# Document-level scouting. A caption, a date field and a narrative mention
# are distinct signals. None of them authorises a population or a date.
SECTION_KEYS = {"parts", "with_text", "listed_caption", "applicant_caption", "application_field",
                "listing_field", "applicant_word", "renewal_word", "application_field_and_caption",
                "applicant_row_status", "listed_row_status", "updating_row_status"}
_SUBJECT = r"(?:imprese|ditte|aziende|operatori economici|soggetti|fornitori)"
_PREFIX = r"^(?:white\s*list\s*)?(?:elenco\s+(?:generale\s+)?(?:(?:delle|dei|degli|delle sole)\s+)?)?"
_WAITING = (r"(?:richiedenti|in attesa di iscrizione|in fase di iscrizione|con istanza"
            r"|che hanno (?:presentato (?:la )?(?:domanda|istanza)|chiesto|richiesto))")
_LISTED = re.compile(_PREFIX + _SUBJECT + r"\s+(?:già\s+)?iscritt[ei]\b")
_APPLICANT = re.compile(_PREFIX + r"(?:(?:" + _SUBJECT + r"\s+)?" + _WAITING +
                        r"|(?:richieste|domande|istanze) (?:di |d )?iscrizione)\b")
_DATEFIELD = re.compile(r"\bdata (?:(?:di |della )?(?:presentazione |ricezione |protocollazione )?)"
                        r"(?:(?:dell|della|di) )?(?:richiesta|istanza|domanda)\b")
_ENROLMENT = re.compile(r"\bdata (?:(?:di|della|dell|d) )?(?:prima )?(?:iscrizione|scadenza)\b")


# In combined rolls the roles may only appear at the end of data rows.
# Examine the terminal cell on the same line as the protocol. Never feed an
# identifier-bearing line into the caption, date or free-text recognisers.
_ROW_STATUS = re.compile(
    r"\bPR_[A-Z]{2}UTG_INGRESSO_[0-9]{1,12}_[0-9]{8}\b[0-9\s./|–—-]{0,80}"
    r"(?:\s|\|)(?:(?P<applicant>richiedente\s+iscrizione)|(?P<listed>iscritta)|"
    r"(?P<updating>in\s+aggiornamento))[\s|]*$", re.I | re.ASCII
)


def section_counts(parts, *, join_lines=True, max_parts=180):
    counts = dict.fromkeys(SECTION_KEYS, 0)
    size = 0
    for lines in parts:
        counts["parts"] += 1
        size += sum(len(line) for line in lines)
        if size > MAX_TEXT or counts["parts"] > max_parts:
            raise ValueError("Text limits")
        flags = set()
        prior = ""
        for line in lines:
            if not line.strip():
                prior = ""
                continue
            flags.add("with_text")
            if len(line) > 400:
                prior = ""
                continue
            if re.search(r"\d{5}", line):
                status = _ROW_STATUS.search(line)
                if status:
                    flags.add(status.lastgroup + "_row_status")
                prior = ""
                continue
            line = " ".join(re.sub(r"[\W_]+", " ", line.casefold()).split())
            if not line:
                prior = ""
                continue
            for value in (line, (prior+" "+line).strip()):
                if _DATEFIELD.search(value):
                    flags.add("application_field")
                if _ENROLMENT.search(value):
                    flags.add("listing_field")
                if re.search(r"\brichiedent[ei]\b", value):
                    flags.add("applicant_word")
                if re.search(r"\brinnov[oi]\b", value):
                    flags.add("renewal_word")
                if len(value) > 200 or re.search(r"\b(?:rinnov\w*|modul\w*|fac simile|come presentare)\b", value):
                    continue
                if _LISTED.search(value):
                    flags.add("listed_caption")
                if _APPLICANT.search(value):
                    flags.add("applicant_caption")
            prior = line if join_lines else ""
        if {"applicant_caption", "application_field"} <= flags:
            flags.add("application_field_and_caption")
        for flag in flags:
            counts[flag] += 1
    if not counts["parts"]:
        raise ValueError("Missing document")
    return counts


def section_profile(raw):
    """Bound native PDF reading to one isolated child and strictly validate its output."""
    if not 0 < len(raw) <= MAX_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Unsupported document")
    done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "sections"],
                          input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          check=True, timeout=9, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
    parsed = json.loads(done.stdout)
    if (set(parsed) != SECTION_KEYS or not 1 <= parsed["parts"] <= _section_limit(raw)
            or any(type(n) is not int or not 0 <= n <= parsed["parts"] for n in parsed.values())):
        raise ValueError("Incomplete diagnostic")
    return parsed


def _worker():
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (768*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    kind = sys.argv[1]
    if kind == "sections":
        raw = sys.stdin.buffer.read(MAX_BYTES+1)
        if not 0 < len(raw) <= MAX_BYTES:
            raise ValueError
        limit = _section_limit(raw)
        print(json.dumps(section_counts(_pages(raw, "pdf", max_pages=limit), max_parts=limit)))
        return
    first = int(sys.argv[2])
    raw = sys.stdin.buffer.read(2*MAX_BYTES+1)
    if kind not in FORMATS or not 0 < first <= MAX_BYTES or not 0 < len(raw)-first <= MAX_BYTES:
        raise ValueError
    print(json.dumps(_compare(_scan(_pages(raw[:first], kind)), _scan(_pages(raw[first:], kind)))))


def compare(prior, current, kind):
    """Do not share native readers between census threads or inherit the archive environment."""
    if kind not in FORMATS or not all(0 < len(blob) <= MAX_BYTES for blob in (prior, current)):
        raise ValueError("Unsupported comparison")
    result = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), kind, str(len(prior))],
                            input=prior+current, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            check=True, timeout=9, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
    parsed = json.loads(result.stdout)
    if (set(parsed) != {"comparison", "margin"} or parsed["comparison"] not in COMPARISONS
            or (parsed["margin"] not in (None, "ambiguous")
                and date.fromisoformat(parsed["margin"]).isoformat() != parsed["margin"])):
        raise ValueError("Unexpected comparison output")
    return parsed


def inspect(store, snapshot, source, url, current, label, checked):
    from .archive_selection import _indexed_capture
    from .paired_discovery import _verify

    anchor = labelled(label)
    prior_proof = None
    try:
        previous = source["resource_url"]
        kind = Path(urlsplit(url).path).suffix.lower()[1:]
        if kind not in FORMATS or Path(urlsplit(previous).path).suffix.lower() != "."+kind:
            raise ValueError
        item = _indexed_capture(snapshot, source["source_key"], source, source["reference_date"])
        if item["byte_size"] > MAX_BYTES:
            raise ValueError
        raw, prior_proof = _verify(store, dict(url=previous, state=item))
        result = compare(raw, current, kind)
    except Exception:
        result = dict(comparison="unverified", margin=None)
    margin = result["margin"]
    clues = {v for v in (anchor, margin) if v}
    if not clues:
        route = "no_explicit_date"
    elif len(clues) > 1 or "ambiguous" in clues:
        route = "review_dates"
    else:
        day, = clues
        if not date.fromisoformat(source["reference_date"]) < date.fromisoformat(day) <= checked.date():
            route = "out_of_range"
        else:
            route = "concordant" if margin and anchor else "label_only" if anchor else "margin_only"
            result["candidate_date"] = day
    # A conflict never publishes the competing dates. No raw excerpt is returned.
    del result["margin"]
    return prior_proof, dict(result, date_signal=route)


if __name__ == "__main__":
    try:
        _worker()
    except Exception:
        raise SystemExit(1) from None
