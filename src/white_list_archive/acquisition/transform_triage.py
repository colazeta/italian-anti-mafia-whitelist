"""Aggregate diagnostics for the existing workers. Never read or emit source rows."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path


_STAGES = frozenset({
    "preflight", "archive_integrity", "capture_persistence", "capture_readback",
    "parser_compatibility", "parsing", "snapshot_reuse", "snapshot_persistence",
    "snapshot_readback", "candidate_lookup", "candidate_runtime", "registered_reader",
    "pdf_table", "header_sheet", "header_pdf", "catania_sheet", "successor_reader",
    "record_contract", "candidate_persistence", "candidate_metrics", "directory_verification",
})
_ERRORS = frozenset({
    "EditionReviewRequired", "ValueError", "TypeError", "IndexError", "KeyError",
    "RuntimeError", "AssertionError", "BadZipFile", "UnicodeDecodeError", "ParseError",
    "InvalidFileException", "TimeoutExpired", "CalledProcessError", "OSError",
    "ClientError", "ConnectTimeoutError", "ReadTimeoutError", "EndpointConnectionError",
    "OperationalError", "InterfaceError", "IntegrityError", "DirectoryEvidenceMissing",
    "LegacyHeaderMismatch", "LegacyGeometryMismatch", "LegacyIdentityUnavailable",
})
_REASONS = frozenset({
    "edition_bound_parser_requires_review", "private_database_writer_unavailable",
    "private_archive_configuration_unavailable", "private_archive_unavailable", "stage_failed",
})


def _profiles():
    # Neither a robot response nor an arbitrary CLI input can supply labels.
    path = Path(__file__).resolve().parents[3] / "data/publication/multi_prefecture_pilot.json"
    try:
        return {s["source_key"]: (s["authority_key"], s["population_scope"], s["parser"])
                for s in json.loads(path.read_bytes())["sources"]}
    except (OSError, KeyError, ValueError, TypeError):
        return {}


def _label(value, choices, default="unknown"):
    return value if type(value) is str and value in choices else default


def summary(outcomes, *, lane, report_verified):
    """Show refusals alongside independently re-read observations on the same shard."""
    if lane not in {"bound_archive", "bound_sql", "unbound"}:
        raise ValueError("Unknown transformation lane")
    profiles = _profiles()
    counts, recovered, held, manual = Counter(), Counter(), Counter(), Counter()
    read, reused = 0, 0
    bound = []
    candidate = lane == "unbound"
    for row in outcomes:
        status = row["status"]
        if status in {"blocked", "quarantined", "reused_candidate_quarantine"}:
            profile = profiles.get(row.get("source_series_hypothesis" if candidate else "source_key"),
                                   ("unknown",) * 3)
            stage = _label(row.get("stage"), _STAGES)
            if status == "blocked":
                reason = _label(row.get("reason"), _REASONS)
                stage = "preflight"
            elif candidate:
                if row.get("private_readback") is not True:
                    reason = "unverified_attempt"
                elif status == "reused_candidate_quarantine":
                    reason = "prior_extraction_refusal"
                else:
                    reason = "new_extraction_refusal"
            else:
                reason = _label(row.get("reason"), _REASONS)
            error = _label(row.get("error_type"), _ERRORS, "other")
            counts[(*profile, stage, reason, error)] += 1
            continue
        if candidate:
            verified = row.get("private_readback") is True
            profile = profiles.get(row.get("source_series_hypothesis"), ("unknown",) * 3)
            if verified and status == "manual_attachment_review":
                manual[profile] += 1
            accepted, repeated = "extracted_candidate_for_review", "reused_candidate_extraction"
        else:
            field = "archive_readback" if lane == "bound_archive" else "database_readback"
            verified = row.get(field) == "verified"
            accepted, repeated = "parsed_private_review_required", "reused_private_interpretation"
        n = row.get("records")
        if verified and type(n) is int and n > 0:
            if status == accepted:
                read += n
                if lane == "bound_archive" and row.get("source_key") in profiles:
                    a, r, p = profiles[row["source_key"]]
                    withheld = row.get("held_rows")
                    good = row.get("fiscal_audit", {}).get("valid_rows")
                    bound.append(dict(authority=a, role=r, profile=p, rows=n,
                                      valid_rows=good if type(good) is int and 0 <= good <= n else None,
                                      held=withheld if type(withheld) is int and withheld >= 0 else None))
                if candidate:
                    recovered[profile] += n
                    withheld = row.get("held_grid_rows")
                    if type(withheld) is int and withheld >= 0:
                        held[profile] += withheld
            elif status == repeated:
                reused += n
    return dict(lane=lane, verified_sources=bound, report_verified=report_verified, verified_rows=read, reused_rows=reused,
                new_candidates=[dict(authority=a, role=r, profile=p, rows=n, held=held.get((a, r, p)))
                                for (a, r, p), n in sorted(recovered.items())],
                new_attachments=[dict(authority=a, role=r, profile=p, files=n)
                                 for (a, r, p), n in sorted(manual.items())],
                failures=[dict(authority=a, role=r, profile=p, stage=s, reason=h, error=e, count=n)
                          for (a, r, p, s, h, e), n in sorted(counts.items())])
