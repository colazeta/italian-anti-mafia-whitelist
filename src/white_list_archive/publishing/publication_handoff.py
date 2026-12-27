"""Prepare a reviewed selector proposal; never approve, merge or deploy it.

Runs inside the existing main-only candidate preserver. Its existing contents
permission may write one deterministic branch, while the authorised orchestrator
opens/reviews its PR and the sole Public retro portal remains the publisher.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from white_list_archive.acquisition.published_monitoring import synchronise
from .public_contract import validate_registry
from .public_snapshot import FILES, restore, validate_manifest, verify

SELECTOR = "data/publication/public_snapshot.json"
MONITORING = "data/monitoring/national_coverage.json"
INTENT = "data/publication/incremental_release_intent.json"
PROPOSAL_PATHS = (SELECTOR, MONITORING)
APPROVAL_PATHS = (
    "src/white_list_archive/publishing", "src/white_list_archive/parsers",
    "src/white_list_archive/acquisition/archive_delivery.py",
    "src/white_list_archive/acquisition/reuse_profile.py",
    "src/white_list_archive/acquisition/reuse_evidence.py",
    "src/white_list_archive/acquisition/reuse_decision.py",
    "src/white_list_archive/acquisition/reuse_sheet.py",
    "src/white_list_archive/acquisition/archive_selection.py",
    "src/white_list_archive/acquisition/archive_commit.py",
    "src/white_list_archive/acquisition/replay_queue.py",
    "src/white_list_archive/acquisition/recover_reviewed_manifest.py",
    "src/white_list_archive/acquisition/taranto_private_check.py",
    "src/white_list_archive/acquisition/taranto_field_review.py",
    "src/white_list_archive/storage", "src/white_list_archive/acquisition/auto_transform.py",
    "src/white_list_archive/acquisition/published_monitoring.py",
    "src/white_list_archive/acquisition/savona_intake.py",
    "src/white_list_archive/acquisition/venezia_intake.py",
    "src/white_list_archive/acquisition/venezia_december_archive_qa.py",
    "src/white_list_archive/acquisition/late_november_pdf_preflight.py",
    "src/white_list_archive/acquisition/reuse_profile.py",
    "src/white_list_archive/acquisition/oristano_intake.py",
    "src/white_list_archive/acquisition/oristano_ods_preflight.py",
    "src/white_list_archive/acquisition/national_index.py",
    "src/white_list_archive/acquisition/release_readiness.py", "scripts", "data/source_registry",
    "data/publication", "docs/sources", "public-site", "pyproject.toml",
    ".github/workflows/public-registry-review.yml", ".github/workflows/public-pages.yml",
    "tests/public_portal_browser.cjs", "tests/public_snapshot_browser.cjs",
)


def _digest(value):
    # Same canonical contract as frozen_release.configuration_sha256, without
    # importing every physical parser into a metadata-only preservation job.
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _groups(registry):
    records = defaultdict(list)
    for row in registry["records"]:
        records[row["source_key"]].append(row)
    reports = {row["source_key"]: row for row in registry["meta"]["sources"]}
    if len(reports) != len(registry["meta"]["sources"]) or set(reports) != set(records):
        raise ValueError("Missing or duplicate public source scope")
    return records, reports


def records_digest(records):
    """Pin every approved public value, including parser and original identity."""
    return _digest(sorted(records, key=lambda row: row["record_locator"]))


def _without_check_time(report):
    return {key: value for key, value in report.items() if key != "document_checked_at"}


def prepare_proposal(*, selected_manifest, candidate_manifest, selected_bytes, candidate_bytes,
                     config, monitoring, intent=None):
    """Pure, fail-closed selection gate after independent five-file verification."""
    validate_manifest(selected_manifest)
    validate_manifest(candidate_manifest)
    verify(selected_bytes, selected_manifest["files"]["registry.json"], "selected registry.json")
    verify(candidate_bytes, candidate_manifest["files"]["registry.json"], "candidate registry.json")
    selected, candidate = json.loads(selected_bytes), json.loads(candidate_bytes)
    validate_registry(selected)
    validate_registry(candidate)
    before, old_reports = _groups(selected)
    after, reports = _groups(candidate)
    for report in reports.values():
        checked = datetime.fromisoformat(report.get("document_checked_at", "").replace("Z", "+00:00"))
        if checked.tzinfo is None:
            raise ValueError("Candidate source has no unambiguous verification time")
    added = set(after) - set(before)
    if set(before) - set(after):
        raise ValueError("Handoff cannot remove selected sources")
    expansion = isinstance(intent, dict) and "expansion_authorities" in intent
    if added and not expansion:
        raise ValueError("Incremental handoff cannot change source coverage")
    existing_changes = {key for key in before if records_digest(before[key]) != records_digest(after[key])
                        or _without_check_time(old_reports[key]) != _without_check_time(reports[key])}
    # The selector may have advanced to the reviewed expansion before the
    # preservation list is enrolled. Revalidate the exact profiles on replay.
    changed = existing_changes | added
    replay = expansion and not changed
    reviewed = changed
    if expansion:
        authorities = intent["expansion_authorities"]
        if replay:
            if (selected_bytes != candidate_bytes or not isinstance(intent.get("changes"), dict)
                    or not isinstance(authorities, list)):
                raise ValueError("An expansion replay requires the exact selected registry")
            reviewed = {key for key, report in reports.items() if report["authority_key"] in authorities}
        expected = {reports[key]["authority_key"] for key in reviewed}
        monitored = {row["authority_key"] for row in monitoring["prefectures"]}
        selected_authorities = {report["authority_key"] for report in old_reports.values()}
        if (not isinstance(authorities, list) or not authorities
                or any(not isinstance(key, str) or not key for key in authorities)
                or authorities != sorted(expected) or (not replay and expected & selected_authorities)
                or not expected <= monitored or existing_changes):
            raise ValueError("Expansion requires exactly the newly reviewed authorities and unchanged selected sources")
        if (candidate["meta"]["authority_count"] != len(selected_authorities | expected)
                or candidate["meta"]["register_count"] != len({row["register_key"] for row in reports.values()})):
            raise ValueError("Expanded public authority or register counts disagree")
    else:
        for field in ("authority_count", "register_count", "source_count"):
            if selected["meta"][field] != candidate["meta"][field]:
                raise ValueError("Incremental handoff changed public coverage")
    receipt = {"schema_version": 1, "state": "no_release_delta" if not changed else "review_intent_required",
               "candidate_release_tag": candidate_manifest["release_tag"],
               "selected_release_tag": selected_manifest["release_tag"],
               "selected_manifest_sha256": _digest(selected_manifest),
               "candidate_manifest_sha256": _digest(candidate_manifest),
               "source_config_sha256": _digest(config), "changed_sources": sorted(changed),
               "publications": 0, "approval_granted": False}
    if (not changed and not replay) or intent is None:
        return receipt, {}
    intent_fields = {"schema_version", "baseline_manifest_sha256", "source_config_sha256", "review_document", "changes"}
    if expansion:
        intent_fields.add("expansion_authorities")
    baseline = intent.get("baseline_manifest_sha256")
    selected_digest = receipt["selected_manifest_sha256"]
    if (set(intent) != intent_fields
            or type(intent["schema_version"]) is not int or intent["schema_version"] != 1
            or not isinstance(baseline, str) or not re.fullmatch(r"[0-9a-f]{64}", baseline)
            or (not replay and baseline != selected_digest)
            or (replay and baseline == selected_digest)
            or intent["source_config_sha256"] != receipt["source_config_sha256"]):
        raise ValueError("Stale or unreviewed publication intent")
    document = intent["review_document"]
    if (not isinstance(document, str) or not re.fullmatch(r"docs/sources/[A-Za-z0-9_-]+\.md", document)):
        raise ValueError("Publication intent lacks a source review document")
    changes = intent["changes"]
    if not isinstance(changes, dict) or set(changes) != reviewed:
        raise ValueError("Candidate differs from the explicitly reviewed source scope")
    configured = {row["source_key"]: row for row in config["sources"]}
    if len(configured) != len(config["sources"]) or set(configured) != set(after):
        raise ValueError("Public candidate does not cover the reviewed configuration")
    # Both populations are required per register, even if only one has changed.
    populations = defaultdict(set)
    for cfg in configured.values():
        scope = cfg["population_scope"]
        populations[(cfg["authority_key"], cfg["register_key"])].update(
            {"listed", "applicant"} if scope == "listed_and_applicant" else {scope})
    for key, spec in changes.items():
        cfg = configured[key]
        if populations[(cfg["authority_key"], cfg["register_key"])] != {"listed", "applicant"}:
            raise ValueError("Incomplete listed/applicant register scope")
        if (not isinstance(spec, dict) or set(spec) != {"count", "statuses", "reference_date", "sha256", "parser", "records_sha256"}
                or type(spec["count"]) is not int or spec["count"] <= 0
                or not isinstance(spec["statuses"], dict)
                or any(type(n) is not int or n <= 0 for n in spec["statuses"].values())
                or not re.fullmatch(r"[0-9a-f]{64}", spec["records_sha256"])):
            raise ValueError("Unreviewed public source profile")
        if (not isinstance(spec["reference_date"], str)
                or date.fromisoformat(spec["reference_date"]).isoformat() != spec["reference_date"]
                or not re.fullmatch(r"(?:[0-9a-f]{64}|bundle:[0-9a-f]{64})", spec["sha256"])):
            raise ValueError("Malformed reviewed date/original identity")
        if len(after[key]) != spec["count"] or dict(Counter(r["source_status"] for r in after[key])) != spec["statuses"]:
            raise ValueError("Reviewed source observation/status count mismatch")
        for field in ("reference_date", "sha256", "parser"):
            if reports[key].get(field) != spec[field] or cfg.get(field) != spec[field]:
                raise ValueError(f"Reviewed source provenance mismatch: {key}/{field}")
        for field in ("authority_key", "register_key", "population_scope"):
            if reports[key].get(field) != cfg[field]:
                raise ValueError("Reviewed source scope mismatch")
        if not spec["reference_date"] or (key in old_reports and spec["reference_date"] < old_reports[key]["reference_date"]):
            raise ValueError("Incremental handoff cannot backdate a selected source")
        if records_digest(after[key]) != spec["records_sha256"]:
            raise ValueError("Reviewed full public observation digest mismatch")
    for key in set(before) - changed:
        if old_reports[key] != reports[key]:
            raise ValueError("Unrelated source verification report changed")
    if replay:
        return receipt, {}
    identity = _digest({"baseline": _digest(selected_manifest), "config": _digest(config), "intent": intent})
    receipt.update(state="selector_proposal_ready", review_document=document,
                   proposal_identity=identity, branch="release/select-validated-" + identity[:24])
    updated = synchronise(monitoring, candidate_manifest, candidate_bytes)
    return receipt, {SELECTOR: json.dumps(candidate_manifest, indent=2) + "\n",
                     MONITORING: json.dumps(updated, ensure_ascii=False, indent=2) + "\n"}


def directory_delta(before, after, aliases, pages, series):
    """Allow only documented discovery → source_mapped transitions on the same roster."""
    previous = {}
    for row in before['prefectures']:
        key = aliases.get(row['authority_key'], row['authority_key'])
        previous[key] = {**row, 'authority_key': key}
    current = {row['authority_key']: row for row in after['prefectures']}
    if (len(previous) != len(before['prefectures']) or len(current) != len(after['prefectures'])
            or previous.keys() != current.keys()):
        raise ValueError('Directory roster drift or alias collision')
    changed = []
    for key, row in current.items():
        old = previous[key]
        if old == row:
            continue
        evidence = [p for p in pages if p['authority_key'] == key]
        sources = [s for s in series if s['authority_key'] == key]
        if (len(evidence) != 1 or evidence[0]['verification_status'] != 'verified'
                or evidence[0]['landing_url'] not in old['official_white_list_urls']
                or old['mapping_status'] != 'discovered' or old['mapped'] or old['published']
                or not sources or len({s['source_series_key'] for s in sources}) != len(sources)):
            raise ValueError('Unexpected directory change or missing landing evidence')
        page = evidence[0]
        scopes = defaultdict(list)
        for source in sources:
            if (source['series_url'] != page['landing_url']
                    or source['resource_resolution_status'] != 'landing_page_resolved'
                    or not source['regime_code'] or not source['publication_model']):
                raise ValueError('Unverified directory series')
            date.fromisoformat(source['verified_date'])
            scopes[source['regime_code']].append(source['population_scope'])
        if any(sorted(roles) not in (['applicant', 'listed'], ['listed_and_applicant'])
               for roles in scopes.values()):
            raise ValueError('Incomplete or ambiguous directory populations')
        expected = {**old, 'mapping_status': 'source_mapped', 'mapped': True,
                    'series_count': len(sources),
                    'publication_models': sorted({s['publication_model'] for s in sources}),
                    'last_project_check': date.fromisoformat(page['verification_date']).isoformat(),
                    'verified_primary_page': page['landing_url']}
        if row != expected:
            raise ValueError('Directory change exceeds verified source scope')
        changed.append(key)
    counts = dict(Counter(r['mapping_status'] for r in current.values()))
    expected_meta = {**before['meta'], 'generated_at': after['meta']['generated_at'],
                     'mapped_count': before['meta']['mapped_count'] + len(changed),
                     'status_counts': counts}
    if (after != {'meta': expected_meta, 'prefectures': after['prefectures']}
            or datetime.fromisoformat(expected_meta['generated_at']).tzinfo is None):
        raise ValueError('Directory metadata mismatch')
    return sorted(changed)


def _directory_proposal(root, receipt, selected_manifest, candidate_manifest, selected_dir,
                        candidate_dir, monitoring, candidate_bytes):
    """A finite, separately reviewed directory release never approves a registry row."""
    path = root / 'data/publication/directory_release_intent.json'
    if not path.exists():
        return None
    review = json.loads(path.read_text())
    if review['baseline_manifest_sha256'] != receipt['selected_manifest_sha256']:
        return None  # Consumed or superseded. No authority to act on a different selector.
    if (receipt['state'] != 'no_release_delta' or any(
            selected_manifest['files'][name] != candidate_manifest['files'][name]
            for name in ('history.json', 'registry.json', 'registry.csv'))):
        raise ValueError('A directory review cannot change registry or history')
    import csv

    def rows(name):
        with (root / 'data/source_registry' / name).open(encoding='utf-8', newline='') as stream:
            return list(csv.DictReader(stream))

    aliases = {r['national_index_key']: r['catalog_authority_key']
               for r in rows('national_index_authority_aliases.csv')}
    before = json.loads((selected_dir / 'prefectures.json').read_bytes())
    after = json.loads((candidate_dir / 'prefectures.json').read_bytes())
    changed = directory_delta(before, after, aliases, rows('verified_primary_pages.csv'),
                              rows('source_series_inventory.csv'))
    document = review['review_document']
    expected = dict(schema_version=1, baseline_manifest_sha256=receipt['selected_manifest_sha256'],
                    source_config_sha256=receipt['source_config_sha256'], review_document=document,
                    mapped_authorities=changed, directory_rows_sha256=_digest(after['prefectures']),
                    csv_sha256=candidate_manifest['files']['prefectures.csv']['sha256'])
    if (not changed or review != expected or not re.fullmatch(r'docs/sources/[A-Za-z0-9_-]+\.md', document)
            or not (root / document).is_file()):
        raise ValueError('Directory does not match the reviewed change list and hashes')
    identity = _digest(review)
    receipt.update(state='selector_proposal_ready', change_kind='directory_only',
                   mapped_authorities=changed, review_document=document,
                   proposal_identity=identity, branch='release/select-validated-' + identity[:24])
    updated = synchronise(monitoring, candidate_manifest, candidate_bytes)
    return receipt, {SELECTOR: json.dumps(candidate_manifest, indent=2) + '\n',
                     MONITORING: json.dumps(updated, ensure_ascii=False, indent=2) + '\n'}


def _git(*args, data=None, env=None):
    return subprocess.check_output(["git", *args], input=data, env=env).decode().strip()


def assert_current_base(build_revision, base_revision):
    if not all(re.fullmatch(r"[0-9a-f]{40}", r or "") for r in (build_revision, base_revision)):
        raise ValueError("Exact trusted revisions required")
    subprocess.run(["git", "merge-base", "--is-ancestor", build_revision, base_revision], check=True)
    if _git("diff", "--name-only", build_revision, base_revision, "--", *APPROVAL_PATHS):
        raise ValueError("Candidate approval inputs changed on main")


def choose_build_artifact(artifacts):
    """A rerun of preserve can reuse its successful build's earlier artifact."""
    eligible = []
    for item in artifacts:
        match = re.fullmatch(r"public-portal-review-attempt-([1-9][0-9]*)", item.get("name", ""))
        if match and item.get("expired") is False:
            eligible.append((int(match[1]), item["name"]))
    if not eligible or len({n for n, _ in eligible}) != len(eligible):
        raise ValueError("Missing or ambiguous trusted public build artifact")
    return max(eligible)[1]


def verify_candidate_files(manifest, directory):
    validate_manifest(manifest)
    for name in FILES:
        verify((directory / name).read_bytes(), manifest["files"][name], name)
    return (directory / "registry.json").read_bytes()


def write_proposal_branch(files, receipt, base_revision, *, remote="origin", existing_validator=None, resume_only=False):
    """Append one two-file proposal branch; never force-push or mutate main."""
    if set(files) != set(PROPOSAL_PATHS) or receipt.get("state") != "selector_proposal_ready":
        raise ValueError("Unapproved proposal write surface")
    branch = receipt["branch"]
    if not re.fullmatch(r"release/select-validated-[0-9a-f]{24}", branch):
        raise ValueError("Invalid proposal branch")
    existing = _git("ls-remote", "--heads", remote, "refs/heads/" + branch)
    if existing:
        sha = existing.split()[0]
        subprocess.run(["git", "fetch", "--no-tags", remote, "refs/heads/" + branch], check=True)
        ancestor = _git("merge-base", sha, base_revision)
        if set(_git("diff", "--name-only", ancestor, sha).splitlines()) != set(files):
            raise ValueError("Existing proposal branch has an unexpected change surface")
        old_files = {path: _git("show", sha + ":" + path) + "\n" for path in files}
        if existing_validator is not None:
            existing_validator(old_files)
        elif old_files != files:
            raise ValueError("Existing proposal branch has conflicting selector bytes")
        return sha, False
    if resume_only:
        raise ValueError("Existing selector disappeared during readback")
    with tempfile.TemporaryDirectory(prefix="publication-proposal-index-") as td:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(td) / "index"),
               "GIT_AUTHOR_NAME": "github-actions[bot]", "GIT_COMMITTER_NAME": "github-actions[bot]",
               "GIT_AUTHOR_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com",
               "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}
        _git("read-tree", base_revision, env=env)
        for path, body in files.items():
            blob = _git("hash-object", "-w", "--stdin", data=body.encode(), env=env)
            _git("update-index", "--add", "--cacheinfo", "100644," + blob + "," + path, env=env)
        tree = _git("write-tree", env=env)
        commit = _git("commit-tree", tree, "-p", base_revision, env=env,
                      data=("Select validated public candidate " + receipt["candidate_release_tag"] + "\n").encode())
        subprocess.run(["git", "push", remote, commit + ":refs/heads/" + branch], check=True, env=env)
    return commit, True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-manifest", type=Path, required=True)
    parser.add_argument("--candidate-data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write-branch", action="store_true")
    mode.add_argument("--resume-branch", action="store_true",
                      help="Revalidate an existing proposal only, without creating any branch")
    mode.add_argument("--review-only", action="store_true",
                      help="Validate the exact reviewed tree without any Git remote or branch operation")
    args = parser.parse_args(argv)
    root = Path.cwd()
    if args.review_only:
        # A PR tree cannot be an ancestor of main. Validate its exact pinned
        # review inputs now; production still rechecks current main after merge.
        selected_manifest = json.loads((root / SELECTOR).read_text())
        monitoring = json.loads((root / MONITORING).read_text())
    else:
        subprocess.run(["git", "fetch", "--no-tags", "origin", "main"], check=True)
        build = _git("rev-parse", "HEAD")
        base = _git("rev-parse", "FETCH_HEAD")
        assert_current_base(build, base)
        selected_manifest = json.loads(_git("show", base + ":" + SELECTOR))
        monitoring = json.loads(_git("show", base + ":" + MONITORING))
    config = json.loads((root / "data/publication/multi_prefecture_pilot.json").read_text())
    candidate_manifest = json.loads(args.candidate_manifest.read_text())
    candidate_bytes = verify_candidate_files(candidate_manifest, args.candidate_data)
    intent_path = root / INTENT
    intent = json.loads(intent_path.read_text()) if intent_path.exists() else None
    if intent and not (root / intent.get("review_document", "")).is_file():
        raise ValueError("Reviewed source document is unavailable")
    def evaluate(manifest, directory, raw):
        with tempfile.TemporaryDirectory(prefix="publication-handoff-baseline-") as td:
            restore(selected_manifest, Path(td))
            receipt, files = prepare_proposal(
                selected_manifest=selected_manifest, candidate_manifest=manifest,
                selected_bytes=(Path(td) / "registry.json").read_bytes(), candidate_bytes=raw,
                config=config, monitoring=monitoring, intent=intent)
            return _directory_proposal(root, receipt, selected_manifest, manifest, Path(td),
                                       directory, monitoring, raw) or (receipt, files)

    receipt, files = evaluate(candidate_manifest, args.candidate_data, candidate_bytes)
    if args.review_only:
        receipt["review_only"] = True
        files = {}  # Only a safe aggregate receipt; no selector files even locally.
    else:
        receipt.update(build_revision=build, base_revision=base)
    if args.resume_branch and not files:
        raise ValueError("No matching selector proposal to resume")
    if files and (args.write_branch or args.resume_branch):
        # Release byte readback may take time. Recheck main immediately before
        # staging the branch and preserve independently newer monitoring facts.
        subprocess.run(["git", "fetch", "--no-tags", "origin", "main"], check=True)
        base = _git("rev-parse", "FETCH_HEAD")
        assert_current_base(build, base)
        monitoring = json.loads(_git("show", base + ":" + MONITORING))
        files[MONITORING] = json.dumps(synchronise(monitoring, candidate_manifest, candidate_bytes),
                                       ensure_ascii=False, indent=2) + "\n"
        receipt["base_revision"] = base
        def verify_existing(old_files):
            old_manifest = json.loads(old_files[SELECTOR])
            validate_manifest(old_manifest)
            with tempfile.TemporaryDirectory(prefix="publication-existing-proposal-") as td:
                restore(old_manifest, Path(td))
                raw = (Path(td) / "registry.json").read_bytes()
                old_receipt, _ = evaluate(old_manifest, Path(td), raw)
            if (old_receipt["state"] != "selector_proposal_ready"
                    or old_receipt["proposal_identity"] != receipt["proposal_identity"]
                    or json.loads(old_files[MONITORING]) != synchronise(monitoring, old_manifest, raw)):
                raise ValueError("Existing proposal requires renewed source/monitoring review")
            receipt.update(old_receipt)
            files.clear()
            files.update(old_files)
        receipt["commit"], _ = write_proposal_branch(
            files, receipt, base, existing_validator=verify_existing, resume_only=args.resume_branch)
        receipt["branch_state"] = "verified"
    args.output.mkdir(parents=True, exist_ok=True)
    for path, body in files.items():
        target = args.output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
    (args.output / "proposal.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
