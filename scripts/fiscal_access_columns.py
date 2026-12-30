"""Private source columns on the same material observations as access-sources."""
from collections import Counter, defaultdict
from hashlib import sha256
import re

import fiscal_access_candidates as candidates
import fiscal_access_sources as sources
from recover_five_cells import _retain
from white_list_archive.publishing import companies
from white_list_archive.semantic import fiscal_audit as fiscal
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.capture_catalogue import CaptureCatalogue, _manifest_sha256
from white_list_archive.storage.evidence import digest_object_key, object_key

# First observation of each selected byte sequence on the selected UTC day,
# from robot-state 506e681e. No live substitution for either Word document.
LATINA = (
    ("e8f65421-c501-4a37-b6ac-d44493e368ad", "2026-12-26T00:12:10.868762+00:00"),
    ("9d3ae445-6d24-4291-a11c-db13d4640f11", "2026-12-25T11:52:24.841634+00:00"),
)
SERIES = {k: v for k, v in sources.prior.TARGETS.items() if not k.startswith(sources.MONZA + "-")}
TOTAL = 1197
FIXED = dict(presences=TOTAL, series=9, structured=TOTAL, newly_valid=0, publications=0,
             status="retained_private", binding_approved=False, publication_approved=False)
_require = sources._require


def _documents(store, area, selected):
    """Reuse the verified body reads. Bind the two Latina digests to the exact catalogue objects."""
    docs = []
    receipts = sources.external.receipts(area) if area in sources.EXTERNAL else None
    for pos, (key, pin) in enumerate(sources._plans(area)):
        raw, digest, url_hash = store._copies[key]
        _require(store._plan[key] == (area, pin) and sha256(raw).hexdigest() == digest)
        if area == "latina":
            cid, when = LATINA[pos]
            source = "latina-robot-discovery"
            item = selected[("listed", "applicant")[pos]]
            manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=cid)
            _require(manifest["captured_at"] == when and item["reference_date"] == when[:10]
                     and item["population_scope"] == pin["population_scope"]
                     and manifest["source_key"] == receipt["source_key"] == source
                     and manifest["capture_id"] == receipt["capture_id"] == cid
                     and manifest["resolved_url"] == manifest["resource_url"] == item["source_url"] == pin["url"]
                     and key == digest == receipt["sha256"] == manifest["sha256"] == pin["sha256"] == item["sha256"]
                     and len(raw) == receipt["byte_size"] == manifest["byte_size"] == pin["byte_size"]
                     and object_key(manifest) == digest_object_key(digest) == receipt["content_object_key"])
            catalogue = receipt["catalogue_record_sha256"]
            proof = _manifest_sha256(manifest)
        else:
            source, cid = key
            proof = store._manifests[key]
            if receipts is not None:
                a, b, catalogue = receipts[pos]
                _require((a, b) == key)
            else:
                _require(len(raw) == pin["byte_size"] and digest == pin["sha256"])
                catalogue = None
        _require(re.fullmatch("[0-9a-f]{64}", proof))
        if receipts is not None or area == "latina":
            _require(type(catalogue) is str and re.fullmatch("[0-9a-f]{64}", catalogue))
        docs.append(dict(capture_source_key=source, capture_id=cid, catalogue_record_sha256=catalogue,
                         capture_manifest_sha256=proof, byte_size=len(raw), sha256=digest, url_sha256=url_hash))
    return docs


def _scheme(label):
    """Only whole, unambiguous headings. No inference from number length or neighbouring cells."""
    _require(isinstance(label, str) and label.strip() and len(label) <= 150 and not re.search(r"\d", label))
    if re.fullmatch(r"(?:c\.?\s*f\.?|cod\.?\s+fisc\.?|codice\s+fiscale)", label.strip(), re.I):
        return "cf"
    if re.fullmatch(r"(?:p\.?\s*|partita\s+)i\.?\s*v\.?\s*a\.?", label.strip(), re.I):
        return "vat"
    return "untyped"


def _cell(area, trace, docs, seen):
    """Preserve all section occurrences. A single presence can only debit one number."""
    candidates._location(area, trace)
    code = trace.pair[1]
    _require(trace.fiscal_heading is True and companies.valid_number(code))
    cells, schemes = [], set()
    for point, header in zip(trace.positions, trace.columns, strict=True):
        doc, *group, row = point
        if area == "latina":
            row += 1  # Word reader uses zero-based physical array offsets.
        line, column, label = header
        _require(doc < len(docs) and type(line) is int and type(column) is int
                 and 0 < line < row and 0 < column <= 100 and (area, point) not in seen)
        seen.add((area, point))
        schemes.add(_scheme(label))
        cells.append(dict(document=doc, group=group, row=row, header_row=line, column=column, heading=label))
    _require(len(schemes) == 1)
    scheme, = schemes
    if area in ("la-spezia", "varese", "mantova", "sondrio"):
        _require(scheme == {"la-spezia": "vat", "varese": "cf"}.get(area, "untyped"))
    return dict(raw_value=code, scheme=scheme, cells=cells)


def _measure(entries, source_rows):
    """Apply the established fiscal measure to independent copies. Never mutate the frozen supplement."""
    projected, before = [], []
    for source, fields in entries.items():
        valid = source_rows[source].copy()
        for row, item in fields:
            code, scheme = item["raw_value"], item["scheme"]
            pair = row["name"], code
            _require(valid[pair] == 1 and row["identifier_field_raw"] == code)
            del valid[pair]
            before.append(row)
            columns = [] if scheme == "untyped" else [(scheme, code)]
            projected.append(dict(row, identifiers=[code], verified_fiscal_columns=columns))
        _require(not valid)
    old, new = fiscal.measure(before), fiscal.measure(projected)
    _require(old["rows"] == old["raw_only"] == old["recoverable"] == old["mixed_number_valid"] ==
             old["valid_rows"] == new["valid_rows"] == new["rows"] == new["structured"] ==
             new["confirmed_single"] == len(projected)
             and not any(new[k] for k in ("both", "recoverable", "unresolved", "conflicts", "failed_rows"))
             and not old["cf_valid"] and not old["vat_valid"])
    return dict(added_cf=new["cf_valid"], added_vat=new["vat_valid"], untyped=new["mixed_number_valid"])


def complete(report):
    if not isinstance(report, dict) or report.keys() != FIXED.keys() | {
            "added_cf", "added_vat", "untyped", "snapshot", "reused"}:
        return False
    values = [report[k] for k in ("added_cf", "added_vat", "untyped")]
    return (all(report[k] == v and type(report[k]) is type(v) for k, v in FIXED.items())
            and all(type(n) is int and n >= minimum for n, minimum in zip(values, (199, 65, 425), strict=True))
            and sum(values) == TOTAL and type(report["reused"]) is bool
            and type(report["snapshot"]) is str and bool(re.fullmatch("[0-9a-f]{64}", report["snapshot"])))


def retain(store, report, evidence, supplement):
    """Called under the original report gate before Inputs releases any of its 38 copies."""
    _require(candidates._digest(report) == candidates.ANCHOR and evidence.keys() == sources.READERS.keys()
             and sum(SERIES.values()) == TOTAL and len(SERIES) == 9)
    by_row, original = {}, defaultdict(Counter)
    for row in supplement:
        source = row["source_key"]
        if source in SERIES:
            pair = row["name"], row["identifier_field_raw"]
            original[source][pair] += 1
            by_row[source, pair] = row
    _require({k: counts.total() for k, counts in original.items()} == SERIES)
    documents, selections, entries, seen = {}, {}, defaultdict(list), set()
    for area, (selected, traces) in evidence.items():
        if area == sources.MONZA:
            _require(all(not t.fiscal_heading and not t.columns for t in traces))
            continue
        docs = documents[area] = _documents(store, area, selected)
        for t in traces:
            item = selected[t.role]
            source = item["source_key"]
            row = by_row[source, t.pair]
            _require(item["authority_key"] == area and item["population_scope"] == t.role
                     and row == dict(item, name=t.pair[0], identifier_field_raw=t.pair[1]))
            selections[source] = item
            entries[source].append((row, _cell(area, t, docs, seen)))
    _require({k: len(v) for k, v in entries.items()} == SERIES)
    counts = _measure(entries, original)
    payload = dict(schema_version=1, method="selected_documentary_columns_v1",
                   national_selection=sources.prior.SELECTION, observations=selections, documents=documents,
                   positions={k: sorted((v for _, v in fields), key=companies.encode) for k, fields in entries.items()},
                   binding_approved=False, publication_approved=False)
    snapshot, reused = _retain(store, payload)
    result = dict(FIXED, **counts, snapshot=snapshot, reused=reused)
    _require(complete(result) and snapshot == companies.digest(companies.encode(payload)))
    return result
