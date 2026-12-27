"""Private, bounded Oristano intake. Public return values are closed aggregate counts.

One observation is a source row within an explicit population, never an entity.
Preserve repeated section occurrences and the entire raw identifier cell.
An unlabelled layout, missing status or unresolved identifier cannot be repaired
by borrowing another worksheet's field, even when the visible names coincide.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from . import oristano_ods_preflight as ods
from .dec03_landing_review import MAX_HTML, _Anchors, _population_label
from .dec04_chieti_oristano_review import _OristanoParagraphDates

ROLES = ("listed", "applicant")
SECTIONS = "I II III IV V VI VII VIII IX X".split()
SECTION = re.compile(r"^(?:SEZ(?:IONE|\.)|CATEGORIA)\s*[-:.]?\s*(X|IX|IV|V?I{1,3}|VI{0,3}|10|[1-9])(?=$|[\s\-–:.)])", re.I)
MONTHS = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
DAY = re.compile(r"(?<!\d)(?:(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})|"
                 r"(\d{4})-(\d{2})-(\d{2})|(\d{1,2})\s+(" + "|".join(MONTHS)
                 + r")\s+(\d{4}))(?!\w)", re.I)
CUE = re.compile(r"\b(?:aggiornat[oaie]|aggiornamento|situazione|elenco|iscritt[ei]|"
                 r"richiedent[ie](?:\s+(?:l['’]\s*)?iscrizion[ei])?|(?:alle|nelle|in) white[- ]list|"
                 r"white[- ]list)\s+(?:al|alla data del)\s+", re.I)
LIMIT = 1500
OFFICE, TABLE, TEXT = ods.OFFICE, ods.TABLE, ods.TEXT


def _date(value):
    match = DAY.fullmatch(value.strip())
    if not match:
        return None
    d, m, y, year, month, day, nd, month_name, ny = match.groups()
    try:
        number = MONTHS.index(month_name.casefold()) + 1 if month_name else int(m or month)
        return date(int(y or year or ny), number, int(d or day or nd)).isoformat()
    except ValueError:
        return None


def _date_signal(label):
    """Only immediate labelled dates. Multiple dates cannot certify an edition."""
    cues = list(CUE.finditer(label))
    matches = list(DAY.finditer(label))
    if not cues:
        return "absent"
    if len(matches) != 1 or len(cues) != 1 or matches[0].start() != cues[0].end():
        return "inconclusive"
    return "matched" if _date(matches[0][0]) == ods.SUCCESSOR_DATE_CLUE else "conflict"


def inspect_landing(raw, population):
    """Caller must validate the pinned page digest, URL and receipt before calling."""
    if population not in ROLES or not isinstance(raw, bytes) or len(raw) > MAX_HTML:
        raise ValueError("Invalid Oristano landing input")
    suffix = "iscritte" if population == "listed" else "richiedenti-iscrizione"
    base = "https://prefettura.interno.gov.it/it/prefetture/oristano/white-list-elenco-imprese-" + suffix
    url = ods.SUCCESSOR_PINS[population][0]
    anchors, notice = _Anchors(base, [url]), _OristanoParagraphDates()
    for parser in (anchors, notice):
        parser.feed(raw.decode("utf-8"))
        parser.close()
    if anchors.current is not None:
        raise ValueError("Unclosed source anchor")
    labels = anchors.labels[url]
    dates = Counter()
    for label in labels:
        if _population_label(label) != population or re.search(r"\.ods\b", label):
            dates["unbound"] += 1
        else:
            dates[_date_signal(label)] += 1
    paragraphs = Counter(_date_signal(t) for t in notice.paragraphs if _population_label(t) == population)
    conflicts = sum(t["inconclusive"] + t["conflict"] for t in (dates, paragraphs))
    return dict(exact_attachment_links=len(labels), unbound_labels=dates["unbound"],
                exact_label_date_matches=dates["matched"], notice_date_matches=paragraphs["matched"],
                conflicting_or_inconclusive_dates=conflicts,
                dec09_anchor_corroborated=len(labels) == dates["matched"] == 1 and not conflicts,
                dec09_notice_and_anchor_agree=len(labels) == dates["matched"] == 1
                and paragraphs["matched"] > 0 and not conflicts, date_approved=False)


@dataclass(frozen=True, repr=False)
class _Cell:
    text: str
    iso: str
    usable: bool
    merged: bool
    formula: bool
    repeated: bool
    covered: bool


@dataclass(frozen=True, repr=False)
class _Slot:
    # Private locator in the expanded grid, including blank runs before the row.
    sheet: int
    row: int
    cells: dict
    def plain(self):
        return {k:c.text for k,c in self.cells.items() if c.usable and c.text}


@dataclass(frozen=True, repr=False)
class _Observation:
    population: str
    slot: _Slot
    header_bound: bool
    name: str
    raw_identifier: str
    section: str | None
    dates: dict
    status: str


@dataclass(repr=False)
class _Workbook:
    records: list
    held: list
    counts: Counter
    sheets: list
    sections: Counter
    context: list


def _text(cell):
    """Respect explicit ODF whitespace and skip annotations."""
    def tokens(node):
        yield node.text or ""
        for part in node:
            if part.tag == TEXT+"s":
                count = int(part.get(TEXT+"c", "1"))
                if not 1 <= count <= 4096:
                    raise ValueError("Unsafe space count")
                yield " "
            elif part.tag in (TEXT+"line-break", TEXT+"tab"):
                yield " "
            else:
                yield from tokens(part)
            yield part.tail or ""
    return " ".join(" ".join("".join(tokens(p)) for p in cell.findall(TEXT+"p")).split())


def _slots(sheet, index):
    slots, pos = [], 0
    for row in ods._rows(sheet):
        times = ods._repeat(row, "number-rows-repeated", ods.MAX_ROWS)
        pos += times
        cols, cells = 0, {}
        for element in row:
            if element.tag not in (TABLE+"table-cell", TABLE+"covered-table-cell"):
                continue
            n = ods._repeat(element, "number-columns-repeated", ods.MAX_COLS)
            col = cols + 1
            cols += n
            literal = _text(element)
            formula = TABLE+"formula" in element.attrib
            if not (literal or formula or any(element.get(a, "").strip() for a in ods.VALUE_ATTRS)):
                continue
            merged = any(ods._repeat(element, "number-"+dim+"-spanned", bound) > 1
                         for dim,bound in (("columns",ods.MAX_COLS), ("rows",ods.MAX_ROWS)))
            covered = element.tag == TABLE+"covered-table-cell"
            if cols > ods.REFERENCE_COLUMN_LIMIT:
                raise ValueError("Unreviewed occupied columns")
            usable = n == 1 and not (merged or formula or covered)
            cells[col] = _Cell(literal, element.get(OFFICE+"date-value", ""),
                               usable, merged, formula, n != 1, covered)
        if cells:
            if times != 1 or len(slots) >= LIMIT:
                raise ValueError("Nonempty repetition or row bound")
            slots.append(_Slot(index, pos, cells))
    return slots


def _section(label):
    match = SECTION.match(label.strip())
    if not match:
        return None
    code = match[1].upper()
    return SECTIONS[int(code)-1] if code.isdigit() else code


def _header(slot):
    fields = defaultdict(list)
    for col, value in slot.plain().items():
        key = ods._header_key(value)
        if key in ods.NAME_HEADERS:
            fields["name"].append(col)
        elif key in ods.ID_HEADERS:
            fields["id"].append(col)
        elif re.search(r"\b(?:scadenz[ae]|fine validit[aà])\b", key):
            fields["expiry"].append(col)
        elif re.search(r"\b(?:data|decorrenza)\b", key):
            if re.search(r"\b(?:richiesta|istanza|domanda|presentazione|ricevimento)\b", key):
                fields["application"].append(col)
            elif re.search(r"\biscrizion[ei]\b", key):
                fields["listing"].append(col)
        elif re.search(r"\b(?:stato|esito)\b", key):
            fields["status"].append(col)
        elif key in {"note", "annotazioni"}:
            fields["note"].append(col)
    if len(fields["name"]) == len(fields["id"]) == 1:
        return {k:v[0] for k,v in fields.items() if len(v) == 1}
    return None


def _heading(slot):
    if len(slot.cells) != 1:
        return ""
    cell = next(iter(slot.cells.values()))
    if cell.formula or cell.repeated or cell.covered:
        return ""
    return cell.text


def _status(value):
    """No administrative outcome can be derived from an absent or novel value."""
    label = ods._header_key(value)
    if label in {"iscritta","iscritto","iscrizione"}:
        return "listed"
    if label in {"in istruttoria","in attesa di iscrizione","pendente","richiesta di iscrizione"}:
        return "pending"
    if re.fullmatch(r"(?:rinnovo|aggiornamento|rinnovo o aggiornamento) in corso", label):
        return "renewal_in_progress"
    return "unclassified" if value else "not_stated"


def _dates(slot, layout, counts):
    result = {}
    for kind in ("listing", "expiry", "application"):
        col = layout.get(kind)
        if not col:
            continue
        cell = slot.cells.get(col)
        if not cell:
            counts[kind+"_blank"] += 1
            continue
        shown = _date(cell.text) if cell.text else None
        stored = _date(cell.iso) if cell.iso else None
        if not cell.usable or (cell.iso and not stored) or (cell.text and not shown):
            counts[kind+"_unresolved"] += 1
        elif shown and stored and shown != stored:
            counts[kind+"_conflict"] += 1
        elif shown or stored:
            result[kind] = shown or stored
            counts[kind+"_read"] += 1
            if kind != "expiry" and result[kind] > ods.SUCCESSOR_DATE_CLUE:
                counts[kind+"_after_candidate_day"] += 1
        else:
            counts[kind+"_unresolved"] += 1
    if "listing" in result and "expiry" in result and result["listing"] > result["expiry"]:
        counts["expiry_before_listing"] += 1
    return result


def _identity(identifier, counts):
    text = identifier.upper()
    if not text:
        counts["identifier_absent_or_nonliteral"] += 1
    elif ods.LITERAL_ID_SHAPE.fullmatch(text):
        counts["numeric_shape" if text.isdigit() else "personal_shape"] += 1
    elif clues := ods._multi_identifier_clues(text):
        counts["multiple_identifier_tokens"] += 1
        counts.update(clues)
    elif ods.IDENTIFIER_TOKEN.search(text):
        counts["one_embedded_identifier"] += 1
    else:
        counts["identifier_unresolved"] += 1


def _sheets(raw, role):
    # Reuse the package, exact part, XML, sheet, repeat and grid bounds of #522.
    physical = ods.profile_ods(raw, population=role, candidate_date=ods.SUCCESSOR_DATE_CLUE,
                               legacy_exception=False)
    with ZipFile(BytesIO(raw)) as z:
        doc = ET.fromstring(ods._entry(z, "content.xml", ods.MAX_CONTENT).decode("utf-8-sig"))
    sheets = doc.findall(f"./{OFFICE}body/{OFFICE}spreadsheet/{TABLE}table")
    groups = []
    for i, (sheet, ref) in enumerate(zip(sheets, physical["sheet_profiles"], strict=True)):
        rows = _slots(sheet, i+1)
        if len(rows) != ref["nonempty_row_slots"]:
            raise ValueError("Nonempty denominator mismatch")
        headers = [(idx, layout) for idx, row in enumerate(rows) if (layout := _header(row))]
        groups.append((rows, headers, _section(sheet.get(TABLE+"name", ""))))
    return groups


def _read_book(raw, role):
    groups = _sheets(raw, role)
    # Only the locations of the identity columns may be compared across worksheets.
    # An exception sheet never inherits dates, outcomes or an administrative status.
    votes = Counter()
    for _, headers, _ in groups:
        if len(headers) == 1 and headers[0][0] < ods.LEADING_NONEMPTY_ROWS:
            layout = headers[0][1]
            votes[layout["name"], layout["id"]] += 1
    peer = None
    if len(votes) == 1 and sum(votes.values()) >= 2:
        name, ident = next(iter(votes))
        peer = {"name":name, "id":ident}
    book = _Workbook([], [], Counter(), [], Counter(), [])
    counts = book.counts
    counts.update(identity_layouts=len(votes), labelled_peer_sheets=sum(votes.values()))
    for rows, headers, sheet_code in groups:
        stats = Counter(nonempty=len(rows), header_rows=len(headers))
        counts["nonempty"] += len(rows)
        counts["formula_cells"] += sum(c.formula for row in rows for c in row.cells.values())
        counts["repeated_cells"] += sum(c.repeated for row in rows for c in row.cells.values())
        header_map = dict(headers)
        first = headers[0][0] if headers else None
        current = None
        explicit = None
        if not headers:
            counts["headerless_sheets"] += 1
        for offset, row in enumerate(rows):
            plain = row.plain()
            heading = _heading(row)
            before = first is not None and offset < first
            if offset in header_map:
                current = header_map[offset]
                for field in ("listing", "application", "expiry", "status", "note"):
                    counts["headers_with_"+field] += int(field in current)
                continue
            if heading and _section(heading) and not ods.IDENTIFIER_TOKEN.search(heading.upper()):
                if before or (len(heading) <= 180 and next(iter(row.cells.values())).merged):
                    explicit = _section(heading)
                    stats["section_headings"] += 1
                    continue
            if before and first < ods.LEADING_NONEMPTY_ROWS:
                # A nonempty identity-like pair before a header is an exception.
                ref = header_map[first]
                if not (plain.get(ref["name"]) and plain.get(ref["id"])):
                    stats["leading_context"] += 1
                    book.context.append(row)
                    for cell in row.cells.values():
                        if cell.formula or cell.repeated or cell.covered:
                            continue
                        label = cell.text.casefold()
                        binding = _population_label(label)
                        if binding == role or (binding is None and ods.POPULATION_TITLE[role].search(label)):
                            counts["leading_role_"+_date_signal(label)] += 1
                    continue
            layout = current or (peer if not headers else None)
            if not layout:
                stats["unresolved"] += 1
                counts["no_layout"] += 1
                book.held.append(row)
                continue
            name, identifier = plain.get(layout["name"], ""), plain.get(layout["id"], "")
            if not name or (not identifier and len(plain) < 2):
                stats["unresolved"] += 1
                counts["unclassified_merged" if any(c.merged for c in row.cells.values())
                       else "missing_identity_context"] += 1
                book.held.append(row)
                continue
            stats["direct_candidates" if current else "peer_candidates"] += 1
            _identity(identifier, counts)
            section = explicit or sheet_code
            if explicit and sheet_code and explicit != sheet_code:
                section = None
                counts["section_conflicts"] += 1
            if section:
                book.sections[section] += 1
            else:
                counts["no_section_evidence"] += 1
            dates = _dates(row, layout, counts)
            status = _status(plain.get(layout.get("status"), ""))
            counts["status_"+status] += 1
            if status != "not_stated" and ((role == "applicant" and status in {"listed","renewal_in_progress"})
                                           or (role == "listed" and status == "pending")):
                counts["cross_role_status"] += 1
            if plain.get(layout.get("note")):
                counts["nonempty_note"] += 1
            if any(cell.formula or cell.repeated or cell.covered or cell.merged for cell in row.cells.values()):
                counts["complex_candidate_rows"] += 1
            book.records.append(_Observation(role,row,bool(current),name,identifier,section,dates,status))
        if sum(stats[k] for k in ("header_rows", "section_headings", "leading_context",
                                  "direct_candidates", "peer_candidates", "unresolved")) != len(rows):
            raise ValueError("Worksheet reconciliation failed")
        for key in ("header_rows", "section_headings", "leading_context", "direct_candidates",
                    "peer_candidates", "unresolved"):
            counts[key] += stats[key]
        book.sheets.append(dict(stats))
    if (len(book.records) != counts["direct_candidates"]+counts["peer_candidates"]
            or len(book.held) != counts["unresolved"]
            or len(book.records) != counts["no_section_evidence"]+sum(book.sections.values())):
        raise ValueError("Workbook reconciliation failed")
    return book


def _pairs(book):
    # Literal co-occurrence only, including unresolved multi-token cells.
    return Counter((r.name,r.raw_identifier) for r in book.records if r.raw_identifier)


def _calendar_cells(slot):
    """Unassigned, non-conflicting calendar cells at the same physical columns."""
    calendar = []
    for col, cell in slot.cells.items():
        if not cell.usable:
            continue
        shown, stored = _date(cell.text), _date(cell.iso)
        if (cell.text and not shown) or (cell.iso and not stored) or (shown and stored and shown != stored):
            continue
        if shown or stored:
            calendar.append((col, shown or stored))
    return tuple(calendar)


def _worksheet_review(book):
    """Disjoint partitions plus overlapping evidence. No row changes its treatment."""
    positions = ("before_candidates", "after_candidates", "between_candidates", "no_candidates")
    reasons = ("absent_identifier", "same_id_and_name_separately", "same_id",
               "same_name", "format_only", "new_pair")
    counts = Counter(dict.fromkeys("""
        held_second_sheet held_headerless held_merged_only held_section_label held_note_label
        held_header_terms held_identifier_token held_role_title held_matches_context held_date
        peer_unmatched peer_single_shape peer_multiple_tokens peer_has_ordinal peer_has_date
        peer_has_section peer_distinct_unmatched_pairs peer_exact_same_dates
        repeats_same_section repeats_across_sections repeats_section_unknown
        repeated_pairs_with_differing_dates repeated_pairs_with_differing_status
        peer_for_review_agreed_calendar peer_for_review_calendar_conflict
        peer_for_review_calendar_unconfirmed
    """.split(), 0))
    for suffix in positions:
        counts["held_" + suffix] = 0
    for suffix in reasons:
        counts["peer_" + suffix] = 0
    bounds = defaultdict(list)
    direct = defaultdict(set)
    groups = defaultdict(list)
    for record in book.records:
        bounds[record.slot.sheet].append(record.slot.row)
        if record.raw_identifier:
            pair = (record.name, record.raw_identifier)
            groups[pair].append(record)
            if record.header_bound:
                direct[pair].add(_calendar_cells(record.slot))
    # Compare only visible cells and column positions with leading context on
    # labelled worksheets. A repeated display is a clue, never a title approval.
    context = defaultdict(set)
    for row in book.context:
        context[tuple(row.cells.items())].add(row.sheet)
    for row in book.held:
        peers = bounds[row.sheet]
        position = ("no_candidates" if not peers else "before_candidates" if row.row < min(peers)
                    else "after_candidates" if row.row > max(peers) else "between_candidates")
        counts["held_" + position] += 1
        counts["held_second_sheet"] += row.sheet == ods.EXCEPTION_SHEET_INDEX + 1
        counts["held_headerless"] += book.sheets[row.sheet - 1]["header_rows"] == 0
        counts["held_matches_context"] += bool(context[tuple(row.cells.items())] - {row.sheet})
        counts["held_merged_only"] += len(row.cells) == 1 and next(iter(row.cells.values())).merged
        labels = [c.text.casefold() for c in row.cells.values() if c.text]
        counts["held_section_label"] += any(ods.SECTION_LABEL.match(s) for s in labels)
        counts["held_note_label"] += any(re.match(r"^(?:not[ae]|n\.?\s*b\.?|avvertenz[ae]|legenda)\b", s) for s in labels)
        counts["held_header_terms"] += any(ods._header_key(s) in ods.NAME_HEADERS | ods.ID_HEADERS for s in labels)
        counts["held_identifier_token"] += any(ods.IDENTIFIER_TOKEN.search(s.upper()) for s in labels)
        counts["held_role_title"] += any(_population_label(s) in ROLES for s in labels)
        counts["held_date"] += any(DAY.search(s) for s in labels) or bool(_calendar_cells(row))
    names = {name for name, _ in direct}
    ids = {identifier for _, identifier in direct}
    # A weaker comparison only diagnoses spelling/spacing. Preserve punctuation,
    # role labels, token order and the full original pair.
    folded = {(name.casefold(), identifier.casefold()) for name, identifier in direct}
    unmatched = set()
    for record in book.records:
        if record.header_bound:
            continue
        name, identifier = pair = (record.name, record.raw_identifier)
        calendar = _calendar_cells(record.slot)
        if pair in direct:
            original_calendars = direct[pair]
            observed_calendars = original_calendars - {()}
            # The older "any match" is retained for comparable receipts. Require
            # unanimity across all headed copies for the separate review count.
            counts["peer_exact_same_dates"] += bool(calendar and calendar in observed_calendars)
            if len(observed_calendars) > 1 or (calendar and observed_calendars
                                              and calendar not in observed_calendars):
                counts["peer_for_review_calendar_conflict"] += 1
            elif calendar and original_calendars == {calendar}:
                counts["peer_for_review_agreed_calendar"] += 1
            else:
                counts["peer_for_review_calendar_unconfirmed"] += 1
            continue
        counts["peer_unmatched"] += 1
        if identifier:
            unmatched.add(pair)
        if not identifier:
            reason = "absent_identifier"
        elif (name.casefold(), identifier.casefold()) in folded:
            reason = "format_only"
        elif identifier in ids and name in names:
            reason = "same_id_and_name_separately"
        elif identifier in ids:
            reason = "same_id"
        elif name in names:
            reason = "same_name"
        else:
            reason = "new_pair"
        counts["peer_" + reason] += 1
        counts["peer_single_shape"] += bool(ods.LITERAL_ID_SHAPE.fullmatch(identifier.upper()))
        counts["peer_multiple_tokens"] += bool(ods._multi_identifier_clues(identifier))
        counts["peer_has_ordinal"] += bool(ods.ASCII_ORDINAL.fullmatch(record.slot.plain().get(1, "")))
        counts["peer_has_date"] += bool(calendar)
        counts["peer_has_section"] += bool(record.section)
    counts["peer_distinct_unmatched_pairs"] = len(unmatched)
    for records in groups.values():
        if len(records) < 2:
            continue
        sections = [r.section for r in records if r.section]
        # One first occurrence per evidenced section. Without any section
        # reserve one unassigned occurrence as the baseline, independent of order.
        counts["repeats_same_section"] += len(sections) - len(set(sections))
        counts["repeats_across_sections"] += max(0, len(set(sections)) - 1)
        counts["repeats_section_unknown"] += len(records) - max(1, len(sections))
        calendars = {_calendar_cells(r.slot) for r in records} - {()}
        states = {r.status for r in records} - {"not_stated", "unclassified"}
        counts["repeated_pairs_with_differing_dates"] += len(calendars) > 1
        counts["repeated_pairs_with_differing_status"] += len(states) > 1
    if (sum(counts["held_" + k] for k in positions) != len(book.held)
            or sum(counts["peer_" + k] for k in reasons) != counts["peer_unmatched"]
            or sum(counts["peer_for_review_" + k] for k in
                   ("agreed_calendar", "calendar_conflict", "calendar_unconfirmed"))
            != sum(not r.header_bound for r in book.records) - counts["peer_unmatched"]
            or sum(counts[k] for k in ("repeats_same_section", "repeats_across_sections",
                                       "repeats_section_unknown")) != sum(len(v) - 1 for v in groups.values())):
        raise ValueError("Worksheet evidence partition mismatch")
    return dict(counts)


def _inventory(book):
    pairs = _pairs(book)
    explicit = {(r.name,r.raw_identifier) for r in book.records if r.header_bound and r.raw_identifier}
    peer = [(r.name,r.raw_identifier) for r in book.records if not r.header_bound and r.raw_identifier]
    by_identifier = defaultdict(set)
    by_name = defaultdict(set)
    membership = defaultdict(set)
    exact = Counter()
    for r in book.records:
        if r.raw_identifier:
            if ods.LITERAL_ID_SHAPE.fullmatch(r.raw_identifier.upper()):
                by_identifier[r.raw_identifier].add(r.name)
                by_name[r.name].add(r.raw_identifier)
            if r.section:
                membership[r.name,r.raw_identifier].add(r.section)
        # Compare all displayed cells and the explicit section, retaining every occurrence.
        exact[r.section, tuple(r.slot.cells.items())] += 1
    return dict(counts=dict(book.counts), sheets=book.sheets, section_memberships=dict(book.sections),
                worksheet_review=_worksheet_review(book),
                candidates=len(book.records), nonempty_accounted=True,
                repeated_pair_occurrences=sum(n-1 for n in pairs.values()),
                repeated_display_occurrences=sum(n-1 for n in exact.values()),
                literal_pairs_in_multiple_sections=sum(len(v)>1 for v in membership.values()),
                identifier_shapes_with_multiple_names=sum(len(v)>1 for v in by_identifier.values()),
                names_with_multiple_identifier_shapes=sum(len(v)>1 for v in by_name.values()),
                peer_exact_pair_hits=sum(k in explicit for k in peer))


def read_private_pair(originals):
    """In-memory only. All candidate rows and unresolved slots retain physical coordinates."""
    if type(originals) is not dict or set(originals) != set(ROLES):
        raise ValueError("Exact Oristano pair required")
    for role in ROLES:
        _, digest, size = ods.SUCCESSOR_PINS[role]
        raw = originals[role]
        if type(raw) is not bytes or len(raw) != size or sha256(raw).hexdigest() != digest:
            raise ValueError("Unexpected Oristano original")
    return {role:_read_book(originals[role], role) for role in ROLES}


def verify_edition(sources, robot, store):
    """Recheck the two dated notices alongside the frozen ODS capture receipts."""
    from . import first_edition, rotating_coverage as rotation
    from ..parsers.oristano_ods import config

    expected = [config(role) for role in ROLES]
    if (len(sources) != 2 or not all(item in sources for item in expected)
            or robot.get("authority_key") != "oristano" or robot.get("population_mapping_reviewed") is not True
            or robot.get("status") not in {"unchanged", "changed", "baseline"}
            or not robot.get("checked_at") or robot["checked_at"] != robot.get("last_successful_check_at")):
        raise ValueError("Both Oristano sources and one successful check required")
    start = rotation.transform._capture_timestamp_utc(robot["checked_at"])
    ids = set()
    # Both notices must come from the same reviewed pair. A styling change
    # never transfers a previous role or date to the newly captured bytes.
    pairs = [
        # Verified together at fbf313378d24738411f5a3fd6c0c9dfbe243384f, job 153844095252.
        {"listed": ("45d2dee4cf27bb51aa623cb7d96cdc95141dba238eb4ea0ae1dca84aa9c25641", 77241),
         "applicant": ("902db5101d939c138f4cccea2e52e8beab87806368cb5b643bafc51e839e1cc5", 77451)},
        {k: v[1:] for k, v in first_edition.ORISTANO_PAGES.items()},
        {"listed": ("1f70126a7d36c59d90717675c32c406e985455c9746083bc6c1feb33dc180f08", 77241),
         "applicant": ("ac5da21f9d2e3d7f8c5101da2072d3e7bed756be0a759fddab53503eb7866eff", 77451)},
    ]
    for cfg in expected:
        role = cfg["population_scope"]
        entry = rotation._entry(robot, cfg["source_page_url"], "landing", start)
        if not entry:
            raise ValueError("Missing Oristano notice")
        digest, size = entry["state"]["sha256"], entry["state"]["byte_size"]
        pairs = [pair for pair in pairs if pair[role] == (digest, size)]
        if not pairs:
            raise ValueError("Oristano edition page changed")
        page, proof = rotation._verify(store, entry)
        if (len(page) != size or sha256(page).hexdigest() != digest
                or not inspect_landing(page, role)["dec09_notice_and_anchor_agree"]):
            raise ValueError("Oristano edition evidence missing or conflicting")
        ids.add(proof["capture_id"])
    if len(ids) != 2:
        raise ValueError("Oristano notices require separate captures")


def _trial_summary(books):
    """Exercise the exact company filter over both populations, without exporting any row."""
    from ..parsers.oristano_ods import _project, config
    from ..publishing.companies import project
    from ..publishing.publication_handoff import records_digest

    summaries, records, sources = {}, [], []
    for role in ROLES:
        rows, summaries[role] = _project(books[role], role)
        if summaries[role]["trial_reconciled"]:
            summaries[role]["trial_records_sha256"] = records_digest(rows)
        records.extend(rows)
        cfg = config(role)
        sources.append({k: cfg[k] for k in ("source_key", "authority_key", "register_key",
                                           "population_scope", "reference_date", "sha256", "parser")})
    if all(v["trial_reconciled"] for v in summaries.values()):
        meta = dict(record_count=len(records), source_count=2, sources=sources,
                    authority_count=1, authority_counts={"oristano": len(records)},
                    register_count=1, register_counts={"oristano-ordinary": len(records)},
                    status_counts=dict(Counter(r["source_status"] for r in records)))
        for series in project(dict(meta=meta, records=records))["series"]:
            summaries[series["population"]]["trial_corporate_rows"] = len(series["rows"])
    return summaries


def inspect_pair(originals):
    """Release counts only. Coverage of physical slots is not a logical row approval."""
    books = read_private_pair(originals)
    trial = _trial_summary(books)
    return dict(listed={**_inventory(books["listed"]), **trial["listed"]},
                applicant={**_inventory(books["applicant"]), **trial["applicant"]},
                cross_population_literal_pairs=len(_pairs(books["listed"]).keys() & _pairs(books["applicant"]).keys()),
                approvals=0, publications=0, rows_released=0, edition_approved=False,
                logical_record_census_approved=False, privacy_approved=False, publication_eligible=False)
