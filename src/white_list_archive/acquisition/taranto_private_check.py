"""Private, finite review of the 11 December Taranto pair against 6 November.

This reader measures literal source exceptions. It cannot grant approval,
validate a tax identifier or infer an individual or administrative event.
No source cell, row key, individual digest or provider error is returned.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tempfile

from . import taranto_field_review as review
from .release_readiness import explicit_update_date, taranto_evidence_rows
from white_list_archive.publishing.frozen_release import (
    PUBLIC_PROJECTOR_REVISION, validate_release_manifest,
)
from white_list_archive.publishing.public_contract import validate_registry
from white_list_archive.publishing.public_national_registry import _semantic_digest
from white_list_archive.publishing.publication_handoff import _groups, records_digest
from white_list_archive.storage.capture_catalogue import CaptureCatalogue

# Checkpoint 49085285528 / 150989269602. The same semantics appeared in
# earlier, byte-distinct wrappers. Never apply this review to those wrappers.
_DATE = "2026-12-11"
_PRIOR = Path("data/publication/archive_replay_requests/taranto-2026-11-06.json")
_PINS = {
    "taranto-listed": {
        "bytes": 152926,
        "sha256": "74322fb930276cf24e0fabb4feb11f2fadc90d53258d4b01cfa47d6b7810e184",
        "semantic": "b1a9bf819a1135c40b297ee67e77da982e6da539c97933e35ae283ee549bafd2",
        "records": "a3ad7dc8175099bd6275d9b9cd9c4e9e142b49cc0534332f52cc687ebdac6a4d",
        "statuses": {"listed": 223, "renewal_update_in_progress": 178},
        "counts": dict(prior_rows=383, same_substantive_rows=344, section_count=10,
                       identifier_shape_rows=59, structured_16_rows=59, other_field_shape_rows=3,
                       raw_only_rows=6, raw_only_short_numeric_rows=5, malformed_listing_cells=1,
                       malformed_expiry_cells=7, new_identifier_shape_contexts=4, new_identifier_shapes=4,
                       new_raw_only_contexts=0),
    },
    "taranto-applicants": {
        "bytes": 108541,
        "sha256": "487d5e07d3bfd749f21b8d16053c2ef04adabb30b04a2454327539c3ed2965b3",
        "semantic": "7d0ef3262038c4c3982f4fa1dd8fa44864ff665728824913c9c5f00884d25bbc",
        "records": "05cc73ea34a86885f90d259971aadcff045d728ea045681c8bd1f1ee20d21cf2",
        "statuses": {"pending": 220},
        "counts": dict(prior_rows=226, same_substantive_rows=203, section_count=9,
                       identifier_shape_rows=25, structured_16_rows=25, other_field_shape_rows=0,
                       raw_only_rows=2, raw_only_short_numeric_rows=1, malformed_listing_cells=0,
                       malformed_expiry_cells=0, new_identifier_shape_contexts=3, new_identifier_shapes=3,
                       new_raw_only_contexts=1),
    },
}
_ZERO = ("email_shape_rows", "blank_office_rows", "blank_identifier_rows", "blank_date_cells",
         "blank_section_rows", "section_residual_rows", "duplicate_section_rows",
         "malformed_application_cells", "new_malformed_contexts", "new_other_shape_contexts",
         "new_other_field_shapes")
# Potential contact or non-identifier data in a source cell must remain a review
# signal even if it did not match the ordinary email check.
_CONTACT = re.compile(r"@|https?://|www\.|\b(?:tel(?:efono)?|cell(?:ulare)?|fax|pec)\s*[:.]", re.I)
_CF_LIKE = re.compile(r"[A-Z]{6}[0-9LMNPQRSTUV]{2}[ABCDEHLMPRST][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]")


def _raw_category(raw):
    if re.fullmatch(r"[0-9]{1,10}", raw):
        return "short_numeric"
    if re.fullmatch(r"[0-9]+", raw):
        return "other_numeric"
    if re.fullmatch(r"[0-9\s.,/;·-]+", raw) and re.search(r"[0-9]", raw):
        return "delimited_numeric"
    if re.fullmatch(r"[A-Za-z0-9]+", raw):
        return "alphanumeric"
    return "other_text"


def _classify(current, prior, sibling_prior):
    # Subtract multiplicities, not sets. An exception with a changed literal
    # context is new even if the spelling occurred elsewhere.
    contexts = current["identifier_shape_contexts"] - prior["identifier_shape_contexts"]
    raw_only = current["raw_only_contexts"] - prior["raw_only_contexts"]
    counts = dict(new_16_standalone=0, new_16_with_other_identifier=0,
                  new_16_mixed_or_reformatted=0, new_16_cf_like=0, new_16_other_shape=0,
                  new_16_seen_in_prior_sibling=0, new_16_also_outside_identifier=0,
                  new_raw_short_numeric=0, new_raw_other_numeric=0, new_raw_delimited_numeric=0,
                  new_raw_alphanumeric=0, new_raw_other_text=0, new_raw_contact_clues=0)
    outside = {value for _, value in current["other_field_shapes"]}
    for (_, _, raw), token in contexts.elements():
        parts = re.split(r"[\s·;,]+", raw.upper())
        if raw.upper() == token:
            counts["new_16_standalone"] += 1
        elif (token in parts and len(parts) > 1 and
              all(re.fullmatch(r"[0-9]{11}|[A-Z0-9]{16}", piece) for piece in parts)):
            counts["new_16_with_other_identifier"] += 1
        else:
            counts["new_16_mixed_or_reformatted"] += 1
        counts["new_16_cf_like" if _CF_LIKE.fullmatch(token) else "new_16_other_shape"] += 1
        counts["new_16_seen_in_prior_sibling"] += token in sibling_prior["identifier_shapes"]
        counts["new_16_also_outside_identifier"] += token in outside
    for _, _, raw in raw_only.elements():
        counts["new_raw_" + _raw_category(raw)] += 1
        counts["new_raw_contact_clues"] += bool(_CONTACT.search(raw))
    return counts


def _population(cfg, prior_cfg, pin, change, capture, rows, store):
    key = cfg["source_key"]
    if (any(cfg[f] != prior_cfg[f] for f in ("parser", "register_key", "population_scope",
                                             "authority_key", "source_page_url", "resource_url"))
            or cfg["reference_date"] != _DATE or cfg["last_source_update"] != _DATE
            or cfg["approval_mode"] != "semantic_sha256" or prior_cfg["reference_date"] != "2026-11-06"
            or cfg["sha256"] != pin["sha256"] or cfg["semantic_sha256"] != pin["semantic"]
            or capture["sha256"] != pin["sha256"] or capture["byte_size"] != pin["bytes"]
            or capture["resource_url"] != cfg["resource_url"]
            or type(cfg["expected_source_rows"]) is not int or cfg["expected_source_rows"] != len(rows)
            or change != dict(sha256=pin["sha256"], records_sha256=pin["records"], count=len(rows),
                              reference_date=_DATE, parser=cfg["parser"], statuses=pin["statuses"])
            or dict(Counter(r["source_status"] for r in rows)) != pin["statuses"]
            or records_digest(rows) != pin["records"] or _semantic_digest(rows) != pin["semantic"]):
        raise ValueError("Unexpected release binding")
    raw = store.read_verified(capture)
    if (len(raw) != pin["bytes"] or hashlib.sha256(raw).hexdigest() != pin["sha256"]
            or explicit_update_date(raw, capture["captured_at"]) != _DATE):
        raise ValueError("Unexpected original")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "table.html"
        path.write_bytes(raw)
        cells = taranto_evidence_rows(path, cfg["population_scope"])
        counts, evidence = review.reconcile(cells, rows, cfg)
    previous = review.prior_request({"source_key": key, "config": prior_cfg})
    prior = review.prior_evidence(store, prior_cfg, previous, capture["captured_at"])
    counts.update(review.compare(evidence, prior))
    # reconcile only touches these counters conditionally on raw-only cells.
    counts.setdefault("raw_only_rows", 0)
    counts.setdefault("raw_only_short_numeric_rows", 0)
    if (any(counts[name] != number for name, number in pin["counts"].items())
            or any(counts[name] != 0 for name in _ZERO)):
        raise ValueError("Unexpected exception counts")
    # Only the fixed counters can enter the external result.
    result = {field: counts[field] for field in review.COUNTERS}
    result["contact_clue_rows"] = sum(any(_CONTACT.search(cell) for cell in row) for row in cells)
    return result, evidence, prior


def _check(request, manifest, registry, store):
    config = request["config"]
    resources = validate_release_manifest(manifest, config)
    validate_registry(registry)
    groups, reports = _groups(registry)
    keys = set(_PINS)
    if (manifest["schema_version"] != 2 or registry["meta"]["contract_version"] != 3
            or set(resources) != {(k, "primary") for k in keys}
            or set(groups) != keys or set(request["changes"]) != keys
            or request["parser_versions"] != {k: "1" for k in keys}
            or any(s["parser_revision"] != s["parser"] + "@1"
                   or s["projector_revision"] != PUBLIC_PROJECTOR_REVISION for s in manifest["sources"])):
        raise ValueError("Unexpected Taranto scope")
    previous = json.loads(_PRIOR.read_bytes())
    prior_cfg = {s["source_key"]: s for s in previous["config"]["sources"]}
    results, current, old = {}, {}, {}
    catalogue = CaptureCatalogue(store)
    for cfg in config["sources"]:
        key = cfg["source_key"]
        if any(reports[key][field] != cfg[field] for field in
               ("authority_key", "register_key", "population_scope", "reference_date", "parser", "sha256")):
            raise ValueError("Unexpected public report")
        resource = resources[key, "primary"]
        catalogue.verify_receipt(resource["capture"], resource["catalogue"])
        results[key], current[key], old[key] = _population(
            cfg, prior_cfg[key], _PINS[key], request["changes"][key], resource["capture"], groups[key], store)
    for key in _PINS:
        sibling, = keys - {key}
        results[key].update(_classify(current[key], old[key], old[sibling]))
    return dict(private_comparison_verified=True, publication_approved=False, privacy_review_required=True,
                new_identifier_contexts=sum(s["new_identifier_shape_contexts"] for s in results.values()),
                new_raw_only_contexts=sum(s["new_raw_only_contexts"] for s in results.values()),
                sources=results)


def check_pair(request, manifest, registry, store):
    """Emit only closed aggregate counters. An independent disposition is required."""
    try:
        return _check(request, manifest, registry, store)
    except Exception:
        # Even a parser error can contain an entire physical row. Never expose
        # exception arguments or transport-specific information to a caller.
        raise ValueError("Private Taranto pair reconciliation failed") from None
