"""Private undated observations from two verified Word applicant layouts."""
from __future__ import annotations

from hashlib import sha256
import re

from .multi_prefecture_tables import ParsedBatch, _clean, _record
from .prato_sources import _APPLICANT_HEADER

PARSERS = {"imperia": "imperia_applicants", "prato": "prato_legacy_applicants"}
PARMA_DIRECTORY = "35677f8c660b24ef185a2e9e76c3175a6313a5f22edacba808a62bdcb7ee2de7"


class LegacyHeaderMismatch(ValueError):
    pass


class LegacyGeometryMismatch(ValueError):
    pass


class LegacyIdentityUnavailable(ValueError):
    pass


def _normal(value):
    return _clean(value).replace("’", "'").casefold()


def _imperia(rows):
    header = list(_APPLICANT_HEADER)
    header[5] = "Data di presentazione dell’istanza"
    active = False
    current = None
    for i, raw in enumerate(rows, 1):
        row = [_clean(x) for x in raw]
        if not any(row):
            continue
        if len(row) != 7:
            raise LegacyGeometryMismatch("Unexpected table width")
        if _normal(row[0]) == "ragione sociale":
            ref = header.copy()
            if not row[2]:
                ref[2] = ""
            if list(map(_normal, row)) != list(map(_normal, ref)):
                raise LegacyHeaderMismatch("Unrecognised repeated header")
            active = True
            continue
        if not active:
            raise LegacyHeaderMismatch("Missing header")
        if not row[0] and row[4] and sum(map(bool, row)) == 1:
            if current is None:
                raise LegacyGeometryMismatch("Unattached activity")
            current["continuations"].append([i, raw])
            continue
        if current:
            yield current
        current = dict(locator=[i], cells=raw, continuations=[])
    if current:
        yield current


def _prato(paragraphs):
    text = " ".join(_clean(p) for p in paragraphs)
    start = re.search("ragione sociale", text, re.I)
    if not start:
        raise LegacyHeaderMismatch("Missing header")
    tokens = text[start.start():].split("|")
    if list(map(_normal, tokens[:7])) != list(map(_normal, _APPLICANT_HEADER)):
        raise LegacyHeaderMismatch("Unrecognised applicant header")
    i = 7
    while i < len(tokens):
        if not _clean(tokens[i]):
            i += 1
            continue
        cells = tokens[i:i+7]
        if (len(cells) != 7 or (i+7 < len(tokens) and _clean(tokens[i+7]))
                or not _clean(cells[1]) or not _clean(cells[4])
                or not re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", _clean(cells[5]))):
            raise LegacyGeometryMismatch("Unconfirmed seven-field boundary")
        yield dict(locator=[i+1, i+7], cells=cells, continuations=[])
        i += 7


def parse(path, cfg, name):
    from white_list_archive.acquisition.rovigo_intake import _docbook, _DocbookFailure
    area = cfg["authority_key"]
    if (area not in PARSERS or cfg["parser"] != PARSERS[area] or cfg["source_key"] != area+"-applicants"
            or cfg["population_scope"] != "applicant" or cfg["register_key"] != area+"-ordinary"
            or cfg["reference_date"] != "" or path.suffix != ".doc" or path.stat().st_size > 2_500_000):
        raise ValueError("Candidate contract")
    raw = path.read_bytes()
    if not raw.startswith(bytes.fromhex("d0cf11e0a1b11ae1")) or sha256(raw).hexdigest() != cfg["sha256"]:
        raise ValueError("Word identity")
    try:
        table, paragraphs = _docbook(raw)
    except _DocbookFailure as exc:
        if exc.phase == "missing":
            raise OSError("DOC runtime missing") from None
        raise
    if bool(table) != (area == "imperia"):
        raise LegacyGeometryMismatch("Unsupported Word representation")
    kind = "docbook_row" if table else "header_relative_pipe_tokens"
    physical = _imperia(table) if table else _prato(paragraphs)
    records, held = [], []
    for item in physical:
        if len(records)+len(held) >= 5000:
            raise ValueError("Observation bound")
        raw = item["cells"]
        company, fiscal = _clean(raw[0]), _clean(raw[3])
        if (not company or len(company)>500 or "@" in company or not any(c.isalpha() for c in company)
                or not re.fullmatch(r"[0-9]{11}|[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]",
                                    "".join(fiscal.upper().split()))):
            held.append([item["locator"], "unconfirmed"])
            continue
        row = _record(cfg, len(records)+1, name=company, office=raw[1], secondary=raw[2],
                      identifier_raw=fiscal, status="other_or_unknown", outcome_raw=raw[6],
                      source_fields=dict(**item, locator_basis=kind, fiscal_cells=[fiscal]))
        row.update(parser_name=name, parser_version="6", identifiers=[])
        records.append(row)
    if not records:
        raise LegacyIdentityUnavailable("No provisional identities")
    return ParsedBatch(records, dict(held_positions=held, candidate_quality_flags=[
        "physical_candidates_only", "incomplete_physical_coverage", "successor_review"],
        publication_approved=False, edition_verified=False))


def directory_clues(text):
    folded = _normal(text)
    return (re.search(r"prefettura.{0,60}parma", folded) is not None
            and re.search(r"telefon|centralino|interni", folded) is not None
            and len(re.findall(r"0521[ /.-]*\d{4,6}", folded)) >= 3
            and not re.search(r"ragione sociale|codice fiscale|partita iva|presentazione istanza|iscrizione|sezione [ivx]+\b", folded))


def telephone_review(raw):
    """Only the exact historical file, with affirmative document evidence."""
    import io
    import pdfplumber
    if len(raw) != 240301 or sha256(raw).hexdigest() != PARMA_DIRECTORY:
        return False
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if not 1 <= len(pdf.pages) <= 40:
            return False
        return directory_clues(" ".join(page.extract_text() or "" for page in pdf.pages))
