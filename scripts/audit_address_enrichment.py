"""Count Istat geography candidates on the selected archive, without row output."""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path

from white_list_archive.geocoding.municipality_candidates import OfficeMatcher, RULESET
from white_list_archive.publishing.public_snapshot import validate_manifest, verify

SELECTOR = Path(__file__).resolve().parents[1] / "data/publication/public_snapshot.json"


def audit(registry: Path, matcher: OfficeMatcher, selector: Path = SELECTOR):
    selection = json.loads(selector.read_bytes())
    validate_manifest(selection)
    raw = registry.read_bytes()
    item = selection["files"]["registry.csv"]
    verify(raw, item, "registry.csv")
    records = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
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
    return {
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--istat-csv", required=True, type=Path)
    parser.add_argument("--istat-manifest", required=True, type=Path)
    args = parser.parse_args()
    reference = OfficeMatcher(args.istat_csv, args.istat_manifest)
    print(json.dumps(audit(args.registry, reference), indent=2, sort_keys=True))
