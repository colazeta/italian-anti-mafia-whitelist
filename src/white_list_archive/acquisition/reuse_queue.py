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


def _latest(authority):
    # A missing assessment on a newer trial must never select an older one.
    candidates = []
    for path in (sheets.ROOT / "archive_trials").glob(authority + "-*.json"):
        trial = _read(path)
        days = {key: date.fromisoformat(row["reference_date"]) for key, row in trial["changes"].items()}
        if not days or not all(source["authority_key"] == authority for source in trial["config"]["sources"]):
            raise ValueError("Unexpected trial scope")
        candidates.append((path, trial, days))
    if not candidates:
        raise ValueError("No current trials")
    # Require one latest trial across ALL populations, including when their dates differ.
    winners = [(p, t) for p, t, dates in candidates
               if all(dates.keys() == other.keys() and all(dates[k] >= other[k] for k in dates)
                      for _, _, other in candidates)]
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


def _assess(authority, today, selector, config):
    path, trial = _latest(authority)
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
    proof = _read(folder / "verifica.json")
    sheet, original = sheets.draft(trial, proof)
    if ((folder / "scheda.md").read_bytes() != sheet.encode()
            or (folder / "proposta.json").read_bytes() != sheets.encoded(original).encode()):
        raise ValueError("Assessment products changed")
    _pinned(path, proof["code_revision"])
    template = recurring_template(trial, proof["reuse_evidence"]["profile"])
    if any(date.fromisoformat(s["reference_date"]) > today for s in sources.values()):
        raise ValueError("Future edition")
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
        try:
            state, files = _assess(authority, today, selector, config)
        except Exception:
            state, files = "unverified", None
        states[authority] = state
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
