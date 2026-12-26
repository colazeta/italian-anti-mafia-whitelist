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

from white_list_archive.publishing import public_snapshot
from white_list_archive.publishing.public_history import aggregate_registry, scope

ALIASES = Path(__file__).resolve().parents[1] / "data/source_registry/national_index_authority_aliases.csv"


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


def release_asset(manifest: dict, name: str) -> bytes:
    """Read one pinned public derivative, verifying its decoded length and hash."""
    import io
    import gzip
    public_snapshot.validate_manifest(manifest)
    item = manifest["files"][name]
    url = f"https://github.com/{public_snapshot.REPOSITORY}/releases/download/{manifest['release_tag']}/{name}.gz"
    compressed = public_snapshot.download(url, item["bytes"] + 65536)
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as handle:
        body = handle.read(item["bytes"] + 1)
    public_snapshot.verify(body, item, name)
    return body


def compare(previous, selected, root):
    """Compare the exact restored files before upload. This grants no delivery credit."""
    public_snapshot.validate_manifest(previous)
    public_snapshot.validate_manifest(selected)
    bodies = {}
    for name, spec in selected["files"].items():
        body = (root / name).read_bytes()
        public_snapshot.verify(body, spec, name)
        if name in {"registry.json", "prefectures.json"}:
            bodies[name] = body
    if previous["release_tag"] == selected["release_tag"] and previous != selected:
        raise ValueError("Conflicting manifests for one release tag")

    def unchanged(name):
        return previous["files"][name] == selected["files"][name]

    new = _editions(bodies.pop("registry.json"))
    old = new if unchanged("registry.json") else _editions(release_asset(previous, "registry.json"))
    directory = bodies.pop("prefectures.json")
    before, universe, mapped, published = _directory(
        directory if unchanged("prefectures.json") else release_asset(previous, "prefectures.json"), old)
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
    return dict(compared_selector=selected, previous_release_tag=previous["release_tag"], state=state,
                before=before, after=after,
                mapped_added=sorted(now_mapped - mapped), mapped_lost=sorted(mapped - now_mapped),
                published_added=sorted(now_published - published), published_lost=sorted(published - now_published),
                roster_changed=universe != current, source_changes=changes, source_regressions=regressions)


def confirm(comparison, selected, base_url=public_snapshot.PAGES_URL):
    """Only the deployed matching selector can confirm the pre-upload result."""
    if comparison["compared_selector"] != selected:
        raise ValueError("Mismatched pre-deploy comparison")
    receipt = public_snapshot.verify_live(selected, base_url)
    if (receipt.get("release_tag") != selected["release_tag"]
            or receipt.get("live_files_verified") != selected["files"]):
        raise ValueError("Incomplete live verification")
    result = {k: v for k, v in comparison.items() if k != "compared_selector"}
    return {**result, **receipt, "registry_publication": result["state"] == "registry_updated"}


def selector_check(pr, base_sha, previous, selected, directory):
    """Rebuild a protected two-file proposal on the actual PR base before merge."""
    import subprocess
    import tempfile
    from white_list_archive.publishing import publication_handoff as handoff

    head, base = pr["head"], pr["base"]
    if (pr["draft"] or any(side["repo"]["full_name"] != public_snapshot.REPOSITORY for side in (base, head))
            or base["ref"] != "main" or base["sha"] != base_sha
            or not all(re.fullmatch("[a-f0-9]{40}", x) for x in (head["sha"], base_sha))
            or not re.fullmatch("release/select-validated-[a-f0-9]{24}", head["ref"])):
        raise ValueError("Invalid selector PR source")
    changes = subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", base_sha, "HEAD", "--"], text=True).splitlines()
    if set(changes) != set(handoff.PROPOSAL_PATHS):
        raise ValueError("Unexpected selector PR files")
    monitoring = json.loads(subprocess.check_output(["git", "show", base_sha + ":" + handoff.MONITORING]))
    config = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())
    intent_path = Path(handoff.INTENT)
    intent = json.loads(intent_path.read_bytes()) if intent_path.exists() else None
    if intent and not Path(intent["review_document"]).is_file():
        raise ValueError("Missing review document")
    raw = handoff.verify_candidate_files(selected, directory)
    # Always replay the finite intent against the previous selector, not
    # against the new selector already present in the proposed merge tree.
    with tempfile.TemporaryDirectory() as tmp:
        baseline = Path(tmp)
        public_snapshot.restore(previous, baseline)
        receipt, files = handoff.prepare_proposal(
            selected_manifest=previous, candidate_manifest=selected,
            selected_bytes=(baseline / "registry.json").read_bytes(), candidate_bytes=raw,
            config=config, monitoring=monitoring, intent=intent)
        receipt, files = handoff._directory_proposal(
            Path.cwd(), receipt, previous, selected, baseline, directory, monitoring, raw) or (receipt, files)
    if (receipt["state"] != "selector_proposal_ready" or receipt["branch"] != head["ref"]
            or set(files) != set(handoff.PROPOSAL_PATHS)
            or any(Path(path).is_symlink() or Path(path).read_bytes() != body.encode("utf-8")
                   for path, body in files.items())):
        raise ValueError("Selector differs from the protected proposal")
    return dict(selector_pr_verified=head["sha"], base=base_sha, release_tag=selected["release_tag"],
                proposal_identity=receipt["proposal_identity"], publications=0, approval_granted=False)


def main(argv=None):
    import os
    import tempfile
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--previous", type=Path)
    mode.add_argument("--confirm-prepared", action="store_true")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--base-url", default=public_snapshot.PAGES_URL)
    parser.add_argument("--prepare-from", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    selected = json.loads(args.manifest.read_bytes())
    if args.confirm_prepared:
        if args.prepare_from:
            parser.error("Cannot combine preparation and confirmation")
        result = confirm(json.loads(os.environ["PREPARED_COMPARISON"]), selected, args.base_url)
    else:
        previous = json.loads(args.previous.read_bytes())
        if args.prepare_from:
            if os.environ.get("CHECK_SELECTOR_PR") == "true":
                event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
                proof = selector_check(event["pull_request"], os.environ["PREVIOUS_REVISION"],
                                       previous, selected, args.prepare_from)
                print(json.dumps(proof, sort_keys=True))
            comparison = compare(previous, selected, args.prepare_from)
            if comparison["state"] == "regression":
                raise SystemExit("Public selection regressed before upload")
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
                output.write("comparison=" + json.dumps(comparison, sort_keys=True) + "\n")
            return
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            public_snapshot.restore(selected, root)
            result = confirm(compare(previous, selected, root), selected, args.base_url)
    message = json.dumps(result, sort_keys=True)
    if args.output:
        args.output.write_text(message + "\n", encoding="utf-8")
    print(message)
    if result["state"] == "regression":
        raise SystemExit("Verified public selection regressed")


if __name__ == "__main__":
    main()
