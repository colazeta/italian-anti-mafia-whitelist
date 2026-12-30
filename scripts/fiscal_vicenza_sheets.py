"""Private, finite documentary projection. Never impute an individual status."""
from collections import Counter
import json
import re

import depth_vicenza as reader
import fiscal_access_eligibility as proof
from white_list_archive.publishing import companies

KEY = "vicenza-listed-observed-20261228"
PREVIOUS = "cc6f40a5cd091041fe9f52425078abced913cb02a58272ed5b3c304372c7ffa7"
_require = proof._require


def _accepted(parts, current):
    pins = reader.PINS_28 if current else reader.PINS
    partitions = reader._PARTITIONS_28 if current else reader._PARTITIONS
    tables = {}
    for role, raw in zip(("listed", "applicant"), parts, strict=True):
        _require((companies.digest(raw), len(raw)) == pins[role])
        tables[role] = reader._table(raw, role, [0], partitions=partitions, current=current)
    veto = {reader._name(row["name"]) for _, _, row in tables["applicant"]}
    rows = []
    reader._analyse(tables["listed"], "listed", veto,
                    cutoff=reader._CAPTURE_28 if current else reader._CAPTURE, accepted=rows)
    # Exact text and both explicitly headed dates. A note or a changed
    # interval never supplies corroboration, even for an identical pair.
    result = {(r["name"], r["identifier"], reader._day(r["listing_date"]), reader._day(r["expiry_date"]))
              for r in rows if reader.intake._shape(r["status"]) == "blank"}
    _require(len(rows) == (265 if current else 266))
    return result


def _confirmed(store, current):
    sources = {s["population_scope"]: s for s in current if s["authority_key"] == "vicenza"}
    parts = store._documents("vicenza", sources)
    earlier = [store.read_digest_verified(reader.PINS[r][0]) for r in ("listed", "applicant")]
    return {(name, number) for name, number, _, _ in _accepted(parts, True) & _accepted(earlier, False)}


def project(store, raw, current, targets, supplement, observations, profiles, vetoes, masked):
    _require(companies.digest(raw) == PREVIOUS and KEY not in masked)
    source = targets[KEY]
    _require(source["authority_key"] == "vicenza" and source["reference_date"] == "2026-12-28"
             and source["population_scope"] == "listed" and source["presences"] == 265
             and source["sha256"] == reader.PINS_28["listed"][0])
    rows = json.loads(raw)["observations"]
    _require(len(rows) == 43)
    confirmed = _confirmed(store, current)
    pairs = Counter((r["name"], r["identifier_field_raw"]) for r in supplement if r["source_key"] == KEY)
    isolated, private, joint, debit = Counter(), Counter(), Counter(), Counter()
    for item, (key, fields, trial) in zip(observations, profiles, strict=True):
        _require(item.source == key and item.fields == fields)
        isolated[key] += 1
        private[key] += int(trial["private_review"])
        joint[key] += int(fields["joint_documentary"])
        if key != KEY or not trial["private_review"] or item.trace.pair not in confirmed:
            continue
        name, code = item.trace.pair
        _require(item.checked_manifest and item.trace.role == "listed" and pairs[name, code] == 1
                 and fields["joint_documentary"] and not fields["literal_status"]
                 and code not in vetoes and proof.candidates.dossier._privacy(name)
                 and not proof._RESTRICTION.search(companies._fold(name)))
        rows.append(dict(proof._origin(source), name=name))
        debit[key] += 1
    _require(debit[KEY] >= 10 and proof._balanced(proof.candidates.prior.TARGETS, isolated,
                                                  private, joint, debit, masked))
    stems = {proof.candidates.dossier._stem(row["name"]) for row in rows}
    _require(len(stems) == len(rows) and all(stems))
    body = companies.encode(dict(schema_version=1, observations=sorted(rows, key=companies.encode)))
    receipt = dict(count=len(rows), bytes=len(body), sha256=companies.digest(body))
    _require(complete(receipt))
    return body, receipt


def complete(receipt):
    if type(receipt) is not dict or type(receipt.get("count")) is not int:
        return False
    n = receipt["count"] - 43
    return (10 <= n <= 265 and proof.candidates.prior._safe(n, 265)
            and receipt.keys() == {"count", "bytes", "sha256"}
            and type(receipt["bytes"]) is int and 8673 < receipt["bytes"] <= 150000
            and type(receipt["sha256"]) is str and bool(re.fullmatch("[a-f0-9]{64}", receipt["sha256"]))
            and receipt["sha256"] != PREVIOUS)
