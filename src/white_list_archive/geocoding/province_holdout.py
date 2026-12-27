"""Offline agreement check with an explicit province marker withheld from both matchers."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re

from .italian_address import _token_spans
from .municipality_candidates import OfficeMatcher, RULESET
from ..publishing.public_snapshot import validate_manifest, verify

SELECTOR = Path(__file__).resolve().parents[3] / "data/publication/public_snapshot.json"
MARKER = re.compile(r"\(\s*([A-Z]{2})\s*\)")


def _empty():
    return dict(eligible=0, baseline_matched=0, baseline_agree=0,
                candidate_matched=0, candidate_agree=0,
                both_matched=0, both_baseline_agree=0, both_candidate_agree=0)


def compare(addresses, matcher: OfficeMatcher, *, restore=False) -> dict:
    """Compare the same masked text. Retain duplicates only in the observation view."""
    plates = {t.municipality.province_plate for t in matcher.units.values()}
    distinct, observations = _empty(), _empty()
    restored = dict(withheld=0, agrees=0, conflicts=0)
    counts = Counter(" ".join(a.upper().split()) for a in addresses)
    for address, frequency in counts.items():
        marks = list(MARKER.finditer(address))
        if len(marks) != 1 or marks[0][1] not in plates:
            continue
        marker = marks[0]
        expected = marker[1]
        hidden = address[:marker.start()] + " " + address[marker.end():]
        old = matcher.baseline.split(hidden)
        new = matcher.match(hidden)
        before = old.split.municipality.province_plate if old.split else None
        if old.status == "missing_street_after_municipality":
            # The frozen splitter records a unique town without returning
            # its value when there is no street. Credit this baseline match.
            tokens = tuple(token for token, _, _ in _token_spans(hidden))
            choices = matcher.names.get(tokens, {})
            if len(choices) != 1:
                raise ValueError("Inconsistent municipality-only baseline")
            before = next(iter(choices.values())).municipality.province_plate
        after = new.territory.municipality.province_plate if new.territory else None
        # Score the masked proposal before restoring the marker. Never change
        # the denominator, discard a disagreement or promote a suggested town.
        if restore and after is not None and after != expected:
            original = matcher.match(address).territory
            action = ("withheld" if original is None else
                      "agrees" if original.municipality.province_plate == expected else "conflicts")
            restored[action] += frequency
        for totals, weight in ((distinct, 1), (observations, frequency)):
            totals["eligible"] += weight
            for key, value in (("baseline", before), ("candidate", after)):
                if value is not None:
                    totals[key + "_matched"] += weight
                    totals[key + "_agree"] += weight * (expected == value)
            if before is not None and after is not None:
                totals["both_matched"] += weight
                totals["both_baseline_agree"] += weight * (expected == before)
                totals["both_candidate_agree"] += weight * (expected == after)
    result = dict(observations=observations, distinct_normalised_strings=distinct)
    if restore:
        result["restored_disagreements_by_observation"] = restored
    return result


def audit(registry: Path, matcher: OfficeMatcher, selector: Path = SELECTOR):
    selected = json.loads(selector.read_bytes())
    validate_manifest(selected)
    pin = selected["files"]["registry.csv"]
    body = registry.read_bytes()
    verify(body, pin, "registry.csv")
    records = csv.DictReader(io.StringIO(body.decode("utf-8-sig")), strict=True)
    if not records.fieldnames or records.fieldnames.count("registered_office") != 1:
        raise ValueError("Missing or repeated office column")
    return dict(release_tag=selected["release_tag"], registry_sha256=pin["sha256"],
                istat_version=matcher.version, istat_sha256=matcher.sha256, ruleset=RULESET,
                **compare((row["registered_office"] for row in records), matcher))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--istat-csv", type=Path, required=True)
    parser.add_argument("--istat-manifest", type=Path, required=True)
    args = parser.parse_args()
    reference = OfficeMatcher(args.istat_csv, args.istat_manifest)
    print(json.dumps(audit(args.registry, reference), indent=2, sort_keys=True))
