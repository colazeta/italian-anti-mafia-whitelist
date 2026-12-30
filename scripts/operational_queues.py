"""Read-only coordination on trusted main. Never export logs or private drafts."""
from collections import Counter
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from white_list_archive.publishing import public_snapshot

WORKFLOW = "transform-reviewed-captures.yml"
ARCHIVE_WORKFLOW = "reviewed-successors.yml"


# Keep in sync with the exact push exclusions in reviewed-successors.yml.
# Bindings themselves still invalidate a census, even when only the robot sweep
# produces its replacement. The national review reads the current ledger.
INDEPENDENT_READBACKS = (
    "data/catalog.csv",
    "data/monitoring/source_population_evidence.csv",
    "data/monitoring/source_population_evidence.json",
    "scripts/replay_field_evidence.py",
    "src/white_list_archive/semantic/locator_replay.py",
    "src/white_list_archive/semantic/edition_positions.py",
    "src/white_list_archive/semantic/office_positions.py",
    "src/white_list_archive/semantic/table_positions.py",
    "src/white_list_archive/semantic/position_contract.py",
    "scripts/review_candidate_receipts.py",
    "scripts/recover_candidate_cells.py",
    "scripts/recover_candidate_grids.py",
    "scripts/fiscal_name_boundaries.py",
    "scripts/fiscal_anchor_glyphs.py",
    "scripts/fiscal_name_literals.py",
    "scripts/fiscal_access_sources.py",
    "scripts/fiscal_name_evidence.py",
    "scripts/fiscal_final.py",
    "scripts/fiscal_remaining.py",
    "scripts/fiscal_receipt_details.py",
    "scripts/fiscal_row_anchors.py",
    "scripts/fiscal_row_precision.py",
    "scripts/fiscal_row_residue.py",
    "scripts/fiscal_row_sections.py",
    "scripts/fiscal_page_profiles.py",
    "scripts/fiscal_grid_anchors.py",
    "scripts/fiscal_archived_positions.py",
    "scripts/fiscal_mixed_access.py",
    "scripts/fiscal_partial_sources.py",
    "scripts/fiscal_access_dossier.py",
    "scripts/fiscal_access_candidates.py",
    "scripts/fiscal_access_eligibility.py",
    "scripts/fiscal_activity_groups.py",
    "scripts/fiscal_access_residue.py",
    "scripts/fiscal_minimal_review.py",
    "scripts/fiscal_spacing.py",
    "scripts/image_candidate_evidence.py",
    "scripts/review_word_continuations.py",
    "scripts/recover_chieti_history.py",
    "scripts/review_word_candidates.py",
    "scripts/recover_current_holds.py",
    "scripts/recover_five_cells.py",
    "scripts/recover_campobasso_applicants.py",
    "scripts/recover_campobasso_headers.py",
    "scripts/review_current_holds.py",
    "scripts/paired_edition_alignment.py",
    "scripts/fiscal_display.py",
    "scripts/fiscal_inheritance.py",
    "scripts/fiscal_residue_map.py",
    "scripts/fiscal_word_cells.py",
    "scripts/fiscal_html_cells.py",
    "scripts/fiscal_pdf_fields.py",
    "scripts/fiscal_brescia_cells.py",
    "scripts/fiscal_pdf_literals.py",
    "scripts/fiscal_udine_grid.py",
    "scripts/fiscal_pdf_dates.py",
    "scripts/fiscal_parma_columns.py",
    "scripts/fiscal_cuneo_roles.py",
    "scripts/fiscal_cuneo_fields.py",
    "scripts/fiscal_prato_roles.py",
    "scripts/fiscal_prato_reconciliation.py",
    "scripts/fiscal_parma_headings.py",
    "scripts/fiscal_cuneo_continuations.py",
    "scripts/fiscal_grosseto_notes.py",
    "scripts/fiscal_prato_cells.py",
    "scripts/fiscal_long_pdf_grids.py",
    "scripts/fiscal_brindisi_holds.py",
    "scripts/fiscal_matera_scope.py",
    "scripts/fiscal_seven_cells.py",
    "scripts/fiscal_quarantine_balance.py",
    "scripts/fiscal_udine_overlap.py",
    "scripts/fiscal_roma_positions.py",
    "scripts/fiscal_seven_positions.py",
    "scripts/fiscal_seven_rows.py",
    "scripts/fiscal_originals.py",
    "scripts/fiscal_milano_recovery.py",
    "scripts/fiscal_milano_changes.py",
    "scripts/fiscal_grosseto_grid.py",
    "scripts/fiscal_dated_candidates.py",
    "scripts/fiscal_dated_positions.py",
    "scripts/fiscal_udine_terms.py",
    "scripts/fiscal_notice_links.py",
    "scripts/fiscal_successor_trials.py",
    "scripts/fiscal_residual.py",
    "scripts/fiscal_residual_names.py",
    "scripts/fiscal_parma_population.py",
    "scripts/fiscal_pending_roles.py",
    "scripts/review_five_candidates.py",
    "src/white_list_archive/semantic/legacy_positions.py",
    "src/white_list_archive/semantic/archived_positions.py",
    "src/white_list_archive/semantic/brescia_replay.py",
)


def api(path):
    # Job logs redirect to a short-lived signed URL. curl drops the GitHub
    # Authorization header on cross-host redirects. Never log the destination.
    label = "log" if path.endswith("/logs") else "jobs" if "/jobs?" in path else "run"
    route = path if re.fullmatch("commits/[0-9a-f]{40}", path) else "actions/" + path
    url = "https://api.github.com/repos/{}/{}".format(os.environ["GITHUB_REPOSITORY"], route)
    result = subprocess.run(
        ["curl", "--silent", "--location", "--proto", "=https", "--max-redirs", "3",
         "--retry", "2", "--max-time", "75", "--header", "@-", "--write-out", "%{http_code}", url],
        input=("Authorization: Bearer " + os.environ["GH_TOKEN"] + "\n").encode(),
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=240)
    code = result.stdout[-3:]
    print("actions_api", label, result.returncode, int(code) if code.isdigit() else 0)
    if result.returncode or code != b"200":
        raise RuntimeError("Unavailable Actions evidence")
    return result.stdout[:-3]


class CensusInProgress(Exception):
    """Only the producer's completion event can resume this attempt."""

    def __init__(self, run):
        self.run_id = run["id"]
        self.attempt = run["run_attempt"]
        self.resume_on = "preparation_completed" if archived(run) else "transform_completed"


class SupersededInputs(ValueError):
    """A real input diff, distinct from a Git error or unrelated history."""


def archived(run):
    return run["path"] == ".github/workflows/" + ARCHIVE_WORKFLOW and run["event"] == "push"


def require_trusted_transform(run, *, allow_running=False, archive=False):
    expected = archived(run) if archive else run["path"] == ".github/workflows/" + WORKFLOW
    if (not expected or run["head_branch"] != "main"
            or run["event"] not in {"workflow_run", "push", "workflow_dispatch", "schedule"}
            or (not allow_running and run["status"] != "completed")
            or any(type(run[k]) is not int or run[k] < 1 for k in ("id", "run_attempt"))
            or run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]):
        raise ValueError("Untrusted transform")


class UnknownAncestor(ValueError):
    """The producer was not verifiably an ancestor of the local checkout."""


def require_compatible_inputs(run):
    """Do not reuse a completed census across changed interpretation inputs."""
    head = run["head_sha"]
    if not re.fullmatch("[0-9a-f]{40}", head):
        raise ValueError("Untrusted transform")
    # No directory or wildcard exclusions. New scripts block until reviewed.
    diagnostics = (
        "national_quality", "verify_quality_snapshot",
        "preserve_salerno_review", "review_ferrara_sections", "review_temporal_evidence",
        "verify_identity_history", "depth_workbooks", "depth_replay",
        "depth_ragusa", "depth_salerno", "depth_sondrio", "depth_varese", "depth_novara",
        "depth_latina", "depth_mantova", "depth_terni", "depth_vicenza",
    )
    for command in (
        ["git", "merge-base", "--is-ancestor", head, "HEAD"],
        ["git", "diff", "--quiet", "--no-ext-diff", head, "HEAD", "--",
         "data", "src", "scripts", "pyproject.toml", "requirements*", "setup.cfg",
         "setup.py", "uv.lock",
         ".github/workflows/" + WORKFLOW, ".github/workflows/reviewed-successors.yml",
         ":(exclude)scripts/operational_queues.py",
         *(f":(exclude){path}" for path in INDEPENDENT_READBACKS),
         *(f":(exclude)scripts/{name}.py" for name in diagnostics),
         ":(exclude)src/white_list_archive/acquisition/vercelli_archive_preflight.py"],
    ):
        code = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        if command[1] == "merge-base" and code:
            raise UnknownAncestor("Changed refresh inputs")
        if command[1] == "diff" and code == 1:
            raise SupersededInputs("Changed refresh inputs")
        if code:
            raise ValueError("Changed refresh inputs")


def ready(run, *, archive=False):
    require_trusted_transform(run, archive=archive, allow_running=True)
    if not archive and run["event"] != "workflow_run":
        raise ValueError("Expected robot-triggered transform")
    require_compatible_inputs(run)
    if run["status"] in {"requested", "waiting", "pending", "queued", "in_progress"} and run.get("conclusion") is None:
        raise CensusInProgress(run)
    require_trusted_transform(run, archive=archive)
    if archive and run.get("conclusion") != "success":
        raise ValueError("Incomplete protected refresh step")
    return run


def current_census(run, *, archive=False):
    try:
        return ready(run, archive=archive)
    except SupersededInputs:
        # A new protected push must recompute BOTH reports. Never combine a
        # stale census with newer readiness, retry bad evidence or relax a pin.
        candidates = json.loads(api(f"workflows/{ARCHIVE_WORKFLOW}/runs?branch=main"
                                    "&event=push&per_page=1"))["workflow_runs"]
        if not candidates or candidates[0]["head_sha"] == run["head_sha"]:
            raise ValueError("Changed refresh inputs") from None
        replacement, = candidates
        try:
            return ready(replacement, archive=True)
        except UnknownAncestor:
            # main may have advanced after checkout. Defer only to a trusted
            # active producer on the immediate child. No logs, drafts or
            # compatibility credit. Its completion starts a fresh checkout.
            if (replacement["status"] not in {"queued", "requested", "waiting", "pending", "in_progress"}
                    or replacement.get("conclusion") is not None):
                raise
            local = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
            child = replacement["head_sha"]
            if not re.fullmatch("[0-9a-f]{40}", local) or local == child:
                raise
            commit = json.loads(api("commits/" + child))
            if (commit.get("sha") != child or len(commit.get("parents", [])) != 1
                    or commit["parents"][0].get("sha") != local):
                raise
            raise CensusInProgress(replacement) from None


def select_transform():
    # The producer runs coverage_census only for workflow_run (robot sweep).
    # A source-only push can have readiness but cannot supply that census.
    # Pin a completion to its own attempt. Other triggers must see the newest
    # robot run INCLUDING any queued/in-progress one. Filtering to completed
    # runs previously sent pushes to stale evidence during a new sweep.
    source = os.environ.get("SOURCE_RUN")
    replay = os.environ.get("PREPARATION_RUN")
    if source and replay:
        raise ValueError("Untrusted transform")
    if source or replay:
        requested = int(source or replay)
        run = json.loads(api("runs/" + str(requested)))
        require_trusted_transform(run, archive=bool(replay))
        attempt = os.environ.get("PRODUCER_ATTEMPT")
        if run["id"] != requested or (attempt and run["run_attempt"] != int(attempt)):
            raise ValueError("Untrusted transform")
        if replay:
            return current_census(run, archive=True)
        if run["event"] == "workflow_run":
            return current_census(run)
        print("refresh_source_without_census", run["id"], run["event"])
    runs = json.loads(api(f"workflows/{WORKFLOW}/runs?branch=main"
                         "&event=workflow_run&per_page=1"))["workflow_runs"]
    if not runs:
        raise ValueError("No completed robot transform")
    run, = runs
    return current_census(run)


def jobs_for(run, revision, *, include_summary=False):
    replay = archived(run)
    require_trusted_transform(run, archive=replay)
    try:
        jobs = json.loads(api(f"runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100"))["jobs"]
    except RuntimeError:
        latest = json.loads(api(f"runs/{run['id']}/jobs?filter=latest&per_page=100"))["jobs"]
        jobs = [j for j in latest if j["run_attempt"] == run["run_attempt"]]
    logs = []
    first_job = None
    expected = (("successors", "Recompute both archived refresh reports"),) if replay else (
        ("transform (0)", "Prepare first editions independently of analytical storage"),
        ("transform (1)", "Prepare bounded archived release-readiness metadata (no approval)"),
    )
    for name, required in expected:
        matches = [j for j in jobs if j["name"] == name and j["head_sha"] == run["head_sha"]
                   and j.get("run_attempt", run["run_attempt"]) == run["run_attempt"]]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous transform job")
        job = matches[0]
        # A separate database stage may fail. Neither evidence step may fail,
        # be skipped or be inferred from a partial JSON line in the job log.
        proofs = [step["conclusion"] for step in job.get("steps", []) if step["name"] == required]
        if proofs != ["success"] or (replay and (run.get("conclusion") != "success" or job.get("conclusion") != "success")):
            raise ValueError("Incomplete protected refresh step")
        if first_job is None:
            first_job = int(job['id'])
        logs.append(api(f"jobs/{job['id']}/logs").decode("utf-8-sig"))
    import prepare_refresh_trial as refresh
    # In archive recovery the single job carries both reports and the frozen
    # revision. The same strict one-of-each parser still validates them.
    inputs = refresh.evidence(logs[0], logs[-1])
    if inputs[1] != revision:
        raise ValueError("Stale robot state")
    if include_summary:
        census = refresh._one(logs[0], "scope", "coverage_census")
        census['verification_job'] = first_job
        first = {}
        for line in refresh._lines(logs[0]):
            if line.startswith('{"coverage_result":'):
                detail = json.loads(line)['coverage_result']
                key = detail['authority']
                if key in first:
                    raise ValueError('Ambiguous first edition route')
                first[key] = detail['delivery']
        if len(first) != census['gaps']:
            raise ValueError('Incomplete first edition routes')
        census['first_delivery'] = first
        return inputs, census
    return inputs


def potenza_draft(summary, inputs):
    """Derive review metadata only, using the same evidence as the HTML queue."""
    from datetime import date
    import re
    import prepare_refresh_trial as refresh
    _, revision, state, national, selector = inputs
    key = "potenza-combined"
    entry = summary["selected_refresh"]["trial_comparisons"].get(key, {})
    if entry.get("state") != "review_changed_records":
        return None
    sig = entry.get("next_trial_signatures", {})
    if (sig.get("independently_verified_receipts") != 2 or sig.get("publication_approved") is not False
            or sig.get("official_edition_date_verified") is not False
            or sig.get("parser_revision") != "potenza_combined@2"
            or entry.get("physical_reconciled") is not True):
        raise ValueError("Require two verified observations")
    day = date.fromisoformat(sig["observed_on"])
    counts = entry["physical_census"]
    n = counts["observations"]
    statuses = {k: counts[k] for k in ("listed", "pending", "renewal_update_in_progress")}
    source, = [s for s in national["sources"] if s["source_key"] == key]
    old = refresh.queue.comparable(source, refresh.queue.comparison_trial("potenza"))
    robot = state["robots"]["potenza"]
    current = robot["resources"][source["resource_url"]]
    if (summary["revision"] != revision or summary["report_verified"] is not True
            or summary["selector"] != selector["release_tag"] or counts["complete"] is not True
            or n != sum(statuses.values()) or n != counts["physical_rows"] or n != entry["observations"]
            or old["reference_date"] != entry["baseline_date"] or day.isoformat() <= old["reference_date"]
            or current["sha256"] != sig["source_sha256"] or current["sha256"] == old["sha256"]
            or any(not re.fullmatch("[a-f0-9]{64}", sig[k]) for k in (
                "source_sha256", "semantic_sha256", "public_records_sha256"))):
        raise ValueError("Inconsistent observed series")
    doc = f"docs/sources/potenza-private-trial-{day}.md"
    label = f"{day.day} {('January February March April May June July August September October November December').split()[day.month-1]} {day.year}"
    item = dict(old, sha256=current["sha256"], reference_date=str(day), last_source_update=str(day),
                expected_source_rows=n, semantic_sha256=sig["semantic_sha256"],
                last_source_update_basis=f"Observed official mutable-source boundary on {label} after matching two independently archived responses. No edition timestamp or legal effect inferred.",
                notes=f"Private trial only. Keep the two matching archived responses and all source observations. See {doc}.")
    change = dict(count=n, statuses=statuses, parser=item["parser"], sha256=item["sha256"],
                  reference_date=str(day), records_sha256=sig["public_records_sha256"])
    target = dict(national, sources=[item if s["source_key"] == key else s for s in national["sources"]])
    return dict(config=dict(national, sources=[item]), changes={key: change}, parser_versions={key: "2"},
                robot_revision=revision, trial=dict(schema_version=1, review_document=doc,
                baseline_manifest_sha256=refresh.digest(selector), source_config_sha256=refresh.digest(target)))



def latest_preparation(source):
    """Wait only for an already running trusted measurement on this head."""
    workflow = "reviewed-successors.yml"
    path = (f"workflows/{workflow}/runs?branch=main&event=workflow_run"
            f"&head_sha={source['head_sha']}&per_page=5")
    for delay in (0, 20, 40, 60):
        if delay:
            time.sleep(delay)
        matches = [r for r in json.loads(api(path))["workflow_runs"]
                   if r["head_sha"] == source["head_sha"] and r["head_branch"] == "main"
                   and r["head_repository"]["full_name"] == os.environ["GITHUB_REPOSITORY"]
                   and r["path"] == ".github/workflows/" + workflow and r["event"] == "workflow_run"]
        if not matches:
            break
        run = max(matches, key=lambda r: int(r["id"]))
        if run["status"] == "completed" and run["conclusion"] == "success":
            return run
        if run["status"] not in {"queued", "in_progress", "pending", "requested"}:
            break
    raise ValueError("No matching protected preparation")


def successor_evidence(source, revision, selector):
    """Never borrow an older run or mix attempts when the latest result is unusable."""
    import prepare_refresh_trial as refresh
    run = source if archived(source) else latest_preparation(source)
    jobs = json.loads(api(f"runs/{run['id']}/jobs?filter=latest&per_page=100"))["jobs"]
    job, = [j for j in jobs if j["name"] == "successors" and j["conclusion"] == "success"
            and j["head_sha"] == run["head_sha"] and j["run_attempt"] == run["run_attempt"]]
    data = api(f"jobs/{job['id']}/logs").decode("utf-8-sig")
    result, = [json.loads(line) for line in refresh._lines(data)
               if line.startswith('{') and '"scope": "reviewed_successors"' in line]
    if result["revision"] != revision or result["selector"] != selector:
        raise ValueError("No matching protected preparation")
    print("reviewed_successors_run", run["id"], "job", job["id"])
    return result


def presence_backlog(work, census, series, robots, now):
    """Compare protected replacement evidence with the actual national product.

    The census compares tokens to the frozen archive. A later selection can
    already be online in presenze.json. Never use the archive gap as a clock
    for that product or treat the discovery of a pair as official publication.
    """
    from collections import Counter, defaultdict
    from datetime import date
    from statistics import mean, median
    from national_quality import evidence, time_of, timing

    roster = {x["authority"] for x in work}
    if (census.get("report_verified") is not True or roster != robots.keys()
            or len(roster) != census["roster"]):
        raise ValueError("Incomplete replacement scope")
    index = defaultdict(list)
    pins = defaultdict(set)
    for row in series:
        owner = row["authority_key"]
        if owner not in roster:
            raise ValueError("Unrecognised live authority")
        index[owner, row["register_key"], row["population_scope"]].append(row)
        if row["digest_basis"] == "raw":
            pins[owner].add(row["sha256"])
    receipts = {}
    for owner in roster:
        if robots[owner].get("authority_key") != owner:
            raise ValueError("Unrecognised capture authority")
        receipts[owner] = evidence(robots[owner], now, pins[owner])[0]
    elapsed = []
    for row in series:
        if row["digest_basis"] == "raw":
            t = timing(receipts[row["authority_key"]].get(row["sha256"]))
            if t["hours"] is not None:
                elapsed.append(t["hours"] * 3600)

    counts = Counter()
    pairs = []
    seen = set()
    for item in work:
        if "version" not in item:
            continue
        owner, register = item["authority"], item["register"]
        if item["version"] in seen:
            raise ValueError("Duplicate replacement")
        seen.add(item["version"])
        hint = census["replacements"]["results"][owner]
        originals = item["originals"]
        if (hint["state"] != "review_replacement_pair" or originals != hint["originals"]
                or set(originals) != {"applicant", "listed"} or len(set(originals.values())) != 2
                or not all(re.fullmatch("[a-f0-9]{64}", s) for s in originals.values())):
            raise ValueError("Replacement evidence mismatch")
        robot = robots[owner]
        checked = time_of(robot.get("checked_at"), now)
        complete = (checked and checked == time_of(robot.get("last_successful_check_at"), now)
                    and (now - checked).total_seconds() <= 86400
                    and robot.get("status") in {"baseline", "changed", "unchanged"}
                    and not robot.get("errors") and not robot.get("pending_urls"))
        roles = {}
        for role, digest in sorted(originals.items()):
            rows = index[owner, register, role]
            result = roles[role] = dict(state="not_comparable")
            if len(rows) != 1 or rows[0]["digest_basis"] != "raw":
                continue
            row = rows[0]
            if row["sha256"] == digest:
                result["state"] = "online"
                continue
            result["state"] = "different_bytes"
            if not complete or not receipts[owner].get(digest):
                continue
            matches = [r for url, r in robot.get("resources", {}).items()
                       if url in robot.get("discovered_documents", ())
                       and url in robot.get("captured_urls", ())
                       and r.get("sha256") == r.get("archived_sha256") == digest
                       and time_of(r.get("last_checked_at"), now) == checked]
            if len(matches) != 1:
                continue
            doc = matches[0]
            if not any(e.get("sha256") == digest and e.get("http_status") == 200
                       and e.get("source_key") == owner + "-robot-discovery"
                       and e.get("capture_id") and e["capture_id"] in doc.get("capture_ids", ())
                       and time_of(e.get("captured_at"), now)
                       and e.get("byte_size") == doc.get("byte_size") and doc.get("byte_size")
                       for e in doc.get("capture_history", ())):
                continue
            check = hint.get("document_checks", {}).get(role, {})
            if (check.get("comparison") != "different_tokens"
                    or check.get("date_signal") not in {"concordant", "margin_only", "label_only"}
                    or row["date_basis"] != "source_reference"):
                continue
            try:
                current = date.fromisoformat(row["reference_date"])
                proposed = date.fromisoformat(check.get("candidate_date"))
            except (TypeError, ValueError):
                continue
            if current < proposed <= checked.date():
                result.update(state="later_candidate", signal=check["date_signal"],
                              live_date=current.isoformat(), candidate_date=proposed.isoformat(),
                              edition_gap_days=(proposed-current).days)
        states = {v["state"] for v in roles.values()}
        category = ("online" if states == {"online"} else
                    "both_later" if states == {"later_candidate"} else
                    "one_later" if "later_candidate" in states else
                    "not_comparable" if "not_comparable" in states else "review")
        counts[category] += 1
        pairs.append(dict(authority=owner, register=register, version=item["version"], roles=roles,
                          category=category, pair_wait_hours=item.get("waiting_hours"),
                          next_action=item["action"]))
    pairs.sort(key=lambda x: (("both_later", "one_later", "review", "not_comparable", "online").index(
        x["category"]), x["pair_wait_hours"] is None, -(x["pair_wait_hours"] or 0), x["authority"]))
    return dict(authorities=len(roster), authorities_with_pair=len({x["authority"] for x in pairs}),
                pairs=len(pairs), classifications=dict(counts), series=len(series),
                link_to_capture_seconds=dict(n=len(elapsed),
                    mean=round(mean(elapsed), 3) if elapsed else None,
                    median=round(median(elapsed), 3) if elapsed else None),
                official_to_first_publication=None, details=pairs)


def report_presence_backlog(result):
    print(json.dumps(dict(presence_backlog=result), sort_keys=True))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as out:
            out.write("\n## Confronto con il registro delle presenze\n\n"
                      f"{result['authorities_with_pair']} autorità con coppie candidate su "
                      f"{result['authorities']} esaminate. La verifica riguarda soltanto le coppie "
                      "con impronte per ruolo. L’assenza di una coppia non certifica l’aggiornamento. "
                      "Le ore decorrono dalla prima acquisizione di entrambi gli allegati. "
                      "Il divario fra date non misura il ritardo di pubblicazione. "
                      "I confronti di contenuto usano l’archivio congelato.\n\n"
                      "| Registro | Esito | Iscritte | Domande | Ore dalla coppia |\n"
                      "|---|---|---|---|---:|\n")
            for item in result["details"]:
                def label(role):
                    r = item["roles"][role]
                    return (f"{r['live_date']} → {r['candidate_date']} ({r['signal']})"
                            if r["state"] == "later_candidate" else r["state"])
                hours = item["pair_wait_hours"]
                out.write(f"| {item['register']} | {item['category']} | {label('listed')} | "
                          f"{label('applicant')} | {hours if hours is not None else '—'} |\n")


def compare_waiting(work, wait, reference, cohorts):
    """Keep exits from the queue visible. The comparison cannot certify releases."""
    from datetime import datetime
    from statistics import median
    from edition_pipeline import edition_key

    def stamp(value):
        when = datetime.fromisoformat(value)
        if when.utcoffset() is None:
            raise ValueError("Naive queue timestamp")
        return when

    def period(values):
        ordered = sorted(values)
        return dict(n=len(ordered), median=round(median(ordered), 3) if ordered else None,
                    p95=round(ordered[(95*len(ordered) - 1) // 100], 3) if ordered else None)

    now, before = stamp(wait["as_of"]), stamp(reference["as_of"])
    if (before > now or not reference["pairs"] or not re.fullmatch("[a-f0-9]{40}", reference["revision"])
            or not re.fullmatch("public-data-[0-9]+-[0-9]+", reference["release_tag"])
            or not re.fullmatch(r"https://github\.com/colazeta/italian-anti-mafia-whitelist/actions/"
                                r"runs/[1-9][0-9]*/job/[1-9][0-9]*", reference["review_url"])):
        raise ValueError("Unverified queue reference")
    known = {edition_key(r["authority"], r["register"], r["originals"]): r for r in cohorts}
    seen, seen_scopes = set(), set()
    current = {}
    routes = {}
    for r in work:
        key = (r["authority"], r.get("register"))
        if key in routes:
            raise ValueError("Ambiguous route")
        routes[key] = r
        if "version" not in r:
            continue
        if r["version"] != edition_key(*key, r["originals"]):
            raise ValueError("Unverified route version")
        if r["action"] != "watch_selected":
            current[r["version"]] = r
    if type(wait["pending_pairs"]) is not int or len(current) != wait["pending_pairs"]:
        raise ValueError("Waiting denominator mismatch")
    previous_age, current_age, blocked_age = [], [], []
    counts = Counter()
    exits = []
    for row in reference["pairs"]:
        version = row["version"]
        key = (row["authority"], row["register"])
        match = known.get(version)
        if (version in seen or key in seen_scopes or not match or (match["authority"], match["register"]) != key
                or set(match["originals"]) != {"listed", "applicant"}):
            raise ValueError("Untracked or repeated baseline version")
        seen.add(version)
        seen_scopes.add(key)
        acquired = stamp(row["acquired_pair_at"])
        if acquired > before:
            raise ValueError("Future acquisition")
        route = routes.get(key, {})
        if version in current:
            latest = current[version].get("acquired_pair_at")
            if latest and stamp(latest) == acquired:
                counts["same_pair"] += 1
                previous_age.append((before - acquired).total_seconds())
                current_age.append((now - acquired).total_seconds())
            else:
                counts["same_pair_unmatched_clock"] += 1
            continue
        if not route:
            reason = "missing_route"
        elif route["action"] in {"recover_check", "recover_original_check"}:
            reason = "check_incomplete"
            blocked_age.append((now - acquired).total_seconds())
        elif route.get("version") == version and route["action"] == "watch_selected":
            reason = "watch_selected"
        elif "version" in route:
            reason = "different_version"
        else:
            reason = "other_route"
        counts[reason] += 1
        exits.append(dict(authority=key[0], register=key[1], version=version, reason=reason))
    added = len(current.keys() - seen)
    if counts.total() != len(seen) or len(seen) - len(exits) + added != len(current):
        raise ValueError("Queue movement imbalance")
    return dict(reference=reference["review_url"], prior_as_of=before.isoformat(),
                as_of=now.isoformat(), previous=len(seen), current=len(current), added=added,
                exited=exits, status=dict(counts), previous_age_seconds=period(previous_age),
                current_age_seconds=period(current_age), incomplete_age_seconds=period(blocked_age),
                incomplete_48h_from_discovery=sum(v >= 48*3600 for v in blocked_age),
                delivery_credit=None)


def report_waiting(production):
    from edition_pipeline import load_cohorts
    reference = json.loads(Path("docs/operations/edition-queue-reference.json").read_bytes())
    report = compare_waiting(production["work"], production["acquisition_wait"], reference, load_cohorts())
    print(json.dumps(dict(queue_comparison=report), sort_keys=True))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as out:
            out.write(f"\n## Confronto con la [coda di riferimento]({report['reference']})\n\n"
                      f"{report['previous']} coppie iniziali, {report['added']} nuove rispetto al riferimento, "
                      f"{len(report['exited'])} uscite, {report['current']} visibili. "
                      "Un’uscita non dimostra una pubblicazione. "
                      "Le attese decorrono dalla prima acquisizione dei due allegati.\n\n")
            for label, key in (("Coppie comuni al primo controllo", "previous_age_seconds"),
                               ("Stesse coppie ora", "current_age_seconds"),
                               ("Coppie sospese per controllo incompleto", "incomplete_age_seconds")):
                ages = report[key]
                times = (f"mediana {ages['median']/3600:.2f} h, p95 {ages['p95']/3600:.2f} h"
                         if ages["n"] else "tempi n.d.")
                out.write(f"- {label} · {ages['n']} · {times}\n")
            for item in report["exited"]:
                out.write(f"- {item['register']} · `{item['version'][:12]}` · {item['reason']}\n")


def prepare(root, revision, report=None, live_series=None):
    import prepare_refresh_trial as refresh
    run = select_transform()
    print("archive_refresh_run" if archived(run) else "transform_run",
          run["id"], "attempt", run["run_attempt"], "head", run["head_sha"])
    inputs, summary = jobs_for(run, revision, include_summary=True)
    if report is not None:
        from edition_pipeline import review
        source = (f'https://github.com/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/'
                  f'{int(run["id"])}/job/{summary["verification_job"]}')
        production, packets = review(report, inputs, summary, source)
        if any(item['action']=='review_physical_profile' for item in production['work']):
            from edition_pipeline import follow_measurement
            try:
                result = successor_evidence(run, revision, summary['selector'])
            except (ValueError, KeyError, TypeError, RuntimeError):
                print("successor_measurement_pending")
            else:
                follow_measurement(production['work'], result, summary, inputs, root)
                from collections import Counter
                production['actions'] = dict(Counter(item['action'] for item in production['work']))
        if live_series is not None:
            from datetime import datetime
            report_presence_backlog(presence_backlog(
                production["work"], summary, live_series, inputs[2]["robots"],
                datetime.fromisoformat(production["acquisition_wait"]["as_of"])))
        report_waiting(production)
        for item in production.pop("work"):
            print(json.dumps(dict(edition_route=item), sort_keys=True))
        print(json.dumps(dict(edition_pipeline=production), sort_keys=True))
        # Never export private drafts or source URLs. Pin the exact proposal
        # and re-create it only with the same trusted run, state and selector.
        packet_dir = root / 'bindings'
        packet_dir.mkdir()
        from edition_pipeline import write_review_packet
        for key in sorted(packets):
            write_review_packet(refresh.digest(packets[key]), key, packets, packet_dir / (key+'.json'))
    for name in refresh.queue.HTML_PAIRS:
        try:
            draft = refresh.prepare(name, *inputs)
        except (KeyError, ValueError, TypeError, AttributeError):
            print(name, "hold_for_review")
            continue
        if draft:
            with (root / (name + ".json")).open("x") as out:
                json.dump(draft, out)
            print(name, "private_draft_for_review", refresh.digest(draft))
        else:
            print(name, "already_compared")

    try:
        draft = potenza_draft(summary, inputs)
        if draft:
            with (root / "potenza.json").open("x") as out:
                json.dump(draft, out)
            print("potenza private_draft_for_review", refresh.digest(draft))
        else:
            print("potenza", summary["selected_refresh"]["trial_comparisons"].get(
                "potenza-combined", {}).get("state", "no_comparison"))
    except (ValueError, KeyError, TypeError, AttributeError):
        print("potenza hold_for_review")


# Only literal, known guard names may leave the job. Other exceptions can
# contain private capture fields, commands, signed URLs or parser input.
SAFE_GUARDS = frozenset({
    "Untrusted transform", "Changed refresh inputs", "Stale robot state",
    "Expected robot-triggered transform", "No completed robot transform",
    "Missing or ambiguous transform job", "Incomplete protected refresh step",
    "Different selector, revision or incomplete readback",
    "Unavailable Actions evidence", "Ambiguous first edition route",
    "Incomplete first edition routes", "Incomplete readback",
    "Live national register mismatch", "Incomplete national readback",
    "Inconsistent national coverage", "Incomplete evidence routing",
    "Unverified national inputs", "Coverage report has moved",
    "Incomplete national plan", "Incomplete selected series",
    "Mismatched first edition evidence", "Not a diagnostic report",
})


def report_blocked(name, exc):
    if type(exc) in (SupersededInputs, UnknownAncestor):
        exc = ValueError("Changed refresh inputs")
    reason = "unclassified"
    if (type(exc) in (ValueError, RuntimeError) and len(exc.args) == 1
            and type(exc.args[0]) is str and exc.args[0] in SAFE_GUARDS):
        reason = exc.args[0]
    print(name, "blocked", type(exc).__name__, reason)


# Only finite routing labels are emitted. Never infer a population from a
# renewal, a web form, an older workbook or a repeated sector document.
MAPPING_ACTIONS = {
    "isernia": "find_separate_application_evidence",
    "livorno": "review_combined_status_column",
    "mantova": "verify_consultation_target",
    "monza-e-della-brianza": "separate_register_from_portal_manual",
    "nuoro": "distinguish_application_from_update",
    "pavia": "review_combined_status_column",
    "rimini": "compare_full_list_and_sector_copies",
    "terni": "verify_current_workbook_application_cells",
    "vercelli": "verify_current_documents_by_role",
}


def national_review(files, receipt, robots, archive, ledger):
    """Split the archive backlog using only the two confirmed national exports."""
    from hashlib import sha256
    from collections import Counter, defaultdict

    if (set(files) != {"presenze.csv", "presenze.json"}
            or receipt["files"] != {k: sha256(v).hexdigest() for k, v in files.items()}):
        raise ValueError("Incomplete national readback")
    data = json.loads(files["presenze.json"])
    rows = data["series"]
    roster = {r["authority_key"] for r in robots}
    selected = {r["authority_key"] for r in archive}
    coverage = {}
    populations = defaultdict(Counter)
    counts = Counter()
    for row in rows:
        key, status = row["authority_key"], row.get("coverage", "national")
        if (key not in roster or status not in {"national", "documentary_only", "corporate_only"}
                or coverage.setdefault(key, status) != status
                or type(row["presences"]) is not int or row["presences"] < 0):
            raise ValueError("Inconsistent national coverage")
        counts[key] += row["presences"]
        if status != "national":
            role = row["population_scope"]
            if role not in {"listed", "applicant"}:
                raise ValueError("Invalid partial population")
            populations[key][role] += row["presences"]
    partial = coverage.keys() - selected
    absent = roster - coverage.keys()
    if (len(roster) != len(robots) or {k for k, v in coverage.items() if v == "national"} != selected
            or len({r["source_key"] for r in rows}) != len(rows)
            or not counts or min(counts.values()) <= 0
            or len(partial) != data["partial_authorities"]
            or not len(coverage) == data["authorities"] == receipt["authorities"]
            or not sum(counts.values()) == data["total"] == receipt["total"]
            or receipt["series"] != len(rows) or receipt["latest"] != data["latest"]):
        raise ValueError("Inconsistent national coverage")

    # Routing evidence is separate from coverage. Retain every regime, even
    # when the same authority has a second, separately governed population.
    from white_list_archive.acquisition.source_population_coverage import (
        NEXT_GATES, RESOLVE_EVIDENCE_CONFIGURATION)
    allowed = {*NEXT_GATES.values(), RESOLVE_EVIDENCE_CONFIGURATION}
    gates = defaultdict(dict)
    if (ledger.get("automation_routing_complete") is not True
            or len(ledger["scopes"]) != ledger["register_scope_count"]):
        raise ValueError("Incomplete evidence routing")
    for scope in ledger["scopes"]:
        key, regime = scope["authority_key"], scope["regime_code"]
        if (scope.get("automation_routing_complete") is not True or key not in roster
                or regime in gates[key] or scope.get("automation_next_gate") not in allowed
                or not re.fullmatch(r"[a-z0-9-]+", key)
                or not re.fullmatch(r"[A-Za-z0-9_-]+", regime)):
            raise ValueError("Incomplete evidence routing")
        gates[key][regime] = scope["automation_next_gate"]

    def route(key):
        return dict(authority=key, coverage=coverage.get(key, "absent"),
                    automation_next_gate=gates.get(key, {}))

    # Order each list by evidence readiness. No mapped scope means the
    # populations still need discovery, not that the source is unpublished.
    order = ("RESOLVE_EVIDENCE_CONFIGURATION", "RESOLVE_ROLE_OR_AUTHORITY_CONFLICT",
             "REVIEW_SOURCE_PARSER_AND_APPROVAL",
             "COMPLETE_OR_REVIEW_DOCUMENT_EVIDENCE_PAIR", "ACQUIRE_AND_REVIEW_DOCUMENT_EVIDENCE")

    def priority(key):
        return next((i for i, gate in enumerate(order) if gate in gates.get(key, {}).values()),
                    len(order)), key

    # A missing regime is not a fabricated regime in the per-register map.
    # Rebuild from the actual ledger on each run, so a resolved authority
    # disappears immediately even when its partial coverage stays unchanged.
    missing_scopes = roster - gates.keys()
    mapping_review = dict(inventory_authorities=len(gates), register_scopes=len(ledger["scopes"]),
                          pending=[dict(authority=k, coverage=coverage.get(k, "absent"),
                                        next_action=MAPPING_ACTIONS.get(k, "review_documentary_roles"))
                                   for k in sorted(missing_scopes, key=lambda k: (k not in absent, k))])
    # No positive count is evidence of a complete role. Preserve a zero
    # published count separately from a missing group in the public export.
    partial_counts = {k: dict(populations[k]) for k in sorted(partial)}
    both = sum(all(values.get(role, 0) > 0 for role in ("listed", "applicant"))
               for values in partial_counts.values())
    if any(sum(partial_counts[k].values()) != counts[k] for k in partial):
        raise ValueError("Partial counts mismatch")
    # Published observations do not discharge outstanding evidence work.
    # Include non-routine regimes even when an authority already has rows.
    maintenance = "MAINTAIN_APPROVED_SOURCES_AND_CHECK_FRESHNESS"
    selected_reviews = [route(k) for k in sorted(selected, key=priority)
                        if not gates.get(k) or set(gates[k].values()) != {maintenance}]
    return dict(authorities=len(roster), archive_selected=len(selected), mapping_review=mapping_review,
                selected_reviews=selected_reviews, partial_counts=partial_counts,
                partial_with_both_roles=both,
                national_presences_verified=receipt, absent=len(absent), partial=len(partial),
                first_presence=[route(k) for k in sorted(absent, key=priority)],
                extend_coverage=[route(k) for k in sorted(partial, key=priority)],
                delivery_credit=None)


def series_timeline(series, reports, now, published_at=None):
    """Match only raw document identities. Deployment is the current release, not first publication."""
    from collections import defaultdict
    from datetime import datetime, timezone

    wanted = {(r["authority_key"], r["sha256"]) for r in series if r["digest_basis"] == "raw"}
    history = defaultdict(list)
    for owner, robot in reports.items():
        for resource in robot.get("resources", {}).values():
            for event in resource.get("capture_history", ()):
                key = (owner, event.get("sha256"))
                if (key not in wanted or event.get("http_status") != 200
                        or not event.get("capture_id") or not event.get("captured_at")):
                    continue
                try:
                    when = datetime.fromisoformat(event["captured_at"])
                except (TypeError, ValueError):
                    continue
                if when.tzinfo and when <= now:
                    history[key].append(when.astimezone(timezone.utc))
    for row in series:
        times = history.get((row["authority_key"], row["sha256"]), []) if row["digest_basis"] == "raw" else []
        observed = row["reference_date"] if row["date_basis"] == "observation" else None
        first = min(times).isoformat() if times else None
        if observed and (not first or observed < first[:10]):
            first = observed
        yield dict(authority=row["authority_key"], source=row["source_key"],
                   edition_date=row["reference_date"] if row["date_basis"] == "source_reference" else None,
                   first_observed_at=first, last_acquired_at=max(times).isoformat() if times else None,
                   release_published_at=published_at)


def attachment_inventory(series, roster, robots, now):
    """Count link occurrences by authority, independently of paired-list reviews."""
    from collections import Counter, defaultdict
    from datetime import timedelta
    from statistics import mean, median
    from national_quality import HASH, KEY, assessment, time_of

    if not roster or robots.keys() - roster or not all(KEY.fullmatch(k) for k in roster):
        raise ValueError("Incomplete attachment scope")
    selected = defaultdict(set)
    for row in series:
        if row["authority_key"] not in roster:
            raise ValueError("Unrecognised attachment owner")
        if row["digest_basis"] == "raw":
            selected[row["authority_key"]].add(row["sha256"])

    elapsed, rows, totals = [], [], Counter()
    for owner in sorted(roster):
        robot = robots.get(owner, {"authority_key": owner})
        if robot.get("authority_key") != owner:
            raise ValueError("Incorrect attachment owner")
        checked = time_of(robot.get("checked_at"), now)
        complete = "controllo" not in assessment([], [], robot, now)["issues"]
        links = set(robot.get("discovered_documents", ()))
        observations = robot.get("document_observations", {})
        counts = Counter(links=len(links), matched=0, other=0, unverified=0,
                         new_links=0, other_new=0, recently_unseen=0, multiple_bodies=0)
        if complete:
            for url in observations.keys() - links:
                last = time_of(observations[url].get("last_seen_at"), now)
                if last and checked - timedelta(hours=48) <= last < checked:
                    counts["recently_unseen"] += 1
        for url in links:
            meta = robot.get("resources", {}).get(url, {})
            info = observations.get(url, {})
            digest = meta.get("sha256")
            start = time_of(info.get("first_seen_at"), now)
            if (not checked or time_of(info.get("last_seen_at"), now) != checked or not start
                    or start > checked or url not in robot.get("captured_urls", ())
                    or time_of(meta.get("last_checked_at"), now) != checked
                    or meta.get("resolved_url") != url or not HASH.fullmatch(digest or "")
                    or meta.get("archived_sha256") != digest or type(meta.get("byte_size")) != int
                    or meta["byte_size"] <= 0):
                counts["unverified"] += 1
                continue
            events = [e for e in meta.get("capture_history", ()) if e.get("http_status") == 200
                      and e.get("capture_id") and HASH.fullmatch(e.get("sha256") or "")
                      and time_of(e.get("captured_at"), now)]
            hits = [e for e in events if e["sha256"] == digest
                    and e.get("byte_size") == meta["byte_size"]]
            if not any(e["capture_id"] in meta.get("capture_ids", ()) for e in hits):
                counts["unverified"] += 1
                continue
            match = digest in selected[owner]
            counts["matched" if match else "other"] += 1
            if complete and checked - start <= timedelta(hours=48):
                counts["new_links"] += 1
                counts["other_new"] += int(not match)
            first = min(time_of(e["captured_at"], now) for e in hits)
            if len({e["sha256"] for e in events}) > 1:
                counts["multiple_bodies"] += 1
            elif complete and start <= first:
                elapsed.append((first - start).total_seconds())
        totals.update(counts)
        rows.append(dict(authority=owner, complete=complete, **counts))

    return dict(authorities=len(rows), with_links=sum(bool(r["links"]) for r in rows),
                complete=sum(r["complete"] for r in rows), missing=len(roster - robots.keys()), **totals,
                link_to_capture_seconds=dict(n=len(elapsed),
                    mean=round(mean(elapsed), 3) if elapsed else None,
                    median=round(median(elapsed), 3) if elapsed else None,
                    by_48h=sum(t <= 48 * 3600 for t in elapsed)), details=rows)


def report_attachments(out, result):
    print(json.dumps(dict(attachment_inventory=result), sort_keys=True))
    out.write("\n## Collegamenti agli allegati per autorità\n\n"
              f"{result['missing']} autorità senza riscontro del robot. "
              f"{result['links']} URL in {result['with_links']} autorità su {result['authorities']}. "
              f"{result['matched']} con impronta nel registro, {result['other']} con altra impronta, "
              f"{result['unverified']} da verificare. I collegamenti possono riguardare modulistica, "
              "copie o edizioni storiche. Una differenza non dimostra un ritardo. "
              "Le ultime due colonne richiedono un controllo completo e usano le 48 ore precedenti "
              "il controllo di ciascuna autorità. Un link non ritrovato richiede conferma.\n\n"
              "| Autorità | Completo | URL | Stessa impronta | Altra | Da verificare | "
              "Nuovi con altra impronta | Non ritrovati di recente |\n"
              "|---|---|---:|---:|---:|---:|---:|---:|\n")
    for item in result["details"]:
        a, b = (item["other_new"], item["recently_unseen"]) if item["complete"] else ("—", "—")
        ok = "sì" if item["complete"] else "no"
        out.write(f"| {item['authority']} | {ok} | {item['links']} | {item['matched']} | "
                  f"{item['other']} | {item['unverified']} | {a} | {b} |\n")


def partial_diagnostics(reports, catalog):
    for robot in catalog:
        key = robot["authority_key"]
        state = reports.get(key, {})
        if state.get("status") != "partial":
            continue
        pages = robot["landing_pages"]
        sources = [s["url"] for s in robot["sources"]]
        issues = []
        for err in state.get("errors", []):
            url = err.get("url")
            role = ("page" if url in pages else "source" if url in sources else "other")
            stage = err.get("stage")
            code = err.get("http_status")
            name = err.get("error")
            issues.append(dict(role=role, index=(pages.index(url) if role == "page" else
                               sources.index(url) if role == "source" else None),
                               stage=stage if stage in ("acquisition", "archive", "discovery",
                               "response_validation", "state_validation") else "other",
                               http=code if type(code) is int else None,
                               error=name if name in ("HTTPError", "ValueError", "URLError",
                               "TimeoutError", "RuntimeError", "ConnectionError") else "other"))
        yield dict(authority=key, pending=len(state.get("pending_urls", [])), issues=issues)


def partial_recovery(report, robot, now):
    """Separate usable archived evidence from a failed poll. Never schedule a retry."""
    from national_quality import HASH, time_of

    owner = robot["authority_key"]
    if report.get("authority_key") != owner or report.get("status") != "partial":
        raise ValueError("Unexpected partial report")
    checked = time_of(report.get("checked_at"), now)
    resources = report.get("resources", {})
    captured = set(report.get("captured_urls", []))
    pending = set(report.get("pending_urls", []))
    errors = report.get("errors", [])
    failed = {e.get("url") for e in errors}
    discovery = owner + "-robot-discovery"

    def receipts(url, role, source, current):
        item = resources.get(url, {})
        at = time_of(item.get("last_checked_at"), now)
        sha = item.get("sha256")
        size = item.get("byte_size")
        if (not checked or not at or at > checked or item.get("role") != role
                or item.get("resolved_url") != url or not HASH.fullmatch(sha or "")
                or item.get("archived_sha256") != sha or type(size) is not int or size <= 0):
            return None
        if current:
            if at != checked or url not in captured or url in failed or url in pending:
                return None
        elif at >= checked:
            return None
        limit = now if current else checked
        events = [(e["capture_id"], time_of(e.get("captured_at"), limit))
                  for e in item.get("capture_history", [])
                  if e.get("source_key") == source and e.get("http_status") == 200
                  and e.get("sha256") == sha and e.get("byte_size") == size
                  and isinstance(e.get("capture_id"), str) and e["capture_id"]]
        hits = [(cid, t) for cid, t in events
                if t and t >= at and cid in item.get("capture_ids", [])]
        if not hits:
            return None
        # Only a second, earlier receipt with a distinct ID counts as corroboration.
        latest, stamp = max(hits, key=lambda pair: pair[1])
        return sha, any(t and t < stamp and cid != latest for cid, t in events)

    counts = Counter()
    for source in robot["sources"]:
        url = source["url"]
        if url in pending:
            counts["pending_sources"] += 1
        hit = receipts(url, "source", source["source_key"], True)
        if hit:
            counts["captured_sources"] += 1
            counts["same_as_approved"] += int(hit[0] == source.get("approved_sha256"))
        elif url in failed or url in pending:
            prior = receipts(url, "source", source["source_key"], False)
            if prior and prior[1] and HASH.fullmatch(source.get("approved_sha256") or ""):
                counts["prior_distinct_repeated"] += int(prior[0] != source["approved_sha256"])

    hubs = {u for u in robot["landing_pages"] if receipts(u, "landing", discovery, True)}
    known = {s.get("approved_sha256") for s in robot["sources"]}
    for url in set(report.get("discovered_documents", [])):
        seen = report.get("document_observations", {}).get(url, {})
        if seen.get("landing_page") not in hubs or time_of(seen.get("last_seen_at"), now) != checked:
            continue
        hit = receipts(url, "candidate", discovery, True)
        if hit and hit[1] and hit[0] not in known:
            counts["hub_candidates_repeated"] += 1
    forbidden = sum(e.get("http_status") == 403 for e in errors)
    transport = sum(e.get("stage") == "acquisition" and e.get("error") == "URLError"
                    and e.get("http_status") is None for e in errors)
    return dict(configured_sources=len(robot["sources"]), forbidden=forbidden, transport=transport,
                **{k:counts[k] for k in ("pending_sources", "captured_sources", "same_as_approved",
                                         "prior_distinct_repeated", "hub_candidates_repeated")})


def report_partial_recovery(out, reports, catalog, now):
    rows = []
    by_owner = {r["authority_key"]: r for r in catalog}
    for issue in partial_diagnostics(reports, catalog):
        owner = issue["authority"]
        robot = by_owner[owner]
        result = partial_recovery(reports[owner], robot, now)
        print(json.dumps(dict(partial_diagnostic=dict(issue, recovery=result)), sort_keys=True))
        rows.append((owner, result))
    if not rows:
        return
    out.write("\n## Recupero dei controlli parziali\n\n"
              "Esaminare le copie in archivio. Nessun recupero autorizza un rilascio o un nuovo "
              "tentativo dopo un 403. Le varianti precedenti riguardano fonti fallite o pendenti. "
              "Le varianti e i candidati richiedono due ricevute distinte degli stessi byte.\n\n"
              "| Autorità | HTTP 403 | URLError | Fonti pendenti | Fonti acquisite nel controllo | "
              "Di cui con impronta approvata | Varianti precedenti | Candidati da pagina riletta |\n"
              "|---|---:|---:|---:|---:|---:|---:|---:|\n")
    for owner, r in rows:
        out.write(f"| {owner} | {r['forbidden']} | {r['transport']} | {r['pending_sources']} | "
                  f"{r['captured_sources']}/{r['configured_sources']} | {r['same_as_approved']} | "
                  f"{r['prior_distinct_repeated']} | {r['hub_candidates_repeated']} |\n")


def release_time(deployed):
    if not deployed:
        return None
    run = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())["workflow_run"]
    if not run.get("id") or not run.get("run_attempt"):
        return None
    try:
        path = f"runs/{int(run['id'])}/attempts/{int(run['run_attempt'])}/jobs?per_page=100"
        job, = [j for j in json.loads(api(path))["jobs"] if j["name"] == "deploy"
                and j["head_sha"] == deployed and j["conclusion"] == "success"]
        return job["completed_at"]
    except (RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


def freshness_summary(series, scopes, roster, reports, now):
    """Report source age separately from polling and approval, without raw robot output."""
    from collections import Counter, defaultdict
    from datetime import date, datetime, timezone
    from statistics import median

    def stamp(value):
        if not value:
            return None
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None or parsed > now:
            raise ValueError("Invalid check timestamp")
        return parsed.astimezone(timezone.utc)

    groups = defaultdict(list)
    gates = defaultdict(list)
    ages = []
    observed = 0
    for item in series:
        key = item["authority_key"]
        day = date.fromisoformat(item["reference_date"])
        age = (now.date() - day).days
        if key not in roster or age < 0:
            raise ValueError("Invalid publication reference")
        if item["date_basis"] == "source_reference":
            ages.append(age)
            label = f"{day} ({age} g)"
        elif item["date_basis"] == "observation":
            observed += 1
            label = f"oss. {day}"
        else:
            raise ValueError("Unknown date basis")
        groups[key].append((item["source_key"], label))
    for scope in scopes:
        gates[scope["authority_key"]].append((scope["regime_code"], scope["automation_next_gate"]))

    totals = Counter()
    table = []
    for key in sorted(roster):
        report = reports.get(key, {})
        checked = stamp(report.get("checked_at"))
        success = stamp(report.get("last_successful_check_at"))
        status = report.get("status", "missing")
        if status not in {"changed", "unchanged", "partial", "missing"}:
            status = "other"
        if not checked or (now - checked).total_seconds() > 86400:
            status = "stale" if checked else "missing"
        totals[status] += 1
        approved = bool(gates[key]) and all(
            action == "MAINTAIN_APPROVED_SOURCES_AND_CHECK_FRESHNESS" for _, action in gates[key])
        totals["approved"] += int(approved)
        priority = (status not in {"missing", "stale", "partial", "other"}, approved, key)
        dates = "<br>".join(f"{source} · {day}" for source, day in sorted(groups[key]))
        actions = "<br>".join(f"{regime} · {action}" for regime, action in sorted(gates[key]))
        def fmt(t):
            return t.strftime("%Y-%m-%d %H:%M") if t else "—"
        table.append((priority, f"| {key} | {status} | {fmt(checked)} | {fmt(success)} | "
                      f"{dates or '—'} | {actions or 'Verificare mappatura'} |"))
    summary = [
        f"\n## Tempestività al {now.date()} UTC",
        "",
        f"{len(roster)} autorità, {totals['approved']} con tutti i regimi censiti approvati.",
        f"Serie con riferimento di fonte {len(ages)}, età mediana {median(ages) if ages else '—'} giorni, "
        f"oltre 90 giorni {sum(n > 90 for n in ages)}. Sole osservazioni escluse dal calcolo {observed}.",
        "Controlli · " + ", ".join(f"{k} {totals[k]}" for k in sorted(totals) if k != "approved"),
        "",
        "Stale indica un tentativo più vecchio di 24 ore. Changed può riguardare la sola pagina. "
        "L’età della fonte non misura il ritardo rispetto a una nuova edizione ufficiale.",
        "",
        "| Autorità | Esito | Tentativo UTC | Ultimo successo UTC | Serie e date | Azione per regime |",
        "|---|---|---|---|---|---|",
    ]
    return "\n".join(summary + [line for _, line in sorted(table)]) + "\n"


def confirm_during_rollout(confirm):
    """Retry the complete byte comparison once during a concurrent Pages push."""
    try:
        return confirm(public_snapshot.PAGES_URL)
    except ValueError as exc:
        if str(exc) != "Live national register mismatch" or not os.environ.get("GH_TOKEN"):
            raise
        runs = json.loads(api("workflows/public-pages.yml/runs?branch=main&event=push&per_page=5"))
        if not any(run["status"] in {"queued", "in_progress", "waiting", "pending"}
                   for run in runs["workflow_runs"]):
            raise
        print("National register differs during Pages rollout. Rechecking in 180 seconds.")
        time.sleep(180)
        return confirm(public_snapshot.PAGES_URL)


def verify_national(*, with_inputs=False):
    from verify_documentary_publication import confirm_presences
    from white_list_archive.publishing.presences import exports

    receipt = confirm_during_rollout(confirm_presences)
    files = exports(Path("data/publication"))
    robots = json.loads(Path("data/source_registry/prefecture_robots.json").read_bytes())["robots"]
    archive = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    ledger = json.loads(Path("data/monitoring/source_population_evidence.json").read_bytes())
    review = national_review(files, receipt, robots, archive, ledger)
    if with_inputs:
        return review, (json.loads(files["presenze.json"])["series"], ledger["scopes"],
                        {robot["authority_key"] for robot in robots})
    return review


def pages_event():
    """Only a successful trusted Pages push can request a delivery-only check."""
    if os.environ.get("GITHUB_EVENT_NAME") != "workflow_run":
        return None
    run = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())["workflow_run"]
    if run["name"] != "Public retro portal":
        return None
    if (run["path"] != ".github/workflows/public-pages.yml" or run["head_branch"] != "main"
            or run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]
            or run["event"] != "push" or run["conclusion"] != "success"
            or not re.fullmatch("[0-9a-f]{40}", run["head_sha"])):
        raise ValueError("Untrusted Pages receipt")
    return run["head_sha"]


def deployment_superseded(sha):
    """main can advance while a previous build is deploying."""
    subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], check=True)
    # Scope the comparison to all inputs of the two exports and the selector.
    # An unrelated commit on main must not invalidate a deploy receipt.
    from white_list_archive.publishing.presences import PARTIAL, SELECTION
    trials = [f"data/publication/archive_trials/{key}.json" for key in sorted(SELECTION.keys() | PARTIAL.keys())]
    decisions = [f"docs/publication/societa/editions/{key}.json" for key in sorted(PARTIAL)]
    result = subprocess.run(["git", "diff", "--quiet", "--no-ext-diff", sha, "HEAD", "--",
                             "data/publication/public_snapshot.json", "data/publication/multi_prefecture_pilot.json",
                             *trials, *decisions,
                             "data/publication/documentary/venezia-2026-12-18.json",
                             "data/publication/documentary/vibo-listed-2026-12-28.json",
                             "data/publication/documentary/vicenza-2026-12-28.json",
                             "data/publication/documentary/la-spezia-2026-12-26.json",
                             "src/white_list_archive/publishing/presences.py",
                             "src/white_list_archive/publishing/observations.py",
                             "src/white_list_archive/publishing/documentary_depth.py"])
    if result.returncode not in (0, 1):
        result.check_returncode()
    return result.returncode == 1


def review_summary(queue):
    """One line per authority, retaining each regime and no source records."""
    mapping = queue["mapping_review"]
    n = queue["national_presences_verified"]
    lines = ["## Registro nazionale", "",
             f"{n['total']} presenze in {n['series']} elenchi · {n['authorities']}/{queue['authorities']} autorità "
             f"di cui {queue['partial']} parziali · {queue['absent']} senza presenze",
             "", f"Inventario delle fonti · {mapping['inventory_authorities']}/{queue['authorities']} autorità "
             f"e {mapping['register_scopes']} ambiti. I dati pubblicati possono avere verifiche ancora aperte.",
             "", f"{queue['partial_with_both_roles']} delle {queue['partial']} autorità parziali hanno "
             "presenze in entrambi i ruoli. Il trattino indica un gruppo assente, lo zero un gruppo senza "
             "presenze pubblicate.",
             "", "| Priorità | Autorità | Copertura | Iscrizioni | Domande | Ambito e controllo successivo |",
             "|---|---|---|---:|---:|---|"]
    pending = {r["authority"]: r["next_action"] for r in mapping["pending"]}
    for group, label in (("first_presence", "Prima presenza"), ("extend_coverage", "Estensione"),
                         ("selected_reviews", "Riesame delle fonti")):
        for row in queue[group]:
            key = row["authority"]
            if not re.fullmatch("[a-z0-9-]+", key):
                raise ValueError("Incomplete evidence routing")
            gates = row["automation_next_gate"]
            action = "<br>".join(f"{r} · `{g}`" for r,g in sorted(gates.items())) if gates else pending[key]
            roles = queue["partial_counts"].get(key, {})
            listed, applicant = (roles.get(role, "—") for role in ("listed", "applicant"))
            lines.append(f"| {label} | {key} | {row['coverage']} | {listed} | {applicant} | {action} |")
    return "\n".join(lines) + "\n"


def cohort_readback(series, root=Path(".")):
    """Compare exact raw inputs without granting delivery credit to any product."""
    from edition_pipeline import edition_key, load_cohorts, load_progress, progress

    work, docs = load_cohorts(root), load_progress(root)
    metrics = progress(work, docs, root)
    selected = Counter((s["authority_key"], s["register_key"], s["population_scope"], s["sha256"])
                       for s in series if s["digest_basis"] == "raw")
    versions = {}

    def add(owner, register, originals, verified):
        version = edition_key(owner, register, originals)
        counts = [selected[owner, register, role, digest] for role, digest in originals.items()]
        matched = counts.count(1)
        if max(counts) > 1:
            alignment = "ambiguous"
        elif matched == len(counts):
            alignment = "all"
        else:
            alignment = "partial" if matched else "none"
        row = versions.setdefault(version, dict(authority=owner, register=register,
                                  version=version, raw_match=alignment, roles=len(counts),
                                  matched_roles=matched, products={}))
        for product in metrics:
            if verified or product not in row["products"]:
                row["products"][product] = "verified" if verified else "acquired"
        return row

    for item in work:
        add(item["authority"], item["register"], item["originals"], item["verified"])
    documented = set()
    for doc in docs:
        if doc["version"] in documented:
            raise ValueError("Repeated edition progress")
        documented.add(doc["version"])
        path = root / "data/publication/archive_trials" / (doc["trial"] + ".json")
        sources = json.loads(path.read_bytes())["config"]["sources"]
        row = add(sources[0]["authority_key"], sources[0]["register_key"],
                  {s["population_scope"]: s["sha256"] for s in sources}, True)
        for product in metrics:
            proof = doc["products"].get(product, {})
            row["products"][product] = ("live" if "live_job" in proof else
                                        "approved" if proof else "validated")
    rows = sorted(versions.values(), key=lambda r: (r["authority"], r["register"], r["version"]))
    for product, totals in metrics.items():
        stages = ("acquired", "verified", "validated", "approved", "live")
        counts = Counter(r["products"][product] for r in rows)
        if any(sum(counts[s] for s in stages[i:]) != totals[stage] for i, stage in enumerate(stages)):
            raise ValueError("Edition stage mismatch")
    return rows


def cohort_summary(rows):
    lines = ["", "## Edizioni tracciate per prodotto", "",
             "Impronte raw coincidenti per autorità, registro e ruolo nel registro delle presenze. "
             "Le fasi indicano l’ultima prova documentata per prodotto. Un riscontro dei byte "
             "non approva una consegna. Per più corrispondenze la verifica resta ambigua.", "",
             "| Autorità | Registro | Versione | Ruoli raw | Esito | Storico | Schede | Aggregati |",
             "|---|---|---|---:|---|---|---|---|"]
    for row in rows:
        stage = row["products"]
        lines.append(f'| {row["authority"]} | {row["register"]} | `{row["version"][:12]}` | '
                     f'{row["matched_roles"]}/{row["roles"]} | {row["raw_match"]} | '
                     f'{stage["register"]} | {stage["companies"]} | {stage["aggregates"]} |')
    return "\n".join(lines) + "\n"


def main():
    deployed = pages_event()
    if deployed and deployment_superseded(deployed):
        print(json.dumps(dict(mode="superseded_deployment", deployed=deployed, delivery_credit=None)))
        return 0
    selector = json.loads(Path("data/publication/public_snapshot.json").read_bytes())
    revision = subprocess.check_output(["git", "rev-parse", "refs/remotes/origin/robot-state"], text=True).strip()
    print("robot_revision", revision, "selector", selector["release_tag"])
    failed = []
    waiting = None
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        current = {}
        live_series = None
        def published():
            # The durable cohort is readable even when the new sweep is pending.
            from edition_pipeline import load_cohorts, load_progress, progress
            print(json.dumps(dict(tracked_editions=progress(load_cohorts(),load_progress())),sort_keys=True))

        def coverage():
            report = json.loads(subprocess.check_output([sys.executable, "scripts/coverage_queue.py"],
                                                        stderr=subprocess.DEVNULL))
            if report["robot_revision"] != revision or report["selector"] != selector["release_tag"]:
                raise ValueError("Coverage report has moved")
            current.update(report)
            print(json.dumps(report, separators=(",", ":")))

        def reuse():
            result = subprocess.check_output([sys.executable, "-m", "white_list_archive.acquisition.reuse_queue",
                                              "--prepare-in", str(root / "reuse")], stderr=subprocess.DEVNULL)
            print(json.dumps(json.loads(result)))

        def national():
            nonlocal live_series
            review, inputs = verify_national(with_inputs=True)
            live_series = inputs[0]
            print(json.dumps(dict(national_review=review), sort_keys=True))
            editions = cohort_readback(live_series)
            print(json.dumps(dict(edition_readback=editions), sort_keys=True))
            if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
                with Path(summary).open("a", encoding="utf-8") as file:
                    file.write(review_summary(review))
                    file.write(cohort_summary(editions))
                    from datetime import datetime, timezone
                    state = json.loads(subprocess.check_output(
                        ["git", "show", revision + ":state.json"], stderr=subprocess.DEVNULL))
                    file.write(f"\nRobot `{revision}` · selezione `{selector['release_tag']}`\n")
                    now = datetime.now(timezone.utc)
                    file.write(freshness_summary(*inputs, state["robots"], now))
                    if inputs[2]:
                        report_attachments(file, attachment_inventory(inputs[0], inputs[2], state["robots"], now))
                    catalog = json.loads(Path("data/source_registry/prefecture_robots.json").read_bytes())
                    report_partial_recovery(file, state["robots"], catalog["robots"], now)
                    file.write("\n## Date per serie (UTC)\n\n| Serie | Riferimento fonte | Prima osservazione nota | Ultima acquisizione | Rilascio Pages |\n|---|---|---|---|---|\n")
                    for row in series_timeline(inputs[0], state["robots"], now, release_time(deployed)):
                        print(json.dumps(dict(series_dates=row)))
                        file.write("| " + " | ".join(row[k] or "—" for k in (
                            "source", "edition_date", "first_observed_at", "last_acquired_at",
                            "release_published_at")) + " |\n")

        def live():
            result = public_snapshot.verify_live(selector)
            if len(result["live_files_verified"]) != 5:
                raise ValueError("Incomplete readback")
            print(json.dumps(result), "live=5/5")

        checks = [("tracked", published), ("national", national)]
        if deployed:
            print("deployment_readback", deployed, "refresh_requires_separate_census")
        else:
            checks.extend([("coverage", coverage), ("reuse", reuse),
                           ("refresh", lambda: prepare(root, revision, current or None, live_series))])
        checks.append(("pages", live))
        for name, operation in checks:
            try:
                operation()
            except CensusInProgress as pending:
                if name != "refresh":
                    raise
                waiting = dict(run=pending.run_id, attempt=pending.attempt,
                               resume_on=pending.resume_on, approvals=0, publications=0)
                print(json.dumps(dict(refresh_pending=waiting)))
                if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
                    with Path(summary).open("a", encoding="utf-8") as file:
                        file.write(f"\n## Aggiornamento in attesa\n\nCensimento {pending.run_id}, "
                                   f"tentativo {pending.attempt}. La coda riparte al completamento. "
                                   "Nessuna nuova pubblicazione.\n")
            except Exception as exc:
                failed.append(name)
                report_blocked(name, exc)
    mode = "deployment_readback" if deployed else "refresh_pending" if waiting else "review_only"
    print(json.dumps(dict(mode=mode, blocked=failed, delivery_credit=None)))
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
