"""Private, reversible comparison of Prato occurrences. A shared token never establishes identity."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys


# Isolated Python omits the script directory. Delay the document readers until after _child's limits.
if __name__ == "__main__" and sys.argv[1:] == ["--read"]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import fiscal_prato_roles as old

MARKER = old.RECONCILIATION
METHOD = "prato_literal_occurrences_v1"
JOB = 162312285455
REVISION = "4a87231c871f8f7a1d6b9767b3d7a2109727c343"
PROFILE = "22621bb502c42ba5c4c3a83c2910aee3317a8cb86a0da409c9ebd59482974fd5"
INPUTS = "eabb779501e5de1cd261bc84c92d2ff2a1ea2abf666492bb8b1b32c717bf038f"
CODE = "493953deba81b05bedb43168b60266f1772e3974"
STATE = "2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a"
ZERO = dict(dates_assigned=0, approvals=0, publications=0, archive_writes=0, quarantine_changes=0,
            identifier_assignments=0, merged_positions=0)
CHECKS = {"unique_section", "one_literal_per_token", "party_cells", "fiscal_members", "fiscal_text",
          "calendar_days", "calendar_cells", "status_cells"}
CAUSES = {"same_section", "party_cells", "fiscal_members", "fiscal_text", "calendar_days",
          "calendar_notation", "status_cells", "combined"}
CROSS = {"review", "no_common_token", "shared_first_four", "shared_with_differences", "mixed"}


def _require(ok):
    if not ok:
        raise ValueError("Unverified Prato comparison")


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _pinned(previous):
    _require(type(previous) is dict and old._complete(previous) and _digest(previous) == PROFILE)


def _scope():
    _require((old.CODE, old.STATE, old.OBSERVED, old.INPUTS) == (CODE, STATE, "2026-12-22", INPUTS))


@dataclass(frozen=True, repr=False)
class Literal:
    role: str
    cells: tuple
    spans: tuple

    @property
    def tokens(self):
        # Case folding is confined to the same fiscal comparison as in the original review.
        return tuple(self.cells[3][a:b].upper() for a, b in self.spans)


@dataclass(frozen=True, repr=False)
class Position:
    original: str
    coordinate: tuple
    header: tuple
    section: tuple
    activity: str


def _literal(role, row):
    """Independently preserve every non-space token and its original offsets, including leading zeroes."""
    import fiscal_prato_cells as f

    _require(role in old.ROLES and type(row) is tuple and len(row) == 7
             and all(type(row[i]) is str for i in (0, 1, 2, 3, 6)))
    spans = tuple(m.span() for m in re.finditer(r"\S+", row[3]))
    item = Literal(role, row, spans)
    tokens = item.tokens
    _require(tokens and tokens == f._tokens(row[3]) and len(set(tokens)) == len(tokens))
    for (a, b), token in zip(spans, tokens, strict=True):
        _require(row[3][a:b].isascii() and f.TOKEN.fullmatch(token)
                 and (f.valid_number(token) or f.valid_cf(token)))
    return item


def _positions(role, digest, reading):
    """Every observation keeps its role, sheet or native DOC row and complete activity field."""
    import fiscal_prato_cells as f

    listed = role == "listed"
    start = 6 if listed else 2
    sections = len(f.prato._ROMAN) if listed else 1
    _require(not reading.blocked and re.fullmatch("[a-f0-9]{64}", digest))
    positions = {}
    for (sheet, n), row in reading.rows.items():
        _require(type(sheet) is int and type(n) is int and 1 <= sheet <= sections and 1 <= n <= 12000)
        if n < start or not any(cell != "" for cell in row):
            continue
        item = _literal(role, row)
        header = reading.rows[sheet, start-1]
        section = reading.rows[sheet, 4] if listed else ()
        if listed:
            activity = f.prato._section_activity(f._text(section[0]), f.prato._ROMAN[sheet-1])
        else:
            activity = row[4]
        _require(type(activity) is str and activity.strip() and
                 all(type(row[i]) in (date, str) and f._calendar(row[i]) for i in ((4, 5) if listed else (5,))))
        key = Position(digest, (sheet, n), header, section, activity)
        positions[key] = item
    _require(positions)
    return positions


def _ledger(role, digest, first, second):
    """Factor strictly equal seven-cell tuples and re-expand against the independent reading."""
    import fiscal_prato_cells as f

    _require(first is not second and first.rows is not second.rows and f._header(role, first, second))
    left = _positions(role, digest, first)
    right = _positions(role, digest, second)
    groups = defaultdict(list)
    for position, item in left.items():
        groups[item].append(position)
    reconstructed = {p: item for item, slots in groups.items() for p in slots}
    _require(len(left) == sum(map(len, groups.values())) == len(reconstructed) and reconstructed == right)
    return groups


def _components(literals):
    """Use shared tokens only to veto a match. Never move a field between literal groups."""
    by_token = defaultdict(set)
    unseen = set(literals)
    for item in unseen:
        for token in item.tokens:
            by_token[token].add(item)
    while unseen:
        stack = [unseen.pop()]
        group = set()
        while stack:
            item = stack.pop()
            group.add(item)
            for token in item.tokens:
                for other in by_token.pop(token, ()):
                    if other in unseen:
                        unseen.remove(other)
                        stack.append(other)
        yield group
    _require(not by_token)


def _defects(component, groups):
    """Separate raw variants from calendar discrepancies without changing a field."""
    import fiscal_prato_cells as f

    defects = set()
    if any(len({p.coordinate[0] for p in groups[item]}) != len(groups[item]) for item in component):
        defects.add("same_section")
    if len(component) == 1:
        return defects
    _require(all(item.role == "listed" for item in component))
    rows = [item.cells for item in component]
    if len({r[:3] for r in rows}) > 1:
        defects.add("party_cells")
    if len({frozenset(item.tokens) for item in component}) > 1:
        defects.add("fiscal_members")
    elif len({r[3] for r in rows}) > 1:
        defects.add("fiscal_text")
    if len({r[4:6] for r in rows}) > 1:
        days = {tuple(f.prato._source_date(v)[0] for v in r[4:6]) for r in rows}
        defects.add("calendar_days" if len(days) > 1 else "calendar_notation")
    if len({r[6] for r in rows}) > 1:
        defects.add("status_cells")
    _require(defects - {"same_section"})
    return defects


def _failed_gates(defects):
    failed = defects & CHECKS
    if "same_section" in defects:
        failed.add("unique_section")
    if defects - {"same_section"}:
        failed.add("one_literal_per_token")
    if "fiscal_members" in defects:
        failed.add("fiscal_text")
    if defects & {"calendar_days", "calendar_notation"}:
        failed.add("calendar_cells")
    return failed


def _role(role, groups, previous):
    from white_list_archive.acquisition.reuse_evidence import MIN_GROUP

    # A component can span several sections, fields and codes. It counts only once for disclosure.
    problems = Counter()
    sectors = families = 0
    _require(all(k.role == role for k in groups) and any(len(k.tokens) > 1 for k in groups))
    for component in _components(groups):
        families += 1
        defects = _defects(component, groups)
        if not defects:
            only, = component
            sectors += len(groups[only]) > 1
            continue
        problems[frozenset(defects)] += 1
    _require(bool(problems) == (previous["reconciliation"] == "review")
             and previous["checksums"] == "checked" and previous["formal"] == "review")
    # Protect even the distinct combinations behind "combined". Suppress the gates together
    # with the causes so their complement cannot identify a rare type of discrepancy.
    sizes = [sectors, families-sectors-problems.total(), *problems.values()]
    disclose = families >= MIN_GROUP and all(n == 0 or n >= MIN_GROUP for n in sizes)
    failed = _failed_gates(set().union(*problems))
    checks = {k: "checked" if disclose and k not in failed else "review" for k in CHECKS}
    outcome = dict(round_trip="checked", fiscal_fields="ordered_literals", attribution="review", checks=checks)
    if role == "listed":
        outcome["isolated_sectors"] = "checked" if min(sectors, families-sectors) >= MIN_GROUP else "review"
        causes = {next(iter(keys)) if len(keys) == 1 else "combined" for keys in problems}
        outcome["causes"] = sorted(causes) if disclose else []
    return outcome


def _cross(ledgers):
    """Disjoint sets concern the printed tokens, never the companies or their legal positions."""
    from white_list_archive.acquisition.reuse_evidence import MIN_GROUP

    whole = token_only = 0
    exclusive = Counter()
    for part in _components(k for ledger in ledgers.values() for k in ledger):
        roles = {k.role for k in part}
        if len(roles) == 1:
            exclusive[next(iter(roles))] += 1
        elif len({k.cells[:4] for k in part}) == 1:
            whole += 1
        else:
            token_only += 1
    if min(exclusive[role] for role in old.ROLES) < MIN_GROUP:
        return "review"
    if not (whole or token_only):
        return "no_common_token"
    if any(0 < n < MIN_GROUP for n in (whole, token_only)):
        return "review"
    return "mixed" if whole and token_only else "shared_first_four" if whole else "shared_with_differences"


def _measure(meta, chunks):
    import fiscal_prato_cells as f

    _scope()
    old._check(meta, chunks)
    readings = {}

    def capture(role, first, second):
        _require(role in old.ROLES and role not in readings)
        readings[role] = (first, second)

    previous = dict(old.CLOSED, results=f.compare(meta, chunks, old.OBSERVED, observer=capture))
    _pinned(previous)
    _require(readings.keys() == set(old.ROLES))
    ledgers = {role: _ledger(role, meta[role][-1], *readings[role]) for role in old.ROLES}
    results = {role: _role(role, ledgers[role], previous["results"][role]) for role in old.ROLES}
    results["cross_role_literals"] = _cross(ledgers)
    return _validate(dict(method=METHOD, previous_revision=REVISION, previous_job=JOB,
                          previous=previous, results=results, **ZERO))


def _validate(report):
    _require(type(report) is dict and report.keys() == ZERO.keys() | {
        "method", "previous_revision", "previous_job", "previous", "results"})
    _require(report["method"] == METHOD and type(report["previous_job"]) is int and report["previous_job"] == JOB
             and report["previous_revision"] == REVISION
             and all(type(report[k]) is int and report[k] == 0 for k in ZERO))
    _pinned(report["previous"])
    results = report["results"]
    _require(type(results) is dict and results.keys() == {*old.ROLES, "cross_role_literals"}
             and type(results["cross_role_literals"]) is str and results["cross_role_literals"] in CROSS)
    for role in old.ROLES:
        row = results[role]
        keys = {"round_trip", "fiscal_fields", "attribution", "checks"}
        if role == "listed":
            keys.update(("isolated_sectors", "causes"))
        _require(type(row) is dict and row.keys() == keys and row["round_trip"] == "checked"
                 and row["fiscal_fields"] == "ordered_literals" and row["attribution"] == "review")
        checks = row["checks"]
        _require(type(checks) is dict and checks.keys() == CHECKS
                 and all(type(v) is str and v in {"checked", "review"} for v in checks.values()))
        failed = {k for k, v in checks.items() if v == "review"}
        if role == "applicant":
            _require(not failed or (failed == CHECKS and results["cross_role_literals"] == "review"))
            continue
        _require("unique_section" in failed or "one_literal_per_token" in failed)
        _require(("one_literal_per_token" in failed) == bool(failed - {"unique_section", "one_literal_per_token"}))
        _require("fiscal_members" not in failed or "fiscal_text" in failed)
        _require("calendar_days" not in failed or "calendar_cells" in failed)
        causes = row["causes"]
        _require(type(causes) is list and all(type(k) is str and k in CAUSES for k in causes)
                 and sorted(set(causes)) == causes and row["isolated_sectors"] in ("review", "checked"))
        expected = _failed_gates(set(causes) - {"combined"})
        if not causes:
            _require(failed == CHECKS)
        elif "combined" in causes:
            # Members imply textual divergence and calendar days imply cell divergence.
            independent = failed - {"one_literal_per_token", "fiscal_members", "calendar_days"}
            _require(expected <= failed and "one_literal_per_token" in failed and len(independent) >= 2)
        else:
            _require(expected == failed)
    return report


def _unique(items):
    result = dict(items)
    _require(len(result) == len(items))
    return result


def _compare(meta, chunks):
    from fiscal_pdf_dates import SAFE_ENV

    old._check(meta, chunks)
    envelope = json.dumps(meta).encode() + b"\n" + b"".join(v for role in old.ROLES for v in chunks[role])
    done = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--read"],
                          input=envelope, env=SAFE_ENV, timeout=130, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    _require(len(done.stdout) <= 4096)
    return _validate(json.loads(done.stdout, object_pairs_hook=_unique))


def run(store):
    """Four authenticated reads, one bounded child. No retries on a missing or divergent input."""
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from fiscal_pdf_dates import _read

            _scope()
            meta, entries = old.frozen_inputs()
            old._check(meta)
            _require(set(entries) == set(old.ROLES))
            seen = set()
            for role in old.ROLES:
                for entry, offset in zip(entries[role], (0, 4), strict=True):
                    state = entry["state"]
                    _require([entry["url"], state["byte_size"], state["sha256"]] == meta[role][offset:offset+3]
                             and state["capture_id"] and state["capture_id"] not in seen)
                    seen.add(state["capture_id"])
            chunks = {role: tuple(_read(store, item) for item in entries[role]) for role in old.ROLES}
            return _validate(_compare(meta, chunks))
    except (Exception, SystemExit):
        raise ValueError("Prato comparison unavailable") from None
    finally:
        logging.disable(previous)


def main():
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from review_current_holds import _trusted
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

            _require(os.getenv("GITHUB_REPOSITORY") == old.REPOSITORY and _trusted(MARKER))
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes(), object_pairs_hook=_unique)
            message = event["head_commit"]["message"]
            _require(event["repository"]["full_name"] == old.REPOSITORY and event["ref"] == "refs/heads/main"
                     and event["after"] == os.environ["GITHUB_SHA"] == event["head_commit"]["id"]
                     and message.split().count(MARKER) == message.casefold().count(MARKER) == 1
                     and old.MARKER not in message.casefold()
                     and subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10,
                                                 stderr=subprocess.DEVNULL).decode().strip() == event["after"])
            cfg = StoreConfig.from_env()
            result = _validate(run(EvidenceStore(client_for(cfg), cfg)))
            output = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
        print("prato_reconciliation_review", output)
        return 0
    except (Exception, SystemExit):
        print("prato_reconciliation_review unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    if sys.argv[1:] == ["--read"]:
        try:
            old._child(reader=_measure)
        except (Exception, SystemExit):
            raise SystemExit(1) from None
    else:
        raise SystemExit(main() if len(sys.argv) == 1 else 1)
