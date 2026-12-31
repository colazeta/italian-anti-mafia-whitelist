"""Private, read-only cell evidence for the selected Brescia pair of 15 December."""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
from zipfile import ZipFile

import openpyxl
from openpyxl.utils.cell import coordinate_to_tuple, get_column_letter

import fiscal_display as display
from white_list_archive.acquisition.reuse_evidence import MIN_GROUP
from white_list_archive.parsers import brescia_openxml as reader
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies, edition_manifest, presences, public_national_registry as registry
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic import fiscal_audit as fiscal


STEM = edition_manifest.BRESCIA_15.stem
TRIAL = edition_manifest.BRESCIA_15.digest
# Original byte length, physical members and fingerprint of the selected series.
PINS = {
    "brescia-listed": (298430, 3543, "b5346b9c0493f8e033af1078b6dffdb4b2158e32d401b516592dc316d20a98fd"),
    "brescia-applicants": (107571, 997, "e705995abf51af47289aeff7cb42c39cf3f090bb5786238f3a2bc3554dc3c90e"),
}
TOTAL = 80
EXPECTED = dict(status="compared", series=2, rows=3187, members=4540, unresolved=TOTAL, reviewed=TOTAL,
                writes=0, corrections=0, approvals=0, publications=0, publication_approved=False)
OUTCOMES = (
    "anchor_review", "header_review", "reader_disagreement", "repeat_disagreement", "formula",
    "visibility_review", "style_review", "short_number_style_review", "long_number_style_review",
    "short_text_style_review", "long_text_style_review", "other_storage", "xml_leading_zero", "explicit_mask",
    "inherited_mask", "short_text_with_mask", "short_number", "long_number", "short_text",
    "long_text", "literal_cf", "literal_vat", "literal_pair", "unqualified_number",
    "spacing_hypothesis", "multiple_or_mixed", "check_failed", "cf_length_review", "vat_length_review",
    "other_text",
)


def _require(ok):
    if not ok:
        raise ValueError("Unbound Brescia evidence")


def _selection():
    folder = Path("data/publication")
    trial = json.loads((folder / "archive_trials" / (STEM + ".json")).read_bytes())
    _require(presences.fingerprint(trial) == presences.SELECTION[STEM] == TRIAL)
    current = json.loads(presences.exports(folder)["presenze.json"])["series"]
    selected = [s for s in current if s["authority_key"] == "brescia"]
    sources = trial["config"]["sources"]
    _require(len(selected) == len(sources) == 2 and {c["source_key"] for c in sources} == PINS.keys())
    for cfg in sources:
        key = cfg["source_key"]
        item, = (s for s in selected if s["source_key"] == key)
        change = trial["changes"][key]
        _require(companies.digest(companies.encode(item)) == PINS[key][2]
                 and fiscal.key(cfg) == fiscal.key(item)
                 and cfg["sha256"] == item["sha256"] == change["sha256"]
                 and cfg["expected_source_rows"] == item["presences"] == change["count"]
                 and (key, cfg["reference_date"], cfg["sha256"]) in reader._REVIEWED_EDITIONS)
    return sources, trial["changes"]


def _groups(originals, records, sources, changes):
    _require(type(originals) is dict and originals.keys() == PINS.keys()
             and type(records) is list and len(records) == EXPECTED["rows"])
    before = fiscal.measure(records)
    _require(before["unresolved"] == before["raw_only"] == TOTAL
             and before["raw"] == 3186 and before["with_token"] == before["structured"] == 3106)
    groups, offset = [], 0
    for cfg in sources:
        key = cfg["source_key"]
        raw = originals[key]
        _require(type(raw) is bytes and len(raw) == PINS[key][0] and companies.digest(raw) == cfg["sha256"])
        change = changes[key]
        rows = records[offset:offset+change["count"]]
        offset += len(rows)
        _require(records_digest(rows) == change["records_sha256"]
                 and all(fiscal.key(row) == fiscal.key(cfg) and row["capture_sha256"] == cfg["sha256"]
                         and row["source_row_ordinal"] == i for i, row in enumerate(rows, 1)))
        groups.append((cfg, raw, rows))
    _require(offset == len(records) == len({row["record_locator"] for row in records}))
    return groups


class _Workbook(BytesIO):
    """Support the reviewed reader's byte check without staging a second copy on disk."""
    def read_bytes(self):
        return self.getvalue()


def _positions(raw, cfg, rows):
    members = _reviewed_members(raw, cfg, rows)
    _require(len(members) == PINS[cfg["source_key"]][1])
    return members


def _reviewed_members(raw, cfg, rows):
    listed = cfg["population_scope"] == "listed"
    parse = reader._listed_batch if listed else reader._applicant_batch
    audit = {}
    with _Workbook(raw) as stream:
        batch = parse(stream, cfg, audit, include_positions=True)
    batch.diagnostics.update(audit, parser_version="2")
    identity = cfg["source_key"], cfg["reference_date"], cfg["sha256"]
    _require(reader.profile_digest(batch) == reader._REVIEWED_EDITIONS[identity])
    registry._validate_batch(cfg, batch)
    registry._apply_parser_lineage(batch, cfg["parser"], "2")
    members = {}
    for original, row in zip(rows, batch.records, strict=True):
        # Remove private provenance from the fresh replay only, before checking the closed contract.
        positions = row["source_fields"].pop("private_workbook_rows")
        _require(public_record(row) == original and positions and positions == sorted(positions))
        sections = row["source_fields"]["sections"] if listed else [None] * len(positions)
        for n, section in zip(positions, sections, strict=True):
            _require(type(n) is int and n > 0 and n not in members)
            members[n] = (section, original)
    _require(len(members) == batch.diagnostics["sector_rows" if listed else "source_rows"])
    return members


_VAT = rf"(?:{fiscal.VAT}|(?:P\.? *|PARTITA +)I\.? *V\.? *A\.?)"


def _role(label):
    for role, pattern in (("cf", fiscal.CF), ("vat", _VAT)):
        if re.fullmatch(pattern, label):
            return role
    return ""


_LABEL = rf"(?:{fiscal.CF}|{_VAT})"
_TOKEN = r"(?:[0-9]{11}|[A-Z0-9]{16})"
_PART = rf"({_LABEL}) *[:=-]? *({_TOKEN})"
_PAIR = re.compile(rf"{_PART}(?: *[/,;] *| +){_PART}")
_SINGLE = re.compile(rf"(?:({_LABEL}) *[:=-]? *)?([A-Z0-9]+(?: [A-Z0-9]+)*)")


def _formal(role, token):
    if fiscal.NUMBER.fullmatch(token):
        return companies.valid_number(token)
    return role != "vat" and fiscal.valid_cf(token)


def _text(value, heading):
    """Whole-cell grammar only. Never split a run of digits, take a substring or add digits."""
    if not re.fullmatch(r"[a-zA-Z0-9. /,;:=&\-\t\n\r\u00a0]+", value):
        return "other_text"
    text = _clean(value).upper()
    if re.fullmatch(r"[0-9]+", text) and len(text) != 11:
        return "short_text" if len(text) < 11 else "long_text"
    column = _role(heading)
    pair = _PAIR.fullmatch(text)
    if pair:
        a, first, b, second = pair.groups()
        roles = _role(a), _role(b)
        if column or roles[0] == roles[1] or first == second:
            return "multiple_or_mixed"
        return ("literal_pair" if _formal(roles[0], first) and _formal(roles[1], second)
                else "check_failed")
    single = _SINGLE.fullmatch(text)
    if single:
        label, field = single.groups()
        role = _role(label or "") or column
        token = field.replace(" ", "")
        if column and role != column:
            return "multiple_or_mixed"
        if label and field.isdigit() and len(field) != 11:
            return role + "_length_review"
        if re.fullmatch(_TOKEN, token) and (token.isdigit() or fiscal.PERSONAL.fullmatch(token)):
            if not _formal(role, token):
                return "check_failed"
            if " " in field:
                return "spacing_hypothesis"
            if not role:
                return "unqualified_number" if token.isdigit() else "literal_cf"
            return "literal_" + role
    if re.search(r"[/,;&]", text) or len(re.findall(_LABEL, text)) >= 2 or len(re.findall(_TOKEN, text)) >= 2:
        return "multiple_or_mixed"
    return "other_text"


def _style(sheet, cell, node, row, cols, styles):
    """Distinguish a cell format from row/column hints. No display emulation."""
    visible = display._visibility(sheet, cell.coordinate)
    direct = display._format(styles, node, cell)
    if visible in ("hidden", "merged") or direct == "suppressed":
        return "visibility_review"
    if visible == "conditional" or direct not in ("general", "integer", "text_style", "eleven_zero_mask"):
        return "style_review"
    inherited = []
    if "s" in row.attrib:
        if row.get("customFormat") not in ("1", "true"):
            return "style_review"
        inherited.append((int(row.get("s")), sheet.row_dimensions.get(cell.row)))
    for col in cols:
        if int(col.get("min")) <= cell.column <= int(col.get("max")) and "style" in col.attrib:
            label = get_column_letter(int(col.get("min")))
            inherited.append((int(col.get("style")), sheet.column_dimensions.get(label)))
    _require(all(0 <= i < len(styles) for i, _ in inherited))
    if any(d is None or d.number_format != styles[i][0] for i, d in inherited):
        return "style_review"
    codes = {styles[i] for i, _ in inherited}
    if not codes:
        return "explicit_mask" if direct == "eleven_zero_mask" else "plain"
    if codes == {("00000000000", False)}:
        if "s" not in node.attrib:
            return "inherited_mask"
        return "explicit_mask" if direct == "eleven_zero_mask" else "style_review"
    if codes <= {("General", False), ("0", False), ("@", False)}:
        return "explicit_mask" if direct == "eleven_zero_mask" else "plain"
    return "style_review"


def _literal(ref, nodes, sheet, saved, shared):
    node = nodes.get(ref)
    if node is None or node.find("{*}f") is not None or sheet[ref].data_type == "f":
        return None
    value = display._value(node, shared)
    return value if value == sheet[ref].value == saved[ref].value and isinstance(value, str) else None


def _fact(record, header, row, nodes, sheet, saved, shared, cols, styles):
    name_col, id_col, heading = header
    r = row.get("r")
    if (name_col == "C" and record["population_scope"] == "listed"
            and not _clean(saved["C"+r].value) and not _clean(saved["B"+r].value)):
        # Exactly the name fallback already admitted by the pinned parser. Never shift the field.
        name_col = "A"
    name, field = name_col+r, id_col+r
    node, cell, cached = nodes[field], sheet[field], saved[field]
    value = display._value(node, shared)
    style = _style(sheet, cell, node, row, cols, styles)
    kind = node.get("t", "n")
    signature = (kind, value, heading, cell.number_format, style, node.findtext("{*}f"))
    if style == "visibility_review":
        reason = "visibility_review"
    elif not heading:
        reason = "header_review"
    elif (name == field or display._visibility(sheet, name) in ("merged", "hidden")
          or _clean(_literal(name, nodes, sheet, saved, shared)) != record["name"]):
        reason = "anchor_review"
    elif (node.find("{*}f") is not None) != (cell.data_type == "f"):
        reason = "reader_disagreement"
    elif cell.data_type == "f":
        reason = "formula"
    elif (cell.value != cached.value or cell.data_type != cached.data_type
          or record["identifier_field_raw"] != _clean(cached.value)):
        reason = "reader_disagreement"
    elif kind in ("s", "str", "inlineStr") and isinstance(cached.value, str):
        if value != cached.value:
            reason = "reader_disagreement"
        else:
            reason = _text(value, heading)
            if style == "style_review":
                reason = reason + "_style_review" if reason in ("short_text", "long_text") else style
            elif reason == "short_text" and style.endswith("_mask"):
                reason = "short_text_with_mask"
    elif kind == "n" and type(cached.value) is int and re.fullmatch(r"[0-9]+", value or ""):
        if int(value) != cached.value:
            reason = "reader_disagreement"
        elif value != str(cached.value):
            reason = "xml_leading_zero"
        elif style == "style_review":
            reason = ("short_number_style_review" if len(value) < 11 else
                      "long_number_style_review" if len(value) > 11 else style)
        elif len(value) < 11:
            reason = style if style.endswith("_mask") else "short_number"
        elif len(value) > 11:
            reason = "long_number"
        else:
            reason = _text(value, heading)
    else:
        reason = "other_storage"
    return reason, signature


def _header(indexes, values, n, nodes, sheet, saved, shared):
    name, field = (get_column_letter(i+1) for i in (indexes[0], indexes[2]))
    heading = values[indexes[2]].upper()
    if (len(set(indexes)) != len(indexes) or sum("RAGIONE SOCIALE" in s.upper() for s in values) != 1
            or sum("CODICE FISCALE" in s.upper() or "PARTITA IVA" in s.upper() for s in values) != 1):
        heading = ""
    for col in (name, field):
        ref = col + str(n)
        if (not _literal(ref, nodes, sheet, saved, shared)
                or display._visibility(sheet, ref) in ("hidden", "merged")):
            heading = ""
    return name, field, heading


def _name_anchor(record, header, n, nodes, sheet, saved, shared):
    name, field, heading = header
    if not heading or name == field:
        return False
    if (name == "C" and record["population_scope"] == "listed"
            and not _clean(saved[f"C{n}"].value) and not _clean(saved[f"B{n}"].value)):
        name = "A"
    ref = f"{name}{n}"
    if name == field or display._visibility(sheet, ref) in ("merged", "hidden"):
        return False
    value = _literal(ref, nodes, sheet, saved, shared)
    return bool(value and _clean(value) == record["name"])


def _read(raw, cfg, members, *, names_only=False):
    listed = cfg["population_scope"] == "listed"
    facts = defaultdict(list)
    with closing(openpyxl.load_workbook(BytesIO(raw), keep_links=False)) as book, \
            closing(openpyxl.load_workbook(BytesIO(raw), data_only=True, keep_links=False)) as cache, \
            ZipFile(BytesIO(raw)) as archive:
        _require(book.sheetnames == cache.sheetnames
                 == (reader._EXPECTED_LISTED_SHEETS if listed else reader._EXPECTED_APPLICANT_SHEETS))
        sheet, saved = book.worksheets[0], cache.worksheets[0]
        xml = display._xml(archive, display._paths(archive, book.sheetnames)[0])
        shared = (display._xml(archive, "xl/sharedStrings.xml").findall("{*}si")
                  if "xl/sharedStrings.xml" in archive.namelist() else [])
        styles = display._styles(archive)
        cols = xml.findall("{*}cols/{*}col")
        previous, section, header = 0, None, None
        seen, headings = set(), []
        for row in xml.findall("{*}sheetData/{*}row"):
            n = int(row.get("r"))
            _require(n > previous)
            previous = n
            nodes = {}
            for node in row.findall("{*}c"):
                ref = node.get("r")
                _require(ref not in nodes and coordinate_to_tuple(ref)[0] == n)
                nodes[ref] = node
            if n not in members:
                # The reviewed parser already established membership. Re-bind every table header.
                values = [""] * max((coordinate_to_tuple(ref)[1] for ref in nodes), default=0)
                for ref in nodes:
                    values[coordinate_to_tuple(ref)[1]-1] = _clean(saved[ref].value)
                marker = reader._section_from_row(values) if listed else None
                if marker:
                    section, header = marker, None
                    continue
                indexes = reader._header_indexes(values, listed=listed)
                if indexes:
                    header = _header(indexes, values, n, nodes, sheet, saved, shared)
                    headings.append(section)
                continue
            group_section, record = members[n]
            _require(group_section == section and header is not None)
            seen.add(n)
            if names_only:
                facts[record["record_locator"]].append(
                    _name_anchor(record, header, n, nodes, sheet, saved, shared))
            elif record["identifier_field_raw"] and not record["identifiers"]:
                facts[record["record_locator"]].append(
                    _fact(record, header, row, nodes, sheet, saved, shared, cols, styles))
        expected = list(reader._EXPECTED_SECTIONS) if listed else [None]
        _require(seen == members.keys() and Counter(headings) == Counter(expected))
    return facts


def _summary(facts):
    _require(len(facts) == TOTAL and all(facts.values()))
    counts = Counter(items[0][0] if len(set(items)) == 1 else "repeat_disagreement"
                     for items in facts.values())
    _require(counts.keys() <= set(OUTCOMES) and counts.total() == TOTAL)
    # A single partition across the two populations. Protect small cells and their complement.
    hidden = {key for key, n in counts.items() if n < MIN_GROUP}
    if hidden and (len(hidden) == 1 or sum(counts[k] for k in hidden) < max(MIN_GROUP, len(hidden)+1)):
        hidden.add(min(counts.keys() - hidden, key=lambda k: (counts[k], k)))
    table = {k: None if k in hidden else counts[k] for k in OUTCOMES}
    return dict(EXPECTED, outcomes=table)


def complete(report):
    """Accept only a complete, aggregate-only partition with no reconstructible small remainder."""
    if (type(report) is not dict or report.keys() != EXPECTED.keys() | {"outcomes"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in EXPECTED.items())):
        return False
    table = report["outcomes"]
    if type(table) is not dict or table.keys() != set(OUTCOMES):
        return False
    shown = [n for n in table.values() if n is not None]
    if any(type(n) is not int or (n != 0 and not MIN_GROUP <= n <= TOTAL) for n in shown):
        return False
    masked, remaining = len(table)-len(shown), TOTAL-sum(shown)
    return remaining == 0 if not masked else masked >= 2 and remaining >= max(MIN_GROUP, masked+1)


def run(originals, records):
    """Re-use only the two verified originals and the exact records returned by replay()."""
    previous = logging.root.manager.disable
    stage = "selection"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            sources, changes = _selection()
            stage = "records"
            groups = _groups(originals, records, sources, changes)
            facts = {}
            for cfg, raw, rows in groups:
                stage = "positions"
                members = _positions(raw, cfg, rows)
                stage = "cells"
                found = _read(raw, cfg, members)
                wanted = [r for r in rows if r["identifier_field_raw"] and not r["identifiers"]]
                keys = {r["record_locator"] for r in wanted}
                repeats = Counter(r["record_locator"] for _, r in members.values() if r["record_locator"] in keys)
                _require(fiscal.measure(wanted)["unresolved"] == len(wanted) and set(found) == keys
                         and {k: len(v) for k, v in found.items()} == repeats
                         and not facts.keys() & found.keys())
                facts.update(found)
            stage = "summary"
            report = _summary(facts)
            _require(complete(report))
            return report
    except (Exception, SystemExit):
        return {"status": "held_" + stage}
    finally:
        logging.disable(previous)
