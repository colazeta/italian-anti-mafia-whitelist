"""Inspect the most recent complete trials. Stage only finite proposals for independent review."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import subprocess

from . import reuse_sheet as sheets
from .reuse_decision import RECURRING, recurring_template


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or untrusted evidence")
    return json.loads(path.read_bytes())


def _trials(authority):
    candidates = []
    for path in (sheets.ROOT / "archive_trials").glob(authority + "-*.json"):
        trial = _read(path)
        days = {key: date.fromisoformat(row["reference_date"]) for key, row in trial["changes"].items()}
        if not days or not all(source["authority_key"] == authority for source in trial["config"]["sources"]):
            raise ValueError("Unexpected trial scope")
        candidates.append((path, trial, days))
    return candidates


def _latest_candidates(candidates):
    # A missing assessment on a newer trial must never select an older one.
    if not candidates:
        raise ValueError("No current trials")
    # Require dominance across ALL populations, including when their dates differ.
    return [(p, t, dates) for p, t, dates in candidates
            if all(dates.keys() == other.keys() and all(dates[k] >= other[k] for k in dates)
                   for _, _, other in candidates)]


def _latest(candidates):
    winners = _latest_candidates(candidates)
    if len(winners) != 1:
        raise ValueError("Ambiguous latest trial")
    return winners[0]


def _pinned(path, revision):
    if (not re.fullmatch("[a-f0-9]{40}", revision)
            or subprocess.run(["git", "merge-base", "--is-ancestor", revision, "HEAD"],
                              stderr=subprocess.DEVNULL).returncode
            or subprocess.check_output(["git", "show", revision + ":" + str(path)],
                                       stderr=subprocess.DEVNULL) != path.read_bytes()):
        raise ValueError("Trial not pinned to its protected revision")


def _verified(path, trial):
    if path != sheets.trial_path(path.stem):
        raise ValueError("Invalid trial name")
    folder = Path("docs/publication/riuso") / path.stem
    if folder.is_symlink() or any((folder / f).is_symlink() for f in ("scheda.md", "proposta.json")):
        raise ValueError("Untrusted assessment products")
    proof = _read(folder / "verifica.json")
    sheet, original = sheets.draft(trial, proof)
    if ((folder / "scheda.md").read_bytes() != sheet.encode()
            or (folder / "proposta.json").read_bytes() != sheets.encoded(original).encode()):
        raise ValueError("Assessment products changed")
    _pinned(path, proof["code_revision"])
    return proof, recurring_template(trial, proof["reuse_evidence"]["profile"])


def _impact(candidates, path, days, current):
    """Compare documented profiles only. Never select a release or supply a decision."""
    counts = current["max_counts"]
    report = dict(schema_version=1, review_required=True, publication_approved=False,
                  current_dates={k: v.isoformat() for k, v in days.items()}, counts=counts)
    older = []
    for candidate in candidates:
        other = candidate[0]
        if other == path:
            continue
        folder = Path("docs/publication/riuso") / other.stem
        if folder.exists() or folder.is_symlink():
            older.append(candidate)
    report["trials_without_profile_folder"] = len(candidates) - 1 - len(older)
    if not older:
        return dict(report, comparison="first_documented_profile")
    try:
        group, = _replay_groups(_latest_candidates(older))
        previous, trial, dates = _replay_representative(group)
        _, baseline = _verified(previous, trial)
        if baseline["source_scope_sha256"] != current["source_scope_sha256"]:
            return dict(report, comparison="scope_changed")
    except Exception:
        # Never skip a broken, ambiguous or incomplete prior assessment.
        return dict(report, comparison="baseline_unverified")
    before = baseline["max_counts"]
    return dict(report, comparison="last_documented_profile",
                previous_dates={k: v.isoformat() for k, v in dates.items()},
                previous_counts=before,
                changes={k: v - before[k] for k, v in counts.items()},
                increased_shares=sorted(k for k in sheets.LABELS
                                        if counts[k] * before["rows"] > before[k] * counts["rows"]),
                status_sets_changed=baseline["allowed_statuses"] != current["allowed_statuses"])


def _variant_report(winners, selector, today):
    """Describe verified same-date alternatives privately, without selecting one."""
    if len(winners) < 2:
        raise ValueError("Not a competing latest edition")
    dates = winners[0][2]
    if (any(other != dates for _, _, other in winners)
            or any(day > today for day in dates.values())
            or len({sheets.digest(trial["changes"]) for _, trial, _ in winners}) != len(winners)):
        raise ValueError("Unresolved trial conflict")
    variants = []
    for path, trial, _ in sorted(winners, key=lambda candidate: candidate[0].name):
        proof, template = _verified(path, trial)
        variants.append(dict(trial_sha256=proof["trial_sha256"],
                             code_revision=proof["code_revision"],
                             counts=template["max_counts"],
                             baseline_matches_selector=(
                                 trial["trial"]["baseline_manifest_sha256"] == sheets.digest(selector))))
    return dict(schema_version=1, review_required=True, publication_approved=False,
                dates={key: day.isoformat() for key, day in dates.items()}, variants=variants)


def _replay_groups(candidates):
    """Group only identical frozen trials except for distinct national pins."""
    groups = {}
    for item in candidates:
        _, trial, _ = item
        identity = sheets.digest(dict(trial, trial={
            key: value for key, value in trial["trial"].items()
            if key != "baseline_manifest_sha256"
        }))
        groups.setdefault(identity, []).append(item)
    for group in groups.values():
        if len(group) > 1:
            baselines = [trial["trial"]["baseline_manifest_sha256"] for _, trial, _ in group]
            if (len(set(baselines)) != len(group)
                    or any(not re.fullmatch(r"[a-f0-9]{64}", pin) for pin in baselines)):
                raise ValueError("Ambiguous baseline replay")
    return list(groups.values())


def _verified_replay_profile(group):
    """Every replay needs a separate pinned assessment and an identical profile."""
    profiles = {_verified(path, trial)[0]["reuse_sha256"] for path, trial, _ in group}
    if len(profiles) != 1:
        raise ValueError("Unreconciled replay profiles")
    return profiles.pop()


def _replay_representative(group, selector=None):
    """For private comparison only; never pick an unverified equivalent replay."""
    if len(group) > 1:
        _verified_replay_profile(group)
    selected = sheets.digest(selector) if selector is not None else None
    return min(group, key=lambda item: (
        item[1]["trial"]["baseline_manifest_sha256"] != selected, item[0].name))


def _assess(authority, today, selector, config, *, impact=None):
    candidates = _trials(authority)
    winners = _latest_candidates(candidates)
    predecessor_profile = None
    if len(winners) > 1:
        if any(day > today for _, _, dates in winners for day in dates.values()):
            raise ValueError("Future edition")
        groups = _replay_groups(winners)
        if len(groups) > 1:
            # Collapse only independently verified, equivalent replays within
            # each variant. Never choose between distinct documentary editions.
            representatives = [_replay_representative(group, selector) for group in groups]
            report = _variant_report(representatives, selector, today)
            return "variant_review", {"variant-review.json": sheets.encoded(report)}
        current = [item for item in winners
                   if item[1]["trial"]["baseline_manifest_sha256"] == sheets.digest(selector)]
        # Never borrow a stale receipt for the new national comparison. Validate
        # every predecessor, then require a fresh pinned assessment below.
        predecessor_profile = _verified_replay_profile([item for item in winners if item not in current])
        if not current:
            return "replay_required", None
        (path, trial, days), = current
        # Equivalent, verified replays are not earlier documentary editions.
        candidates = [item for item in candidates if item[0] == path or item not in winners]
    else:
        path, trial, days = _latest(candidates)
    stem = path.stem
    if path != sheets.trial_path(stem):
        raise ValueError("Invalid trial name")
    sources = {s["source_key"]: s for s in trial["config"]["sources"]}
    old = {s["source_key"]: s for s in config["sources"] if s["authority_key"] == authority}
    if set(old) != set(sources):
        raise ValueError("Changed national series")
    if all(sources[k]["sha256"] == s["sha256"] and sources[k]["reference_date"] == s["reference_date"]
           for k, s in old.items()):
        return "already_selected", None
    target = dict(config, sources=[sources.get(s["source_key"], s) for s in config["sources"]])
    if (trial["trial"]["baseline_manifest_sha256"] != sheets.digest(selector)
            or trial["trial"]["source_config_sha256"] != sheets.digest(target)
            or any(sources[k]["reference_date"] < s["reference_date"] for k, s in old.items())):
        return "replay_required", None
    folder = Path("docs/publication/riuso") / stem
    if not (folder / "verifica.json").exists():
        return "assessment_required", None
    proof, template = _verified(path, trial)
    if predecessor_profile is not None and proof["reuse_sha256"] != predecessor_profile:
        raise ValueError("Unreconciled current replay profile")
    if any(date.fromisoformat(s["reference_date"]) > today for s in sources.values()):
        raise ValueError("Future edition")
    if impact is not None:
        impact.update(_impact(candidates, path, days, template))
    try:
        proposal = sheets.proposal(stem, trial, proof, today=today)
    except ValueError:
        return "decision_review", None
    existing = [record for p in (sheets.ROOT / "archive_replay_requests").glob("*.json")
                if (record := _read(p)).get("changes") == trial["changes"] or p.stem == stem]
    if proposal is None:
        if existing:
            return "decision_review", None
        return "controller_review", {stem + ".pending.json": sheets.encoded(template)}
    document, request = proposal
    files = {"auto-reuse-" + stem + ".md": document, stem + ".json": sheets.encoded(request)}
    if existing:
        if len(existing) != 1 or existing[0].get("changes") != trial["changes"]:
            return "decision_review", None
        review = Path(request["publication"]["review_document"])
        if (sheets.digest(existing[0]) == sheets.digest(request)
                and not review.is_symlink() and review.is_file() and review.read_bytes() == document.encode()):
            return "request_exists", None
        return "replacement_for_review", files
    return "proposal_for_review", files


def inspect_queue(*, today=None, output=None):
    """Emit fixed status labels only. No private evidence, policy pins or records in logs."""
    today = today or datetime.now(timezone.utc).date()
    selector = _read(sheets.ROOT / "public_snapshot.json")
    config = _read(sheets.ROOT / "multi_prefecture_pilot.json")
    if output is not None:
        output.mkdir(mode=0o700, exist_ok=False)
    states = {}
    for authority in RECURRING:
        impact = {} if output is not None else None
        try:
            state, files = _assess(authority, today, selector, config, impact=impact)
        except Exception:
            state, files = "unverified", None
        states[authority] = state
        if impact and state != "unverified":
            folder = output / "impact"
            folder.mkdir(mode=0o700, exist_ok=True)
            with (folder / (authority + ".json")).open("x", encoding="utf-8") as stream:
                stream.write(sheets.encoded(impact))
        if output is not None and files:
            dest = output / state / authority
            dest.mkdir(parents=True)
            for name, body in files.items():
                with (dest / name).open("x", encoding="utf-8") as stream:
                    stream.write(body)
    return dict(schema_version=1, states=states, approvals=0, publications=0)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prepare-in", type=Path, help="New private directory outside the repository")
    args = cli.parse_args()
    if args.prepare_in is not None and args.prepare_in.resolve().is_relative_to(Path.cwd().resolve()):
        cli.error("Use a new private directory outside the repository")
    print(json.dumps(inspect_queue(output=args.prepare_in), sort_keys=True))
