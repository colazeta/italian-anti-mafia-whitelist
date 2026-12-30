"""Reproduce the two Grosseto roles and compare listed cells without assigning a new status."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import sys

import fiscal_grosseto_grid as grid


MARKER = "[grosseto-notes]"
REPO = "colazeta/italian-anti-mafia-whitelist"
# #1055, run 52475651156, attempt 1, job 162337617864, grosseto_grid.
PRIOR = "d1b3db1c219baec6e55e74c74ac2444332802f5cb0afd34cd7594384730a56be"
SIZES = {"selected": (800, 762, 0), "candidate": (806, 761, 7)}


def _require(ok):
    if not ok:
        raise ValueError("Grosseto listed evidence held")


def _digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


class _Inputs:
    """Five exact reads. Retain the two listed grids solely within the job."""

    def __init__(self, store):
        self._store = store
        self._listed = {}
        self._expected = {grid.LANDING[1]: grid.LANDING[2]}
        for role, cfg in grid._config().items():
            _, before, _, other, after = grid.FILES[role]
            for key, n, version in ((cfg["sha256"], before, "selected"), (other, after, "candidate")):
                _require(key not in self._expected)
                self._expected[key] = n
                if role == "listed":
                    self._listed[key] = version
        _require(len(self._expected) == 5 and len(self._listed) == 2)
        self._bodies = {}

    def read_digest_verified(self, key):
        _require(key in self._expected)
        size = self._expected.pop(key)
        raw = grid._read(self._store, key, size, grid.MAX_HTML)
        if key in self._listed:
            self._bodies[self._listed[key]] = raw
        return raw

    def listed(self):
        _require(not self._expected and self._bodies.keys() == SIZES.keys())
        return self._bodies

    def close(self):
        self._bodies.clear()
        self._expected.clear()
        self._store = None


def _boundaries(rows):
    """Second pass using the actual header positions and their two preceding nonblank rows."""
    header = grid.HEADERS["listed"]
    visible = [i for i, line in rows.items() if any(map(grid._nonempty, line))]
    ranks = [k for k, n in enumerate(visible)
             if tuple(grid.original._clean(v).casefold() for v in rows[n][:7]) == header]
    _require(len(ranks) == 10 and ranks[0] == 5)
    _require(all(not any(map(grid._nonempty, rows[n][1:])) for n in visible[:3]))
    _require(grid.original._section_marker(rows[visible[2]][0]) == 1)
    for section, k in enumerate(ranks, 1):
        marker, title, labels = (rows[i] for i in visible[k - 2:k + 1])
        _require(grid.original._section_marker(marker[0]) == section
                 and grid._title(title[0], section)
                 and not any(map(grid._nonempty, marker[1:] + title[1:] + labels[7:])))
        end = ranks[section] - 2 if section < 10 else len(visible)
        _require(k < end)
        for n in visible[k + 1:end]:
            yield section, n


def _occurrences(raw, version, prior):
    rows, mismatches, hidden = grid._sheet(raw)
    size, admissible, notes = SIZES[version]
    _require(list(rows) == list(range(1, size + 1)) and not mismatches)
    scan = grid._scan("listed", rows, mismatches, hidden)
    _require(_digest(scan.summary()) == _digest(prior)
             and scan.counts["held"] == scan.counts["held_note"] == notes
             and not scan.counts["unknown"] and scan.counts["ordered_ten"] == 1
             and scan.sectors.total() == admissible)
    observed, unresolved = Counter(), Counter()
    membership = {(s, n): key for key, locs in scan.groups.items() for s, n in locs}
    _require(len(membership) == admissible)
    addresses = set()
    for section, n in _boundaries(rows):
        line = rows[n]
        _require(n not in addresses and n not in hidden and len(line) >= 7
                 and not any(map(grid._nonempty, line[7:])))
        addresses.add(n)
        cells = line[:7]
        occurrence = section, tuple(map(grid._literal, cells))
        key, reason = grid._candidate_key(cells, "listed")
        if reason == "note":
            _require(key is None and (section, n) not in membership
                     and type(cells[6]) is str and grid._nonempty(cells[6]))
            # Check all first six columns independently of the unclassified status.
            _require(type(cells[0]) is str and grid._nonempty(cells[0])
                     and all(v is None or type(v) is str for v in cells[1:3])
                     and (cells[3] is None or type(cells[3]) is str or
                          (type(cells[3]) is int and cells[3] > 0))
                     and all(not grid._nonempty(v) or grid.original._source_date(v) for v in cells[4:6]))
            unresolved[occurrence] += 1
        else:
            _require(not reason and key is not None and membership.pop((section, n)) == key)
            observed[occurrence] += 1
    _require(len(addresses) == admissible + notes and not membership
             and observed == scan.sectors and unresolved.total() == notes
             and not (observed & unresolved))
    return observed + unresolved


def _evidence(overlap):
    # Avoid exposing rare changes or their complements in either prior population.
    shared = overlap["shared"]
    _require(overlap.keys() == {"shared", "selected_only", "candidate_only"}
             and all(type(v) is int and v >= 0 for v in overlap.values())
             and shared + overlap["selected_only"] == 762
             and shared + overlap["candidate_only"] == 768 and shared <= 761)
    public = overlap if min(shared, 761 - shared, 762 - shared, 768 - shared) >= 10 else None
    return _report(public)


def _report(public):
    return dict(previous_sha256=PRIOR, indexed_captures=5, compared_role="listed",
                selected_physical=762, candidate_physical=768, candidate_prior_accepted=761,
                status_held=7, typed_sector_rows=public, status_comparison_complete=False,
                reference_day=None, approvals=0, bindings=0, publications=0, writes=0)


def run(store):
    captures = grid._index()
    _require(type(captures) is int and captures == 5)
    source = _Inputs(store)
    try:
        prior = grid.run(source)
        prior["indexed_captures"] = captures
        _require(_digest(prior) == PRIOR and not grid._complete(prior))
        pair = prior["series"]["listed"]
        copies = source.listed()
        left, right = (_occurrences(copies[k], k, pair[k]) for k in ("selected", "candidate"))
        return _evidence(grid._overlap(left, right))
    finally:
        source.close()


def complete(report):
    try:
        overlap = report["typed_sector_rows"]
        expected = _report(None) if overlap is None else _evidence(overlap)
        return _digest(report) == _digest(expected)
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def _trusted():
    from review_current_holds import _trusted as trusted

    if os.getenv("GITHUB_REPOSITORY") != REPO or not trusted(MARKER):
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    return (event["repository"]["full_name"] == REPO and event["ref"] == "refs/heads/main"
            and event["after"] == os.environ["GITHUB_SHA"]
            and message.casefold().count(MARKER) == message.split().count(MARKER) == 1
            and "[grosseto-grid]" not in message.casefold())


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            if not _trusted():
                return 1
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            _require(complete(result))
            line = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
        print("grosseto_notes", line)
        return 0
    except (Exception, SystemExit):
        print("grosseto_notes unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
