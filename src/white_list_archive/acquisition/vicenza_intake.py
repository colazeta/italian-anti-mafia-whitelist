"""Private, bounded row reconciliation for the Vicenza originals in #528/#531.

Only inspect_pair crosses the worker boundary. No edition, person, status
change, publication or binding is inferred from position or the capture date.
"""
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
import re
import warnings
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook

from . import new_authority_archive_probe as probe
from .trento_vicenza_review import PINS
from .worksheet_titles import _hint, _settings

_PINS = {role: (digest, size) for role, _, digest, size, _ in PINS["vicenza"][1]}

# Exact successor pair read back in coverage_census, 16 December 2026.
# Retain the previous pair for historical review; never mix editions.
_SUCCESSOR_PINS = {
    "listed": ("40f3f460e73bb8d3c9c2a97a3934e7160faa596552cf5ff4c72e9ee1ae1796f0", 67399),
    "applicant": ("c97b35ce27389ed435906766415b9101075ae0be5ad98ebca56c2227a3a47e74", 11197),
}
# The 18 December pair has independent discovery and series receipts.
_DEC18 = {
    "listed": ("1742e122f107470d29257734722175ad02aa6dc7b036e2dc4f432d3bac53ef89", 82187),
    "applicant": ("00c791dac8791a7b48c0aec05154f3bc23793d68f885dfc7c8ab54b6166a3916", 15143),
}
# Current pair observed 28 December; both exact originals were rehashed by the
# protected coverage census before admission to source-capture review.
# It has not yet been accepted as an edition or public-release candidate.
_DEC28 = {
    "listed": ("f30cb448c69fcb78c083230584136c28cb135fe74404703da3925d88b6bdf0f5", 67535),
    "applicant": ("20fa6c78c683dc39d89005c944e99e60cb7b579500cbb485cd7538c714c68327", 11314),
}
# Per-role, closed limits, independent of worksheet dimension metadata.
_LAYOUT = {"listed": (1242, 10, 3), "applicant": (92, 6, 2)}
_DEC18_LAYOUT = {"listed": (1243, 10, 3), "applicant": (93, 6, 2)}
# The exact 28 December applicant workbook has 97 physically encoded rows,
# six columns and two sheets (protected census 52313684191, shard 0). Its
# payload reaches the same coordinate, with no tail or coordinate conflicts.
# Retain a separate finite envelope, never a global limit change.
_DEC28_LAYOUT = {"listed": (1243, 10, 3), "applicant": (97, 6, 2)}
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_DATE_FIELDS = ("application_date", "listing_date", "expiry_date")
_MONTHS = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
           "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")
_CAPTION = re.compile(
    r"\b(?:aggiornat[oaie]\s+(?:al\b|all['’])|aggiornamento\s*(?:al\b|del\b|:)|"
    r"edizione\s*(?:del\b|:))\s*"
    r"(\d{1,2}(?:[/.-]\d{1,2}[/.-]|\s+[a-z]+\s+)\d{4})\b", re.I)
_EXTRA = {
    "name": r"(?:denominazione|ragione sociale)(?: (?:della |dell )?(?:impresa|ditta|societa|società|ragione sociale))?|ditta|azienda|denominazione sociale",
    "identifier": r"(?:c f|cf|cod fisc|codice fiscale|partita iva|p iva|piva)(?: (?:e |o )?(?:c f|cf|cod fisc|codice fiscale|partita iva|p iva|piva))?",
    "address": r"(?:comune|provincia|indirizzo)(?: (?:della )?sede legale)?|sede legale(?: e operativa| comune(?: e provincia)?| indirizzo)?",
    # Institutional headings also used in the published Biella and Prato schemas.
    # A secondary office is never substituted for the registered address.
    "secondary_office": r"sede secondaria(?: con rappresentanza(?: stabile)? in italia)?",
    "sector": (r"(?:sezion[ei]|settor[ei]|attivit[àa])(?: di (?:attivit[àa]|iscrizione))?"
               r"|(?:attivit[àa]|sezion[ei]|settor[ei]) per (?:cui|(?:la|il|le|i) qual[ei]) "
               r"(?:(?:è|e) richiesta|si richiede) l iscrizione(?: sezioni)?"),
    "application_date": r"data (?:di )?(?:(?:presentazione|ricezione|inoltro) (?:dell |della )?)?(?:domanda|richiesta|istanza)(?: (?:di |d )?iscrizione(?: (?:in |alla |nella )?white list)?)?",
    "listing_date": r"data (?:di? )?(?:prima )?iscrizione(?: in white list)?",
    "expiry_date": r"(?:data )?(?:di )?scadenza(?: (?:dell )?iscrizione)?|valida fino al",
    "status": r"stato(?: (?:della )?(?:pratica|domanda|richiesta|iscrizione))?|note|annotazioni|aggiornamento|rinnovo|aggiornamento in corso",
    "ordinal": r"(?:n|nr|numero)(?: (?:ord|ordine|d ordine|prog|progressivo))?|progressivo",
}
_TAX_HINT = re.compile(r"\b(?:fiscal[ei]|iva|piva|c f|cf|cod fisc|p i)\b")
_TAX_TOKEN = re.compile(r"\b(?:[0-9]{11}|[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}"
                        r"[A-Z][0-9LMNPQRSTUV]{3}[A-Z])\b", re.I)


@dataclass(frozen=True, repr=False)
class _PrivateRow:
    number: int
    values: tuple = field(repr=False)
    kind: str
    hidden: bool



# First paired captures, robot-state cbc60997. Read-only historical replay.
HISTORY = {
    ("2026-12-04", "listed"): (
        "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte.xlsx",
        "020d43bd-cd76-44db-8e34-a8d5e985f80c",
        "a1855d994e1ca2928a1cf585f1d3f337d31eb316f5fd2bc60c0cd2ae0195b9bd", 67572),
    ("2026-12-04", "applicant"): (
        "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_0.xlsx",
        "bcc80817-7348-4351-b605-3b86e3867778",
        "772b1093ad414f4e3bab2afca4cd9a8c85deb7279bf937b268ce56d005b07da7", 10931),
    ("2026-12-09", "listed"): (
        "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte_0.xlsx",
        "9e345050-57a5-45d4-b70c-42f1837028f6",
        "20fa5d69c4b6645f40ba814f1699ba4783291b9b5c06b59dbe683785a461a7cf", 67551),
    ("2026-12-09", "applicant"): (
        "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_1.xlsx",
        "298de937-0d4e-4c97-bef9-5a3668ed3004",
        "d828a0ba5bf28257253bdabe7f2026787d33dd69be4c8d04d941964588bff9de", 15116),
    ("2026-12-10", "listed"): (
        "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte_1.xlsx",
        "5978ef01-c397-44e1-999e-5dbd94c874d4",
        "f1caf73bdce4265d4a26ac007275a5f177a8c1fc6d147cdd9219e62c3df49831", 67564),
    ("2026-12-10", "applicant"): (
        "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_2.xlsx",
        "74518386-9e90-43ff-a76d-25073b716d01",
        "ba2118dbc7412abd2864917ad011576186108e1d6302156845b09d55d512b369", 11123),
    ("2026-12-14", "listed"): (
        "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte_2.xlsx",
        "5182e8d9-7a47-4ae1-b5fa-02c82045bfdf",
        "40f3f460e73bb8d3c9c2a97a3934e7160faa596552cf5ff4c72e9ee1ae1796f0", 67399),
    ("2026-12-14", "applicant"): (
        "https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_3.xlsx",
        "e09559af-74b1-4d2e-862f-68742d44100b",
        "c97b35ce27389ed435906766415b9101075ae0be5ad98ebca56c2227a3a47e74", 11197),
}


def _layout(raw, role, *, history=None):
    identity = (sha256(raw).hexdigest(), len(raw))
    if history is not None and identity != HISTORY[history, role][2:]:
        raise ValueError
    if history is not None or identity == _DEC28[role]:
        # Only the exact successor can use its measured extent, within its
        # independently verified finite envelope. The historical maxima and
        # sheet counts remain unchanged. No terminal-row exception is inherited.
        parts = probe.workbook_coordinate_diagnostic(raw)["xml_parts"]
        active = [p for p in parts if p["encoded_row_elements"] or p["encoded_cell_elements"]]
        maximum_height, maximum_width, expected_sheets = _DEC28_LAYOUT[role]
        if len(active) != 1 or len(parts) != expected_sheets:
            raise ValueError
        height = active[0]["greatest_encoded_row"]
        if history is not None and role == "applicant" and height == 1048576:
            # _physical still requires exactly one empty terminal row.
            height = active[0]["greatest_payload_marker_row"]
        width = active[0]["greatest_encoded_column"]
        if not (1 <= height <= maximum_height and 1 <= width <= maximum_width):
            raise ValueError
        return height, width, expected_sheets
    return (_DEC18_LAYOUT if identity == _DEC18[role] else _LAYOUT)[role]


def _physical(raw, role, *, history=None):
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if (len(members) > 150 or len(set(archive.namelist())) != len(members)
                or sum(m.file_size for m in members) > 8_000_000):
            raise ValueError
        relationships = Counter()
        for member in members:
            if member.flag_bits & 1:
                raise ValueError
            if _settings(member) or member.is_dir():
                continue
            if not member.filename.lower().endswith((".xml", ".rels")):
                raise ValueError
            content = archive.read(member)
            if b"\x00" in content or re.search(br"<!DOCTYPE|<!ENTITY", content, re.I):
                raise ValueError
            if member.filename.lower().endswith(".rels"):
                for rel in ET.fromstring(content):
                    if rel.get("TargetMode", "").casefold() == "external":
                        relationships["external"] += 1
                    elif rel.get("Type", "").endswith("/worksheet"):
                        relationships["worksheets"] += 1
                    elif rel.get("Type", "").endswith("/printerSettings"):
                        relationships["printer_settings"] += 1
                    elif member.filename.startswith("xl/worksheets/"):
                        relationships["other_sheet_relationships"] += 1
        height, width, sheets = _layout(raw, role, history=history)
        parts = probe.workbook_coordinate_diagnostic(raw)["xml_parts"]
        paths = [m.filename for m in members if re.fullmatch(r"xl/worksheets/sheet[0-9]+\.xml", m.filename)]
        active = [(p, d) for p, d in zip(paths, parts, strict=True)
                  if d["encoded_row_elements"] or d["encoded_cell_elements"]]
        if len(paths) != sheets or len(active) != 1 or relationships["worksheets"] != sheets:
            raise ValueError
        path, part = active[0]
        if any(d["noncell_feature_clues"] for d in parts if d is not part):
            raise ValueError
        bad = ("cells_without_coordinates", "rows_without_coordinates",
               "unlocated_cell_with_payload_marker", "cell_row_coordinate_conflicts",
               "cells_outside_row", "out_of_policy_cell_elements")
        tail = int(role == "applicant" and height == _LAYOUT[role][0]
                   and (sha256(raw).hexdigest(), len(raw)) != _DEC28[role])
        if history is not None:
            tail = int(role == "applicant" and part["greatest_encoded_row"] == 1048576)
        if (any(part[k] for k in bad) or part["out_of_policy_explicit_row_elements"] != tail
                or part["explicit_tail_rows_format_only"] != tail
                or not 1 <= part["greatest_payload_marker_row"] <= height
                or (tail and part["greatest_payload_marker_row"] != height)
                or (not tail and part["greatest_encoded_row"] != height)
                or part["greatest_encoded_column"] > width):
            raise ValueError
        part["relationships"] = dict(relationships)
        # Independently enumerate the actual OOXML rows and cells. No expansion
        # of sparse dimensions and no trust in worksheet.max_row or max_column.
        root = ET.fromstring(archive.read(path))
        rows = root.findall(f"./{_NS}sheetData/{_NS}row")
        numbers = [int(r.attrib["r"]) for r in rows]
        if (numbers != sorted(set(numbers)) or len(rows) != part["encoded_row_elements"]
                or (tail and numbers[-1] != 1048576)):
            raise ValueError
        markers, populated, hidden = set(), set(), set()
        cell_count = 0
        for n, row in zip(numbers, rows, strict=True):
            if n == 1048576 and tail and not len(row) and not (row.text or "").strip():
                continue
            if not 1 <= n <= height:
                raise ValueError
            if row.get("hidden") in ("true", "1"):
                hidden.add(n)
            previous = 0
            for cell in row.findall(_NS + "c"):
                r, c = probe._coordinate_numbers(cell.attrib["r"])
                if r != n or not previous < c <= width:
                    raise ValueError
                previous = c
                cell_count += 1
                children = set()
                for item in cell:
                    if item.tag in {_NS+"v", _NS+"is", _NS+"f"}:
                        if item.tag in children:
                            raise ValueError
                        children.add(item.tag)
                        markers.add((n, c))
                        if item.tag == _NS+"f" or any(item.itertext()):
                            populated.add((n, c))
                if _NS+"is" in children and len(children) > 1:
                    raise ValueError
        if (cell_count != part["encoded_cell_elements"]
                or len(markers) != part["encoded_cells_with_payload_marker"]):
            raise ValueError
        merged = set()
        for node in root.findall(f"./{_NS}mergeCells/{_NS}mergeCell"):
            start, end = [probe._coordinate_numbers(ref) for ref in node.attrib["ref"].split(":")]
            if start[0] > end[0] or start[1] > end[1]:
                raise ValueError
            # Only intersecting rows matter here. The XML pass independently
            # counts ranges beyond the physical extent, without expanding them.
            if start[1] <= width:
                merged.update(range(start[0], min(height, end[0]) + 1))
    return path, paths, part, markers, populated, hidden, merged


def _token(value):
    return re.sub(r"[\W_]+", " ", value.casefold()).strip() if isinstance(value, str) else ""


def _headers(values):
    result = probe._header_role_columns(values)
    for i, v in enumerate(values):
        if not isinstance(v, str) or v.startswith("=") or len(v) > 200:
            continue
        token = _token(v)
        for key, pattern in _EXTRA.items():
            if re.fullmatch(pattern, token) and i not in result.get(key, ()):
                result.setdefault(key, []).append(i)
    return result


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        token = value.strip()
        parts = token.casefold().split()
        if len(parts) == 3 and parts[1] in _MONTHS:
            token = f"{parts[0]}/{_MONTHS.index(parts[1])+1}/{parts[2]}"
        for fmt in ("%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(token, fmt).date()
            except ValueError:
                continue
    return None


def _shape(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 10**10 <= value < 10**11 and int(value) == value:
            return "eleven_digit_numeric_shape"
        return "numeric"
    if isinstance(value, str) and re.fullmatch(r"\s*[0-9./-]{8,10}\s*", value) and _date(value):
        return "date_text"
    return probe.cell_shape(value)


def _status(value):
    if not isinstance(value, str):
        return "other"
    token = " ".join(value.casefold().split())
    if re.fullmatch(r"(?:in (?:fase di |corso di )?)?(?:aggiornamento|rinnovo)(?: in corso)?", token):
        return "renewal_or_update"
    if token in {"in istruttoria", "in attesa", "richiedente"}:
        return "pending"
    if token in {"iscritta", "iscritto"}:
        return "listed"
    return "other"


_CLUES = {
    "tax": _TAX_HINT,
    "activity": re.compile(r"\b(?:sez|settor[ei]|sezion[ei]|attivit[àa])\b"),
    "address": re.compile(r"\b(?:sede|prov|provincia|indirizzo|comune|rappresentanza|località)\b"),
    "number": re.compile(r"\b(?:ord|ordine|prog|progressivo|numero|nr)\b"),
    "protocol": re.compile(r"\b(?:prot|protocollo)\b"),
    "date": re.compile(r"\b(?:data|scadenza|fino|decorrenza|validità)\b"),
    "status": re.compile(r"\b(?:stato|esito|aggiornamento|istruttoria|rinnovo)\b"),
}


def _unbound_review(private, head, bound):
    """Report unknown headings and shapes without binding by order or resemblance."""
    result = Counter()
    rows = [r for r in private if r.number > head.number
            and r.kind in {"record_candidate", "unresolved_multi"}]
    for i, label in enumerate(head.values):
        if i in bound or _shape(label) == "blank":
            continue
        clue = next((name for name, pattern in _CLUES.items()
                     if pattern.search(_token(label))), "other")
        result["unbound_" + clue + "_hint"] += 1
        values = [r.values[i] for r in rows if i < len(r.values) and _shape(r.values[i]) != "blank"]
        if not values:
            shape = "empty"
        elif any(_TAX_TOKEN.search(str(v)) for v in values):
            shape = "identifier"
        elif all(_date(v) for v in values):
            shape = "calendar"
        elif all(re.fullmatch(r"[A-Za-z]{2}", str(v).strip()) for v in values):
            shape = "alpha_pair"
        elif all(re.fullmatch(r"[0-9]+", str(v).strip()) for v in values):
            shape = ("sequence" if len(values) == len(rows) and all(
                str(v).strip() == str(n) for n, v in enumerate(values, 1)) else "numeric")
        else:
            shape = "other"
        result["unbound_" + shape] += 1
    return dict(result)


def _review_rows(private, role, merged, unsafe):
    """Reconcile the header, one-cell residuals and no-ID observations separately.

    An unrecognised heading does not establish that identifiers are absent.
    No inferred tax number, inferred date, row collapse or entity matching.
    """
    header = dict.fromkeys(("headers exact_repeats conflicting_repeats name identifier identifier_hint "
                            "address application_date sector ordinal status unknown_columns "
                            "unlabelled_populated_columns").split(), 0)
    singles = dict.fromkeys(("before_header after_header between_headers trailing merged name identifier "
                             "address date sector status ordinal unknown title_hint section_hint "
                             "number_only identifier_shape").split(), 0)
    applications = dict.fromkeys(("no_identifier_column empty_identifier_cell rows_with_name rows_with_address "
                                  "rows_with_application_date rows_with_unbound_date rows_with_identifier_shape "
                                  "unknown_columns_with_values unsafe_rows dated_candidates address_candidates "
                                  "unresolved_without_identifier repeated_candidate_rows").split(), 0)
    heads = [r for r in private if r.kind == "header"]
    header["headers"] = len(heads)
    first = heads[0].number if heads else len(private)+1
    last = heads[-1].number if heads else first
    last_multi = max((row.number for row in private if row.kind in
                      {"record_candidate", "unresolved_multi", "header"}), default=0)
    columns = _headers(heads[0].values) if heads else {}
    labelled = set()
    bound = {col: key for key, indices in columns.items() for col in indices}
    for i, head in enumerate(heads):
        labels = _headers(head.values)
        if i:
            same = tuple(map(_token, head.values)) == tuple(map(_token, heads[0].values))
            header["exact_repeats" if same else "conflicting_repeats"] += 1
        for key, indices in labels.items():
            if key in header:
                header[key] += len(indices)
        for col, value in enumerate(head.values):
            if _shape(value) != "blank":
                labelled.add(col)
                header["identifier_hint"] += int(bool(_TAX_HINT.search(_token(value))))
                if not any(col in indices for indices in labels.values()):
                    header["unknown_columns"] += 1

    candidates = Counter()
    unknown_populated = {i for row in private if row.number > first and row.kind in
                         {"record_candidate", "unresolved_multi"} for i, v in enumerate(row.values)
                         if i not in labelled and _shape(v) != "blank"}
    header["unlabelled_populated_columns"] = len(unknown_populated)
    stable = bool(heads and not header["conflicting_repeats"] and
                  not any(h.hidden or h.number in unsafe for h in heads))
    no_id = (stable and not header["identifier_hint"] and not header["identifier"]
             and not header["unknown_columns"] and not unknown_populated
             and len(bound) == sum(map(len, columns.values())))
    extra = _unbound_review(private, heads[0], bound) if stable else {}
    extra.update(secondary_office_columns=len(columns.get("secondary_office", ())),
                 listing_date_columns=len(columns.get("listing_date", ())),
                 expiry_date_columns=len(columns.get("expiry_date", ())))
    for idx, row in enumerate(private):
        cells = {i: v for i, v in enumerate(row.values) if _shape(v) != "blank"}
        if len(cells) == 1:
            col, value = next(iter(cells.items()))
            position = ("before_header" if row.number < first else
                        "between_headers" if row.number < last else
                        "trailing" if row.number > last_multi else "after_header")
            singles[position] += 1
            singles["merged"] += int(row.number in merged)
            field_name = bound.get(col) if stable and row.number > first else None
            tag = "date" if field_name in _DATE_FIELDS else field_name
            singles[tag if tag in singles else "unknown"] += 1
            singles["title_hint"] += int(_caption_role(value) == role)
            singles["section_hint"] += int(bool(re.match(r"^(?:sezione|settore)\b", _token(value))))
            singles["number_only"] += int(bool(re.fullmatch(r"[0-9]+", str(value).strip())))
            singles["identifier_shape"] += int(bool(_TAX_TOKEN.search(str(value))))
        if (role != "applicant" or row.kind != "unresolved_multi" or row.number <= first
                or any(i in cells for i in columns.get("identifier", ()))):
            continue
        if "identifier" in columns:
            applications["empty_identifier_cell"] += 1
        elif no_id:
            applications["no_identifier_column"] += 1
        unknown = set(cells) - set(bound)
        applications["unknown_columns_with_values"] += int(bool(unknown))
        date_values = [v for i, v in cells.items() if bound.get(i) == "application_date"]
        valid_date = len(date_values) == 1 and _date(date_values[0]) is not None
        applications["rows_with_application_date"] += int(valid_date)
        unbound_date = any(_date(v) for i, v in cells.items() if bound.get(i) not in _DATE_FIELDS)
        applications["rows_with_unbound_date"] += int(unbound_date)
        tax_shape = any(_TAX_TOKEN.search(str(v)) for v in cells.values())
        applications["rows_with_identifier_shape"] += int(tax_shape)

        def has_text(index):
            value = cells.get(index)
            return (isinstance(value, str) and any(c.isalpha() for c in value)
                    and not value.strip().startswith(("=", "#")) and not _date(value)
                    and not re.fullmatch(r"(?:totale|subtotale|n d|nd|non disponibile|omissis|nessun[ao]?)",
                                         _token(value)))

        name = len(columns.get("name", [])) == 1 and has_text(columns["name"][0])
        address = any(has_text(i) and _token(heads[0].values[i]) != "provincia"
                      for i in columns.get("address", ()))
        applications["rows_with_name"] += int(name)
        applications["rows_with_address"] += int(address)
        bad = (row.hidden or row.number in unsafe or row.number in merged or unbound_date or tax_shape
               or any(_shape(v) == "formula" for v in cells.values())
               or any(i in cells and not re.fullmatch(r"[0-9]+", str(cells[i]).strip())
                      for i in columns.get("ordinal", ()))
               or any(_status(cells.get(i)) == "listed" for i in columns.get("status", ())))
        applications["unsafe_rows"] += int(bad)
        eligible = (no_id and name and not bad and not unknown
                    and len(columns.get("application_date", [])) <= 1
                    and not {"listing_date", "expiry_date"} & set(columns)
                    and (valid_date or ("application_date" not in columns and address)))
        if not eligible:
            applications["unresolved_without_identifier"] += 1
            continue
        # A document occurrence, never an entity. Exact repetitions stay distinct.
        private[idx] = replace(row, kind="application_without_identifier_candidate")
        applications["dated_candidates" if valid_date else "address_candidates"] += 1
        candidates[row.values] += 1
    applications["repeated_candidate_rows"] = sum(n-1 for n in candidates.values())
    if (sum(candidates.values()) != applications["dated_candidates"] + applications["address_candidates"]
            or sum(singles[k] for k in ("before_header", "between_headers", "after_header", "trailing"))
            != sum(r.kind in {"caption_candidate", "unresolved_single"} for r in private)):
        raise ValueError
    return {"header_review": header, "single_review": singles, "vicenza_review": extra,
            **({"applicant_review": applications} if role == "applicant" else {})}


def _caption_role(value):
    """Distinguish a titled list of applicants from guidance on how to apply."""
    hint = _hint(value)
    if (hint is not None or not isinstance(value, str) or len(value) > 1024
            or value.strip().startswith("=") or re.search(r"\.(?:xlsx?|pdf|docx?)\b", value, re.I)):
        return hint
    token = _token(value)
    if (re.match(r"^elenco (?:delle )?(?:imprese|ditte) che hanno (?:presentato "
                 r"(?:l |la )?(?:domanda|istanza|richiesta) di iscrizione|"
                 r"richiesto (?:l |la )?iscrizione)\b", token)
            and not re.search(r"\biscritt[ei]\b", token)):
        return "applicant"
    return None


def _census(rows, hidden, role, merged=frozenset(), unsafe=frozenset(), *, expected_height=None):
    private, identifiers, captions = [], Counter(), set()
    shape_counts = [Counter() for _ in range(_LAYOUT[role][1])]
    counts, dates, statuses, hints = Counter(), Counter(), Counter(), Counter()
    signals, singles, header_signals = Counter(), Counter(), Counter()
    id_shapes = {"eleven_digit_numeric_shape", "eleven_digit_shape",
                 "sixteen_character_shape_privacy_review"}
    bindings = None
    for n, values in enumerate(rows, 1):
        shapes = tuple(map(_shape, values))
        populated = [i for i, shape in enumerate(shapes) if shape != "blank"]
        for col, shape in enumerate(shapes):
            shape_counts[col][shape] += 1
        headings = _headers(values)
        if len(populated) == 1:
            singles[shapes[populated[0]]] += 1
        if len(populated) >= 2:
            signals["multi_cell"] += 1
            signals["with_identifier_shape"] += int(bool(set(shapes) & id_shapes))
            signals["with_date_shape"] += int(bool(set(shapes) & {"date_typed_cell", "date_text"}))
            signals["with_update_marker"] += int(any(
                _status(values[i]) == "renewal_or_update" for i in populated))
        if headings:
            header_signals["+".join(sorted(headings))] += 1
        if not populated:
            kind = "blank"
        elif len(headings) >= 2 and ("name" in headings or "identifier" in headings):
            kind = "header"
            if bindings is None:
                bindings = headings
            elif bindings != headings:
                counts["conflicting_headers"] += 1
                bindings = {}  # never reuse an obsolete mapping
        elif bindings is None and len(populated) == 1:
            value = values[populated[0]]
            hint = _caption_role(value)
            counts["title_role_matches"] += int(hint == role)
            matches = (_CAPTION.findall(value) if isinstance(value, str)
                       and len(value) <= 1024 and not value.startswith("=") else [])
            counts["title_update_labels"] += len(matches)
            if matches and (n in unsafe or n in hidden or str(value).strip().startswith("=")):
                counts["invalid_caption_dates"] += 1
            for candidate in matches:
                if parsed := _date(candidate):
                    captions.add(parsed)
                    if hint == role:
                        counts["role_bound_caption_dates"] += 1
                else:
                    counts["invalid_caption_dates"] += 1
            if hint in {"applicant", "listed", "ambiguous_combined"}:
                hints[hint] += 1
            kind = "caption_candidate" if hint or matches else "unresolved_single"
        elif len(populated) == 1:
            kind = "unresolved_single"
        elif not bindings:
            kind = "unresolved_multi"
        else:
            fields = {k: [values[i] for i in cols if i in populated] for k, cols in bindings.items()}
            names, ids = fields.get("name", []), fields.get("identifier", [])
            kind = "record_candidate" if len(names) == 1 and ids else "unresolved_multi"
            if len(names) != 1:
                counts["missing_or_ambiguous_name"] += 1
            if not ids:
                counts["missing_identifier"] += 1
            if len(ids) > 1:
                counts["multiple_identifiers"] += 1
            if not fields.get("sector"):
                counts["no_bound_sector_value"] += 1
            if not fields.get("status"):
                counts["no_bound_status_value"] += 1
            if role == "listed" and "listing_date" not in fields:
                counts["no_bound_listing_date_column"] += 1
            if role == "applicant" and "application_date" not in fields:
                counts["no_bound_application_date_column"] += 1
            for ident in ids:
                shape = _shape(ident)
                counts["identifier_" + shape] += 1
                if shape in {"eleven_digit_shape", "sixteen_character_shape_privacy_review"}:
                    identifiers[ident.strip().upper()] += 1
            valid = {}
            for key in _DATE_FIELDS:
                if key not in fields:
                    continue
                entries = fields[key]
                if not entries:
                    dates[key + "_missing"] += 1
                elif len(entries) != 1:
                    dates[key + "_ambiguous"] += 1
                elif (d := _date(entries[0])) is not None:
                    valid[key] = d
                    dates[key + "_valid"] += 1
                else:
                    dates[key + "_unparsed"] += 1
                    statuses[_status(entries[0]) + "_in_date_field"] += 1
            ordered = [valid[k] for k in _DATE_FIELDS if k in valid]
            if ordered != sorted(ordered):
                dates["out_of_order"] += 1
            for value in fields.get("status", []):
                statuses[_status(value)] += 1
        private.append(_PrivateRow(n, values, kind, n in hidden))
    reviews = _review_rows(private, role, merged, unsafe)
    reviews["vicenza_review"].update(
        invalid_dates=sum(dates[k + "_unparsed"] + dates[k + "_ambiguous"] for k in _DATE_FIELDS),
        missing_dates=sum(dates[k + "_missing"] for k in _DATE_FIELDS),
        inverted_dates=dates["out_of_order"], title_role_matches=counts["title_role_matches"],
        title_update_labels=counts["title_update_labels"],
        title_date_conflicts=counts["invalid_caption_dates"] + int(len(captions) > 1),
    )
    partition = Counter(row.kind for row in private)
    summary = {
        **reviews,
        "row_partition": dict(partition), "physical_rows": len(private),
        "header_role_signals": dict(header_signals),
        "multicell_signals": dict(signals), "single_cell_shapes": dict(singles),
        "unresolved_rows": partition["unresolved_multi"] + partition["unresolved_single"],
        "identifier_shape_rows_without_candidate": sum(
            row.kind != "record_candidate" and any(_shape(v) in id_shapes for v in row.values)
            for row in private),
        "header_columns": {k: [i+1 for i in v] for k, v in sorted((bindings or {}).items())},
        "column_shapes": [dict(c) for c in shape_counts],
        "field_counts": dict(counts), "dates": dict(dates), "statuses": dict(statuses),
        "caption_role_hints": dict(hints), "distinct_caption_date_candidates": len(captions),
        "caption_role_conflicts": sum(count for key, count in hints.items() if key != role),
        "caption_date_candidate": (next(iter(captions)).isoformat() if len(captions) == 1
                                   and counts["role_bound_caption_dates"] and len(hints) == 1
                                   and not counts["invalid_caption_dates"] else None),
        "duplicate_identifier_occurrences": sum(v-1 for v in identifiers.values()),
        "hidden_rows": len(hidden), "row_partition_reconciled": sum(partition.values()) == (expected_height or _LAYOUT[role][0]),
    }
    return summary, private, identifiers, captions


def _read(raw, role, *, history=None):
    path, paths, part, markers, populated, hidden, merged = _physical(raw, role, history=history)
    height, width, _ = _layout(raw, role, history=history)
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        by_path = {ws._worksheet_path: ws for ws in book.worksheets}
        if len(book.worksheets) != len(paths) or set(by_path) != set(paths):
            raise ValueError
        ws = by_path[path]
        matrix, seen, unsafe = [], set(), set()
        kinds = Counter()
        for n, row in enumerate(ws.iter_rows(min_row=1, max_row=height, min_col=1, max_col=width), 1):
            if len(row) != width:
                raise ValueError
            for c, cell in enumerate(row, 1):
                if cell.value is not None:
                    if (cell.row, cell.column) != (n, c) or (n, c) not in markers:
                        raise ValueError
                    seen.add((n, c))
                    if cell.data_type in {"f", "e"}:
                        unsafe.add(n)
                        kinds["formula" if cell.data_type == "f" else "error"] += 1
            matrix.append(tuple(cell.value for cell in row))
        if len(matrix) != height or not populated.issubset(seen):
            raise ValueError
        summary, private, identifiers, captions = _census(matrix, hidden, role, merged, unsafe, expected_height=height)
        summary.update({
            "xml_reconciled": True, "empty_worksheets": len(paths)-1,
            "active_sheet_visible": ws.sheet_state == "visible",
            "physical_columns": width,
            "implicit_blank_rows": height - part["encoded_row_elements"] + part["explicit_tail_rows_format_only"],
            "decoded_cells": len(seen), "empty_payload_markers": len(markers-seen),
            "effective_cells": sum(v for col in summary["column_shapes"] for k, v in col.items() if k != "blank"),
            "formula_cells": kinds["formula"], "error_cells": kinds["error"],
            **{k: part[k] for k in ("declared_rows", "declared_columns", "encoded_row_elements",
                                   "encoded_cell_elements", "explicit_tail_rows_format_only",
                                   "encoded_cells_with_payload_marker", "greatest_payload_marker_row",
                                   "greatest_payload_marker_column", "noncell_feature_clues",
                                   "merge_range_review", "relationships")},
        })
        return summary, private, identifiers, captions
    finally:
        book.close()


def inspect_pair(originals: dict[str, bytes]) -> dict:
    """Aggregate only. Both role-specific byte identities precede interpretation."""
    result = {"pair_reconciled": False, "source_edition_approved": False,
              "privacy_approved": False, "publication_approved": False,
              "logical_record_census_approved": False, "status": "unverified"}
    if not isinstance(originals, dict) or set(originals) != set(_PINS):
        return {**result, "failure": "pair_shape"}
    if any(not isinstance(raw, bytes) for raw in originals.values()):
        return {**result, "failure": "original_identity"}
    pair = {role: (sha256(raw).hexdigest(), len(raw)) for role, raw in originals.items()}
    if pair not in (_PINS, _SUCCESSOR_PINS, _DEC18, _DEC28):
        return {**result, "failure": "original_identity"}
    identities = {}
    for role in _PINS:
        try:
            # Even library warnings can contain a cell value or locator.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                result[role], _, identities[role], _ = _read(originals[role], role)
        except Exception:
            result[role] = {"failure": "bounded_read_failed"}
            if pair in (_DEC18, _DEC28):
                # The exact new pair may have a different layout. Report the
                # physical envelope for review without changing the old bounds.
                try:
                    from .worksheet_titles import coordinate_counts
                    parts = coordinate_counts(originals[role])
                    active = [p for p in parts if p["encoded_row_elements"] or p["encoded_cell_elements"]]
                    if len(active) == 1:
                        result[role]["geometry"] = dict(active[0], xml_sheets=len(parts))
                except Exception:
                    pass
    if pair in (_DEC18, _DEC28) and any("geometry" in result[r] for r in _PINS):
        result["status"] = "partial"
    if len(identities) == 2:
        result["status"] = "diagnostic_only"
        result["pair_reconciled"] = all(result[r]["row_partition_reconciled"] for r in _PINS)
        result["cross_role_identifier_overlap"] = len(set(identities["listed"]) & set(identities["applicant"]))
        result["one_common_caption_date"] = bool(
            result["listed"]["caption_date_candidate"]
            and result["listed"]["caption_date_candidate"] == result["applicant"]["caption_date_candidate"])
    return result
