"""Private, sequential readback of the two frozen Chieti DOC populations."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import html
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

from recover_campobasso_applicants import _keep, _masked, _scheme
from recover_five_cells import REPOSITORY, _read, _require, _retain
import review_word_candidates as word
import review_word_continuations as doc
from white_list_archive.acquisition import candidate_extract as queue
from white_list_archive.parsers.multi_prefecture_tables import _clean


MARKER = "[chieti-word-history]"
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


def _screen(positions, native, *, applicant):
    """Require both complete headings, the same physical row and the original fiscal literal."""
    result = word.Evidence()
    active, stop = None, "no_heading"
    header_counts = Counter()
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
        if boundary or "\r" in other[0]:
            active, stop = None, "paragraph_boundary"
        if any(doc.columns(r) is not None or word._label(r[0]).startswith("ragionesociale")
               for r in (row, other)):
            active, stop = None, "label_boundary"
        elif not applicant and any("iscrizione" in word._label(c) or "scadenz" in word._label(c)
                                   for r in (row, other) for c in r[3:5]):
            active, stop = None, "label_boundary"
        elif (not doc._readable(row) or not doc._readable(other)
              or tuple(map(_clean, row)) != tuple(map(_clean, other))):
            active, stop = None, "reader_disagreement"
        reason = doc._record(result, pos, row, other, stop, active, i, None, applicant=applicant)
        if reason == "eligible":
            pair = result.rows[-1]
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
    _require(len(positions) == result.counts["data_rows"] + result.counts["headers"] + result.counts["blank"])
    return result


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


def _population(store, key, jobs, *, retain, previous=None):
    applicant = key == APPLICANTS
    scope = dict(schema_version=1, hypothesis=key, population_scope=word.PROFILES[key][1],
                 robot_state=word.STATE, prior_revision=word.CODE, source_reference_date=None,
                 positions="paragraph_bel" if applicant else "table_row", **doc.FLAGS)
    failures, layout, counts, held = Counter(), Counter(), Counter(), Counter()
    versions, prior, index = [], None, None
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
            stage = "reader"
            try:
                result = _extract(raw, key)
            except word.LayoutError as exc:
                _require(exc.args[0] in LAYOUT)
                layout[exc.args[0]] += 1
                versions.append(dict(reference, layout_hold=exc.args[0]))
                continue
            count = len(result.rows)
            entry = dict(reference, pairs=count, counts=dict(result.counts), held=result.held)
            if count and retain:
                stage = "readback"
                payload = dict(scope, **entry, method="chieti_doc_cells_v1",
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
    if retain and not failures and retained:
        try:
            index, _ = _retain(store, dict(scope, method="chieti_doc_index_v1", jobs_sha256=PINS[key][2],
                                           prior=prior, versions=versions))
        except Exception:
            failures["index"] += 1
    boundary = sum(held[reason] for reason in BOUNDARY)
    return dict(verified=counts["verified"], prior_pairs=prior["pairs"] if prior else 0,
                new_versions=counts["new_versions"], reused_versions=counts["reused_versions"],
                layout_holds=dict(layout), without_pairs=counts["without_pairs"],
                **_masked(dict(held_rows=held.total())),
                **_masked(dict(boundary_holds=boundary, field_holds=held.total() - boundary)),
                **_masked(dict(eligible_pairs=counts["eligible_pairs"], retained_pairs=retained)),
                **_masked(dict(new_pairs=counts["new_pairs"], reused_pairs=counts["reused_pairs"])),
                **_masked({k: counts[k] for k in ("cf", "vat", "untyped")}),
                index=index, failures=dict(failures), bindings=0, promotions=0)


def audit(store, selected, *, retain=False):
    previous, cases = selected
    return {key: _population(store, key, cases[key], retain=retain, previous=previous if key == LISTED else None)
            for key in PINS}


def _revision():
    sha = os.environ["GITHUB_SHA"]
    _require(os.environ["GITHUB_REF"] == "refs/heads/main" and os.environ["GITHUB_JOB"] == "replay-916"
             and os.environ["GITHUB_EVENT_NAME"] == "push" and re.fullmatch("[a-f0-9]{40}", sha)
             and os.environ["GITHUB_REPOSITORY"] == REPOSITORY)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPOSITORY
             and event["after"] == event["head_commit"]["id"] == sha
             and message.split().count(MARKER) == message.count(MARKER) == 1
             and not any(tag in message for tag in ("[word-52393971951]", "[word-continuations]", "[replay-916]",
                         "[images-52385071265]", "[recover-52385071265]", "[recover-grids-52385071265]")))
    revs = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                   timeout=10, stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin"})
    _require(revs.decode("ascii").splitlines() == [sha, sha] and shutil.which("antiword"))
    return sha


def main():
    label = "chieti_word_history"
    stage = "authorization"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
            revision = _revision()
            stage = "cohort"
            selected = cohort()
            stage = "archive"
            config = StoreConfig.from_env()
            result = audit(EvidenceStore(client_for(config), config), selected, retain=True)
            message = json.dumps(dict(revision=revision, results=result), sort_keys=True)
            _require(len(message) < 4000)
    except Exception:
        print(label, "unavailable", stage)
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return int(result[LISTED]["prior_pairs"] != 518 or any(
        report["failures"] or not report["index"] or report["verified"] != PINS[key][0] - int(key == LISTED)
        for key, report in result.items()))


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
