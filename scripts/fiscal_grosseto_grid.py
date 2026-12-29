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


def _agrees(node, cell, shared):
    """Check each literal directly in its OOXML cell. Do not execute or trust formula caches."""
    from fiscal_display import _value
    if node.find("{*}f") is not None or cell.data_type in ("f", "e", "b"):
        return False
    kind = node.get("t", "n")
    if kind == "inlineStr" and node.find("{*}is") is None:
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


def _sheet(raw):
    from fiscal_display import _xml, _paths
    with ZipFile(BytesIO(raw)) as archive:
        files = archive.infolist()
        _require(len(set(archive.namelist())) == len(files) <= 64
                 and sum(m.file_size for m in files) <= 8_000_000
                 and all(not m.flag_bits & 1 and not m.filename.endswith(".bin") for m in files))
        path, = _paths(archive, ["Foglio1"])
        shared = list(_xml(archive, "xl/sharedStrings.xml")) if "xl/sharedStrings.xml" in archive.namelist() else []
        doc = _xml(archive, path)
        cells, hidden = {}, set()
        for row in doc.findall("{*}sheetData/{*}row"):
            n = int(row.get("r"))
            _require(1 <= n <= 2000)
            if row.get("hidden") in ("true", "1"):
                hidden.add(n)
            for node in row.findall("{*}c"):
                ref = node.get("r")
                _require(re.fullmatch(r"[A-Z]" + str(n), ref) and ref not in cells)
                cells[ref] = node
    with closing(openpyxl.load_workbook(BytesIO(raw), read_only=True, keep_links=False)) as book:
        sheet, = book.worksheets
        _require(sheet.title == "Foglio1" and sheet.sheet_state == "visible"
                 and book.epoch.year == 1899 and 1 <= sheet.max_row <= 2000 and 1 <= sheet.max_column <= 26)
        mismatches, values, addressed = Counter(), {}, set()
        for n, line in enumerate(sheet.iter_rows(), 1):
            values[n] = tuple(cell.value for cell in line)
            for cell in line:
                address = getattr(cell, "coordinate", None)
                if address is not None:
                    _require(address in cells and address not in addressed)
                    addressed.add(address)
                    if not _agrees(cells[address], cell, shared):
                        mismatches[n] += 1
        _require(len(values) == sheet.max_row and addressed == set(cells))
    for column in doc.findall("{*}cols/{*}col"):
        _require(column.get("hidden") not in ("true", "1") or int(column.get("min")) > 7)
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


def _compare(left, right, replay):
    result = dict(selected=left.summary(), candidate=right.summary(), prior_parser_matches=replay,
                  complete_comparison=bool(replay and _covered(left) and _covered(right)))
    if result["complete_comparison"]:
        result.update(typed_sector_rows=_overlap(left.sectors, right.sectors),
                      groups_with_sections=_overlap(left.grouped(), right.grouped()))
    return result


def run(store):
    report = dict(revision=REVISION, pair=PAIR, series={}, landing_verified=False,
                  approvals=0, bindings=0, publications=0, writes=0, reference_day=None)
    config = _config()
    try:
        report["links"] = _anchors(_read(store, LANDING[1], LANDING[2], MAX_HTML))
        report["landing_verified"] = True
    except (Exception, SystemExit):
        pass
    for role, (_, size, _, digest, length) in FILES.items():
        cfg = config[role]
        stage = "selected_original"
        try:
            raw = _read(store, cfg["sha256"], size, 100000)
            stage = "selected_grid"
            left = _scan(role, *_sheet(raw))
            stage = "selected_parser"
            replay = _selected(raw, cfg, left) if _covered(left) else False
            stage = "candidate_original"
            new = _read(store, digest, length, 100000)
            stage = "candidate_grid"
            right = _scan(role, *_sheet(new))
            report["series"][role] = _compare(left, right, replay)
        except (Exception, SystemExit):
            report["series"][role] = {"unverified": stage}
    return report


def _complete(report):
    # Evidence of a measurement, never an exemption from date, content or admission rules.
    return (report["landing_verified"] and set(report["series"]) == set(FILES)
            and all("unverified" not in v and v["selected"]["sheet_rows"] and v["candidate"]["sheet_rows"]
                    for v in report["series"].values())
            and report["reference_day"] is None
            and all(report[key] == 0 for key in ("approvals", "bindings", "publications", "writes")))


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
