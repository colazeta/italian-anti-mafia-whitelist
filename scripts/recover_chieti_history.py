"""Private, sequential readback of the two frozen Chieti DOC populations."""
from bisect import bisect_right
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import html
import json
import logging
import os
from pathlib import Path
import re
import shutil
from struct import unpack_from
import subprocess
import sys
from unicodedata import normalize
from xml.etree import ElementTree as ET

from recover_campobasso_applicants import _keep, _masked, _scheme
from recover_five_cells import REPOSITORY, _read, _require, _retain
import review_word_candidates as word
import review_word_continuations as doc
from white_list_archive.acquisition import candidate_extract as queue
from white_list_archive.parsers.multi_prefecture_tables import _clean


MARKER = "[chieti-word-history]"
BEL_MARKER = "[chieti-bel]"
LISTED_INDEX = "f9a07141a401706be51ab94e5e08cfc78a6e8028f6bda49dcb6d8874d4338035"
LISTED_TOTALS = (8596, 15223, 6248)
BEL_ROWS = 3147
LISTED, APPLICANTS = doc.SOURCE, "chieti-applicants"
# Number, byte total and digest of the complete ordered candidate jobs, before exclusions.
PINS = {
    LISTED: (23, 59_301_376, "5521557ff674ff79544f87eb709ee4a9832981820815a48c18bb0f56d3e21f71"),
    APPLICANTS: (17, 9_086_464, "9cb8f27af7da23d74218cb51e3955d20e8ca98b36255027797a7e39cb65275f3"),
}
DELTA = "a7b45b86fa3ed5c1cc5b27e59a4d058d3af7c0c6eeddd9849222b0aadd76203c"
DELTA_REVISION = "b7087c7668e53726e49b2c942dbf47a013ef94bd"
LAYOUT = ("role", "listed_grid", "applicant_blocks", "native_grid", "heading", "doc_geometry",
          "doc_census", "doc_columns", "doc_boundaries", "native_markers", "native_row")
BOUNDARY = ("no_heading", "unconfirmed_heading", "blank_boundary", "paragraph_boundary",
            "label_boundary", "reader_disagreement")
DIRECT_BOUNDARY = BOUNDARY + ("in_cell_paragraph", "repeated_anchor", "header_grid", "row_grid", "grid_shift")


def cohort():
    """Only unambiguous DOC candidates. Never select by date or promote a filename hint."""
    state, _, _, jobs = word._jobs()
    cases, seen, previous = {}, set(), None
    _require(len(jobs) == 1434)
    for key, pin in PINS.items():
        subset = [j for j in jobs if j["source_key_hypothesis"] == key]
        _require((len(subset), sum(j["capture"]["byte_size"] for j in subset), queue._digest(subset)) == pin)
        cases[key] = []
        for j in subset:
            cfg, digest = j["config"], j["capture"]["sha256"]
            _require((cfg["parser"], cfg["population_scope"], queue._suffix(j["url"])) == word.PROFILES[key]
                     and j["authority_key"] == "chieti" and cfg["register_key"] == "chieti-ordinary"
                     and queue._scope_hint(j["url"]) == cfg["population_scope"] and digest not in seen)
            seen.add(digest)
            if digest == word.CHIETI_DOCUMENT:
                _require(key == LISTED)
                previous = j
            else:
                cases[key].append(j)
    resources = state["robots"]["chieti"]["resources"]
    history = {c["sha256"] for url, r in resources.items()
               if r.get("role") == "candidate" and queue._suffix(url) == ".doc" and queue._candidate_filename(url)
               for c in r.get("capture_history", [])}
    _require(history == seen and previous is not None
             and not any(j["config"]["sha256"] in seen for j in jobs if j["source_key_hypothesis"] in PINS))
    return previous, cases


def _prior(store, job):
    """Read the two immutable results and the refusal only, never the processed original."""
    identity, proof = word._verified_receipt(store, job)
    _require(identity["document_sha256"] == word.CHIETI_DOCUMENT
             and proof["capture_id"] == job["capture"]["capture_id"])
    old = doc._reuse(store, proof)
    delta = json.loads(_read(store, DELTA))
    _require(delta["method"] == "word_continuations_52393971951_v1" and delta["revision"] == DELTA_REVISION
             and delta["prior_snapshot"] == doc.V3_DIGEST and delta["prior_revision"] == doc.V3_REVISION
             and all(delta[k] == old[k] for k in ("hypothesis", "document_sha256", "columns", "capture_id",
                                                  "capture_manifest_sha256", "refusal"))
             and all(delta[k] is False for k in doc.FLAGS))
    prior = {tuple(c["position"]) for c in old["cells"]}
    held = {tuple(p) for p, why in old["held"] if why in doc.TARGETS}
    additions = {tuple(c["position"]) for c in delta["cells"]}
    remaining = {tuple(p) for p, _ in delta["held"]}
    _require(len(prior) == len(old["cells"]) == 485 and len(held) == 880 and not prior & held
             and len(additions) == len(delta["cells"]) == 33 and len(remaining) == len(delta["held"]) == 847
             and additions | remaining == held)
    return dict(document_sha256=word.CHIETI_DOCUMENT, snapshots=[doc.V3_DIGEST, DELTA],
                pairs=len(prior) + len(additions))


def _applications(xml):
    """One exact legacy paragraph. Positions are the paragraph and first BEL cell, both one-based."""
    # BEL is not an XML character. Check the surrounding DocBook grammar separately.
    rows, _ = word._docbook_rows(xml.replace(b"\x07", b" "))
    if rows or b"<informaltable" in xml:
        raise word.LayoutError("role")
    text = xml.decode("utf-8")
    profile = word.legacy.profile_docbook(text, "applicant")
    if "review_code" in profile:
        raise word.LayoutError("applicant_blocks")
    (number, paragraph), = [(i, s) for i, s in enumerate(re.findall(r"<para>(.*?)</para>", text, re.S), 1)
                            if "\x07" in s]
    tokens = html.unescape(re.sub(r"<[^>]+>", "", paragraph)).split("\x07")
    if not _clean(tokens[-1]) and len(tokens) % 8 == 1:
        tokens.pop()
    if (paragraph.count("\x07") != text.count("\x07") or len(tokens) != profile["counts"]["tokens"]
            or len(tokens) % 8 or any(map(_clean, tokens[7::8]))):
        raise word.LayoutError("applicant_blocks")
    return [((number, start + 1), tuple(tokens[start:start + 7])) for start in range(0, len(tokens), 8)]


def _positions(xml, applicant):
    try:
        if applicant:
            return _applications(xml)
        if b"\x07" in xml:
            raise word.LayoutError("role")
        tables = word.docbook_tables(xml)
        return [((t, n), row) for t, table in enumerate(tables, 1) for n, row in enumerate(table, 1)]
    except word.LayoutError:
        raise
    except (ValueError, ET.ParseError):
        raise word.LayoutError("applicant_blocks" if applicant else "listed_grid") from None


def _grids(pieces, runs, data, width):
    """Read each row's own PAPX grid at the final BEL, in main-story order."""
    from fiscal_word_cells import _plain_grid, _properties
    starts = [run[0] for run in runs]
    grids, marks = [], 0
    for start, stride, text in pieces:
        for mark in re.finditer(r"\x07", text):
            marks += 1
            if marks % (width + 1):
                continue
            offset = start + stride * mark.start()
            n = bisect_right(starts, offset) - 1
            _require(n >= 0 and offset < runs[n][1])
            props = runs[n][2]
            _require(doc.doc._row_flag(props, data))
            edges = None
            if _plain_grid(props, data, width):
                grid, = (v for op, v in _properties(props, data) if op == 0xD608)
                edges = unpack_from(f"<{width + 1}h", grid, 1)
            grids.append(edges)
    _require(marks == len(grids) * (width + 1))
    return grids


def _registered(header, row):
    """Every cell must contain its counterpart's centre in both directions."""
    return bool(header and row and len(header) == len(row) and all(
        2 * a < c + d < 2 * b and 2 * c < a + b < 2 * d
        for a, b, c, d in zip(header, header[1:], row, row[1:])))


def _signature(table, cells, applicant):
    # The fiscal field and literal name are always included. Repeats between
    # sectors are independent. Never search another row for a missing value.
    columns = (0, 1, 3, 5) if applicant else range(5)
    return table, tuple(_clean(cells[i]) for i in columns)


def _differences(row, other):
    """No transcoding, replacement, case folding or punctuation changes to values."""
    return [i for i, (a, b) in enumerate(zip(row, other, strict=True), 1)
            if _clean(a) != _clean(b) or not doc._readable((a, b))]


def _difference_type(a, b):
    """Fixed diagnostic only. Never use a converted value to recover a row."""
    if "\ufffd" in a + b:
        return "replacement"
    if not doc._readable((a, b)):
        return "control"
    a = _clean(a)
    if normalize("NFC", a) == normalize("NFC", _clean(b)):
        return "unicode_form"
    if a == _clean(b.replace("\r", "").replace("\v", "")):
        return "line_break"
    try:
        if a == _clean(b.encode("cp1252").decode("utf-8")):
            return "encoding"
    except UnicodeError:
        pass
    return "different_text"


def _screen(positions, native, *, applicant, targets=None, grids=None):
    """Original sequence proof, or a new direct proof for explicitly held addresses only."""
    result = word.Evidence()
    active, stop = None, "no_heading"
    header_counts = Counter()
    direct = targets is not None
    if direct:
        _require(len(grids) == len(positions) == len(native))
        left = Counter(_signature(pos[0], row, applicant) for pos, row in positions)
        right = Counter(_signature(pos[0], other, applicant)
                        for (pos, _), (_, other) in zip(positions, native, strict=True))
    for i, ((pos, row), (boundary, other)) in enumerate(zip(positions, native, strict=True), 1):
        _require(len(row) == len(other) == (7 if applicant else 6))
        if any(word._header(r, not applicant) for r in (row, other)):
            raise word.LayoutError("role")
        if word._header(row, applicant):
            result.counts["headers"] += 1
            if not doc._heading(row, other, header_counts, applicant=applicant):
                active, stop = None, "unconfirmed_heading"
                continue
            active, stop = (pos, i), None
            fiscal_header = row[3 if applicant else 2]
            result.counts["confirmed_headers"] += 1
            continue
        if not any(map(_clean, row)) and not any(map(_clean, other)):
            result.counts["blank"] += 1
            active, stop = None, "blank_boundary"
            continue
        if boundary or ("\r" in other[0] and not direct):
            active, stop = None, "paragraph_boundary"
        if any(doc.columns(r) is not None or word._label(r[0]).startswith("ragionesociale")
               for r in (row, other)):
            active, stop = None, "label_boundary"
        elif not applicant and any("iscrizione" in word._label(c) or "scadenz" in word._label(c)
                                   for r in (row, other) for c in r[3:5]):
            active, stop = None, "label_boundary"
        elif not direct and _differences(row, other):
            active, stop = None, "reader_disagreement"
        if direct:
            # A second table, real paragraph, empty row or ambiguous heading
            # ends the block even when the previous row was not a target.
            if active and active[0][0] != pos[0]:
                active, stop = None, "no_heading"
            if not any(map(_clean, row)) or not any(map(_clean, other)):
                active, stop = None, "blank_boundary"
            if pos not in targets:
                continue
        reason = stop
        if direct:
            differences = _differences(row, other)
            result.counts.update(f"column_{c}" for c in differences)
            result.counts.update("difference_" + _difference_type(row[c - 1], other[c - 1]) for c in differences)
            if active:
                signature = _signature(pos[0], row, applicant)
                if "\r" in other[0]:
                    reason = "in_cell_paragraph"
                elif differences:
                    reason = "reader_disagreement"
                elif left[signature] != 1 or right[signature] != 1:
                    reason = "repeated_anchor"
                elif not grids[active[1] - 1]:
                    reason = "header_grid"
                elif not grids[i - 1]:
                    reason = "row_grid"
                elif not _registered(grids[active[1] - 1], grids[i - 1]):
                    reason = "grid_shift"
        reason = doc._record(result, pos, row, other, reason, active, i,
                             targets[pos] if direct else None, applicant=applicant)
        if reason == "eligible":
            pair = result.rows[-1]
            if direct:
                pair.update(header_edges=grids[active[1] - 1], row_edges=grids[i - 1])
            else:
                del pair["prior_hold"]
            scheme = _scheme(fiscal_header, pair)
            if scheme == "conflict":
                result.rows.pop()
                result.held.append((pos, "conflict"))
            else:
                pair.update(fiscal_header=fiscal_header, scheme=scheme)
    if not result.counts["confirmed_headers"] or (applicant and result.counts["headers"] != 1):
        raise word.LayoutError("heading")
    result.counts.update(physical_rows=len(positions), data_rows=len(result.rows) + len(result.held))
    if direct:
        _require(result.seen == targets.keys() and result.counts["data_rows"] == len(targets))
    else:
        _require(len(positions) == result.counts["data_rows"] + result.counts["headers"] + result.counts["blank"])
    return result


def _direct(raw, applicant, prior):
    positions = _positions(word._chieti_xml(raw), applicant)
    width = 7 if applicant else 6
    rows, pieces, runs, data = doc._native_streams(raw, len(positions), width)
    _, native = doc._first_cells(rows, pieces, runs, width=width)
    if applicant:
        baseline = _screen(positions, native, applicant=True)
        _require(not baseline.rows and baseline.held and all(why in BOUNDARY for _, why in baseline.held))
        targets = dict(baseline.held)
    else:
        # A change in DocBook segmentation could move an old pair to a
        # previously held address. Check the rendition without re-extracting it.
        kept, held, physical = prior
        data_rows = {pos: row for (pos, row), (_, other) in zip(positions, native, strict=True)
                     if not word._header(row, False) and (any(map(_clean, row)) or any(map(_clean, other)))}
        _require(len(positions) == physical and data_rows.keys() == kept.keys() | held.keys()
                 and all((data_rows[p][0], data_rows[p][2]) == (pair["name_cell"], pair["fiscal_cell"])
                         for p, pair in kept.items()))
        targets = {p: why for p, why in held.items() if why == "reader_disagreement"}
    grids = _grids(pieces, runs, data, width)
    return _screen(positions, native, applicant=applicant, targets=targets, grids=grids)


def _extract(raw, key):
    applicant = key == APPLICANTS
    positions = _positions(word._chieti_xml(raw), applicant)
    try:
        _, native = doc._native_positions(raw, len(positions), 7 if applicant else 6)
    except word.LayoutError:
        raise
    except (ValueError, IndexError):
        raise word.LayoutError("native_grid") from None
    return _screen(positions, native, applicant=applicant)


def _original(store, job):
    capture = job["capture"]
    _require(capture["sha256"] != word.CHIETI_DOCUMENT)
    manifest, receipt, raw = queue._verified_capture(store, dict(url=job["url"], state=capture))
    when = queue._capture_timestamp_utc(manifest["captured_at"])
    _require(when is not None and when == queue._capture_timestamp_utc(capture["captured_at"]))
    return raw, dict(document_sha256=manifest["sha256"], document_bytes=manifest["byte_size"],
                     capture_id=manifest["capture_id"], capture_source_key=manifest["source_key"],
                     captured_at=manifest["captured_at"], capture_manifest_sha256=queue._digest(manifest),
                     catalogue_record_sha256=receipt["catalogue_record_sha256"])


def _scope(key):
    return dict(schema_version=1, hypothesis=key, population_scope=word.PROFILES[key][1],
                robot_state=word.STATE, prior_revision=word.CODE, source_reference_date=None,
                positions="paragraph_bel" if key == APPLICANTS else "table_row", **doc.FLAGS)


def _listed_index(store, jobs):
    """Only reopen versions with a prior reader disagreement, never an unheaded sector."""
    index = json.loads(_read(store, LISTED_INDEX))
    versions = index["versions"]
    prior = dict(document_sha256=word.CHIETI_DOCUMENT, snapshots=[doc.V3_DIGEST, DELTA], pairs=518)
    _require(index == dict(_scope(LISTED), method="chieti_doc_index_v1", jobs_sha256=PINS[LISTED][2],
                           prior=prior, versions=versions) and len(versions) == len(jobs) == 22)
    selected, held = {}, Counter()
    for entry, job in zip(versions, jobs, strict=True):
        capture = job["capture"]
        _require(entry["document_sha256"] == capture["sha256"] and entry["document_bytes"] == capture["byte_size"]
                 and entry["capture_id"] == capture["capture_id"] and entry["pairs"] > 0
                 and entry["counts"]["data_rows"] == entry["pairs"] + len(entry["held"]))
        holds = {tuple(p): why for p, why in entry["held"]}
        _require(len(holds) == len(entry["held"]))
        held.update(holds.values())
        if "reader_disagreement" in holds.values():
            selected[capture["sha256"]] = entry
    boundary = sum(held[k] for k in BOUNDARY)
    _require((sum(v["pairs"] for v in versions), boundary, held.total() - boundary) == LISTED_TOTALS)
    return selected


def _listed_snapshot(store, entry, reference):
    """Bind the delta to the prior proof and the same original, excluding every previous pair."""
    _require(all(entry[k] == v for k, v in reference.items()))
    proof = json.loads(_read(store, entry["snapshot"]))
    cells = proof.pop("cells")
    saved = {k: v for k, v in entry.items() if k != "snapshot"}
    _require(proof == dict(_scope(LISTED), **saved, method="chieti_doc_cells_v1", columns=dict(name=1, fiscal=3)))
    prior = {tuple(cell["position"]): cell for cell in cells}
    held = {tuple(p): why for p, why in entry["held"]}
    _require(len(prior) == len(cells) == entry["pairs"] and not prior.keys() & held.keys())
    return prior, held, entry["counts"]["physical_rows"]


def _partition(counter):
    """Pool rare and complementary holds without exposing a small cell by subtraction."""
    result = {k: n for k, n in counter.items() if n >= 10}
    pooled = counter.total() - sum(result.values())
    if 0 < pooled < 10 and result:
        pooled += result.pop(min(result, key=result.get))
    return dict(result, **_masked(dict(pooled=pooled)))


def _population(store, key, jobs, *, retain, previous=None, direct=False, selected=None):
    applicant = key == APPLICANTS
    scope = _scope(key)
    method = "chieti_doc"
    failures, layout, counts, held = Counter(), Counter(), Counter(), Counter()
    versions, prior, index = [], None, None
    if direct:
        method = "chieti_doc_anchors"
        scope.update(baseline_job=162395585966)
        if not applicant:
            prior = dict(index=LISTED_INDEX, pairs=LISTED_TOTALS[0], older_pairs=518)
            scope.update(prior_index=LISTED_INDEX)
            jobs = [job for job in jobs if job["capture"]["sha256"] in selected]
            if not jobs:
                index = LISTED_INDEX
    if previous is not None:
        try:
            prior = _prior(store, previous)
        except Exception:
            failures["prior"] += 1
    for job in jobs:
        stage = "capture"
        try:
            raw, reference = _original(store, job)
            counts["verified"] += 1
            snapshot = None
            if direct and not applicant:
                stage = "previous_snapshot"
                old = selected[reference["document_sha256"]]
                snapshot = _listed_snapshot(store, old, reference)
                reference.update(prior_snapshot=old["snapshot"])
            stage = "reader"
            try:
                result = _direct(raw, applicant, snapshot) if direct else _extract(raw, key)
            except word.LayoutError as exc:
                _require(exc.args[0] in LAYOUT)
                layout[exc.args[0]] += 1
                versions.append(dict(reference, layout_hold=exc.args[0]))
                continue
            count = len(result.rows)
            entry = dict(reference, pairs=count, counts=dict(result.counts), held=result.held)
            if count and retain:
                stage = "readback"
                payload = dict(scope, **entry, method=method + "_cells_v1",
                               columns={"name": 1, "fiscal": 4 if applicant else 3}, cells=result.rows)
                entry["snapshot"], created = _keep(store, payload)
                counts["new_versions" if created else "reused_versions"] += 1
                counts["new_pairs" if created else "reused_pairs"] += count
                counts.update(pair["scheme"] for pair in result.rows)
            held.update(why for _, why in result.held)
            counts["eligible_pairs"] += count
            counts["without_pairs"] += not count
            versions.append(entry)
        except Exception:
            failures[stage] += 1
    retained = counts["new_pairs"] + counts["reused_pairs"]
    _require(len(versions) + failures.total() - failures["prior"] == len(jobs)
             and (not retain or (retained == counts["eligible_pairs"] == sum(counts[k] for k in ("cf", "vat", "untyped"))
                                  and counts["new_versions"] + counts["reused_versions"] + layout.total()
                                  + counts["without_pairs"] == len(versions))))
    diagnostics = {}
    if direct:
        columns, differences = Counter(), Counter()
        for version in versions:
            for k, n in version.get("counts", {}).items():
                if k.startswith("column_"):
                    columns[k] += n
                elif k.startswith("difference_"):
                    differences[k.removeprefix("difference_")] += n
        expected = BEL_ROWS if applicant else sum(
            why == "reader_disagreement" for entry in selected.values() for _, why in entry["held"])
        if not failures and (layout or held.total() + counts["eligible_pairs"] != expected):
            failures["census"] += 1
        diagnostics = dict(requested=len(jobs),
                           boundaries=_partition(Counter({k: n for k, n in held.items() if k in DIRECT_BOUNDARY})),
                           fields=_partition(Counter({k: n for k, n in held.items() if k not in DIRECT_BOUNDARY})),
                           differences=_partition(columns), difference_types=_partition(differences))
        if not applicant:
            diagnostics.update(indexed=22, prior_index=LISTED_INDEX, older_pairs=518)
    if retain and not failures and retained:
        try:
            index, _ = _retain(store, dict(scope, method=method + "_index_v1", jobs_sha256=PINS[key][2],
                                           prior=prior, versions=versions))
        except Exception:
            failures["index"] += 1
    boundary = sum(held[reason] for reason in DIRECT_BOUNDARY)
    return dict(verified=counts["verified"], prior_pairs=prior["pairs"] if prior else 0,
                new_versions=counts["new_versions"], reused_versions=counts["reused_versions"],
                layout_holds=dict(layout), without_pairs=counts["without_pairs"],
                **_masked(dict(held_rows=held.total())),
                **_masked(dict(boundary_holds=boundary, field_holds=held.total() - boundary)),
                **_masked(dict(eligible_pairs=counts["eligible_pairs"], retained_pairs=retained)),
                **_masked(dict(new_pairs=counts["new_pairs"], reused_pairs=counts["reused_pairs"])),
                **_masked({k: counts[k] for k in ("cf", "vat", "untyped")}),
                index=index, failures=dict(failures), bindings=0, promotions=0, **diagnostics)


def audit(store, selected, *, retain=False, direct=False):
    previous, cases = selected
    if direct:
        result = {APPLICANTS: _population(store, APPLICANTS, cases[APPLICANTS], retain=retain, direct=True)}
        try:
            targets = _listed_index(store, cases[LISTED])
        except Exception:
            result[LISTED] = dict(failures=dict(prior_index=1), index=None, promotions=0, bindings=0)
        else:
            result[LISTED] = _population(store, LISTED, cases[LISTED], retain=retain, direct=True, selected=targets)
        return result
    return {key: _population(store, key, cases[key], retain=retain, previous=previous if key == LISTED else None)
            for key in PINS}


def _revision(*, direct=False):
    marker, other = (BEL_MARKER, MARKER) if direct else (MARKER, BEL_MARKER)
    sha = os.environ["GITHUB_SHA"]
    _require(os.environ["GITHUB_REF"] == "refs/heads/main" and os.environ["GITHUB_JOB"] == "replay-916"
             and os.environ["GITHUB_EVENT_NAME"] == "push" and re.fullmatch("[a-f0-9]{40}", sha)
             and os.environ["GITHUB_REPOSITORY"] == REPOSITORY)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPOSITORY
             and event["after"] == event["head_commit"]["id"] == sha
             and message.split().count(marker) == message.count(marker) == 1 and other not in message
             and not any(tag in message for tag in ("[word-52393971951]", "[word-continuations]", "[replay-916]",
                         "[images-52385071265]", "[recover-52385071265]", "[recover-grids-52385071265]")))
    revs = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                   timeout=10, stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin"})
    _require(revs.decode("ascii").splitlines() == [sha, sha] and shutil.which("antiword"))
    return sha


def main(*, direct=False):
    label = "chieti_bel" if direct else "chieti_word_history"
    stage = "authorization"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
            revision = _revision(direct=direct)
            stage = "cohort"
            selected = cohort()
            stage = "archive"
            config = StoreConfig.from_env()
            result = audit(EvidenceStore(client_for(config), config), selected, retain=True, direct=direct)
            message = json.dumps(dict(revision=revision, results=result), sort_keys=True)
            _require(len(message) < 4000)
    except Exception:
        print(label, "unavailable", stage)
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    if direct:
        return int(any(r["failures"] or not r["index"] or r["verified"] != r["requested"]
                       for r in result.values())
                   or result[APPLICANTS]["verified"] != PINS[APPLICANTS][0]
                   or result[LISTED]["indexed"] != 22 or result[LISTED]["prior_pairs"] != LISTED_TOTALS[0])
    return int(result[LISTED]["prior_pairs"] != 518 or any(
        report["failures"] or not report["index"] or report["verified"] != PINS[key][0] - int(key == LISTED)
        for key, report in result.items()))


if __name__ == "__main__":
    raise SystemExit(main(direct=bool(sys.argv[1:])) if sys.argv[1:] in ([], ["--bel"]) else 1)
