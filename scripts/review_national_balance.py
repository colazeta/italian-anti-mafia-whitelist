"""Reproduce the two frozen candidate cohorts against selected observations."""
from collections import Counter, defaultdict
from contextlib import redirect_stdout, redirect_stderr
from datetime import date
import io
import json
import logging
import os
from pathlib import Path
import re
import sys
import unicodedata
from zipfile import ZipFile
from xml.etree import ElementTree

import reconcile_successors as prior
from white_list_archive.semantic.brescia_replay import lucca_pair
from white_list_archive.semantic.fiscal_pairs import recheck
from white_list_archive.parsers.lucca_tables import _source_identifiers

SECOND = "e313da98f3b13e1b13968671f389c884d7dca405"
COUNTS = {"napoli-applicants":2639, "firenze-applicants":124,
          "matera-listed":287, "matera-applicants":40, "lucca-listed":324, "lucca-applicants":99}


def spelling(value):
    # Retain legal words, digits, accents and word order.
    return re.sub(r"[\s.,’'‐–-]+", "", unicodedata.normalize("NFC", value).casefold())


def adjudicate(code, label, same, other, candidate_labels, source_conflict):
    hits = [r for r in same if code in prior.tokens(r)]
    if not hits:
        if any(code in prior.tokens(r) for r in other):
            return "other_series"
        if any(spelling(prior.name(r)) == spelling(label) for r in same):
            return "name_only"
        return "absent_from_selection"
    if source_conflict or len({spelling(v) for v in candidate_labels}) != 1:
        return "candidate_conflict"
    if any(prior.tokens(r) != {code} or spelling(prior.name(r)) != spelling(label) for r in hits):
        return "prior_conflict"
    if len(hits) == 1:
        return "spelling_match"
    activities = {tuple(r.get("requested_activities") or ()) for r in hits}
    if len(activities) > 1 and () not in activities:
        return "sector_match"
    return "repeated_match"


def original(job, store, old):
    manifest, _, data = prior.queue._verified_capture(store, dict(url=job["url"], state=job["capture"]))
    if prior.queue._digest(manifest) != old["capture_manifest_sha256"]:
        raise ValueError("Capture drift")
    return data


def evidence(job, data):
    suffix = prior.queue._suffix(job["url"])
    if suffix == ".pdf":
        import fitz
        with fitz.open(stream=data, filetype="pdf") as doc:
            return [p.get_text() for p in doc]
    if suffix in (".docx", ".xlsx"):
        with ZipFile(io.BytesIO(data)) as archive:
            part = "word/document.xml" if suffix == ".docx" else "xl/sharedStrings.xml"
            if part not in archive.namelist():
                return []
            tree = ElementTree.fromstring(archive.read(part))
            if suffix == ".docx":
                return [" ".join("".join(cell.itertext()) for cell in row.findall("./{*}tc"))
                        for row in tree.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tr")]
            return [" ".join(tree.itertext())]
    if suffix == ".doc":
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            file = Path(root) / "document.doc"
            file.write_bytes(data)
            return [subprocess.check_output(["antiword", str(file)], timeout=30,
                                             stderr=subprocess.DEVNULL).decode(errors="replace")]
    return []


def edition(texts, base, captured, details=None):
    dates = set()
    for text in texts:
        for d, m, y in re.findall(r"(?:ultima modifica|aggiornat[oa] al|aggiornamento al|ultimo aggiornamento|stand vom)\s*[:\-]?\s*(\d{1,2})[./-](\d{1,2})[./-](20\d\d)", text, re.I):
            try:
                dates.add(date(int(y), int(m), int(d)).isoformat())
            except ValueError:
                return "uncertain"
    if len(dates) != 1:
        return "uncertain"
    marker, = dates
    if marker > captured:
        return "uncertain"
    if details is not None:
        details["document_marker_" + marker] = 1
    return "later_marker" if marker > base else "not_later"


def investigate(store, job, old, series, base):
    cfg = job["config"]
    area, source = job["authority_key"], cfg["source_key"]
    extra = source in COUNTS
    proof = prior.receipt(store, job, old, SECOND if extra else prior.PIN)
    rows = proof["records"]
    expected = COUNTS[source] if extra else prior.EXPECTED[area]
    if len(rows) != expected or len({r["record_locator"] for r in rows}) != expected:
        raise ValueError("Candidate count")
    k, = [k for k in series if k[:4] == prior.key(dict(cfg, reference_date=""))[:4]]
    same = base[k]
    if not same or len(same) != series[k]["presences"]:
        raise ValueError("Selected population")
    physical = None
    if not extra or area == "lucca":
        data = original(job, store, old)
        other = [r for key, group in base.items() if key != k and key[0] == area for r in group]
    if area in {"palermo", "lucca"}:
        local = [key for key in series if key[0] == area and key != k]
        if len(local) != 1 or any(len(base[key]) != series[key]["presences"] for key in local):
            raise ValueError("Incomplete comparison series")
        physical = recheck(data, source, rows, proof["diagnostics"]["held_positions"])
    if area == "lucca":
        for row in rows:
            fields = row["source_fields"]
            raw, = fields["fiscal_cells"]
            fields["fiscal_cells"] = _source_identifiers(raw) or [raw]
    counts, decisions, held = prior.compare(rows, same)
    details = Counter()
    if not extra:
        texts = evidence(job, data)
        captured = job["capture"]["captured_at"][:10]
        marker = edition(texts, k[-1], captured, details if area == "palermo" else None)
        details["capture_before_or_same"] = int(captured <= k[-1])
        details[marker] = 1
        raw_codes = set(prior.TOKEN.findall("\n".join(texts).upper()))
        by_loc = {r["record_locator"]:r for r in rows}
        labels, ids = defaultdict(set), defaultdict(set)
        for row in rows:
            for field in row["source_fields"]["fiscal_cells"]:
                code = "".join(field.upper().split())
                if code:
                    labels[code].add(prior.name(row))
                    ids[prior.name(row)].add(code)
        for item in decisions:
            category = item["category"]
            if category == "matched":
                continue
            row = by_loc[item["locators"][0]]
            label = prior.name(row)
            code, = {"".join(v.upper().split()) for v in row["source_fields"]["fiscal_cells"] if v.strip()}
            conflict = len(ids[label]) != 1 or any(code not in prior.tokens(r) for r in same if prior.name(r) == label)
            result = adjudicate(code, label, same, other, labels[code], conflict)
            if category == "ambiguous" and result == "absent_from_selection":
                result = "candidate_conflict"
            item.update(review=result, marker=marker, raw_token=code in raw_codes)
            details[category+"_"+result] += 1
            if category == "unseen":
                if area == "bolzano-bozen":
                    details["same_xml_row"] += int(any(code in text.upper() and spelling(label) in spelling(text) for text in texts))
                if area == "palermo":
                    p = row["source_fields"]["physical_position"][0]
                    details["same_pdf_page"] += int(code in texts[p-1].upper() and spelling(label) in spelling(texts[p-1]))
                details["token_confirmed"] += int(code in raw_codes)
                details["later_and_confirmed"] += int(marker == "later_marker" and code in raw_codes
                                                       and result == "absent_from_selection")
    if physical:
        checks, suspended, measurements = physical
        measurements.update(prior.compare_fiscal_fields(rows, same, other, checks, held, decisions))
        if area == "palermo" and (len(held) != 132 or len(suspended) != 3 or
                                  measurements["previous_absent"] != 57 or len(same) != 609):
            raise ValueError("Frozen cohort drift")
        digest = prior.save_snapshot(store, dict(schema_version=2, method="fiscal_fields_v1",
            revision=os.environ["GITHUB_SHA"], candidate=proof["payload_sha256"],
            capture=proof["capture_manifest_sha256"], selected=series[k],
            other_selected=[s for key,s in series.items() if key != k and key[0] == area],
            measurements=dict(measurements), rows=checks, suspended=suspended,
            publication_approved=False))
        details.update({"fiscal_" + key: value for key, value in measurements.items()})
        details["fiscal_snapshot_" + digest] = 1
    prior.save_snapshot(store, dict(schema_version=1, candidate=proof["payload_sha256"],
        selected=series[k], counts=counts, review=dict(details), decisions=decisions,
        unresolved=held, publication_approved=False))
    return counts, details


def main(path):
    logging.disable(logging.CRITICAL)
    cfg = prior.StoreConfig.from_env()
    store = prior.EvidenceStore(prior.client_for(cfg), cfg)
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        cases = prior.cohort(store)
        series, base = prior.selected(path)
        lucca, _ = lucca_pair(store)
        for row in lucca:
            base[prior.key(row)].append(row)
    first, second, review = Counter(), Counter(), Counter()
    seen = set()
    for _, _, job, old in cases:
        source = job["config"]["source_key"]
        if source == "forli-cesena-combined":
            continue
        if source in seen:
            raise ValueError("Repeated cohort")
        seen.add(source)
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                counts, details = investigate(store, job, old, series, base)
        except Exception as exc:
            import traceback
            lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == __file__]
            raise SystemExit(f"Review failed {source} {type(exc).__name__} {lines}") from None
        (second if source in COUNTS else first).update(counts)
        review.update(details)
        print("review_area", source, json.dumps(dict(counts, **details)), flush=True)
    if (len(seen) != 16 or first["rows"] != 4216 or second["rows"] != 3513
            or first["ambiguous"] != 387 or first["unseen"] != 207
            or any(sum(v for k,v in review.items() if k.startswith(group+"_")) != first[group]
                   for group in ("ambiguous", "unseen"))):
        raise SystemExit("Unbalanced cohorts")
    print("review_totals", json.dumps(dict(first=first, second=second, review=review)))


if __name__ == "__main__":
    main(sys.argv[1])
