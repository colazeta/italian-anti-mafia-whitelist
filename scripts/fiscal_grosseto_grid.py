"""Reconcile the four pinned Grosseto sheets, without dating or admitting a successor."""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

import openpyxl

from white_list_archive.acquisition.dec03_landing_review import (
    HOST, MAX_HTML, _Anchors, _population_label, _read,
)
from white_list_archive.acquisition.replacement_evidence import labelled
from white_list_archive.acquisition.worksheet_titles import _settings
from white_list_archive.parsers import grosseto_openxml as original
from white_list_archive.semantic import office_positions

REVISION = "506e681e4b7ac85ac57ede4c2845612c982216d1"
STATE = "5c624fdb96f811e5b7fd040bca948367d99b54069cea0dbc1f38a22256b66d43"
PAIR = "dc3e21dcc1b99c6f87be9c165e8052c2f31fe2c51fc0a08591e03fbc37c9498e"
LANDING = (HOST + "/it/prefetture/grosseto/evidenza/white-list",
           "c4842d9121643c4495435a4b88ae8b40dda1c5d41707862f1b87c3809fc1c049", 115539)
ROOT = HOST + "/sites/default/files/45/2026-12/"
FILES = {
    "listed": ("grosseto-listed", 61019, ROOT + "imprese-iscritte-white-list.xlsx",
               "ca0a084bf8f26f767758237dd32cf2347b850ba61a21d739dc72673213775b3f", 61967),
    "applicant": ("grosseto-applicants", 13878, ROOT + "imprese-richiedenti-iscrizione.xlsx",
                  "6fcc62ed06a275ee3989da21ee26d744ef7db1f0ebc0cb1cecd6613d30d018e1", 13678),
}
_HEAD = ("ragione sociale", "sede legale", "sede secondaria con rappresentanza stabile in italia",
         "codice fiscale partita iva")
HEADERS = {
    "listed": _HEAD + ("data di iscrizione", "data scadenza iscrizione", "aggiornamento in corso"),
    "applicant": _HEAD + ("data presentazione domanda",),
}


def _require(ok):
    if not ok:
        raise ValueError("Unverified Grosseto comparison")


def _config():
    from edition_pipeline import edition_key

    doc = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())
    allowed = [r for r in doc["sources"] if r["authority_key"] == "grosseto"]
    _require(len(allowed) == 2 and edition_key("grosseto", "grosseto-ordinary",
                                             {r: v[3] for r, v in FILES.items()}) == PAIR)
    result = {}
    for role, (key, _, replacement, *_) in FILES.items():
        cfg, = (r for r in allowed if r["source_key"] == key)
        _require(office_positions.EDITIONS[key].matches(cfg) and cfg["population_scope"] == role
                 and cfg["source_page_url"] == LANDING[0]
                 and cfg["resource_url"] == replacement.replace("2026-12/", "2026-09/"))
        result[role] = cfg
    return result


def verify_index(raw):
    """Offline only. Bind both roles to archived objects in one successful capture."""
    from white_list_archive.acquisition import archive_selection, rotating_coverage as rotation
    _require(sha256(raw).hexdigest() == STATE)
    snapshot = json.loads(raw)["robots"]["grosseto"]
    start = rotation.transform._capture_timestamp_utc(snapshot["checked_at"])
    _require(snapshot["authority_key"] == "grosseto" and snapshot["mode"] == "capture"
             and snapshot["status"] in ("changed", "unchanged")
             and snapshot["last_successful_check_at"] == snapshot["checked_at"]
             and snapshot["population_mapping_reviewed"] is True and not snapshot["errors"]
             and not snapshot["pending_queue"] and not snapshot["pending_urls"] and start)
    url, digest, size = LANDING
    landing = rotation._entry(snapshot, url, "landing", start)
    _require(landing and landing["state"]["sha256"] == digest and landing["state"]["byte_size"] == size)
    ids = set(snapshot["resources"][url]["capture_ids"])
    _require(len(ids) == 1)
    for role, cfg in _config().items():
        key, old_size, new, fingerprint, length = FILES[role]
        old = cfg["resource_url"]
        source = snapshot["resources"][old]
        prior = archive_selection._indexed_capture(snapshot, key, cfg, cfg["reference_date"])
        later = rotation._entry(snapshot, new, "candidate", start)
        _require(source["role"] == "source" and source["source_keys"] == [key] and prior
                 and source["last_checked_at"] == snapshot["checked_at"]
                 and prior["byte_size"] == source["byte_size"] == old_size and source["resolved_url"] == old
                 and source["archived_sha256"] == source["sha256"] == cfg["sha256"]
                 and source["capture_ids"] == [prior["capture_id"]] and old in snapshot["captured_urls"]
                 and start <= rotation.transform._capture_timestamp_utc(prior["captured_at"]) <= start + rotation.BUDGET
                 and later and new in snapshot["captured_urls"] and new in snapshot["discovered_documents"]
                 and snapshot["resources"][new]["resolved_url"] == new and not snapshot["resources"][new]["source_keys"]
                 and later["state"]["byte_size"] == length and later["state"]["sha256"] == fingerprint)
        ids.add(prior["capture_id"])
        ids.update(snapshot["resources"][new]["capture_ids"])
    _require(len(ids) == 5)
    return len(ids)


def _anchors(raw):
    parser = _Anchors(LANDING[0], [v[2] for v in FILES.values()])
    parser.feed(raw.decode("utf-8-sig"))
    parser.close()
    _require(parser.current is None)
    result = {}
    for role, spec in FILES.items():
        texts = parser.labels[spec[2]]
        result[role] = dict(anchors=len(texts), explicit_role=len(texts) == 1 and _population_label(texts[0]) == role,
                            labelled_date=len(texts) == 1 and labelled(texts[0]) not in (None, "ambiguous"))
    return result


_PKG = "http://schemas.openxmlformats.org/package/2006/"
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_SHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_PRINT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.printerSettings"
_STAGES = {
    "original", "zip_open", "zip_limits", "members", "workbook_links", "sheet_xml",
    "content_types", "relationships", "print_binding", "shared_strings", "cell_coordinates",
    "column_visibility", "styles", "workbook_open", "sheet_shape", "row_reader", "cell_address",
    "cell_value", "grid_balance", "section_scan", "selected_parser", "measured",
}


@dataclass
class _Trace:
    stage: str = "original"
    package: str = "unverified"
    styled_blanks: str = "unverified"
    empty_shared: str = "unverified"
    coverage: str = "unverified"

    def report(self):
        _require(self.stage in _STAGES and self.package in {"unverified", "xml", "print_settings"}
                 and {self.styled_blanks, self.empty_shared} <= {"unverified", "present", "absent"}
                 and self.coverage in {"unverified", "held", "covered"})
        return dict(stage=self.stage, package=self.package, styled_blanks=self.styled_blanks,
                    empty_shared=self.empty_shared, coverage=self.coverage)


def _members(archive):
    """Match the restricted worksheet print path. Never open a binary member."""
    files = archive.infolist()
    _require(len({m.filename.casefold() for m in files}) == len(files))
    settings = []
    for m in files:
        name = m.filename
        _require(m.orig_filename == name and not re.search(r"[\\:?#%]", name)
                 and not {"", ".", ".."}.intersection(name.removesuffix("/").split("/")))
        if m.is_dir():
            _require(m.file_size == 0)
        elif _settings(m):
            _require(m.file_size > 0)
            settings.append(name)
        else:
            _require(name.endswith((".xml", ".rels")))
    _require(len(settings) <= 1)
    return settings[0] if settings else None


def _types(archive, settings):
    from fiscal_display import _xml

    types = _xml(archive, "[Content_Types].xml")
    ns = "{" + _PKG + "content-types}"
    _require(types.tag == ns + "Types")
    defaults, overrides = {}, {}
    for item in types:
        value = item.get("ContentType", "")
        if item.tag == ns + "Default":
            ext = item.get("Extension", "").casefold()
            _require(ext and ext not in defaults)
            defaults[ext] = value
            printer = ext == "bin"
        else:
            _require(item.tag == ns + "Override")
            path = item.get("PartName", "")
            _require(path.startswith("/") and path[1:] in archive.namelist()
                     and path[1:].casefold() not in overrides)
            overrides[path[1:].casefold()] = value
            printer = path[1:] == settings
        if printer:
            _require(settings and value == _PRINT_TYPE)
        else:
            _require((value == "application/xml" or value.endswith("+xml"))
                     and "macroenabled" not in value.casefold() and "printersettings" not in value.casefold())
    if settings:
        _require(("bin" in defaults) != (settings.casefold() in overrides))


def _target(source, target):
    _require(target and not re.search(r"[\\:?#%]", target) and not target.startswith("//"))
    parts = [] if target.startswith("/") else source.split("/")[:-1]
    for part in target.removeprefix("/").split("/"):
        if part == "..":
            _require(parts)
            parts.pop()
        else:
            _require(part not in ("", "."))
            parts.append(part)
    return "/".join(parts)


def _relationships(archive, path, settings):
    from fiscal_display import _xml

    names = set(archive.namelist())
    ns = "{" + _PKG + "relationships}"
    links = []
    for name in sorted(n for n in names if n.endswith(".rels")):
        source = ""
        if name != "_rels/.rels":
            prefix, sep, suffix = name.rpartition("/_rels/")
            _require(sep and "/" not in suffix)
            source = prefix + "/" + suffix.removesuffix(".rels")
            _require(source in names and source.endswith(".xml"))
        root = _xml(archive, name)
        _require(root.tag == ns + "Relationships")
        ids = set()
        for rel in root:
            link, kind, target = (rel.get(k, "") for k in ("Id", "Type", "Target"))
            _require(rel.tag == ns + "Relationship" and link and link not in ids and kind
                     and rel.get("TargetMode", "Internal") == "Internal")
            ids.add(link)
            resolved = _target(source, target)
            _require(resolved in names)
            if resolved == settings or kind.casefold().endswith("/printersettings"):
                _require(settings and source == path and kind == _OFFICE + "/printerSettings"
                         and target in ("../" + settings.removeprefix("xl/"), "/" + settings)
                         and resolved == settings)
                links.append(link)
    return links


def _print_binding(doc, settings, links):
    attr = "{" + _OFFICE + "}id"
    setups = doc.findall("{*}pageSetup")
    _require(len(setups) <= 1)
    bound = [v for setup in setups for k, v in setup.attrib.items() if k == "id" or k.endswith("}id")]
    if not settings:
        _require(not links and not bound)
        return
    _require(len(links) == 1 and bound == links and setups[0].tag == "{" + _SHEET + "}pageSetup"
             and setups[0].get(attr) == links[0]
             and [node for node in doc.iter() if node.get(attr) == links[0]] == setups)


def _styled_blank(node, cell, styles):
    # A missing pointer is blank only with a real, explicit style and no payload.
    # An index of zero is a reference to the first shared string, never a blank.
    style = node.get("s", "")
    return (style.isascii() and style.isdigit() and int(style) < styles and cell.value is None
            and node.get("t", "n") in {"n", "s", "str", "inlineStr", "d"}
            and set(node.attrib) <= {"s", "t", "r"} and not (node.text or "").strip()
            and (not len(node) or (len(node) == 1 and node[0].tag == "{" + _SHEET + "}v"
                                     and node[0].text is None and not len(node[0]) and not node[0].attrib
                                     and not (node[0].tail or "").strip())))


def _agrees(node, cell, shared):
    """Check each literal directly in its OOXML cell. Do not execute or trust formula caches."""
    from fiscal_display import _value
    if node.find("{*}f") is not None or cell.data_type in ("f", "e", "b"):
        return False
    kind = node.get("t", "n")
    expected = "is" if kind == "inlineStr" else "v"
    if (kind not in {"n", "s", "str", "inlineStr", "d"} or len(node) > 1
            or (len(node) and node[0].tag != "{" + _SHEET + "}" + expected)
            or (node.text or "").strip()):
        return False
    if kind == "inlineStr" and not len(node):
        return cell.value is None
    raw = _value(node, shared)
    if raw is None:
        return cell.value is None
    if kind in ("s", "inlineStr", "str"):
        return raw == cell.value
    if kind == "d":
        return isinstance(cell.value, (date, datetime)) and raw == cell.value.isoformat()
    if kind != "n":
        return False
    if isinstance(cell.value, datetime):
        serial = Decimal(raw)
        return (cell.value.time() == time() and 60 < serial < 100000 and serial == int(serial)
                and date(1899, 12, 30) + timedelta(days=int(serial)) == cell.value.date())
    return type(cell.value) in (int, float) and Decimal(raw) == Decimal(str(cell.value))


def _sheet(raw, trace=None):
    from fiscal_display import _xml, _paths

    trace = trace or _Trace()
    trace.stage = "zip_open"
    with ZipFile(BytesIO(raw)) as archive:
        trace.stage = "zip_limits"
        files = archive.infolist()
        _require(0 < len(set(archive.namelist())) == len(files) <= 64
                 and sum(m.file_size for m in files) <= 8_000_000
                 and all(not m.flag_bits & 1 for m in files))
        trace.stage = "members"
        settings = _members(archive)
        trace.stage = "workbook_links"
        path, = _paths(archive, ["Foglio1"])
        trace.stage = "sheet_xml"
        doc = _xml(archive, path)
        _require(doc.tag == "{" + _SHEET + "}worksheet" and len(doc.findall("{*}sheetData")) == 1)
        trace.stage = "content_types"
        _types(archive, settings)
        trace.stage = "relationships"
        links = _relationships(archive, path, settings)
        trace.stage = "print_binding"
        _print_binding(doc, settings, links)
        trace.package = "print_settings" if settings else "xml"
        trace.stage = "shared_strings"
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = _xml(archive, "xl/sharedStrings.xml")
            _require(strings.tag == "{" + _SHEET + "}sst")
            shared = strings.findall("{" + _SHEET + "}si")
        trace.stage = "styles"
        styles = 0
        if "xl/styles.xml" in archive.namelist():
            definitions = _xml(archive, "xl/styles.xml").findall("{*}cellXfs")
            _require(len(definitions) <= 1)
            if definitions:
                styles = len(definitions[0].findall("{" + _SHEET + "}xf"))
        trace.stage = "cell_coordinates"
        cells, hidden, last = {}, set(), 0
        for row in doc.findall("{*}sheetData/{*}row"):
            n = int(row.get("r"))
            _require(str(n) == row.get("r") and last < n <= 2000)
            last = n
            if row.get("hidden") in ("true", "1"):
                hidden.add(n)
            for node in row.findall("{*}c"):
                ref = node.get("r")
                _require(re.fullmatch(r"[A-Z]" + str(n), ref) and ref not in cells)
                cells[ref] = node
        _require(len(cells) == len(doc.findall(".//{*}c")))
        trace.stage = "column_visibility"
        for column in doc.findall("{*}cols/{*}col"):
            _require(column.get("hidden") not in ("true", "1") or int(column.get("min")) > 7)
    trace.stage = "workbook_open"
    with closing(openpyxl.load_workbook(BytesIO(raw), read_only=True, keep_links=False)) as book:
        trace.stage = "sheet_shape"
        sheet, = book.worksheets
        _require(sheet.title == "Foglio1" and sheet.sheet_state == "visible"
                 and book.epoch.year == 1899 and 1 <= last <= sheet.max_row <= 2000
                 and 1 <= sheet.max_column <= 26)
        mismatches, values, addressed = Counter(), {}, set()
        styled = empty_shared = False
        trace.stage = "row_reader"
        for n, line in enumerate(sheet.iter_rows(), 1):
            values[n] = tuple(cell.value for cell in line)
            _require(len(line) == sheet.max_column)
            for i, cell in enumerate(line):
                trace.stage = "cell_address"
                address = getattr(cell, "coordinate", None)
                expected = f"{chr(65 + i)}{n}"
                if address is None:
                    _require(expected not in cells and cell.value is None)
                    continue
                _require(address == expected and address in cells and address not in addressed)
                addressed.add(address)
                trace.stage = "cell_value"
                node = cells[address]
                if "s" in node.attrib:
                    style = node.get("s")
                    _require(style.isascii() and style.isdigit() and int(style) < styles)
                if _styled_blank(node, cell, styles):
                    styled = True
                    empty_shared |= node.get("t") == "s"
                elif not _agrees(node, cell, shared):
                    mismatches[n] += 1
            trace.stage = "row_reader"
        trace.stage = "grid_balance"
        _require(len(values) == sheet.max_row and addressed == set(cells))
    trace.styled_blanks = "present" if styled else "absent"
    trace.empty_shared = "present" if empty_shared else "absent"
    return values, mismatches, hidden


@dataclass
class Scan:
    counts: Counter = field(default_factory=Counter)
    sectors: Counter = field(default_factory=Counter, repr=False)
    groups: dict = field(default_factory=lambda: defaultdict(list), repr=False)

    def summary(self):
        return {**self.counts, "sector_rows": self.sectors.total(),
                "distinct_sector_rows": len(self.sectors), "grouped_tuples": len(self.groups),
                "repeated_group_sections": sum(len(links) - len({s for s, _ in links})
                                               for links in self.groups.values())}

    def grouped(self):
        return Counter((k, tuple(sorted(s for s, _ in rows))) for k, rows in self.groups.items())


def _literal(cell):
    if cell is None:
        return ("blank", "")
    return type(cell).__name__, cell.isoformat() if isinstance(cell, date) else str(cell)


def _title(value, section):
    name = original._SECTION_LABELS[section]
    key = original._clean(value)
    if section == 10:
        return key.startswith(name)
    return key.casefold().replace(" ", "") == name.casefold().replace(" ", "")


def _nonempty(value):
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def _candidate_key(row, role):
    # Mirror the previously reviewed grouping rule. Do not join a record by name.
    values = tuple(original._clean(v) for v in row[:4])
    if (not values[0] or not isinstance(row[0], str)
            or any(v is not None and not isinstance(v, str) for v in row[1:3])
            or (row[3] is not None and type(row[3]) not in (int, str))
            or (type(row[3]) is int and row[3] <= 0)):
        return None, "profile"
    dates = tuple(original._source_date(d) for d in row[4:6])
    if (any(_nonempty(d) and not parsed for d, parsed in zip(row[4:6], dates, strict=True))
            or (role == "applicant" and not dates[0])):
        return None, "date"
    status = ()
    if role == "listed":
        if row[6] is not None and not isinstance(row[6], str):
            return None, "profile"
        note = original._clean(row[6])
        try:
            status = (original._listed_status(note), note.casefold())
        except RuntimeError:
            return None, "note"
    return office_positions._grosseto_key(values, dates, status), ""


def _scan(role, rows, mismatches, hidden):
    header = HEADERS[role]
    width = len(header)
    scan = Scan()
    counts = scan.counts
    counts.update(sheet_rows=len(rows), blank=0, markers=0, titles=0, headers=0,
                  preamble=0, unknown=0, held=0, cell_disagreements=sum(mismatches.values()),
                  affected_rows=len(mismatches), hidden_content=0, labelled_preamble=0)
    section, next_section = None, 1
    expect = "marker"
    for n, line in rows.items():
        if not any(map(_nonempty, line)) and not mismatches.get(n):
            counts["blank"] += 1
            continue
        if n in hidden or mismatches.get(n):
            counts["hidden_content"] += n in hidden
            counts["held"] += 1
            # Do not keep using the previous section across an unreadable boundary.
            if expect != "data" or original._section_marker(line[0]) or not any(map(_nonempty, line[1:])):
                expect = "unknown"
            continue
        marker = original._section_marker(line[0])
        if marker and not any(map(_nonempty, line[1:])):
            counts["markers"] += 1
            if (role == "listed" and marker == 1 and section == 1 and expect == "title"
                    and counts["markers"] == 2):
                # The selected listed file prints Section I twice before the first title.
                counts["double_first"] += 1
                continue
            if marker != next_section or expect not in ("marker", "data", "unknown"):
                counts["sequence_breaks"] += 1
            section = marker
            next_section = section + 1
            expect = "title"
            continue
        if section is None:
            if n <= 2 and not any(map(_nonempty, line[1:])) and isinstance(line[0], str):
                counts["preamble"] += 1
                counts["labelled_preamble"] += labelled(line[0]) not in (None, "ambiguous")
            else:
                counts["unknown"] += 1
            continue
        if expect == "title" and _title(line[0], section) and not any(map(_nonempty, line[1:])):
            expect = "header"
            counts["titles"] += 1
            continue
        matches = tuple(original._clean(v).casefold() for v in line[:width]) == header
        if expect == "header" and matches and not any(map(_nonempty, line[width:])):
            expect = "data"
            counts["headers"] += 1
            continue
        if (expect != "data" or matches or original._section_marker(line[0])
                or original._clean(line[0]).casefold() == header[0] or len(line) < width
                or not any(map(_nonempty, line[1:width]))):
            counts["unknown"] += 1
            expect = "unknown"
            continue
        if any(map(_nonempty, line[width:])):
            counts["held"] += 1
            counts["trailing"] += 1
            continue
        key, reason = _candidate_key(line[:width], role)
        if key is None:
            counts["held"] += 1
            counts["held_" + reason] += 1
            continue
        scan.sectors[(section, tuple(map(_literal, line[:width])))] += 1
        scan.groups[key].append((section, n))
    counts["ordered_ten"] = int(next_section == 11 and counts["headers"] == counts["titles"] == 10
                                and not counts["sequence_breaks"] and expect == "data")
    _require(sum(counts[k] for k in ("blank", "markers", "titles", "headers", "preamble", "unknown", "held"))
             + scan.sectors.total() == len(rows))
    return scan


def _selected(raw, cfg, scan):
    # Reproduce every previously approved parser group, including its set of physical rows.
    key = cfg["source_key"]
    _require(sha256(raw).hexdigest() == cfg["sha256"])
    batch, positions = office_positions.evidence(BytesIO(raw), cfg)
    own = [[f"s1:r{n}" for _, n in cells] for cells in scan.groups.values()]
    _require(positions == own and len(batch.records) == len(scan.groups) == cfg["expected_source_rows"])
    for record, (k, members) in zip(batch.records, scan.groups.items(), strict=True):
        role = cfg["population_scope"]
        dates = ((record["observed_listing_date"], record["observed_expiry_date"]) if role == "listed"
                 else (record["application_date"],))
        flags = ((record["source_status"], record["outcome_raw"].casefold()) if role == "listed" else ())
        _require(office_positions._grosseto_key(office_positions._identity(record), dates, flags) == k
                 and record["source_key"] == key
                 and [f"Sezione {s}" for s, _ in sorted(members)] == record["requested_activities"])
    return scan.sectors.total() == cfg["expected_sector_rows"]


def _overlap(left, right):
    return dict(selected_only=(left - right).total(), shared=(left & right).total(),
                candidate_only=(right - left).total())


def _covered(scan):
    facts = scan.summary()
    return (facts["ordered_ten"] == 1 and not facts["unknown"] and not facts["held"]
            and not facts["repeated_group_sections"] and facts["sector_rows"] > 0)


def _compare(left, right, replay, *, links=True):
    result = dict(selected=left.summary(), candidate=right.summary(), prior_parser_matches=replay,
                  complete_comparison=bool(links and replay is True and _covered(left) and _covered(right)))
    if result["complete_comparison"]:
        result.update(typed_sector_rows=_overlap(left.sectors, right.sectors),
                      groups_with_sections=_overlap(left.grouped(), right.grouped()))
    return result


def _version(store, role, cfg, version, digest, size):
    """Check one pinned workbook in isolation, even when its counterpart failed."""
    trace, scan, replay = _Trace(), None, None
    failure = version + "_original"
    try:
        raw = _read(store, digest, size, 100000)
        failure = version + "_grid"
        rows = _sheet(raw, trace)
        trace.stage = "section_scan"
        scan = _scan(role, *rows)
        trace.coverage = "covered" if _covered(scan) else "held"
        if version == "selected":
            failure = trace.stage = "selected_parser"
            replay = trace.coverage == "covered" and _selected(raw, cfg, scan)
        trace.stage = "measured"
        failure = None
    except (Exception, SystemExit):
        pass
    return scan, replay, failure, trace.report()


def _linked(report):
    return (report["landing_verified"] is True and report.get("links", {}).keys() == FILES.keys()
            and all(type(link.get("anchors")) is int and link["anchors"] == 1
                    and link.get("explicit_role") is True and type(link.get("labelled_date")) is bool
                    for link in report["links"].values()))


def run(store):
    report = dict(revision=REVISION, pair=PAIR, series={}, diagnostics={}, landing_verified=False,
                  approvals=0, bindings=0, publications=0, writes=0, reference_day=None)
    config = _config()
    try:
        report["links"] = _anchors(_read(store, LANDING[1], LANDING[2], MAX_HTML))
        report["landing_verified"] = True
    except (Exception, SystemExit):
        pass
    for role, (_, size, _, digest, length) in FILES.items():
        cfg = config[role]
        left, replay, first, before = _version(store, role, cfg, "selected", cfg["sha256"], size)
        right, _, second, after = _version(store, role, cfg, "candidate", digest, length)
        report["diagnostics"][role] = dict(selected=before, candidate=after)
        if first or second:
            # Preserve the original first failure label. Keep positive evidence
            # from either independent scan without manufacturing a difference.
            result = dict(unverified=first or second)
            if left is not None:
                result["selected"] = left.summary()
            if replay is not None:
                result["prior_parser_matches"] = replay
            if right is not None:
                result["candidate"] = right.summary()
        else:
            result = _compare(left, right, replay, links=_linked(report))
        report["series"][role] = result
    return report


def _complete(report):
    """Require positive measurements on all four grids and both prior replays."""
    try:
        if (report["revision"] != REVISION or report["pair"] != PAIR or not _linked(report)
                or type(report["indexed_captures"]) is not int or report["indexed_captures"] != 5
                or report["series"].keys() != report["diagnostics"].keys() or report["series"].keys() != FILES.keys()
                or report["reference_day"] is not None
                or any(type(report[k]) is not int or report[k] for k in ("approvals", "bindings", "publications", "writes"))):
            return False
        for role, pair in report["series"].items():
            trace = report["diagnostics"][role]
            if ("unverified" in pair or pair["prior_parser_matches"] is not True
                    or pair["complete_comparison"] is not True or trace.keys() != {"selected", "candidate"}):
                return False
            for version, info in trace.items():
                readings = pair[version]
                if (info["stage"] != "measured" or info["coverage"] != "covered"
                        or info["package"] not in {"xml", "print_settings"}
                        or not {info["styled_blanks"], info["empty_shared"]} <= {"present", "absent"}
                        or (info["empty_shared"] == "present" and info["styled_blanks"] != "present")
                        or any(type(v) is not int or v < 0 for v in readings.values())
                        or readings["ordered_ten"] != 1 or readings["headers"] != 10 or readings["titles"] != 10
                        or any(readings[k] for k in ("unknown", "held", "repeated_group_sections",
                                                     "cell_disagreements", "affected_rows", "hidden_content"))
                        or not 0 < readings["grouped_tuples"] <= readings["sector_rows"]
                        or sum(readings[k] for k in ("blank", "markers", "titles", "headers", "preamble",
                                                     "sector_rows")) != readings["sheet_rows"]):
                    return False
            prefix = "_EXPECTED_" + role.upper()
            if (pair["selected"]["sector_rows"] != getattr(original, prefix + "_SOURCE_ROWS")
                    or pair["selected"]["grouped_tuples"] != getattr(original, prefix + "_RECORDS")):
                return False
            for key, field in (("typed_sector_rows", "sector_rows"), ("groups_with_sections", "grouped_tuples")):
                counts = pair[key]
                if (counts.keys() != {"selected_only", "candidate_only", "shared"}
                        or any(type(v) is not int or v < 0 for v in counts.values())
                        or any(counts[v + "_only"] + counts["shared"] != pair[v][field] for v in trace)):
                    return False
        return True
    except (KeyError, AttributeError, TypeError):
        return False


def _index():
    local = dict(GIT_NO_LAZY_FETCH="1", PATH=os.environ["PATH"])
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], env=local, timeout=10)
    _require(revision.decode().strip() == os.environ["GITHUB_SHA"])
    data = subprocess.check_output(["git", "show", REVISION + ":state.json"], env=local, timeout=60)
    _require(verify_index(data) == 5)
    return 5


def main():
    from review_current_holds import _trusted
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    marker = "[grosseto-grid]"
    repo = "colazeta/italian-anti-mafia-whitelist"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if os.getenv("GITHUB_REPOSITORY") != repo or not _trusted(marker):
            return 1
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        if (event["repository"]["full_name"] != repo or event["ref"] != "refs/heads/main"
                or event["after"] != os.environ["GITHUB_SHA"]
                or "[grosseto-notes]" in event["head_commit"]["message"].casefold()
                or event["head_commit"]["message"].count(marker) != 1
                or event["head_commit"]["message"].split().count(marker) != 1):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            captures = _index()
            cfg = StoreConfig.from_env()
            report = run(EvidenceStore(client_for(cfg), cfg))
            report["indexed_captures"] = captures
            result = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
            _require(len(result) < 8000)
        print("grosseto_grid", result)
        return int(not _complete(report))
    except (Exception, SystemExit):
        print("grosseto_grid unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    import sys
    raise SystemExit(main() if not sys.argv[1:] else 1)
