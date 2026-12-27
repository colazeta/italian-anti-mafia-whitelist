from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

TARGET_POPULATIONS = ("listed", "applicant")
ALLOWED_SCOPES = {"listed", "applicant", "listed_and_applicant"}
UNRESOLVED_REGISTER = "UNRESOLVED_REGISTER"
APPROVED_ROBOT_PAIR = "APPROVED_ROBOT_PAIR"
REVIEWED_CAPTURE_PAIR_NOT_APPROVED = "REVIEWED_CAPTURE_PAIR_NOT_APPROVED"
PARTIAL_DOCUMENT_EVIDENCE = "PARTIAL_DOCUMENT_EVIDENCE"
INVENTORY_ONLY = "INVENTORY_ONLY"
INVENTORY_INCOMPLETE = "INVENTORY_INCOMPLETE"
EVIDENCE_CONFLICT_REQUIRES_REVIEW = "EVIDENCE_CONFLICT_REQUIRES_REVIEW"
EVIDENCE_STATES = (
    APPROVED_ROBOT_PAIR,
    REVIEWED_CAPTURE_PAIR_NOT_APPROVED,
    PARTIAL_DOCUMENT_EVIDENCE,
    INVENTORY_ONLY,
    INVENTORY_INCOMPLETE,
    EVIDENCE_CONFLICT_REQUIRES_REVIEW,
)
NEXT_GATES = {
    APPROVED_ROBOT_PAIR: "MAINTAIN_APPROVED_SOURCES_AND_CHECK_FRESHNESS",
    REVIEWED_CAPTURE_PAIR_NOT_APPROVED: "REVIEW_SOURCE_PARSER_AND_APPROVAL",
    PARTIAL_DOCUMENT_EVIDENCE: "COMPLETE_OR_REVIEW_DOCUMENT_EVIDENCE_PAIR",
    INVENTORY_ONLY: "ACQUIRE_AND_REVIEW_DOCUMENT_EVIDENCE",
    INVENTORY_INCOMPLETE: "COMPLETE_SOURCE_SERIES_INVENTORY",
    EVIDENCE_CONFLICT_REQUIRES_REVIEW: "RESOLVE_ROLE_OR_AUTHORITY_CONFLICT",
}
RESOLVE_EVIDENCE_CONFIGURATION = "RESOLVE_EVIDENCE_CONFIGURATION"
SCOPE_CSV_FIELDS = [
    "authority_key",
    "regime_code",
    "source_population_complete",
    "listed_status",
    "applicant_status",
    "evidence_status",
    "next_gate",
    "automation_next_gate",
    "automation_routing_complete",
    "configuration_issue_count",
    "configuration_issue_source_keys",
    "approved_robot_pair_complete",
    "approved_robot_populations",
    "approved_robot_source_keys",
    "reviewed_capture_pair_complete",
    "reviewed_capture_populations",
    "reviewed_capture_source_keys",
    "documented_populations",
    "unreviewed_robot_source_keys",
    "invalid_evidence_source_keys",
    "evidence_conflict_source_keys",
    "evidence_note",
]


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _populations(population_scope: str) -> set[str]:
    if population_scope not in ALLOWED_SCOPES:
        raise ValueError(f"Unsupported population_scope {population_scope!r}")
    if population_scope == "listed_and_applicant":
        return set(TARGET_POPULATIONS)
    return {population_scope}


def _ordered_populations(populations: set[str]) -> list[str]:
    return [target for target in TARGET_POPULATIONS if target in populations]


def _valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value) is not None


def _issue_sort_key(issue: dict[str, Any]) -> tuple[str, ...]:
    return tuple(
        str(issue.get(field) or "")
        for field in (
            "input",
            "authority_key",
            "regime_code",
            "source_key",
            "reason",
        )
    )


def _ascoli_coverage_match(
    source_series: list[dict[str, str]],
    robot_profiles: list[dict[str, Any]],
    publication_sources: list[dict[str, Any]] | None,
) -> dict[str, str] | None:
    """Check one frozen source at the coverage layer only. Never relabel a capture."""
    if not publication_sources:
        return None
    from white_list_archive.acquisition.approved_source_alias_audit import (
        LEGACY_KEY, REGISTERED_KEY, APPROVED_SHA256, APPROVED_DATE, EXPECTED_ROWS,
    )

    authority = "ascoli-piceno"
    landing = "https://prefettura.interno.gov.it/it/prefetture/ascoli-piceno/elenco-iscritti-white-list"
    url = "https://prefettura.interno.gov.it/sites/default/files/31/2026-08/elenco-degli-iscritti.pdf"
    keys = {LEGACY_KEY, REGISTERED_KEY}
    inventory = [r for r in source_series if r["source_series_key"] in keys]
    selected = [r for r in publication_sources if r.get("source_key") in keys]
    robots = [(profile, s) for profile in robot_profiles for s in profile.get("sources", [])
              if s.get("source_key") in keys]
    if len(inventory) != 1 or len(selected) != 1 or len(robots) != 1:
        return None
    profile, source = robots[0]
    if (profile.get("authority_key") != authority or profile.get("population_mapping_reviewed") is not True
            or profile.get("landing_pages") != [landing]):
        return None

    listed = dict(source_key=LEGACY_KEY, population_scope="listed", parser="ascoli_piceno_listed")
    expected = (
        (source, dict(listed, part="main", url=url, approved_sha256=APPROVED_SHA256)),
        (selected[0], dict(listed, authority_key=authority, register_key="ascoli-piceno-ordinary",
                           resource_url=url, source_page_url=landing, reference_date=APPROVED_DATE,
                           sha256=APPROVED_SHA256, expected_source_rows=EXPECTED_ROWS)),
        (inventory[0], dict(source_series_key=REGISTERED_KEY, authority_key=authority,
                            regime_code="WL-REGIME-L190-2012", population_scope="listed",
                            sector_scope="all", publication_model="periodic_attachment", series_url=landing)),
    )
    if any(row.get(k) != v for row, fields in expected for k, v in fields.items()):
        return None
    return dict(robot_source_key=LEGACY_KEY, source_series_key=REGISTERED_KEY,
                approved_sha256=APPROVED_SHA256, reference_date=APPROVED_DATE)


def _add_evidence_coverage(
    report: dict[str, Any],
    source_series: list[dict[str, str]],
    robot_profiles: list[dict[str, Any]],
    reviewed_capture_bindings: list[dict[str, Any]],
    publication_sources: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Add reconciled document evidence without redefining inventory completeness."""
    inventory: dict[str, dict[str, str]] = {}
    for row in source_series:
        key = row["source_series_key"]
        if key in inventory and inventory[key] != row:
            raise ValueError(f"Conflicting inventory rows for source series {key}")
        inventory[key] = row

    match = _ascoli_coverage_match(source_series, robot_profiles, publication_sources)
    entries: list[dict[str, Any]] = []
    for robot in robot_profiles:
        for source in robot.get("sources", []):
            entries.append(
                {
                    "input": "robot",
                    "authority_key": robot.get("authority_key"),
                    "reviewed": robot.get("population_mapping_reviewed") is True,
                    "source": source,
                }
            )
    for binding in reviewed_capture_bindings:
        entries.append(
            {
                "input": "reviewed_capture_binding",
                "authority_key": binding.get("authority_key"),
                "reviewed": True,
                "source": binding,
            }
        )

    approved_populations: dict[tuple[str, str], set[str]] = defaultdict(set)
    approved_sources: dict[tuple[str, str], set[str]] = defaultdict(set)
    capture_populations: dict[tuple[str, str], set[str]] = defaultdict(set)
    capture_sources: dict[tuple[str, str], set[str]] = defaultdict(set)
    unreviewed_sources: dict[tuple[str, str], set[str]] = defaultdict(set)
    invalid_sources: dict[tuple[str, str], set[str]] = defaultdict(set)
    conflict_sources: dict[tuple[str, str], set[str]] = defaultdict(set)
    conflicts_by_scope: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    unmatched_entries: list[dict[str, Any]] = []
    role_conflicts: list[dict[str, Any]] = []
    invalid_entries: list[dict[str, Any]] = []

    for entry in entries:
        source = entry["source"]
        source_key = source.get("source_key")
        base_issue = {
            "input": entry["input"],
            "authority_key": entry.get("authority_key"),
            "source_key": source_key,
            "declared_population_scope": source.get("population_scope"),
        }
        if not source_key:
            invalid_entries.append({**base_issue, "reason": "MISSING_SOURCE_KEY"})
            continue

        inventoried = inventory.get(source_key)
        if match and entry["input"] == "robot" and source_key == match["robot_source_key"]:
            inventoried = inventory[match["source_series_key"]]
        if inventoried is None:
            reason = ("MIXED_SCOPE_REQUIRES_POPULATION_REVIEW"
                      if source.get("population_scope") == "operational_mixed"
                      else "SOURCE_KEY_NOT_IN_INVENTORY")
            unmatched_entries.append({**base_issue, "reason": reason})
            continue

        scope = (inventoried["authority_key"], inventoried["regime_code"])
        conflict_fields = []
        if entry.get("authority_key") != inventoried["authority_key"]:
            conflict_fields.append("authority_key")
        if source.get("population_scope") != inventoried["population_scope"]:
            conflict_fields.append("population_scope")
        if conflict_fields:
            issue = {
                **base_issue,
                "regime_code": inventoried["regime_code"],
                "inventory_authority_key": inventoried["authority_key"],
                "inventory_population_scope": inventoried["population_scope"],
                "conflict_fields": conflict_fields,
                "reason": "INVENTORY_DECLARATION_CONFLICT",
            }
            role_conflicts.append(issue)
            conflicts_by_scope[scope].append(issue)
            conflict_sources[scope].add(source_key)
            continue

        population_scope = inventoried["population_scope"]
        if entry["input"] == "robot" and not entry["reviewed"]:
            unreviewed_sources[scope].add(source_key)
            continue

        if entry["input"] == "robot":
            required = ("url", "parser", "approved_sha256")
            missing = [field for field in required if not source.get(field)]
            reason = None
            if missing:
                reason = "MISSING_APPROVAL_FIELDS"
            elif not _valid_sha256(source.get("approved_sha256")):
                reason = "INVALID_APPROVED_SHA256"
            if reason:
                issue = {
                    **base_issue,
                    "regime_code": inventoried["regime_code"],
                    "reason": reason,
                    "missing_fields": missing,
                }
                invalid_entries.append(issue)
                invalid_sources[scope].add(source_key)
                continue
            approved_populations[scope].update(_populations(population_scope))
            approved_sources[scope].add(source_key)
            continue

        required = ("landing_url", "url", "sha256", "byte_size", "review_url")
        missing = [field for field in required if not source.get(field)]
        reason = None
        if missing:
            reason = "MISSING_REVIEWED_CAPTURE_FIELDS"
        elif not _valid_sha256(source.get("sha256")):
            reason = "INVALID_CAPTURE_SHA256"
        else:
            try:
                valid_size = int(source.get("byte_size")) > 0
            except (TypeError, ValueError):
                valid_size = False
            if not valid_size:
                reason = "INVALID_CAPTURE_BYTE_SIZE"
        if reason:
            issue = {
                **base_issue,
                "regime_code": inventoried["regime_code"],
                "reason": reason,
                "missing_fields": missing,
            }
            invalid_entries.append(issue)
            invalid_sources[scope].add(source_key)
            continue
        capture_populations[scope].update(_populations(population_scope))
        capture_sources[scope].add(source_key)

    # Conflicts and invalid entries reconciled to an inventory row have an exact
    # scope. An unmatched or incomplete key does not: assign it only when the
    # authority has one resolved coverage scope. Otherwise the issue remains
    # unscoped and automatic routing must stop rather than guess a register/regime.
    configuration_by_scope: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(
        list
    )
    for scope, issues in conflicts_by_scope.items():
        configuration_by_scope[scope].extend(
            {**issue, "scope_assignment": "EXACT_INVENTORY_SCOPE"}
            for issue in issues
        )

    scopes_by_authority: dict[str, list[dict[str, Any]]] = defaultdict(list)
    scope_keys: set[tuple[str, str]] = set()
    for scope_row in report["scopes"]:
        authority = str(scope_row["authority_key"])
        regime = str(scope_row["regime_code"])
        scopes_by_authority[authority].append(scope_row)
        scope_keys.add((authority, regime))
    unscoped_configuration_issues: list[dict[str, Any]] = []
    for issue in invalid_entries:
        scope = (
            str(issue.get("authority_key") or ""),
            str(issue.get("regime_code") or ""),
        )
        if (
            not issue.get("source_key")
            or not issue.get("regime_code")
            or scope not in scope_keys
        ):
            unscoped_configuration_issues.append(
                {**issue, "scope_assignment": "EXACT_INVENTORY_SCOPE_UNAVAILABLE"}
            )
            continue
        configuration_by_scope[scope].append(
            {**issue, "scope_assignment": "EXACT_INVENTORY_SCOPE"}
        )

    for issue in unmatched_entries:
        authority = str(issue.get("authority_key") or "")
        candidates = scopes_by_authority.get(authority, [])
        if (
            len(candidates) == 1
            and candidates[0]["regime_code"] != UNRESOLVED_REGISTER
        ):
            regime = str(candidates[0]["regime_code"])
            configuration_by_scope[(authority, regime)].append(
                {**issue, "regime_code": regime, "scope_assignment": "UNAMBIGUOUS_AUTHORITY"}
            )
        else:
            if not candidates:
                assignment = "AUTHORITY_NOT_IN_COVERAGE"
            elif len(candidates) == 1:
                assignment = "REGISTER_REGIME_UNRESOLVED"
            else:
                assignment = "AMBIGUOUS_REGISTER_REGIME"
            unscoped_configuration_issues.append(
                {**issue, "scope_assignment": assignment}
            )
    for issues in configuration_by_scope.values():
        issues.sort(key=_issue_sort_key)
    unscoped_configuration_issues.sort(key=_issue_sort_key)
    automation_routing_complete = not unscoped_configuration_issues

    evidence_notes = {
        APPROVED_ROBOT_PAIR: (
            "Reviewed robot sources with parsers and approved SHA-256 identities cover both "
            "populations. This is not a new durable-capture receipt, public-release or "
            "freshness assertion."
        ),
        REVIEWED_CAPTURE_PAIR_NOT_APPROVED: (
            "Reviewed capture bindings cover both populations, but no complete approved robot "
            "pair is reconciled. Source/parser approval remains open."
        ),
        PARTIAL_DOCUMENT_EVIDENCE: (
            "Reconciled evidence does not form a complete approved robot or reviewed capture "
            "pair; it may be missing a population or split across inputs. Missing evidence is "
            "unresolved, not evidence of non-publication."
        ),
        INVENTORY_ONLY: (
            "Both populations are inventoried, but no reconciled approved robot or reviewed "
            "capture evidence covers them."
        ),
        INVENTORY_INCOMPLETE: (
            "The inventory ledger is incomplete; evidence inputs cannot silently repair it."
        ),
        EVIDENCE_CONFLICT_REQUIRES_REVIEW: (
            "Conflicting authority or population-role declarations require review; no "
            "evidence-complete state is inferred."
        ),
    }

    for scope_row in report["scopes"]:
        scope = (scope_row["authority_key"], scope_row["regime_code"])
        approved_complete = approved_populations[scope] == set(TARGET_POPULATIONS)
        capture_complete = capture_populations[scope] == set(TARGET_POPULATIONS)
        if conflicts_by_scope[scope]:
            evidence_status = EVIDENCE_CONFLICT_REQUIRES_REVIEW
        elif not scope_row["source_population_complete"]:
            evidence_status = INVENTORY_INCOMPLETE
        elif approved_complete:
            evidence_status = APPROVED_ROBOT_PAIR
        elif capture_complete:
            evidence_status = REVIEWED_CAPTURE_PAIR_NOT_APPROVED
        elif approved_populations[scope] or capture_populations[scope]:
            evidence_status = PARTIAL_DOCUMENT_EVIDENCE
        else:
            evidence_status = INVENTORY_ONLY
        documented = approved_populations[scope] | capture_populations[scope]
        configuration_issues = configuration_by_scope[scope]
        if conflicts_by_scope[scope]:
            automation_next_gate = NEXT_GATES[EVIDENCE_CONFLICT_REQUIRES_REVIEW]
        elif configuration_issues:
            automation_next_gate = RESOLVE_EVIDENCE_CONFIGURATION
        else:
            automation_next_gate = NEXT_GATES[evidence_status]
        scope_row.update(
            {
                "evidence_status": evidence_status,
                "next_gate": NEXT_GATES[evidence_status],
                "automation_next_gate": automation_next_gate,
                "automation_routing_complete": automation_routing_complete,
                "configuration_issue_count": len(configuration_issues),
                "configuration_issue_source_keys": sorted(
                    {
                        str(issue["source_key"])
                        for issue in configuration_issues
                        if issue.get("source_key")
                    }
                ),
                "configuration_issues": configuration_issues,
                "approved_robot_pair_complete": approved_complete,
                "approved_robot_populations": _ordered_populations(approved_populations[scope]),
                "approved_robot_source_keys": sorted(approved_sources[scope]),
                "reviewed_capture_pair_complete": capture_complete,
                "reviewed_capture_populations": _ordered_populations(capture_populations[scope]),
                "reviewed_capture_source_keys": sorted(capture_sources[scope]),
                "documented_populations": _ordered_populations(documented),
                "unreviewed_robot_source_keys": sorted(unreviewed_sources[scope]),
                "invalid_evidence_source_keys": sorted(invalid_sources[scope]),
                "evidence_conflict_source_keys": sorted(conflict_sources[scope]),
                "evidence_note": evidence_notes[evidence_status],
            }
        )

        if match and match["robot_source_key"] in approved_sources[scope]:
            scope_row["coverage_key_match"] = match
            scope_row["evidence_note"] += (
                " The frozen ascoli-piceno-listed input matches ascoli-piceno-listed-comprehensive"
                " for coverage only. Sector files are excluded."
            )
        if any(i["reason"] == "MIXED_SCOPE_REQUIRES_POPULATION_REVIEW" for i in configuration_issues):
            scope_row["evidence_note"] += (
                " Review the mixed table against the two source roles separately."
                " It contributes no population evidence."
            )

    state_counts = Counter(row["evidence_status"] for row in report["scopes"])
    ordered_state_counts = {state: state_counts[state] for state in EVIDENCE_STATES}
    unmatched_entries.sort(key=_issue_sort_key)
    role_conflicts.sort(key=_issue_sort_key)
    invalid_entries.sort(key=_issue_sort_key)
    unmatched_keys = sorted({str(row["source_key"]) for row in unmatched_entries})
    unreviewed_keys = sorted(
        {key for keys in unreviewed_sources.values() for key in keys}
    )
    approved_scope_count = ordered_state_counts[APPROVED_ROBOT_PAIR]
    scoped_configuration_issue_count = sum(
        len(issues) for issues in configuration_by_scope.values()
    )
    configuration_issue_count = (
        len(unmatched_entries) + len(role_conflicts) + len(invalid_entries)
    )
    if (
        scoped_configuration_issue_count + len(unscoped_configuration_issues)
        != configuration_issue_count
        or sum(row["configuration_issue_count"] for row in report["scopes"])
        != scoped_configuration_issue_count
    ):
        raise ValueError("Configuration issues were lost during scope assignment")
    report.update(
        {
            "evidence_input": "ROBOT_APPROVALS_AND_REVIEWED_CAPTURE_BINDINGS_V1",
            "evidence_state_counts": ordered_state_counts,
            "approved_robot_scope_count": approved_scope_count,
            "approved_robot_authority_count": len(
                {
                    row["authority_key"]
                    for row in report["scopes"]
                    if row["evidence_status"] == APPROVED_ROBOT_PAIR
                }
            ),
            "not_approved_robot_scope_count": report["register_scope_count"]
            - approved_scope_count,
            "configuration_issue_count": configuration_issue_count,
            "scoped_configuration_issue_count": scoped_configuration_issue_count,
            "unscoped_configuration_issue_count": len(unscoped_configuration_issues),
            "unscoped_configuration_issues": unscoped_configuration_issues,
            "automation_routing_complete": automation_routing_complete,
            "unmatched_source_key_count": len(unmatched_keys),
            "unmatched_source_keys": unmatched_keys,
            "unmatched_source_entries": unmatched_entries,
            "role_conflict_count": len(role_conflicts),
            "role_conflicts": role_conflicts,
            "invalid_evidence_entry_count": len(invalid_entries),
            "invalid_evidence_entries": invalid_entries,
            "unreviewed_robot_source_key_count": len(unreviewed_keys),
            "unreviewed_robot_source_keys": unreviewed_keys,
        }
    )
    return report


def build_coverage(
    verified_pages: list[dict[str, str]],
    source_series: list[dict[str, str]],
    *,
    robot_profiles: list[dict[str, Any]] | None = None,
    reviewed_capture_bindings: list[dict[str, Any]] | None = None,
    publication_sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if (robot_profiles is None) != (reviewed_capture_bindings is None):
        raise ValueError(
            "robot_profiles and reviewed_capture_bindings must be supplied together"
        )
    if publication_sources is not None and robot_profiles is None:
        raise ValueError("Publication reconciliation requires both evidence inputs")
    verified_authorities = {row["authority_key"] for row in verified_pages}
    by_authority_regime: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)

    for row in source_series:
        scope = row["population_scope"]
        if scope not in ALLOWED_SCOPES:
            raise ValueError(
                f"Unsupported population_scope {scope!r} for {row['source_series_key']}"
            )
        if row["authority_key"] not in verified_authorities:
            raise ValueError(
                f"Source series {row['source_series_key']} belongs to an authority without a verified primary page"
            )
        by_authority_regime[(row["authority_key"], row["regime_code"])].append(row)

    scopes: dict[str, list[str]] = defaultdict(list)
    for authority, regime in by_authority_regime:
        scopes[authority].append(regime)
    for authority in verified_authorities:
        if authority not in scopes:
            scopes[authority] = [UNRESOLVED_REGISTER]

    rows: list[dict[str, Any]] = []
    scope_summaries: list[dict[str, Any]] = []

    for authority in sorted(scopes):
        for regime in sorted(set(scopes[authority])):
            series = by_authority_regime.get((authority, regime), [])
            statuses: dict[str, str] = {}
            for target in TARGET_POPULATIONS:
                combined = sorted(
                    row["source_series_key"]
                    for row in series
                    if row["population_scope"] == "listed_and_applicant"
                )
                direct = sorted(
                    row["source_series_key"]
                    for row in series
                    if row["population_scope"] == target
                )
                if combined:
                    status = "COVERED_COMBINED_SERIES"
                    covering = combined
                    note = "A combined source series explicitly covers both logical populations."
                elif direct:
                    status = "COVERED_SEPARATE_SERIES"
                    covering = direct
                    note = f"A source series explicitly covers the {target} population."
                else:
                    status = "UNRESOLVED_REQUIRES_REVIEW"
                    covering = []
                    if regime == UNRESOLVED_REGISTER:
                        note = (
                            "Primary White List page is verified, but source-series/register discovery "
                            "has not yet accounted for this logical population."
                        )
                    else:
                        note = (
                            f"No {target} source series is yet inventoried for this register/regime. "
                            "Absence from the registry is not evidence that the population is not published."
                        )
                statuses[target] = status
                rows.append(
                    {
                        "authority_key": authority,
                        "regime_code": regime,
                        "population_target": target,
                        "coverage_status": status,
                        "covering_series_keys": covering,
                        "note": note,
                    }
                )

            complete = all(statuses[target].startswith("COVERED_") for target in TARGET_POPULATIONS)
            scope_summaries.append(
                {
                    "authority_key": authority,
                    "regime_code": regime,
                    "listed_status": statuses["listed"],
                    "applicant_status": statuses["applicant"],
                    "source_population_complete": complete,
                }
            )

    complete_scopes = sum(bool(row["source_population_complete"]) for row in scope_summaries)
    report = {
        "required_populations": list(TARGET_POPULATIONS),
        "verified_authority_count": len(verified_authorities),
        "register_scope_count": len(scope_summaries),
        "complete_register_scope_count": complete_scopes,
        "incomplete_register_scope_count": len(scope_summaries) - complete_scopes,
        "rows": rows,
        "scopes": scope_summaries,
    }
    if robot_profiles is not None and reviewed_capture_bindings is not None:
        return _add_evidence_coverage(
            report,
            source_series,
            robot_profiles,
            reviewed_capture_bindings,
            publication_sources,
        )
    return report


def _write_csv(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "authority_key",
        "regime_code",
        "population_target",
        "coverage_status",
        "covering_series_keys",
        "note",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in report["rows"]:
            value = dict(row)
            value["covering_series_keys"] = ";".join(value["covering_series_keys"])
            writer.writerow(value)


def _scope_csv_rows(report: dict[str, Any]) -> list[dict[str, str]]:
    if "evidence_state_counts" not in report:
        raise ValueError("Scope evidence CSV requires robot and capture-binding inputs")
    rows = []
    for scope in report["scopes"]:
        row = {}
        for field in SCOPE_CSV_FIELDS:
            value = scope[field]
            if isinstance(value, bool):
                row[field] = "true" if value else "false"
            elif isinstance(value, list):
                row[field] = ";".join(str(item) for item in value)
            else:
                row[field] = str(value)
        rows.append(row)
    return rows


def _write_scope_csv(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SCOPE_CSV_FIELDS)
        writer.writeheader()
        writer.writerows(_scope_csv_rows(report))


def _payload_entries(payload: Any, key: str) -> list[dict[str, Any]]:
    entries = payload.get(key) if isinstance(payload, dict) else payload
    if not isinstance(entries, list) or not all(isinstance(row, dict) for row in entries):
        raise ValueError(f"Expected a list of objects in {key}")
    return entries


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Build the mandatory listed/applicant source-population coverage ledger. "
            "A register scope is inventory-complete only when both populations are accounted for. "
            "Optional robot/capture inputs add a separate evidence-aware status."
        )
    )
    parser.add_argument(
        "--verified-pages",
        type=Path,
        default=Path("data/source_registry/verified_primary_pages.csv"),
    )
    parser.add_argument(
        "--source-series",
        type=Path,
        default=Path("data/source_registry/source_series_inventory.csv"),
    )
    parser.add_argument("--robot-profiles", type=Path)
    parser.add_argument("--reviewed-capture-bindings", type=Path)
    parser.add_argument("--publication-config", type=Path,
                        help="Require the exact approved publication descriptor for the Ascoli key match")
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--output-csv", type=Path)
    parser.add_argument("--output-scope-csv", type=Path)
    args = parser.parse_args()

    if bool(args.robot_profiles) != bool(args.reviewed_capture_bindings):
        parser.error("--robot-profiles and --reviewed-capture-bindings must be used together")
    if args.output_scope_csv and not args.robot_profiles:
        parser.error("--output-scope-csv requires both evidence inputs")

    if args.publication_config and not args.robot_profiles:
        parser.error("--publication-config requires both evidence inputs")
    robot_profiles = None
    reviewed_capture_bindings = None
    if args.robot_profiles and args.reviewed_capture_bindings:
        robot_profiles = _payload_entries(_read_json(args.robot_profiles), "robots")
        reviewed_capture_bindings = _payload_entries(
            _read_json(args.reviewed_capture_bindings), "bindings"
        )

    report = build_coverage(
        _read_csv(args.verified_pages),
        _read_csv(args.source_series),
        robot_profiles=robot_profiles,
        reviewed_capture_bindings=reviewed_capture_bindings,
        publication_sources=(_payload_entries(_read_json(args.publication_config), "sources")
                             if args.publication_config else None),
    )
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if args.output_csv:
        _write_csv(args.output_csv, report)
    if args.output_scope_csv:
        _write_scope_csv(args.output_scope_csv, report)
    print(json.dumps({k: v for k, v in report.items() if k.endswith("count")}, indent=2))


if __name__ == "__main__":
    main()
