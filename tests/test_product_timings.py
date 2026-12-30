"""Synthetic public metadata, including reused roles, shared jobs and an unchanged URL."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import UUID

import pytest

sys.path.insert(0, str(Path("research").resolve()))
import product_timings as p

TRIAL = p.quality.REPO + "/actions/runs/10/job/100"
LIVE = p.quality.REPO + "/actions/runs/11/job/110"
TAG = "public-data-80-1"
NOW = p.TWO_DAYS + 13


def at(seconds):
    return (datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds)).isoformat()


def encode(state):
    return (json.dumps(dict(schema_version=1, robots=state), indent=2, ensure_ascii=False) + "\n").encode()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def step(title, start, end):
    return dict(name=title, started_at=at(start), completed_at=at(end), conclusion="success")


def job(run, start, end, steps):
    return dict(id=run*10, run_id=run, run_attempt=1, head_sha="e"*40, conclusion="success",
                started_at=at(start), completed_at=at(end), steps=steps)


def receipt(key, digest, seconds):
    uid = UUID(bytes=sha256(f"{key}{digest}{seconds}".encode()).digest()[:16])
    return dict(source_key=key, sha256=digest, capture_id=str(uid), byte_size=100,
                http_status=200, captured_at=at(seconds))


@pytest.fixture
def sample(tmp_path):
    publication = tmp_path/"data/publication"
    write(publication/"public_snapshot.json", {"release_tag": TAG})
    robots, work, cohort = {}, [], []
    for owner, entries in {
        "a": [("listed", "a", 10), ("applicant", "b", 13)],
        "b": [("listed", "c", 20), ("applicant", "c", 22)],
        "c": [("listed", "d", NOW-60), ("applicant", "e", NOW-20)],
        "d": [("listed_and_applicant", "f", 25)],
    }.items():
        robot = robots[owner] = dict(authority_key=owner, resources={}, document_observations={})
        original, sources = {}, []
        for role, char, seconds in entries:
            digest = original[role] = char*64
            url = "https://private.invalid/"+char
            key = owner+"-"+role
            sources.append(dict(source_key=key, authority_key=owner, register_key="ordinary", resource_url=url,
                                sha256=digest, population_scope=role, parser="fixture"))
            resource = robot["resources"].setdefault(url, dict(sha256=digest, archived_sha256=digest,
                byte_size=100, resolved_url=url, capture_history=[]))
            robot["document_observations"][url] = {"first_seen_at": at(0)}
            recorded = owner+"-robot-discovery" if owner in ("a", "c") else key
            resource["capture_history"] += [receipt(recorded, digest, seconds+3), receipt(recorded, digest, seconds)]
        pin = dict(authority=owner, register="ordinary", originals=original, verified=owner=="a")
        version = p.editions.edition_key(owner, "ordinary", original)
        if owner in ("a", "c"):
            cohort.append(pin)
            row = dict(pin, version=version, action="review_dates_or_contents")
        else:
            row = dict(authority=owner, action="watch_selected")
        work.append(row)
        if owner == "c":
            continue
        counts = dict(listed=15, pending=12, renewal_update_in_progress=10)
        trial = dict(config=dict(sources=sources), changes=dict(example=dict(statuses=counts)))
        trial_hash = p.editions.digest(trial)
        write(publication/"archive_trials"/(owner+".json"), trial)
        decision = p.quality.REPO+"/pull/1"
        summary = dict(authority=owner, total=37, **counts)
        product = dict(aggregates=dict(decision=decision, live_job=LIVE, verified_files=5,
            aggregate=dict(summary, proof=TRIAL), sha256=p.editions.digest(summary)))
        if owner == "a":
            product["companies"] = dict(sha256="0"*64, decision=decision, live_job=LIVE, verified_files=5)
            write(tmp_path/"docs/publication/societa/review_receipts/a.json",
                  dict(trial_sha256=trial_hash, private_trial_verified=True, private_readback=True,
                       corporate_projection=dict(sha256="0"*64)))
            row.update(trial=owner, action="resume_product_review",
                       products=dict(aggregates="live", companies="live", register="validated"))
        doc = dict(trial=owner, trial_sha256=trial_hash, release_tag=TAG, version=version,
                   trial_job=TRIAL, products=product)
        write(tmp_path/"docs/operations/edition-progress"/(owner+".json"), doc)

    write(tmp_path/"docs/operations/edition-cohorts/baseline.json",
          dict(release_tag=TAG, review_url=TRIAL, revision="a"*40, editions=cohort))
    wait = p.editions.prioritise_waiting(work, robots, p._time(at(NOW)))
    conversion = p.editions.progress(p.editions.load_cohorts(tmp_path)+work,
                                     p.editions.load_progress(tmp_path), tmp_path)
    summary = dict(authorities=len(robots), actions=dict(Counter(r["action"] for r in work)),
                   acquisition_wait=wait, cohort_versions=len(cohort), conversion=conversion)
    meta = dict(run=234, attempt=1, job=345, source=123, source_attempt=2, flow="White List operational queues",
                step="Reconcile selected data and prepare private reviews", branch="main",
                robot="e"*40, state=sha256(encode(robots)).hexdigest(), code="b"*40, selector=TAG,
                started=at(NOW-5), finished=at(NOW+1), conclusion="success", mode="review_only", distribution=False)
    jobs = [job(10, 30, 65, [step(p.TRIAL, 40, 60)]),
            job(11, 77, 105, [step(p.DEPLOY[0], 80, 90), step(p.CHECK, 92, 95),
                              step(p.LIVE, 96, 97), step(p.CORPORATE, 98, 102)])]
    return dict(queue=dict(meta=meta, work=work[::-1], summary=summary), robots=robots, jobs=jobs, root=tmp_path)


def test_activity_and_product_proofs_are_counted_by_their_own_units(sample):
    before = deepcopy(sample)
    result = p.build(**sample)
    assert sample == before
    trials = result["trials"]["validated"]
    assert trials["versions"] == 3 and trials["step_per_job"] == p._stats([20])
    assert trials["receipt_to_start"] == p._stats([27, 18, 15])
    assert trials["role_to_start"]["listed"] == p._stats([30, 20])
    assert trials["role_to_start"]["applicant"] == p._stats([27, 18])
    assert trials["role_to_start"]["listed_and_applicant"] == p._stats([15])
    configured = result["capture"]["configured_trial"]
    assert configured["distinct_bodies"] == 2 and configured["versions"] == 2
    assert configured["role_spread"] == p._stats([2, None])
    pending = result["waiting"]
    assert pending["age"] == p._stats([p.TWO_DAYS, 20])
    assert pending["age_at_least_48h"] == p._stats([p.TWO_DAYS])
    assert pending["age_without_tracked_trial"] == p._stats([20])
    assert pending["validated_in_queue"] == pending["validated_at_least_48h"] == 1
    assert pending["receipt_at_least_48h"]["roles"]["listed"]["link_to_capture"] == p._stats([10])
    products = result["products"]
    aggregates = products["aggregates"]
    assert aggregates["trial_to_check"] == p._stats([37]*3)
    assert aggregates["receipt_to_check"] == p._stats([84, 75, 72])
    assert aggregates["trial_to_check_per_job_pair"] == p._stats([37])
    assert aggregates["trial_to_deploy"] == p._stats([20]*3)
    assert aggregates["deploy_to_check"] == p._stats([7]*3)
    assert aggregates["trial_to_job_end_upper_bound"] == p._stats([45]*3)
    assert aggregates["deploy_step_per_job"] == p._stats([10])
    assert aggregates["verification_step_per_job"] == p._stats([1])
    assert products["companies"]["trial_to_check"] == p._stats([42, None, None])
    assert products["companies"]["without_tracked_check"] == p._stats([None, NOW-60, NOW-60])
    assert products["register"]["trial_to_check"] == p._stats([None]*3)
    assert all(v["eligibility_to_first_delivery"] == p._stats([None]*3) for v in products.values())
    assert all(x == p._stats([None]*4) for x in result["unknown"].values())
    text = p.markdown(result)
    assert text.startswith("## ") and "n.d." in text and "validabilità" in text
    assert all(token not in text + json.dumps(result) for token in ("private.invalid", "capture_id",
                                                                   receipt("b-listed", "c"*64, 20)["capture_id"]))


def test_repeated_receipt_does_not_inflate_the_link_sample():
    first = p.Receipt(p._time(at(5)), p._time(at(0)), None)
    pairs = [p.Version(("same", "ordinary"), {"listed": "x", "applicant": str(t)},
                       {"listed": first, "applicant": p.Receipt(p._time(at(t)), None, "no_prior_observation")},
                       p._time(at(t))) for t in (6, 20)]
    summary = p._capture_summary(pairs)
    role = summary["roles"]["listed"]
    assert role["members"] == 2 and role["reused"] == 1
    assert role["link_to_capture"] == p._stats([5])
    assert role["capture_to_complete"] == p._stats([1, 15])
    assert summary["distinct_bodies"] == 3


def test_durations_use_the_integer_upper_rank_and_explicit_exclusions():
    assert p._stats([None, *range(1, 21)]) == dict(n=20, denominator=21, excluded=1,
                                                  median_seconds=10.5, p95_seconds=19)
    assert p._stats([])["p95_seconds"] is None
    assert p._elapsed(None, p._time(at(0))) is None
    with pytest.raises(ValueError):
        p._elapsed(p._time(at(1)), p._time(at(0)))


@pytest.mark.parametrize("reason", ["late", "missing", "old_digest", "current_digest", "redirect", "ambiguous"])
def test_failed_link_attribution_preserves_a_known_receipt_and_the_pair_age(sample, reason):
    robot = sample["robots"]["a"]
    url = "https://private.invalid/a"
    res = robot["resources"][url]
    if reason == "late":
        robot["document_observations"][url]["first_seen_at"] = at(12)
    elif reason == "missing":
        del robot["document_observations"][url]
    elif reason == "old_digest":
        res["capture_history"].append(receipt("a-robot-discovery", "f"*64, 1))
    elif reason == "current_digest":
        res["sha256"] = "b"*64
    elif reason == "redirect":
        res["resolved_url"] = "https://private.invalid/replaced"
    else:
        robot["resources"][url+"2"] = deepcopy(res)
    event = p._receipt(robot, "a"*64, "a-robot-discovery", p._time(at(NOW)))
    assert event.acquired == p._time(at(10)) and event.seen is None and event.exclusion


@pytest.mark.parametrize("key,value", [
    ("capture_id", None), ("source_key", "b-listed"), ("sha256", "d"*64),
    ("captured_at", at(NOW+1)), ("captured_at", "2026-12-01T10:00:00"), ("http_status", 403),
    ("byte_size", 0), ("byte_size", True),
])
def test_configured_role_requires_its_own_receipt_even_for_shared_bytes(sample, key, value):
    res = sample["robots"]["b"]["resources"]["https://private.invalid/c"]
    for entry in res["capture_history"]:
        if entry["source_key"] == "b-applicant":
            entry[key] = value
    sample["queue"]["meta"]["state"] = sha256(encode(sample["robots"])).hexdigest()
    result = p.build(**sample)
    assert result["trials"]["configured_trial"]["receipt_to_start"]["excluded"] == 1
    assert result["trials"]["configured_trial"]["role_to_start"]["listed"]["n"] == 1


@pytest.mark.parametrize("case", ["missing_jobs", "missing_trial", "missing_check", "missing_deploy", "v5"])
def test_only_the_proved_step_is_timed(sample, case):
    jobs = sample["jobs"]
    if case == "missing_jobs":
        jobs.clear()
    elif case == "missing_trial":
        jobs[0]["steps"] = []
    elif case == "missing_check":
        jobs[1]["steps"].pop()
    elif case == "missing_deploy":
        jobs[1]["steps"].pop(0)
    else:
        jobs[1]["steps"][0]["name"] = p.DEPLOY[1]
    result = p.build(**sample)
    corp = result["products"]["companies"]
    assert corp["credited"] == 1
    assert corp["trial_to_check"]["n"] == int(case in ("v5", "missing_deploy"))
    assert corp["trial_to_deploy"]["n"] == int(case == "v5")
    assert corp["trial_to_job_end_upper_bound"]["n"] == int(case not in ("missing_jobs", "missing_trial"))
    if case == "missing_check":
        assert result["products"]["aggregates"]["trial_to_check"]["n"] == 3
    if case == "missing_jobs":
        assert result["waiting"]["age"]["n"] == 2
        assert result["jobs"] == 0


@pytest.mark.parametrize("defect", ["state", "binding", "selector", "failed", "wrong_action", "cohort", "age",
                                    "version", "trial", "product", "job_repeat", "run", "sha", "attempt",
                                    "job_error", "step_error", "overlap", "duplicate_step", "after_queue",
                                    "trial_predates_acquisition", "duplicate_doc", "changed_trial"])
def test_drift_rejects_the_whole_enrichment_without_mutation(sample, defect):
    queue, jobs, root = sample["queue"], sample["jobs"], sample["root"]
    row, = [r for r in queue["work"] if r["authority"] == "a"]
    if defect == "state":
        queue["meta"]["state"] = "0"*64
    elif defect == "binding":
        sample["robots"]["a"]["authority_key"] = "b"
        queue["meta"]["state"] = sha256(encode(sample["robots"])).hexdigest()
    elif defect == "selector":
        queue["meta"]["selector"] = "public-data-99-9"
    elif defect == "failed":
        queue["meta"]["conclusion"] = "failure"
    elif defect == "wrong_action":
        row["action"] = "watch_selected"
    elif defect == "cohort":
        queue["summary"]["conversion"]["companies"]["live"] += 1
    elif defect == "age":
        row["waiting_hours"] = 47
    elif defect == "version":
        row["version"] = "f"*64
    elif defect == "trial":
        row["trial"] = "another"
    elif defect == "product":
        row["products"]["register"] = "live"
    elif defect == "job_repeat":
        jobs.append(deepcopy(jobs[0]))
    elif defect == "run":
        jobs[0]["run_id"] = 1
    elif defect == "sha":
        jobs[0]["head_sha"] = "public"
    elif defect == "attempt":
        jobs[0]["run_attempt"] = True
    elif defect == "job_error":
        jobs[0]["conclusion"] = "failure"
    elif defect == "step_error":
        jobs[1]["steps"][1]["conclusion"] = "skipped"
    elif defect == "overlap":
        jobs[1]["steps"][2]["started_at"] = at(92)
    elif defect == "duplicate_step":
        jobs[1]["steps"].append(deepcopy(jobs[1]["steps"][0]))
    elif defect == "after_queue":
        jobs[1]["completed_at"] = at(NOW+1)
    elif defect == "trial_predates_acquisition":
        jobs[0]["started_at"] = at(5)
        jobs[0]["steps"][0]["started_at"] = at(10)
    elif defect == "duplicate_doc":
        doc = root/"docs/operations/edition-progress/a.json"
        write(doc.with_name("another.json"), p._read(doc))
    else:
        doc = root/"data/publication/archive_trials/b.json"
        write(doc, dict(p._read(doc), unreviewed=True))
    before = deepcopy(sample)
    with pytest.raises(ValueError):
        p.build(**sample)
    assert before == sample


def test_one_receipt_cannot_be_spent_on_two_configured_roles(sample):
    history = sample["robots"]["b"]["resources"]["https://private.invalid/c"]["capture_history"]
    history[2]["capture_id"] = history[0]["capture_id"]
    sample["queue"]["meta"]["state"] = sha256(encode(sample["robots"])).hexdigest()
    with pytest.raises(ValueError):
        p.build(**sample)


def test_absent_pair_clock_stays_in_the_denominator(sample):
    robot = sample["robots"]["c"]
    del robot["resources"]["https://private.invalid/d"]
    q = sample["queue"]
    q["meta"]["state"] = sha256(encode(sample["robots"])).hexdigest()
    q["summary"]["acquisition_wait"] = p.editions.prioritise_waiting(
        q["work"], sample["robots"], p._time(at(NOW)))
    result = p.build(**sample)
    assert result["waiting"]["age"] == p._stats([p.TWO_DAYS, None])
    assert result["waiting"]["at_least_48h"] == 1
    assert result["waiting"]["by_role"]["applicant"]["n"] == 2


@pytest.mark.parametrize("defect", [None, "ref", "state_bytes", "duplicate_job_field", "malformed"])
def test_offline_cli_rechecks_exact_bytes_without_diagnostics(sample, monkeypatch, capsys, defect):
    root, q = sample["root"], sample["queue"]
    write(root/"queue.json", q)
    (root/"ref").write_text(q["meta"]["robot"] if defect != "ref" else "0"*40)
    raw = encode(sample["robots"])
    (root/"state.json").write_bytes(raw + (b" " if defect == "state_bytes" else b""))
    jobs = "\n".join(map(json.dumps, sample["jobs"]))
    if defect == "duplicate_job_field":
        jobs += '\n{"id":123,"id":"confidential-token"}'
    if defect == "malformed":
        jobs += "\nconfidential-token"
    (root/"jobs").write_text(jobs)
    build = p.build
    monkeypatch.setattr(p, "build", lambda queue, robots, jobs: build(queue, robots, jobs, root=root))
    args = [str(root/"queue.json"), str(root), "--jobs", str(root/"jobs")]
    if defect is None:
        p.main(args)
        result = json.loads(capsys.readouterr().out)
        assert result == build(**sample)
        p.main(args+["--markdown"])
        assert capsys.readouterr().out.strip() == p.markdown(result).strip()
    else:
        with pytest.raises(SystemExit):
            p.main(args)
        log = capsys.readouterr()
        assert not log.out and "confidential-token" not in log.err and "private.invalid" not in log.err


def _tracked_review(sample):
    q = sample["queue"]
    row, = [r for r in q["work"] if r["authority"] == "c"]
    row.update(trial="c-pending", action="resume_tracked_review")
    q["summary"]["actions"] = dict(Counter(r["action"] for r in q["work"]))
    path = sample["root"]/"data/publication/archive_trials/c-pending.json"
    sources = [dict(authority_key="c", register_key="ordinary", source_key="c-"+role, parser="fixture",
                    population_scope=role, sha256=sha, resource_url="https://private.invalid/"+sha[0])
               for role, sha in row["originals"].items()]
    write(path, dict(config=dict(sources=sources)))
    return row, path, sources


def test_tracked_review_without_progress_still_waits_for_validation(sample):
    baseline = p.build(**sample)
    row, path, sources = _tracked_review(sample)
    # A trial can cover other scopes. Only the exact pair can resume work.
    write(path, dict(config=dict(sources=sources+[dict(sources[0], authority_key="another")])))
    result = p.build(**sample)
    assert result == baseline
    assert row["trial"] not in json.dumps(result)
    assert result["waiting"]["validated_in_queue"] == 1
    assert result["waiting"]["age_without_tracked_trial"] == p._stats([20])
    assert result["trials"]["validated"]["versions"] == result["products"]["aggregates"]["credited"] == 3


@pytest.mark.parametrize("defect", ["name", "missing", "symlink", "action", "products", "no_trial",
                                    "listed", "applicant", "authority", "register", "duplicate_role",
                                    "missing_role", "duplicate_key", "bundle", "selective"])
def test_tracked_review_binds_the_named_trial_and_both_roles(sample, defect):
    q = sample["queue"]
    row, path, sources = _tracked_review(sample)
    if defect == "name":
        row["trial"] = "../archive_trials/c-pending"
    elif defect == "missing":
        row["trial"] = "missing"
    elif defect == "symlink":
        row["trial"] = "alias"
        path.with_name("alias.json").symlink_to(path)
    elif defect == "action":
        row["action"] = "review_dates_or_contents"
        q["summary"]["actions"] = dict(Counter(r["action"] for r in q["work"]))
    elif defect == "products":
        row["products"] = {}
    elif defect == "no_trial":
        del row["trial"]
    elif defect in ("listed", "applicant"):
        next(s for s in sources if s["population_scope"] == defect)["sha256"] = "0"*64
    elif defect in ("authority", "register"):
        sources[0][defect+"_key"] = "other"
    elif defect == "duplicate_role":
        sources.append(dict(sources[0], source_key="another"))
    elif defect == "missing_role":
        sources.pop()
    elif defect == "duplicate_key":
        sources[0]["source_key"] = sources[1]["source_key"]
    elif defect == "bundle":
        sources[0]["resources"] = {"part": {}}
    else:
        sources[1]["parser"] = "selective_xlsx"
    write(path, dict(config=dict(sources=sources)))
    with pytest.raises(ValueError):
        p.build(**sample)


@pytest.mark.parametrize("later_check", [False, True])
def test_cohort_repeated_preserves_review_evidence_but_never_adds_a_version(sample, later_check):
    baseline = p.build(**sample)
    root, q = sample["root"], sample["queue"]
    path = root/"docs/operations/edition-cohorts/baseline.json"
    batch = p._read(path)
    batch["editions"][1]["verified"] = later_check
    write(path.with_name("second.json"), batch)
    summary = q["summary"]
    if later_check:
        summary["conversion"] = p.editions.progress(q["work"]+p.editions.load_cohorts(root),
                                                    p.editions.load_progress(root), root)
    result = p.build(**sample)
    assert baseline == result
    assert result["capture"]["replacement"]["versions"] == summary["cohort_versions"] == 2
    summary["cohort_versions"] = 4
    with pytest.raises(ValueError):
        p.build(**sample)


@pytest.mark.parametrize("owner", ["a", "b", "c"])
def test_missing_or_unearned_progress_cannot_be_hidden_by_switching_action(sample, owner):
    q = sample["queue"]
    row, = [r for r in q["work"] if r["authority"] == owner]
    row["action"] = "resume_tracked_review" if owner != "c" else "resume_product_review"
    q["summary"]["actions"] = dict(Counter(r["action"] for r in q["work"]))
    with pytest.raises(ValueError):
        p.build(**sample)


def test_tracked_review_cannot_resume_a_mixed_population(sample, monkeypatch):
    row, _, _ = _tracked_review(sample)
    monkeypatch.setitem(p.population_scope.EXCLUDED_ROLES, row["originals"]["listed"], {"listed"})
    with pytest.raises(ValueError):
        p.build(**sample)
