"""Measure one selector transition against the five files actually served by Pages.

The ordered release-tag pair identifies the result. Rechecking the same transition
is not another publication. The previous selector is a comparison baseline, not
proof that a previous deployment succeeded.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
import json
from pathlib import Path
import re

from . import public_snapshot
from .public_history import aggregate_registry, scope

ALIASES = Path(__file__).resolve().parents[3] / "data/source_registry/national_index_authority_aliases.csv"


def _key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,119}", value):
        raise ValueError("Invalid public scope key")
    return value


def _editions(body):
    # Reuse the history contract: validate rows/denominators and fingerprint the
    # multiset of substantive fields, excluding order, locators and provenance.
    editions = aggregate_registry(json.loads(body))["editions"]
    sources = {_key(row["source_key"]): row for row in editions}
    if not sources or len(sources) != len(editions):
        raise ValueError("A selection requires one edition per source")
    return sources


def _directory(body, sources):
    with ALIASES.open(encoding="utf-8", newline="") as stream:
        aliases = {r["national_index_key"]: r["catalog_authority_key"] for r in csv.DictReader(stream)}
    data = json.loads(body)
    meta = data["meta"]
    roster, mapped, published = set(), set(), set()
    for row in data["prefectures"]:
        name = _key(row["authority_key"])
        key = _key(aliases.get(name, name))
        if key in roster or type(row["mapped"]) is not bool or type(row["published"]) is not bool:
            raise ValueError("Invalid or duplicate territorial identity")
        roster.add(key)
        if row["mapped"]:
            mapped.add(key)
        if row["published"]:
            published.add(key)
    if (len(roster) != meta["authority_count"] or len(mapped) != meta["mapped_count"]
            or len(published) != meta["published_count"] or not published <= mapped
            or published != {s["authority_key"] for s in sources.values()}):
        raise ValueError("Directory and registry denominators disagree")
    counts = dict(authorities=len(roster), mapped=len(mapped), published=len(published),
                  registers=len({s["register_key"] for s in sources.values()}),
                  sources=len(sources), source_presences=sum(s["total"] for s in sources.values()))
    return counts, roster, mapped, published


def _delta(old, new):
    changes, regressions = {}, []
    for key in sorted(old.keys() | new.keys()):
        a, b = old.get(key), new.get(key)
        item = a or b
        start, end = a and a["reference_date"], b and b["reference_date"]
        days = (date.fromisoformat(end) - date.fromisoformat(start)).days if start and end else None
        if not b:
            kind = "source_lost"
        elif not a:
            kind = "source_added"
        elif scope(a) != scope(b):
            kind = "scope_changed"
        elif start and (not end or end < start):
            kind = "date_regressed"
        elif a["data_fingerprint"] != b["data_fingerprint"]:
            kind = "observations_updated"
        elif days and days > 0 and a["document_sha256"] != b["document_sha256"]:
            kind = "newer_edition_same_observations"
        else:
            continue
        if kind in {"source_lost", "scope_changed", "date_regressed"}:
            regressions.append(key)
        changes[key] = dict(kind=kind, authority_key=_key(item["authority_key"]),
                            before_date=start, after_date=end, reference_days_advanced=days,
                            before_count=a["total"] if a else 0, after_count=b["total"] if b else 0)
    return changes, regressions


def verified_outcome(previous, selected, base_url=public_snapshot.PAGES_URL):
    public_snapshot.validate_manifest(previous)
    live = {}
    receipt = public_snapshot.verify_live(selected, base_url, verified_json=live)
    if receipt["live_files_verified"] != selected["files"]:
        raise ValueError("Incomplete live verification")
    if previous["release_tag"] == selected["release_tag"] and previous != selected:
        raise ValueError("Conflicting manifests for one release tag")

    def unchanged(name):
        return previous["files"][name] == selected["files"][name]

    new = _editions(live.pop("registry.json"))
    old = new if unchanged("registry.json") else _editions(public_snapshot.release_asset(previous, "registry.json"))
    directory = live.pop("prefectures.json")
    before, universe, mapped, published = _directory(
        directory if unchanged("prefectures.json") else public_snapshot.release_asset(previous, "prefectures.json"), old)
    after, current, now_mapped, now_published = _directory(directory, new)
    changes, regressions = _delta(old, new)
    if regressions or universe != current or mapped - now_mapped or published - now_published:
        state = "regression"
    elif changes:
        state = "registry_updated"
    elif now_mapped - mapped:
        state = "directory_only"
    else:
        state = "no_publication_delta"
    return dict(**receipt, previous_release_tag=previous["release_tag"], state=state,
                registry_publication=state == "registry_updated", before=before, after=after,
                mapped_added=sorted(now_mapped - mapped), mapped_lost=sorted(mapped - now_mapped),
                published_added=sorted(now_published - published), published_lost=sorted(published - now_published),
                roster_changed=universe != current, source_changes=changes, source_regressions=regressions)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--base-url", default=public_snapshot.PAGES_URL)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = verified_outcome(json.loads(args.previous.read_bytes()), json.loads(args.manifest.read_bytes()), args.base_url)
    message = json.dumps(result, sort_keys=True)
    if args.output:
        args.output.write_text(message + "\n", encoding="utf-8")
    print(message)
    if result["state"] == "regression":
        raise SystemExit("Verified public selection regressed")


if __name__ == "__main__":
    main()
