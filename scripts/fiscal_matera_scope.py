"""Read-only Matera review. Keep attachment labels, row status and procedure evidence separate."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

import openpyxl

import matera_timeline as history
from white_list_archive.acquisition import (
    capture_bindings, dec03_landing_review as landing, novara_dec08_local_context as context,
    paired_discovery, population_scope, replacement_evidence as dates,
)
from white_list_archive.parsers import matera_openxml as july


mt = history.mt
MARKER = "[matera-scope]"
REPO = "colazeta/italian-anti-mafia-whitelist"
STATE = "506e681e4b7ac85ac57ede4c2845612c982216d1"
INDEX = "1748adb3402d2cf4ac8ec3fd0cbee5206526f29a91ea378f95abb7090cbd594f"
REVIEW = "cb062930ac4cc383b712c575e8dc77d53c0a708e"
PROFILE = "c146d8eeb907f923d2a69e6995b2a306dc6eda341c5a2223cb1d156b5a49f29d"
# Indices within the frozen HTML history, not dates attributed to the workbooks.
PAGES = {"2026-10-15": 18, "2026-10-16": 19, "2026-10-17": 20, "2026-12-29": 104}
FIRST = "2026-10-16"
SHAPES = {"listed": (288, 10), "applicant": (101, 6)}
STATUSES = {"listed": {"listed": 254, "request": 33}, "applicant": {"request": 33, "update": 67}}
PREVIOUS = {"listed": history.HISTORY["listed_2"][1], "applicant": history.HISTORY["requests"][1]}


def _require(ok):
    if not ok:
        raise ValueError("Frozen Matera evidence differs")


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def _index():
    from review_quarantines_914 import read
    snapshot = read(STATE, "state.json")["robots"]["matera"]
    _require(_digest(snapshot) == INDEX and snapshot["authority_key"] == "matera"
             and not snapshot["errors"] and not snapshot["pending_urls"] and not snapshot["pending_queue"])
    resources = snapshot["resources"]
    pages = {}
    for day, slot in PAGES.items():
        row = resources[mt.PAGE]["capture_history"][slot]
        _require(row["captured_at"][:10] == day and row["content_type"].startswith("text/html")
                 and 0 < row["byte_size"] <= landing.MAX_HTML)
        pages[day] = dict(url=mt.PAGE, state=row)

    originals, receipts = {}, {}
    for role, (url, capture, size, digest) in mt.PINS.items():
        entries = resources[url]["capture_history"]
        review, = [e for e in entries if e["capture_id"] == capture]
        _require(review["sha256"] == digest and review["byte_size"] == size)
        receipts[role] = dict(url=url, capture_id=capture, byte_size=size, sha256=digest,
                              source_key=review["source_key"], captured_at=review["captured_at"])
        if role == "page":
            continue
        _require(len(entries) == len({e["capture_id"] for e in entries}) == 100
                 and entries[0]["captured_at"][:10] == FIRST and entries[-1]["captured_at"][:10] == "2026-12-29"
                 and all(e["sha256"] == digest and e["byte_size"] == size for e in entries))
        originals[role] = dict(url=url, state=entries[0])
        before_url, uid, length, old_sha = PREVIOUS[role]
        old = resources[before_url]["capture_history"][-1]
        _require((old["capture_id"], old["byte_size"], old["sha256"]) == (uid, length, old_sha))
        for day, doc in (("2026-10-15", old), (FIRST, entries[0])):
            start = datetime.fromisoformat(pages[day]["state"]["captured_at"])
            _require(start < datetime.fromisoformat(doc["captured_at"]) <= start + timedelta(seconds=15))
    for entry in (*pages.values(), *originals.values()):
        row = entry["state"]
        _require(row["source_key"] == "matera-robot-discovery" and row["http_status"] == 200
                 and row["reference_date"] is None)
    _require(population_scope.needs_review({k: mt.PINS[k][3] for k in SHAPES}))
    return pages, originals, receipts


class _Links(context._Probe):
    """Use the bounded local-context reader without attributing the surrounding page date."""
    def handle_starttag(self, tag, attrs):
        if tag == "base" and "href" in dict(attrs):
            raise ValueError("Unexpected base")
        if tag == "a":
            _require(sum(k == "href" for k, _ in attrs) <= 1)
        super().handle_starttag(tag, attrs)


_PUBLISHED = re.compile(r"\b(?:pubblicat[oaie]\s+(?:il|in data)|data\s+(?:di\s+)?pubblicazione)"
                        r"\s*[:\-]?\s*")
_EDITION = re.compile(r"\b(?:aggiornat[oaie]\s+(?:al\b|all['’]|alla data del\b)|"
                      r"aggiornamento\s+(?:al|del)\b|edizione\s+del\b|"
                      r"(?:elenco|situazione|iscritt[ei]|richiedent[ie])\s+al\b)\s*[:\-]?\s*")
_UNBOUND = re.compile(r"\b(?:pagina|ultimo aggiornamento|sito web|copyright)\b|@|\.(?:pdf|xlsx?|docx?)\b")


def _clue(labels, pattern, observed):
    found = set()
    for label in labels:
        if _UNBOUND.search(label) or dates.TOKEN.search(label) or len(label) > 400:
            continue
        for cue in pattern.finditer(label):
            stamp = dates.DAY.match(label, cue.end())
            if stamp is None:
                continue
            anchors = {m.end() for matcher in (_EDITION, _PUBLISHED) for m in matcher.finditer(label)}
            if any(day.start() not in anchors for day in dates.DAY.finditer(label)):
                return "ambiguous"
            try:
                found.add(dates._day(stamp))
            except ValueError:
                return "ambiguous"
    if not found:
        return None
    if len(found) != 1:
        return "ambiguous"
    value, = found
    return value if value <= observed else "after_capture"


def _signal(link, observed):
    label = context._normalise(link.parts)
    blocks = {context._normalise(c.parts) for c in link.contexts
              if not c.overflow and not c.unrelated_links and c.links == 1 and len(c.roles) == 1}
    labels = [label, *blocks]
    roles = {capture_bindings._role(x, "matera") for x in labels}
    roles.discard(None)
    indicator = next(iter(roles)) if len(roles) == 1 else "conflict" if roles else "undetermined"
    _require(indicator in {"listed", "applicant", "ambiguous_combined", "conflict", "undetermined"})
    update = any(re.search(r"\b(?:in aggiornamento|richieste? di aggiornamento|rinnovo)\b", s)
                 for s in labels if not _UNBOUND.search(s))
    result = dict(wording=indicator, update_wording=update, local_context=any(blocks))
    for kind, pattern in (("edition", _EDITION), ("publication", _PUBLISHED)):
        result[kind+"_clue"] = _clue(labels, pattern, observed)
        result[kind+"_locations"] = [where for where, texts in (("anchor", [label]), ("context", blocks))
                                    if _clue(texts, pattern, observed)]
    return result


def _page(raw, day):
    _require(0 < len(raw) <= landing.MAX_HTML)
    targets = {mt.PINS[k][0]: k for k in SHAPES}
    targets.update({p[0]: "previous_" + k for k, p in PREVIOUS.items()})
    visible = _Links(mt.PAGE, targets)
    direct = landing._Anchors(mt.PAGE, targets)
    for parser in (visible, direct):
        parser.feed(raw.decode("utf-8-sig"))
        parser.close()
    _require(direct.current is None)
    observed = {}
    for url, key in targets.items():
        links = visible.links[url]
        if (len(links) > 1 or any(not link.closed for link in links)
                or [context._normalise(link.parts) for link in links] != direct.labels[url]):
            observed[key] = {"anchor": "ambiguous"}
        elif not links:
            observed[key] = {"anchor": "absent"}
        else:
            observed[key] = dict(anchor="unique", **_signal(links[0], day))
    return observed


def _links(store, pages):
    results = {}
    for day, entry in pages.items():
        try:
            body, _ = paired_discovery._verify(store, entry)
            results[day] = _page(body, day)
        except Exception:
            results[day] = None
    def transition(day, current):
        prefix, opposite = ("", "previous_") if current else ("previous_", "")
        return bool(results[day] and all(results[day][prefix+k]["anchor"] == "unique"
                    and results[day][opposite+k]["anchor"] == "absent" for k in SHAPES))
    return dict(pages=results, verified_pages=sum(bool(v) for v in results.values()),
                previous_pair_only=transition("2026-10-15", False),
                current_pair_only=all(transition(day, True) for day in PAGES if day >= FIRST))


# Only fields bearing their own unambiguous heading may support a procedure.
# The historical spelling "inizo" is preserved in the selected July reader.
FIELDS = {
    "start": {"datainizoiscrizione", "datainizioiscrizione", "dataiscrizione", "datadiiscrizione"},
    "expiry": {"datascadenza", "datadiscadenza"},
    "application": {"datapresentazioneistanza", "datadipresentazioneistanza",
                    "datapresentazionedellistanza", "datapresentazionedomanda"},
    "protocol": {"protocollorichiesta", "protocolloistanza"},
    "sectors": {"settoridiiscrizione", "settoririchiesti"},
}


def _literal(cell, grid):
    text = mt.prior.reader.literal(cell)
    if text or cell.data_type in {"s", "f"}:
        _require(text == grid.get(cell.coordinate, ""))
    return text


def _calendar(cell, grid, epoch):
    """No cached formula, untyped serial or inferred date from another field."""
    value = cell.value
    if isinstance(value, date):
        if isinstance(value, datetime) and value.time() != datetime.min.time():
            return ""
        raw = grid.get(cell.coordinate, "")
        if re.fullmatch(r"[0-9]+(?:\.0+)?", raw):
            _require(float(raw) == openpyxl.utils.datetime.to_excel(value, epoch))
        else:
            _require(raw in {value.isoformat(), value.isoformat()[:10]})
        return value.isoformat()[:10]
    return july._source_date(_literal(cell, grid))


def _journal(store, receipts):
    data = history.review(store)
    _require(data["revision"] == REVIEW and data["edition_verified"] is False
             and _digest(data["counts"]) == PROFILE and data["originals"] == receipts)
    by_address = {role: {} for role in SHAPES}
    for item in data["journal"]:
        row = item["row"]
        fields = row["source_fields"]
        facts = fields["confirmed"]
        position = (facts["sheet"], facts["row"])
        target = by_address[item["role"]]
        _require(position == tuple(fields["physical_position"]) and position not in target
                 and fields["fiscal_cells"] == [facts["fiscal"]] and facts["scheme"] == "cf"
                 and row["name"] == facts["name"] and facts["status"] in STATUSES[item["role"]])
        target[position] = row
    return by_address


def _extent(raw, role, sheet, grid):
    """Distinguish a declared, empty right margin from a change of physical cells."""
    n, width = SHAPES[role]
    # The last three columns of the July listing can contain repeated notes.
    # A missing physical column is never assumed to exist, even if it is in
    # dimension.ref. All six columns of the other file are mandatory.
    minimum = len(july._LISTED_HEADER) if role == "listed" else width
    _require(sheet.sheet_state == "visible" and sheet.max_row == n
             and minimum <= sheet.max_column <= width and grid)
    cells = [openpyxl.utils.cell.coordinate_to_tuple(address) for address in grid]
    _require(all(1 <= i <= n and 1 <= j <= sheet.max_column for i, j in cells)
             and max(i for i, _ in cells) == n and max(j for _, j in cells) == sheet.max_column)
    reference = openpyxl.load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        frozen, = reference.worksheets
        _require(frozen.sheet_state == "visible" and (frozen.max_row, frozen.max_column) == (n, width)
                 and frozen.title == sheet.title)
    finally:
        reference.close()


def _workbook(raw, role, journal, *, phase=None):
    """Report only the type of check in progress, never a row, value or exception."""
    if phase is None:
        phase = {}
    phase["check"] = "journal_positions"
    n = SHAPES[role][0]
    _require(set(journal) == {(1, i) for i in range(2, n+1)})
    phase["check"] = "zip_bounds"
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        _require(len({m.filename for m in members}) == len(members) <= 500
                 and sum(m.file_size for m in members) <= 40_000_000
                 and not any(m.flag_bits & 1 or m.filename.startswith("xl/externalLinks/") for m in members))
    phase["check"] = "xml_addresses"
    (index, grid), = mt.xml_sheets(raw)
    phase["check"] = "workbook_reader"
    book = openpyxl.load_workbook(BytesIO(raw), read_only=False, data_only=False, keep_links=False)
    records, unique = {}, set()
    try:
        phase["check"] = "sheet_count"
        sheet, = book.worksheets
        phase["check"] = "sheet_extent"
        _require(index == 1)
        _extent(raw, role, sheet, grid)
        phase["check"] = "heading_literals"
        labels = [re.sub(r"[\s_'’.-]", "", _literal(c, grid).casefold()) for c in sheet[1]]
        phase["check"] = "layout"
        authority, fiscal, company = mt.prior.reader.matera_layout(labels)
        phase["check"] = "status_column"
        status, = [j for j, v in enumerate(labels) if v in {"statoiscrizione", "stato", "statoistanza"}]
        phase["check"] = "scheme"
        _require(labels[fiscal] in {"codicefiscale", "cf"})
        columns = [authority, fiscal, company, status]
        head = [openpyxl.utils.get_column_letter(i+1) for i in columns]
        fields = {}
        for key, names in FIELDS.items():
            hits = [j for j, label in enumerate(labels) if label in names]
            if len(hits) == 1:
                fields[key] = hits[0]
        used = {j+1 for j in (*columns, *fields.values())}
        phase["check"] = "visibility"
        _require(not any(d.hidden and any(d.min <= j <= d.max for j in used)
                         for d in sheet.column_dimensions.values()))
        phase["check"] = "row_visibility"
        _require(not any(r.hidden for r in sheet.row_dimensions.values()))
        phase["check"] = "cell_merges"
        _require(not any(any(r.min_col <= j <= r.max_col for j in used) for r in sheet.merged_cells.ranges))
        for i, line in enumerate(sheet.iter_rows(min_row=2), 2):
            row = journal[1, i]
            facts = row["source_fields"]["confirmed"]
            phase["check"] = "anchor_literals"
            owner, code, name, state = [_literal(line[j], grid) for j in columns]
            phase["check"] = "authority"
            _require(owner.casefold() in {"mt", "matera", "prefettura di matera"})
            phase["check"] = "journal_literals"
            _require(name == facts["name"] and code == facts["fiscal"] and facts["columns"] == head)
            phase["check"] = "status_literal"
            _require(re.fullmatch(r"[A-Za-z_ ]+", state) and mt.STATUSES.get(mt.normal(state)) == facts["status"])
            phase["check"] = "identity"
            identity = history.identity(row)
            phase["check"] = "uniqueness"
            _require(identity not in records and identity[0] not in unique)
            unique.add(identity[0])
            values = {}
            for key, j in fields.items():
                cell = line[j]
                if key in {"application", "start", "expiry"}:
                    phase["check"] = "calendar"
                    values[key] = _calendar(cell, grid, book.epoch)
                else:
                    phase["check"] = "procedure_literal"
                    value = _literal(cell, grid)
                    if key == "sectors":
                        try:
                            values[key] = tuple(july._sections(value))
                        except RuntimeError:
                            values[key] = ()
                    elif re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{2,99}", value) and re.search(r"[1-9]", value):
                        values[key] = value
            phase["check"] = "date_order"
            start, end = values.get("start"), values.get("expiry")
            values["listing_pair"] = bool(start and end and start <= FIRST and start <= end)
            if start and start > FIRST:
                values["start"] = ""
            if values.get("application", "") > FIRST:
                values["application"] = ""
            records[identity] = dict(values, status=facts["status"], literal=(code, name, state))
    finally:
        book.close()
    phase["check"] = "status_counts"
    _require(Counter(r["status"] for r in records.values()) == STATUSES[role])
    return records, sorted(fields)


def _counts(total, **values):
    """Only disclose complete or empty coverage on the frozen denominators.

    The sheets and their intersections share rows. Even widely spaced counts
    could expose a small residual by inclusion-exclusion across three reports.
    """
    _require(total in {254, 67, 33, 21} and all(type(v) is int and 0 <= v <= total for v in values.values()))
    return dict(rows=total, **{k: "partial" if 0 < v < total else v for k, v in values.items()})


def _coverage(records):
    summary = {}
    for status in sorted({v["status"] for v in records.values()}):
        group = [v for v in records.values() if v["status"] == status]
        summary[status] = _counts(len(group), **{
            k: sum(bool(v.get(k)) for v in group)
            for k in ("start", "expiry", "listing_pair", "application", "protocol", "sectors")})
    return summary


def _overlap(first, second):
    """Compare procedure fields only within the already reviewed, unique name/code pairs."""
    shared = first.keys() & second.keys()
    requests = [k for k in shared if first[k]["status"] == second[k]["status"] == "request"]
    updates = [k for k in shared if first[k]["status"] == "listed" and second[k]["status"] == "update"]
    _require(len(shared) == 54 and len(requests) == 33 and len(updates) == 21)
    frequencies = [Counter(v.get("protocol") for v in group.values()) for group in (first, second)]
    matched = Counter()
    for k in requests:
        a, b = first[k], second[k]
        same = a["literal"] == b["literal"]
        matched["literal_fields"] += same
        complete = same
        for field in ("application", "protocol", "sectors"):
            value = a.get(field)
            comparable = bool(value and b.get(field))
            equal = comparable and value == b[field]
            matched[field + "_comparable"] += comparable
            matched[field + "_conflicting"] += comparable and not equal
            if field == "protocol":
                equal = equal and all(counts[value] == 1 for counts in frequencies)
            matched[field + "_confirmed"] += equal
            complete = complete and equal
        matched["all_fields"] += complete
    return dict(requests=_counts(len(requests), **matched),
                distinct_statuses=_counts(len(updates), both_dated=sum(
                    bool(first[k]["listing_pair"] and second[k].get("application")) for k in updates)))


def _replay(raw, role, journal):
    """An independent reproduction of the pinned result, never a field-check fallback."""
    try:
        config = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
        cfg, = [s for s in config if s["sha256"] == mt.BASE[role]]
        rows, proof = mt.inspect(raw, role, cfg)
        evidence = {}
        for row in rows:
            address = tuple(row["source_fields"]["physical_position"])
            _require(address not in evidence)
            evidence[address] = row["source_fields"]["confirmed"]
        expected = {key: row["source_fields"]["confirmed"] for key, row in journal.items()}
        _require(proof["held"] == 0 and len(rows) == SHAPES[role][0] - 1
                 and evidence == expected and proof["cf_valid"] == len(rows))
        return "confirmed"
    except (Exception, SystemExit):
        return "unverified"


def _procedures(store, originals, receipts):
    try:
        journal = _journal(store, receipts)
    except Exception:
        return dict(previous_verified=False, files={}, overlap=None)
    records, reports = {}, {}
    for role, entry in originals.items():
        stage, phase, replay = "original_unverified", {}, "unverified"
        try:
            raw, _ = paired_discovery._verify(store, entry)
            stage = "fields_unverified"
            replay = _replay(raw, role, journal[role])
            group, headings = _workbook(raw, role, journal[role], phase=phase)
            phase["check"] = "previous_reader"
            _require(replay == "confirmed")
            phase["check"] = "coverage"
            reports[role] = dict(state="measured", fields=headings, by_status=_coverage(group))
            records[role] = group
        except Exception:
            reports[role] = dict(state=stage)
            if stage == "fields_unverified":
                reports[role].update(previous_reader=replay, check=phase.get("check", "unverified"))
    overlap = None
    if records.keys() == SHAPES.keys():
        try:
            overlap = _overlap(records["listed"], records["applicant"])
        except ValueError:
            pass  # The two independent sheet measurements remain available.
    return dict(previous_verified=True, files=reports, overlap=overlap)


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            pages, originals, receipts = _index()
            links = _links(store, pages)
            procedures = _procedures(store, originals, receipts)
    finally:
        logging.disable(previous)
    return dict(scope="matera_mixed_attachment", state_revision=STATE, previous_job=161914527451,
                previous_receipt=history.REVIEW, links=links, procedures=procedures,
                complete=links["verified_pages"] == len(PAGES) and procedures["overlap"] is not None,
                edition_verified=False, publication_approved=False, bindings=0, promotions=0, writes=0)


def _revision():
    from review_current_holds import _trusted
    sha = os.environ["GITHUB_SHA"]
    _require(_trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == REPO)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPO
             and event["after"] == sha and event["head_commit"]["message"].split().count(MARKER) == 1)
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                        timeout=10, stderr=subprocess.DEVNULL,
                                        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    label = "matera_scope_161914527451"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = _revision()
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            message = json.dumps(dict(result, revision=revision), sort_keys=True)
            _require(len(message) <= 16000)
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return int(not result["complete"])


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
