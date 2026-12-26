"""Aggregate census of source scopes, national presences and selected archive fields."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from white_list_archive.acquisition.source_population_coverage import build_coverage
from white_list_archive.publishing import presences, public_contract, public_snapshot


def index(rows, *keys):
    result = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        if not all(key) or key in result:
            raise ValueError(f"Missing or duplicate census key for {keys}")
        result[key] = row
    return result


def validated_series(registry, inventory):
    """Count only explicit bindings with a validated, compatible semantic profile."""
    families = index(registry("parser_families"), "parser_family_code")
    profiles = index(registry("semantic_profiles"), "semantic_profile_code")
    bound = set()
    for binding in registry("parser_bindings"):
        if binding["binding_status"] != "validated_current":
            continue
        key = binding["source_series_key"]
        family = families[binding["parser_family_code"],]
        profile = profiles[family["semantic_profile_code"],]
        if (
            (key,) not in inventory
            or not family["record_contract_code"]
            or family["record_contract_code"] != profile["record_contract_code"]
            or any(
                r["validation_status"] != "validated_current" for r in (family, profile)
            )
        ):
            raise ValueError("Invalid explicit semantic binding")
        bound.add(key)
    return bound


def has_text(value):
    if isinstance(value, list):
        return any(has_text(v) for v in value)
    return isinstance(value, str) and bool(value.strip())


def flags(row):
    fields = row.get("source_fields", {})
    result = {
        k: has_text(row.get(k))
        for k in (
            "name",
            "registered_office",
            "secondary_office",
            "identifier_field_raw",
            "requested_activities_raw",
            "requested_activities",
            "source_status",
            "outcome_raw",
            "observed_listing_date",
            "decision_date",
            "registration_date",
            "observed_expiry_date",
            "record_locator",
            "capture_sha256",
            "parser_name",
            "parser_version",
        )
    }
    result["identifiers"] = any(
        has_text(v.get("raw_value") if isinstance(v, dict) else v)
        for v in row.get("identifiers", [])
    )
    result["application_date"] = has_text(row.get("application_date")) or has_text(
        row.get("application_dates")
    )
    result["sections"] = has_text(fields.get("sections"))
    result["physical_locator"] = has_text(fields.get("physical_locator")) or has_text(
        fields.get("physical_locators")
    )
    result["date_conflict"] = has_text(fields.get("date_conflict_fields"))
    return result


def archive_counts(registry, sources):
    public_contract.validate_registry(registry)
    counts = defaultdict(Counter)
    expected = index(sources, "source_key", "reference_date")
    actual = Counter()
    for row in registry["records"]:
        key = row["source_key"], row["reference_date"]
        if key not in expected or any(
            row[k] != expected[key][k]
            for k in ("authority_key", "register_key", "population_scope")
        ):
            raise ValueError("Historical row outside selected scope")
        actual[key] += 1
        counts[key].update(flags(row))
    if actual != {k: s["expected_source_rows"] for k, s in expected.items()}:
        raise ValueError("Archive denominators do not reconcile")
    return counts


def census(data=Path("data"), raw=None):
    directory = data / "source_registry"
    publication = data / "publication"

    def read(name):
        with (directory / (name + ".csv")).open(
            encoding="utf-8-sig", newline=""
        ) as stream:
            return list(csv.DictReader(stream))

    authorities = index(read("territorial_authorities"), "authority_key")
    if len(authorities) != 106:
        raise ValueError("Review change to national universe")
    inventory = index(read("source_series_inventory"), "source_series_key")
    bound = validated_series(read, inventory)
    sources = json.loads((publication / "multi_prefecture_pilot.json").read_bytes())[
        "sources"
    ]
    manifest = json.loads((publication / "public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(manifest)
    if raw is not None:
        public_snapshot.verify(raw, manifest["files"]["registry.json"], "registry.json")
    national = json.loads(presences.exports(publication)["presenze.json"])
    measured = archive_counts(json.loads(raw), sources) if raw is not None else {}
    coverage = build_coverage(
        read("verified_primary_pages"),
        list(inventory.values()),
        robot_profiles=json.loads((directory / "prefecture_robots.json").read_bytes())[
            "robots"
        ],
        reviewed_capture_bindings=json.loads(
            (directory / "reviewed_capture_bindings.json").read_bytes()
        )["bindings"],
        publication_sources=sources,
    )
    keys = "authority_key", "regime_code"
    scopes = index(coverage["scopes"], *keys)
    pending = index(read("pending_source_reviews"), *keys)
    if scopes.keys() & pending.keys():
        raise ValueError("Review pending scope already in inventory")
    by_authority = {
        a: {"authority_key": a, "scopes": [], "national": [], "archive": []}
        for (a,) in sorted(authorities)
    }
    grouped = defaultdict(list)
    for (key,), row in inventory.items():
        grouped[row["authority_key"], row["regime_code"]].append(key)
    for a, regime in sorted(scopes.keys() | pending.keys()):
        info = scopes.get((a, regime))
        series = sorted(grouped[a, regime])
        by_authority[a]["scopes"].append(
            {
                "regime": regime,
                "series": series,
                "explicitly_bound": sorted(bound.intersection(series)),
                "listed": info["listed_status"]
                if info
                else "UNRESOLVED_REQUIRES_REVIEW",
                "applicant": info["applicant_status"]
                if info
                else "UNRESOLVED_REQUIRES_REVIEW",
                "evidence": info["evidence_status"] if info else "PENDING_REVIEW",
                "complete": bool(info and info["source_population_complete"]),
                "gate": info["automation_next_gate"] if info else None,
            }
        )
    for row in national["series"]:
        projection = {
            k: row[k]
            for k in (
                "source_key",
                "register_key",
                "population_scope",
                "reference_date",
                "date_basis",
                "presences",
            )
        }
        projection["coverage"] = row.get("coverage", "national")
        by_authority[row["authority_key"]]["national"].append(projection)
    for row in sources:
        key = row["source_key"], row["reference_date"]
        by_authority[row["authority_key"]]["archive"].append(
            {
                "source_key": key[0],
                "reference_date": key[1],
                "register_key": row["register_key"],
                "population_scope": row["population_scope"],
                "expected_rows": row["expected_source_rows"],
                "fields": measured.get(key),
            }
        )
    totals = Counter()
    for item in by_authority.values():
        if not item["scopes"]:
            raise ValueError("Unaccounted authority")
        kinds = {r["coverage"] for r in item["national"]}
        item["coverage"] = "+".join(sorted(kinds)) or "not_observed"
        item["presences"] = (
            sum(r["presences"] for r in item["national"]) if kinds else None
        )
        item["archive_rows"] = (
            sum(s["expected_rows"] for s in item["archive"])
            if item["archive"]
            else None
        )
        fields = Counter()
        for edition in item["archive"]:
            if edition["fields"] is not None:
                fields.update(edition["fields"])
        item["archive_fields"] = fields if fields else None
        totals.update(fields)
    rows = list(by_authority.values())
    summary = {
        "authorities": len(rows),
        "scopes": len(scopes) + len(pending),
        "complete_scopes": coverage["complete_register_scope_count"],
        "inventory_series": len(inventory),
        "mapped_authorities": coverage["verified_authority_count"],
        "explicitly_bound_series": len(bound),
        "evidence": Counter(s["evidence"] for a in rows for s in a["scopes"]),
        "automation_routing_complete": coverage["automation_routing_complete"],
        "national_coverage": Counter(a["coverage"] for a in rows),
        "missing_national": [a["authority_key"] for a in rows if not a["national"]],
        "national_presences": national["total"],
        "national_series": len(national["series"]),
        "archive_tag": manifest["release_tag"],
        "archive_sha256": manifest["files"]["registry.json"]["sha256"],
        "archive_authorities": sum(bool(a["archive"]) for a in rows),
        "archive_expected": sum(s["expected_source_rows"] for s in sources),
        "archive_fields": totals if raw is not None else None,
    }
    return {"schema_version": 1, "summary": summary, "authorities": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry", type=Path, help="Verified selected historical registry.json"
    )
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    report = census(raw=args.registry.read_bytes() if args.registry else None)
    print(
        json.dumps(
            report["summary"] if args.summary else report, indent=2, sort_keys=True
        )
    )


if __name__ == "__main__":
    main()
