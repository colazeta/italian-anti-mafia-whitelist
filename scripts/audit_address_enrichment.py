"""Count Istat geography candidates on the selected archive, without row output."""
import argparse
from collections import Counter
import csv
import io
from hashlib import sha256
import json
from pathlib import Path

from white_list_archive.geocoding.municipality_candidates import OfficeMatcher, RULESET
from white_list_archive.geocoding.province_holdout import compare, MARKER
from white_list_archive.publishing.public_snapshot import validate_manifest, verify

SELECTOR = Path(__file__).resolve().parents[1] / "data/publication/public_snapshot.json"


PISTOIA = SELECTOR.parents[1] / "validation/pistoia/address-review-2026-09-09.csv"
PISTOIA_DIGEST = "39e8e6cda6480804529332f07a842de0076c4de2757b3855633c3db1a14129cb"


def reviewed_towns(matcher: OfficeMatcher, path=PISTOIA):
    """Compare only municipality names in the five independently reviewed cases."""
    body = path.read_bytes()
    if sha256(body).hexdigest() != PISTOIA_DIGEST:
        raise ValueError("Changed Pistoia reference")
    rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig")), strict=True))
    if len(rows) != 5 or any(row["review_verdict"] != "correct" for row in rows):
        raise ValueError("Unexpected reviewed population")
    totals = {"original": 0, "masked": 0}
    for row in rows:
        # The penultimate field of this exact, reviewed format holds the town.
        expected = row["provider_normalised_address"].split(",")[-2].strip().casefold()
        original = row["source_address"].upper()
        for key, text in (("original", original), ("masked", MARKER.sub(" ", original))):
            territory = matcher.match(text).territory
            if territory and territory.municipality.display_name.casefold() == expected:
                totals[key] += 1
    return dict(reference_sha256=PISTOIA_DIGEST, reviewed=len(rows), town_agreement=totals)


def audit(registry: Path, matcher: OfficeMatcher, selector: Path = SELECTOR, *, validate=False):
    selection = json.loads(selector.read_bytes())
    validate_manifest(selection)
    raw = registry.read_bytes()
    item = selection["files"]["registry.csv"]
    verify(raw, item, "registry.csv")
    records = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    if not records.fieldnames or records.fieldnames.count("registered_office") != 1:
        raise ValueError("Missing or repeated office column")
    grouped = Counter(row["registered_office"] for row in records)
    baseline, outcomes, transition = Counter(), Counter(), Counter()
    municipalities, regions = set(), set()
    marker_count = 0
    changed_road_types = Counter()
    for address, count in grouped.items():
        previous = matcher.baseline.split(address)
        candidate = matcher.match(address)
        baseline[previous.status] += count
        outcomes[candidate.status] += count
        if candidate.territory:
            municipalities.add(candidate.territory.municipality.municipality_code)
            regions.add(candidate.territory.region_code)
        marker_count += count * candidate.marker_removed
        before = previous.status in {"exact", "missing_street_after_municipality"}
        after = candidate.territory is not None
        if before and after:
            changed = previous.split and (
                previous.split.municipality != candidate.territory.municipality)
            key = "changed_municipality" if changed else "retained"
            if changed and previous.split.municipality.display_name in {"Viale", "Contrada"}:
                changed_road_types[previous.split.municipality.display_name] += count
        else:
            key = "new" if after else "withheld" if before else "unresolved_both"
        transition[key] += count
    report = {
        "release_tag": selection["release_tag"], "registry_sha256": item["sha256"],
        "istat_version": matcher.version, "istat_sha256": matcher.sha256,
        "ruleset": RULESET, "unit": "registered_office_per_archive_observation",
        "observations": grouped.total(), "baseline": dict(baseline),
        "outcomes": dict(outcomes), "transition": dict(transition),
        "candidate_observations": outcomes["prefix"] + outcomes["suffix"] + outcomes["municipality_only"],
        "candidate_municipalities": len(municipalities), "candidate_regions": len(regions),
        "civic_markers_removed": marker_count,
        "changed_road_type_collisions": dict(changed_road_types),
    }
    if validate:
        report["province_holdout"] = compare(grouped.elements(), matcher, restore=True)
        report["pistoia_review"] = reviewed_towns(matcher)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--istat-csv", required=True, type=Path)
    parser.add_argument("--istat-manifest", required=True, type=Path)
    parser.add_argument("--validate", action="store_true",
                        help="Also mask and restore province markers and check five reviewed Pistoia towns")
    args = parser.parse_args()
    reference = OfficeMatcher(args.istat_csv, args.istat_manifest)
    print(json.dumps(audit(args.registry, reference, validate=args.validate), indent=2, sort_keys=True))
