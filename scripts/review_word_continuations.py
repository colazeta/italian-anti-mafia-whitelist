"""Incremental, private review of a single Chieti DOC. No publication or SQL."""
from bisect import bisect_right
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
import gzip
from hashlib import sha256
from io import StringIO
import json
import logging
import os
from pathlib import Path
import re
from struct import unpack_from
from unicodedata import normalize

import review_word_candidates as previous
from recover_candidate_cells import Evidence, columns
from white_list_archive.acquisition import rovigo_intake as doc
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing.companies import valid_number
from white_list_archive.semantic.fiscal_audit import CF, VAT, valid_cf
from white_list_archive.storage.private_observations import save_snapshot


SOURCE = "chieti-listed"
V3_REVISION = "75f448cfe2a3390b48d74c3ffc333aab6878d416"
V3_DIGEST = "f2a4abd977cb96837cc48fc46ba3b42a53ea037ea89cf0db59aedf6a7c2f464a"
V3_COUNTS = dict(tables=22, physical_rows=1387, blank=1, headers=10, data_rows=1376, local_heading=485)
V3_HOLDS = dict(no_local_header=685, fiscal=195, name=2, structure=9)
DOC_SIZE = 2_600_448
TARGETS = ("no_local_header", "fiscal")
FLAGS = dict(edition_verified=False, binding_approved=False, publication_approved=False)


def _check(condition):
    if not condition:
        raise ValueError("Chieti evidence disagreement")


def _reuse(store, proof):
    """Verify the immutable v3 object and bind it to this same refused receipt."""
    obj = store.client.get_object(Bucket=store.config.bucket,
                                  Key=f"history/v1/observations/{V3_DIGEST}.json.gz")
    with closing(obj["Body"]) as stream, gzip.GzipFile(fileobj=stream) as f:
        content = f.read(2_000_001)
    _check(len(content) <= 2_000_000 and sha256(content).hexdigest() == V3_DIGEST)
    old = json.loads(content)
    expected = dict(schema_version=1, method="word_cells_52393971951_v3", revision=V3_REVISION,
                    prior_revision=previous.CODE, robot_state=previous.STATE, run=52393971951,
                    attempt=1, job=previous.JOB, hypothesis=SOURCE, refusal=proof["payload_sha256"],
                    capture_id=proof["capture_id"], capture_manifest_sha256=proof["capture_manifest_sha256"],
                    document_sha256=previous.CHIETI_DOCUMENT, columns=dict(name=1, fiscal=3),
                    counts=V3_COUNTS, **FLAGS)
    _check(previous.queue._digest(old) == V3_DIGEST and old == dict(expected, cells=old["cells"], held=old["held"]))
    _check(all(old[k] is False for k in FLAGS))
    return old


def _positions(tables, old):
    """Do not transfer positions across renditions just because the row count is unchanged."""
    _check(previous._cell_profile(tables) == previous.DOC_PROFILE)
    kept = {tuple(row["position"]): row for row in old["cells"]}
    held = {tuple(loc): reason for loc, reason in old["held"]}
    _check(len(kept) == len(old["cells"]) == V3_COUNTS["local_heading"] and not kept.keys() & held.keys())
    _check(len(held) == len(old["held"]) and Counter(held.values()) == V3_HOLDS)
    aligned = []
    seen = set()
    for t, table in enumerate(tables, 1):
        header = None
        for r, row in enumerate(table, 1):
            pos = (t, r)
            _check(len(row) == 6)
            if previous._header(row, False):
                header = pos
            elif any(map(_clean, row)):
                seen.add(pos)
                _check((header is None) == (held.get(pos) == "no_local_header"))
                if pos in kept:
                    prior = kept[pos]
                    _check(prior["name_cell"] == row[0] and prior["fiscal_cell"] == row[2])
            aligned.append((pos, row, held.get(pos), header))
    _check(seen == kept.keys() | held.keys() and len(aligned) == V3_COUNTS["physical_rows"])
    return aligned


def _in_table(props):
    """Positive, direct sprmPFInTable only. Skip each SPRM's whole operand."""
    found = False
    i = 2
    while i < len(props):
        op = doc._word(props, i)
        i += 2
        length = (1, 1, 2, 4, 2, 2, None, 3)[op >> 13]
        if length is None:
            if op in (0xD608, 0xD606):
                length = doc._word(props, i) - 1
                i += 2
            else:
                length = props[i]
                i += 1
        operand = doc._span(props, i, length)
        if op == 0x2416:
            if found or operand != b"\x01":
                return False
            found = True
        # Decline indirect properties, nested tables and row terminators.
        if (op in (0x6645, 0x6646, 0x646B, 0x244B, 0x244C, 0x2417)
                or (op == 0x6649 and doc._long(operand, 0) != 1)):
            return False
        i += length
    return found


def _first_cells(rows, pieces, runs, *, width=6):
    """Recover in-cell paragraphs lost by the generic first-cell rpartition.

    An unconfirmed paragraph is a boundary. Never reach through one for text.
    """
    story = "".join(text for _, _, text in pieces)
    legacy = previous._boundaries(rows, story, width=width)
    stride_cells = width + 1
    first = story.split("\x07")[::stride_cells]
    starts = [run[0] for run in runs]
    marks, breaks = 0, {}
    for start, stride, text in pieces:
        for match in re.finditer(r"[\r\x07]", text):
            if match[0] == "\x07":
                marks += 1
            elif marks % stride_cells == 0 and marks // stride_cells < len(rows):
                fc = start + stride * match.start()
                j = bisect_right(starts, fc) - 1
                inside = j >= 0 and fc < runs[j][1] and _in_table(runs[j][2])
                breaks.setdefault(marks // stride_cells, []).append(inside)
    output = []
    for i, (_, row) in enumerate(legacy):
        flags = breaks.get(i, [])
        parts = first[i].split("\r")
        _check(len(parts) == len(flags) + 1)
        left = max((j + 1 for j, flag in enumerate(flags) if not flag), default=0)
        cell = "\r".join(parts[left:])
        output.append((bool(left), (cell, *row[1:])))
    return legacy, output


def _native(raw):
    _check(len(raw) == DOC_SIZE and sha256(raw).hexdigest() == previous.CHIETI_DOCUMENT
           and raw.startswith(previous.legacy.OLE))
    return _native_positions(raw, V3_COUNTS["physical_rows"], 6)


def _native_positions(raw, expected, width):
    """Only for a byte-pinned Chieti input with a bounded DocBook census."""
    rows, pieces, runs, _ = _native_streams(raw, expected, width)
    return _first_cells(rows, pieces, runs, width=width)


def _native_streams(raw, expected, width):
    """Keep the original PAPX and Data operands for independent grid checks."""
    from xlrd.compdoc import CompDoc

    _check(width in (6, 7) and 0 < expected <= previous.legacy.MAX_ROWS
           and len(raw) <= previous.legacy.MAX_BYTES and raw.startswith(previous.legacy.OLE))
    compound = CompDoc(raw, logfile=StringIO())
    word = compound.get_named_stream("WordDocument")
    table = compound.get_named_stream("1Table" if doc._word(word, 10) & 0x200 else "0Table")
    data = compound.get_named_stream("Data") or b""
    rows, _ = doc._read_streams(word, table, data)
    _check(len(rows) == expected and all(len(row) == width for row in rows))
    offset = 34 + 2 * doc._word(word, 32)
    count = doc._long(word, offset + 14)
    fib = offset + 2 + 4 * doc._word(word, offset)
    clx = unpack_from("<II", word, fib + 2 + 8 * 33)
    papx = unpack_from("<II", word, fib + 2 + 8 * 13)
    return rows, list(doc._pieces(word, table, *clx, count)), doc._paragraphs(word, table, *papx), data


def _readable(row):
    return all("\ufffd" not in text and not re.search(r"[\x00-\x08\x0c\x0e-\x1f\x7f]", text) for text in row)


def _heading(left, right, counts, *, applicant=False):
    """Allow Word presentation controls on complete labels only, never on a value."""
    shown = tuple(c.replace("\x1f", "").replace("\xad", "").replace("\x1e", "-") for c in right)
    counts["first_cell_paragraph"] += "\r" in right[0]
    counts["manual_line_break"] += any("\v" in c for c in right)
    counts["hyphen_control"] += shown != right
    counts["native_labels"] += previous._header(shown, applicant)
    same = True
    for i, (a, b) in enumerate(zip(left, shown, strict=True), 1):
        a, b = (normalize("NFC", _clean(value)) for value in (a, b))
        if a != b and a.casefold() == b.casefold():
            counts["case_only_cells"] += 1
        if a.casefold() != b.casefold():
            counts[f"unmatched_column_{i}"] += 1
            same = False
    return same and _readable(left) and _readable(shown) and previous._header(shown, applicant)


_JOIN = r"(?:\s*(?:/|:|-|&|,|e/o|ed?|o)\s*|\s+)"
_FIELD = re.compile(rf"(?:(?P<label>{CF}{_JOIN}{VAT}|{VAT}{_JOIN}{CF}|{CF}|{VAT})\s*[:=-]?\s*)?"
                    r"(?P<value>[0-9]{11}|[A-Z0-9]{16})", re.ASCII | re.I)


def _fiscal(text):
    """One uninterrupted literal. No reconstructed digits or role assignment."""
    source = text.strip(" \t\r\n").replace("\u00a0", " ").strip(" ")
    if not source:
        return None, "blank"
    if not source.isascii():
        return None, "non_ascii"
    match = _FIELD.fullmatch(source)
    if not match:
        if len(re.findall(r"[0-9]{11}|[A-Z0-9]{16}", source, re.I)) > 1:
            return None, "multiple_runs"
        if re.fullmatch(r"[0-9]{1,10}", source):
            return None, "short_digits"
        return None, "non_exact"
    value, label = match["value"], match["label"]
    if len(value) == 16 and label and not re.fullmatch(CF, label, re.ASCII | re.I):
        return None, "label_conflict"
    if not (valid_number(value) or valid_cf(value.upper())):
        return None, "invalid"
    return value, "single_literal"


def _record(result, pos, row, other, reason, active, native_index, origin, *, applicant=False):
    content = row[0].strip(" \r\n\t")
    literal = None
    column = 3 if applicant else 2
    if not reason:
        literal, category = _fiscal(row[column])
        if applicant:
            dates = all(previous.chieti._source_date(r[5]) for r in (row, other))
            anchors = (other[0], other[1], other[3], other[5])
        else:
            dates = previous._dates(row, False) and previous._dates(other, False)
            anchors = other[:5]
        if not _clean(row[1]) or not dates:
            reason = "structure"
        elif any(ord(c) < 32 for cell in anchors for c in cell) or any(c in content for c in "\t\r\n"):
            reason = "internal_control"
        elif not literal:
            reason = category
        elif _fiscal(other[column]) != (literal, category):
            reason = "fiscal_disagreement"
    before = len(result.rows)
    result.add(pos, row[0], literal, reason)
    if len(result.rows) == before:
        return result.held[-1][1]
    primary_header, native_header = active
    result.rows[-1].update(prior_hold=origin, docbook_header=primary_header,
                           native_header_and_row=(native_header, native_index),
                           native_name_cell=other[0], native_fiscal_cell=other[column],
                           name_content=content, fiscal_cell=row[column], identifier_literal=literal)
    return "eligible"


def _screen(aligned, native):
    """Only an uninterrupted Word table with an independently matched heading can anchor data."""
    result = Evidence()
    diagnostics = Counter()
    alignment = Counter()
    groups = {key: Counter() for key in TARGETS}
    fiscal = Counter()
    active, stop = None, "no_heading"
    for i, ((pos, row, origin, local), (boundary, other)) in enumerate(zip(aligned, native, strict=True), 1):
        _check(len(row) == len(other) == 6)
        if local == pos:
            if _heading(row, other, diagnostics):
                active, stop = (pos, i), None
                diagnostics["confirmed"] += 1
            else:
                active, stop = None, "unconfirmed_heading"
                diagnostics["unconfirmed"] += 1
            continue
        if origin == "no_local_header" and pos[1] == 1:
            alignment["unheaded_table_starts"] += 1
            alignment["starts_after_paragraph"] += boundary
        if boundary or "\r" in other[0]:
            active, stop = None, "paragraph_boundary"
        if not any(map(_clean, row)) or not any(map(_clean, other)):
            active, stop = None, "blank_boundary"
        elif (columns(other) is not None or previous._label(other[0]).startswith("ragionesociale")
              or any("iscrizione" in previous._label(c) or "scadenz" in previous._label(c) for c in other[3:5])):
            active, stop = None, "label_boundary"
        elif (not _readable(row) or not _readable(other)
              or tuple(map(_clean, row)) != tuple(map(_clean, other))):
            active, stop = None, "reader_disagreement"
            alignment["different_data_rows"] += 1
            for col, (a, b) in enumerate(zip(row, other), 1):
                if _clean(a) != _clean(b):
                    alignment[f"different_column_{col}"] += 1
        if origin not in groups:
            continue
        if origin == "fiscal":
            fiscal[_fiscal(row[2])[1]] += 1
        alignment[f"{origin}_corroborated"] += bool(active)
        if active:
            _check(local is None or local == active[0])
        reason = _record(result, pos, row, other, stop, active, i, origin)
        groups[origin][reason] += 1
    _check(diagnostics["confirmed"] + diagnostics["unconfirmed"] == V3_COUNTS["headers"])
    _check(all(groups[key].total() == V3_HOLDS[key] for key in TARGETS))
    _check(fiscal.total() == V3_HOLDS["fiscal"] and
           len(result.rows) == sum(group["eligible"] for group in groups.values()) and
           len(result.rows) + len(result.held) == sum(V3_HOLDS[key] for key in TARGETS))
    return result, dict(headers=dict(diagnostics), alignment=dict(alignment), groups=groups,
                        previous_fiscal=dict(fiscal))


def run(store, revision=None):
    """Read-only by default. Keep a new, disjoint proof only for a trusted revision."""
    if revision is not None and not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Invalid revision")
    report = dict(verified_receipts=0, previous_pairs=0, eligible_pairs=0, retained_pairs=0, promotions=0)
    stage = "receipt"
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            _, jobs = previous.cohort()
            raw, proof = previous.verified_input(store, jobs[SOURCE])
            _check(len(raw) == DOC_SIZE and sha256(raw).hexdigest() == previous.CHIETI_DOCUMENT)
            report["verified_receipts"] = 1
            stage = "prior_proof"
            old = _reuse(store, proof)
            stage = "docbook"
            tables = previous.chieti_tables(raw)
            aligned = _positions(tables, old)
            stage = "native"
            legacy, native = _native(raw)
            profile = {}
            previous._native_anchors(tables, legacy, profile)
            _check(profile == dict(headers=0, supported=0, rows=V3_COUNTS["physical_rows"]))
            report["previous_pairs"] = len(old["cells"])
            stage = "comparison"
            evidence, metrics = _screen(aligned, native)
            report.update(metrics, eligible_pairs=len(evidence.rows), held_targets=len(evidence.held),
                          untouched_holds=V3_HOLDS["name"] + V3_HOLDS["structure"])
            _check(len(evidence.rows) + len(evidence.held) + report["previous_pairs"] + report["untouched_holds"]
                   == V3_COUNTS["data_rows"])
            if revision is not None and evidence.rows:
                stage = "retention"
                delta = dict(schema_version=1, method="word_continuations_52393971951_v1", revision=revision,
                             prior_snapshot=V3_DIGEST, prior_revision=V3_REVISION, hypothesis=SOURCE,
                             refusal=proof["payload_sha256"], capture_id=proof["capture_id"],
                             capture_manifest_sha256=proof["capture_manifest_sha256"],
                             document_sha256=previous.CHIETI_DOCUMENT, columns=dict(name=1, fiscal=3),
                             cells=evidence.rows, held=evidence.held, **metrics, **FLAGS)
                digest = previous.queue._digest(delta)
                _check(digest != V3_DIGEST and save_snapshot(store, delta) == digest)
                report.update(snapshot=digest, retained_pairs=len(evidence.rows))
    except Exception:
        report["failed"] = stage
    return report


def main():
    import review_candidate_receipts as prior

    logging.disable(logging.CRITICAL)
    revision = os.getenv("GITHUB_SHA", "")
    if (os.getenv("GITHUB_EVENT_NAME") != "push" or os.getenv("GITHUB_REF") != "refs/heads/main"
            or os.getenv("GITHUB_JOB") != "replay-916" or not re.fullmatch("[a-f0-9]{40}", revision)
            or os.getenv("GITHUB_REPOSITORY") != "colazeta/italian-anti-mafia-whitelist"):
        return 1
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        head = event["head_commit"]
        message = head["message"]
        if (event["ref"] != "refs/heads/main" or event["after"] != revision or head["id"] != revision
                or event["repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]
                or message.split().count("[word-continuations]") != 1
                or message.count("[word-continuations]") != 1
                or any(tag in message for tag in (
                    "[word-52393971951]", "[images-52385071265]", "[recover-52385071265]",
                    "[recover-grids-52385071265]", "[replay-916]"))):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            config = prior.StoreConfig.from_env()
            report = run(prior.EvidenceStore(prior.client_for(config), config), revision)
            message = json.dumps(report, sort_keys=True)
            _check(len(message) <= 4000)
    except Exception:
        print("candidate_word_continuations unavailable")
        return 1
    print("candidate_word_continuations", message)
    return int(bool(report.get("failed")) or report["promotions"] != 0
               or report["verified_receipts"] != 1 or report["previous_pairs"] != V3_COUNTS["local_heading"]
               or not report["retained_pairs"] or report["retained_pairs"] != report["eligible_pairs"])


if __name__ == "__main__":
    raise SystemExit(main())
