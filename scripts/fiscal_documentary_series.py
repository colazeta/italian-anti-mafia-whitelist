"""Private national measurement and a separate, opt-in five-field handoff."""
from collections import Counter, defaultdict
import json
import re

import fiscal_access_columns as columns
import fiscal_access_eligibility as proof
from recover_five_cells import _read
from white_list_archive.publishing import companies
from white_list_archive.semantic import fiscal_audit

# Whole private column receipt from job 162717541152. No name or ordinal join.
COLUMNS = "a335ae7f602f0dab5e4ff3886e0ad238708caea23071c21aedee9f78882549da"
CURRENT = "a34da8b02f797ed29499bb481d88fca318209a20c84371a1a6805bc3cdde83a0"
AREAS = ("la-spezia", "latina", "mantova", "sondrio")
_require = proof._require


def _receipt(store, current):
    raw = _read(store, COLUMNS)
    payload = json.loads(raw)
    selected = {s["source_key"]: s for s in current if s["source_key"] in columns.SERIES}
    _require(companies.digest(raw) == COLUMNS and companies.encode(payload) == raw
             and payload["method"] == "selected_documentary_columns_v1" and payload["schema_version"] == 1
             and payload["national_selection"] == companies.digest(companies.encode(current))
             == columns.sources.prior.SELECTION and payload["observations"] == selected
             and payload["binding_approved"] is payload["publication_approved"] is False
             and {k: len(v) for k, v in payload["positions"].items()} == columns.SERIES
             and selected.keys() == columns.SERIES.keys())
    return payload


def national(store, current, supplement, *, vibo_cells=None):
    """The protected measurement alone uses this view. No catalogue or archive writes."""
    import fiscal_workbooks

    prior = fiscal_workbooks.national_literals(supplement)
    if companies.digest(companies.encode(current)) != columns.sources.prior.SELECTION:
        return prior
    payload = _receipt(store, current)
    sources = payload["observations"]
    expected, schemes = Counter(), {}
    for key, fields in payload["positions"].items():
        area = sources[key]["authority_key"]
        scheme = {"la-spezia": "vat", "varese": "cf"}.get(area, "untyped")
        for field in fields:
            value = field["raw_value"]
            _require(companies.valid_number(value) and field["scheme"] == scheme and field["cells"]
                     and all(columns._scheme(c["heading"]) == scheme for c in field["cells"]))
            expected[key, value] += 1
            schemes[key] = scheme
    result, projected = [], []
    for row in prior:
        key = row["source_key"]
        if key in sources:
            value = row["identifier_field_raw"]
            base = dict(sources[key], name=row["name"], identifier_field_raw=value)
            if row["authority_key"] == "vicenza":
                base["identifiers"] = [value]
            _require(expected[key, value] > 0 and row == base)
            expected[key, value] -= 1
            row = dict(row, identifiers=[value])
            if schemes[key] != "untyped":
                row["verified_fiscal_columns"] = [(schemes[key], value)]
            projected.append(row)
        result.append(row)
    counts = fiscal_audit.measure(projected)
    _require(not any(expected.values()) and len(projected) == counts["structured"] == counts["valid_rows"]
             == counts["confirmed_single"] == 1197 and counts["cf_valid"] == 199
             and counts["vat_valid"] == 65 and counts["mixed_number_valid"] == 933)
    singles = _single_cells(current, result, vibo_cells=vibo_cells)
    return _sequences(current, _ragusa_pairs(singles))


def _tokens(raw):
    # Preserve the sequence, including repeats. Reject the entire field on a
    # failed check, a partial digit string or a token introduced by cleaning.
    tokens = fiscal_audit.TOKEN.findall(raw)
    if (tokens == fiscal_audit.TOKEN.findall(fiscal_audit.clean(raw))
            and not re.search(r"\d", fiscal_audit.TOKEN.sub("", raw))
            and all(companies.valid_number(t) or fiscal_audit.valid_cf(t) for t in tokens)):
        return tokens
    return []


def _ragusa_pairs(rows):
    """Measure complete mixed cells after the two-reader Ragusa replay only."""
    # fiscal_remaining already required exact compact agreement on the
    # whole PDF cell. Token boundaries come only from the retained text.
    batch = [r for r in rows if r["authority_key"] == "ragusa"]
    if not batch:
        return rows
    before = fiscal_audit.measure(batch)
    if not (len(batch) == before["valid_rows"] == 251 and before["structured"] == 242
            and before["recoverable"] == before["multiple"] == before["cf_valid"] == 9):
        return rows
    recovered = {}
    for i, row in enumerate(rows):
        if row["authority_key"] != "ragusa" or "identifiers" in row:
            continue
        if row["source_key"] != "ragusa-observed-20261221" or row["population_scope"] != "applicant":
            return rows
        values = _tokens(row["identifier_field_raw"])
        if (len(values) != 2 or sum(companies.valid_number(v) for v in values) != 1
                or sum(fiscal_audit.valid_cf(v) for v in values) != 1):
            return rows
        recovered[i] = dict(row, identifiers=values)
    _require(len(recovered) == 9)
    result = [recovered.get(i, r) for i, r in enumerate(rows)]
    after = fiscal_audit.measure([r for r in result if r["authority_key"] == "ragusa"])
    _require(after["structured"] == 251 and after["raw_only"] == after["recoverable"] == 0
             and all(after[k] == v for k, v in before.items() if k not in
                     {"structured", "raw_only", "recoverable"}))
    return result


def _sequences(current, rows):
    """Only on the frozen replay of the ODS, PDF and two text columns."""
    anchors = {"oristano": (302, 297), "teramo": (282, 275), "rieti": (277, 242)}
    selected = {fiscal_audit.key(s): s for s in current if s["authority_key"] in anchors}
    if not selected:
        return rows
    result, batches = [], defaultdict(list)
    for row in rows:
        key = fiscal_audit.key(row)
        if key in selected:
            _require(selected[key].items() <= row.items() and "identifiers" not in row
                     and "verified_fiscal_columns" not in row and "fiscal_hold" not in row)
            batches[key].append(row)
            values = _tokens(row["identifier_field_raw"])
            if values:
                row = dict(row, identifiers=values)
        result.append(row)
    _require({k: len(v) for k, v in batches.items()} == {k: v["presences"] for k, v in selected.items()})
    for area, expected in anchors.items():
        before = fiscal_audit.measure([r for k, group in batches.items() if k[0] == area for r in group])
        after = fiscal_audit.measure([r for r in result if r["authority_key"] == area])
        changed = {"structured", "confirmed_single", "distinct_confirmed", "raw_only", "recoverable"}
        _require((before["rows"], before["recoverable"]) == expected
                 and after["structured"] == before["recoverable"]-after["recoverable"]
                 == before["raw_only"]-after["raw_only"]
                 and all(after[k] == v for k, v in before.items() if k not in changed))
    return result


def _vibo_literal(raw, readings):
    # The historical key was casefolded. Only the two original physical
    # readings can provide the spelling. Do not repair or retype a key.
    pairs = readings.get(raw, [])
    if len(pairs) == 1:
        left, right = (v.strip(" \r\n\t") for v in pairs[0])
        if (left == right and left.isascii() and left.casefold() == raw
                and fiscal_audit.valid_cf(left.upper())):
            return left


def _single_cells(current, rows, *, vibo_cells=None):
    """Measure only whole, already verified fields from the two paired replays."""
    # fiscal_final and fiscal_remaining bind these source keys to the archived
    # documents before producing any rows. No tokenisation of composite cells.
    anchors = {"rovigo": (327, 321, 5), "vibo-valentia": (334, 331, 0),
               "novara": (254, 248, 0), "ragusa": (251, 251, 0)}
    selected = {s["source_key"]: s for s in current if s["authority_key"] in anchors}
    if not selected:
        return rows
    _require(len(selected) == 8)
    batches = defaultdict(list)
    result = []
    verified = {}
    for row in rows:
        key = row["source_key"]
        if key in selected:
            source = selected[key]
            _require(source.items() <= row.items() and source["coverage"] == "documentary_only"
                     and "identifiers" not in row and "verified_fiscal_columns" not in row)
            batches[source["authority_key"]].append(row)
            if "fiscal_hold" in row:
                _require(source["authority_key"] == "rovigo" and source["population_scope"] == "applicant"
                         and row["fiscal_hold"] == "documentary" and "identifier_field_raw" not in row)
            else:
                value = row["identifier_field_raw"]
                if companies.valid_number(value) or fiscal_audit.valid_cf(value):
                    row = dict(row, identifiers=[value])
                elif source["authority_key"] == "vibo-valentia" and vibo_cells:
                    literal = _vibo_literal(value, vibo_cells.get(source["population_scope"], {}))
                    if literal:
                        verified[len(result)] = literal
        result.append(row)
    _require(Counter(r["source_key"] for batch in batches.values() for r in batch)
             == {k: s["presences"] for k, s in selected.items()})
    # All thirteen previously valid, unstructured fields or none.
    # Do not expose a small residual or change the historical supplement.
    if len(verified) == 13:
        for i, literal in verified.items():
            result[i] = dict(result[i], identifiers=[literal])
    for area, (size, valid, held) in anchors.items():
        before = fiscal_audit.measure(batches[area])
        after = fiscal_audit.measure([r for r in result if r["authority_key"] == area])
        _require((before["rows"], before["valid_rows"], before["held_documentary"]) == (size, valid, held)
                 and after["structured"] == after["confirmed_single"] == valid-after["recoverable"]
                 and all(after[k] == v for k, v in before.items() if k not in
                         {"structured", "confirmed_single", "distinct_confirmed", "raw_only", "recoverable"}))
    return result


def _dated(area, trace):
    # The source readers independently verify the explicit Sondrio listing
    # title plus request/renewal and expiry, or Mantova's 'nuova iscrizione'
    # plus review date. Neither is represented as a listing or application date.
    return (trace.event_date or (area, trace.role) in {("sondrio", "listed"), ("mantova", "applicant")})


def project(store, raw, current, targets, observations, profiles, vetoes, masked):
    """Replay the approved 81 first. Add only whole, independently safe source groups."""
    _require(companies.digest(raw) == CURRENT)
    rows = json.loads(raw)["observations"]
    _require(len(rows) == 81)
    payload = _receipt(store, current)
    docs = payload["documents"]
    for area in AREAS:
        selected = {s["population_scope"]: s for s in current if s["authority_key"] == area}
        # In particular the two Latina captures now have independent catalogue
        # and manifest proofs, which the original digest-only pass lacked.
        _require(columns._documents(store, area, selected) == docs[area])
    isolated, eligible, dated, groups = Counter(), Counter(), Counter(), defaultdict(list)
    seen = set()
    for item, (key, fields, trial) in zip(observations, profiles, strict=True):
        _require(item.source == key and item.fields == fields)
        isolated[key] += 1
        source, trace = targets[key], item.trace
        area = source["authority_key"]
        if area not in AREAS or key in masked:
            continue
        _require(source == payload["observations"][key] and trace.role == source["population_scope"]
                 and (item.checked_manifest or area == "latina"))
        name, code = trace.pair
        field = columns._cell(area, trace, docs[area], seen)
        _require(payload["positions"][key].count(field) == 1)
        evidence = fields["corporate_form"] and fields["same_pair"] and _dated(area, trace)
        dated[key] += int(evidence)
        if not (trial["name_screen"] and trial["national_and_index_clear"]):
            continue
        _require(code not in vetoes and proof.candidates.dossier._privacy(name)
                 and (area == "latina" or trial["before_group_check"]))
        eligible[key] += 1
        if evidence:
            groups[key].append(name)
    debits = Counter()
    for key, names in groups.items():
        n = len(names)
        if (all(proof.candidates.prior._safe(n, size) for size in
                (targets[key]["presences"], isolated[key], eligible[key], dated[key]))
                and proof.candidates.prior._safe(eligible[key], targets[key]["presences"])
                and not any(proof._RESTRICTION.search(companies._fold(name)) for name in names)):
            debits[key] = n
            rows.extend(dict(proof._origin(targets[key]), name=name) for name in names)
    _require(proof._balanced(proof.candidates.prior.TARGETS, isolated, eligible, dated, debits, masked))
    stems = {proof.candidates.dossier._stem(row["name"]) for row in rows}
    _require(len(stems) == len(rows) and all(stems) and len(rows) == 81 + debits.total())
    body = companies.encode(dict(schema_version=1, observations=sorted(rows, key=companies.encode)))
    receipt = dict(count=len(rows), bytes=len(body), sha256=companies.digest(body))
    _require(complete(receipt))
    return body, receipt


def complete(receipt):
    return (type(receipt) is dict and receipt.keys() == {"count", "bytes", "sha256"}
            and type(receipt["count"]) is int and 91 <= receipt["count"] <= 814
            and type(receipt["bytes"]) is int and 17870 < receipt["bytes"] <= 150000
            and type(receipt["sha256"]) is str and bool(re.fullmatch("[a-f0-9]{64}", receipt["sha256"]))
            and receipt["sha256"] != CURRENT)
