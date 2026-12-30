"""Synthetic archive, clocks and Actions metadata. No extra jobs or network."""
from collections import Counter
import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path

import pytest

REV = "a" * 40
ROB = "b" * 40
TAG = "public-data-111-1"
NOW = "2026-12-29T04:30:07+00:00"
PREFIX = "2026-12-29T04:30:"
SHA = dict(listed="c" * 64, applicant="d" * 64)
BASE = dict(revision=REV, release_tag=TAG,
            review_url="https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50/job/300")


@pytest.fixture(scope="module")
def reader():
    with pytest.MonkeyPatch.context() as mp:
        for folder in ("scripts", "research"):
            mp.syspath_prepend(str(Path(folder).resolve()))
        import queue_receipt
        import queue_readback
        import national_readback

        yield queue_readback, queue_receipt, national_readback


def document(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


@pytest.fixture
def sample(reader, tmp_path, monkeypatch):
    q, collector, national = reader
    monkeypatch.chdir(tmp_path)
    checked = "2026-12-29T03:30:07Z"
    start = "2026-12-23T04:30:07+00:00"
    before = "2026-12-26T04:30:07+00:00"
    robots = {}
    groups = []
    work, known = [], []
    for key in ["uno", "due", "tre", "quattro"]:
        events = [dict(sha256=sha, captured_at=time, http_status=200, byte_size=60, source_key=key+"-robot-discovery")
                  for sha, time in zip(SHA.values(), ["2026-12-01T04:30:07Z", before if key == "uno" else start])]
        robots[key] = dict(authority_key=key, resources={"r": dict(capture_history=events)})
        if key == "quattro":
            work.append(dict(authority=key, register=None, action="review_link_labels"))
            continue
        register = key+"-ordinary"
        groups.append(dict(authority_key=key, register_key=register))
        current = dict(authority=key, register=register, originals=SHA.copy(), verified=False,
                       version=q.editions.edition_key(key, register, SHA))
        known.append(current)
        if key == "tre":
            work.append(dict(authority=key, register=register, action="recover_original_check"))
            continue
        work.append(dict(current, action="review_physical_profile" if key == "uno" else "review_dates_or_contents"))
    document("data/publication/multi_prefecture_pilot.json", dict(sources=groups))
    document("docs/operations/edition-cohorts/baseline.json", dict(BASE, editions=known))
    reference = dict(BASE, as_of="2026-12-27T01:00:00Z",
                     pairs=[dict(row, acquired_pair_at=before if i == 0 else start) for i, row in enumerate(known)])
    document("docs/operations/edition-queue-reference.json", reference)
    wait = q.editions.prioritise_waiting(work, robots, datetime.fromisoformat(NOW))
    work[0]["action"] = "repair_source_reader"  # follow_measurement changes the label after sorting
    comp = q.operations.compare_waiting(work, wait, reference, known)
    summary = dict(acquisition_wait=wait, actions=dict(Counter(r["action"] for r in work)),
                   authorities=4, selected_registers=3, missing=1,
                   cohort="documented_replacement_pairs_and_tracked_progress", cohort_versions=3,
                   conversion=q.editions.progress(work+known, []))
    state = json.dumps(dict(robots=robots)).encode()
    digest = hashlib.sha256(state).hexdigest()
    meta = dict(q.JOB, source=5, source_attempt=2, run=6, job=11, attempt=1, code=REV, robot=ROB,
                selector=TAG, state=digest, started=PREFIX+"06Z", finished=PREFIX+"08Z")
    packet = dict(meta=meta, work=work, comparison=comp, summary=summary)
    context = dict(selector=TAG, robot_sha256=digest, ciclo_robot=dict(checked_at=checked), indicatori={}, limiti=[])
    return context, [dict(id=key) for key in robots], robots, packet


def test_replay_preserves_stage_order_and_incomplete_exits(reader, sample):
    q, _, _ = reader
    context, owners, robots, packet = sample
    before = copy.deepcopy(packet)
    q.attach(context, owners, robots, packet, ROB)
    assert packet == before
    routing = context["operativita"]
    assert routing["attesa"]["pending_pairs"] == 2
    assert routing["confronto"]["status"] == {"same_pair": 2, "check_incomplete": 1}
    assert routing["confronto"]["delivery_credit"] is None
    assert routing["ambiti"][0]["id"] == "uno"
    assert routing["ambiti"][0]["ore_dalla_scoperta"] == 72
    assert routing["ambiti"][1]["ore_dalla_scoperta"] == 144
    assert routing["ambiti"][0]["registro"] == "uno-ordinary"
    assert routing["ambiti"][0]["esito_registro"] is None
    assert all(r["azioni_coda"] for r in owners)
    assert context["indicatori"]["edizioni_registro"]["denominatore"] is None
    assert context["indicatori"]["eta_48h"]["numeratore"] == 2
    assert context["indicatori"]["azioni"]["numeratore"] == 4
    with pytest.raises(ValueError):
        q.attach(context, owners, robots, packet, ROB)


@pytest.mark.parametrize("defect", ["absent", "swapped", "other", "selective", "valid"])
def test_standalone_queue_requires_the_tracked_pair_without_job_timings(reader, sample, defect):
    q, _, _ = reader
    context, owners, robots, packet = sample
    row = packet["work"][0]
    row.update(action="resume_tracked_review", trial="uno-tracked")
    packet["summary"]["actions"] = dict(Counter(r["action"] for r in packet["work"]))
    sources = [dict(authority_key=row["authority"], register_key=row["register"], source_key="uno-"+role,
                    parser="example", population_scope=role, sha256=value)
               for role, value in row["originals"].items()]
    if defect == "swapped":
        sources[0]["sha256"], sources[1]["sha256"] = sources[1]["sha256"], sources[0]["sha256"]
    if defect == "other":
        sources[0]["authority_key"] = "due"
    if defect == "selective":
        sources[1]["parser"] = "selective_test"
    if defect != "absent":
        document("data/publication/archive_trials/uno-tracked.json", dict(config=dict(sources=sources)))
    if defect == "valid":
        q.attach(context, owners, robots, packet, ROB)
        assert context["operativita"]["attesa"]["pending_pairs"] == 2
        assert context["operativita"]["ambiti"][0]["esito_registro"] is None
    else:
        with pytest.raises(ValueError):
            q.attach(context, owners, robots, packet, ROB)
        assert "operativita" not in context and not context["indicatori"]
        assert not any("azioni_coda" in r for r in owners)


@pytest.mark.parametrize("target,path,value", [
    ("meta", "mode", "waiting"), ("meta", "run", True), ("meta", "source_attempt", 0),
    ("meta", "conclusion", "failure"), ("meta", "robot", REV), ("meta", "selector", "other"),
    ("meta", "branch", "feature"), ("meta", "code", "a" * 39), ("meta", "distribution", 0),
    ("meta", "state", "d" * 64), ("meta", "step", "deploy"), ("meta", "started", PREFIX+"08Z"),
    ("meta", "finished", PREFIX+"06Z"), ("meta", "finished", PREFIX+"08"), ("meta", "extra", "text"),
    ("summary", "authorities", 3), ("summary", "missing", True), ("summary", "cohort_versions", 2),
    ("comparison", "delivery_credit", 1), ("comparison", "previous", 2), ("comparison", "exited", []),
    ("first", "verified", 0), ("first", "version", "c" * 64), ("first", "acquired_pair_at", NOW),
    ("first", "waiting_hours", 24), ("first", "authority", "due"), ("first", "register", "due-ordinary"),
    ("first", "action", "resume_product_review"), ("first", "action", "watch_selected"),
    ("first", "action", "unknown"), ("first", "products", {}), ("first", "extra", "not a permitted field"),
    ("first", "originals", {"listed_and_applicant": "a" * 64}), ("last", "action", "repair_source_reader"),
])
def test_mutations_fail_before_output(reader, sample, target, path, value):
    q, _, _ = reader
    context, owners, robots, packet = sample
    obj = {"first": packet["work"][0], "last": packet["work"][-1]}.get(target, packet.get(target))
    obj[path] = value
    with pytest.raises(ValueError):
        q.attach(context, owners, robots, packet, ROB)
    assert "operativita" not in context and not context["indicatori"]
    assert not any("azioni_coda" in r for r in owners)


@pytest.mark.parametrize("error", ["future", "missing", "extra", "wrong", "reordered", "roles", "owner"])
def test_scopes_and_role_receipts(reader, sample, error):
    q, _, _ = reader
    context, owners, robots, packet = sample
    if error == "future":
        context["ciclo_robot"]["checked_at"] = PREFIX + "09Z"
    elif error == "missing":
        packet["work"].pop()
    elif error == "extra":
        packet["work"].append(packet["work"][0])
    elif error == "wrong":
        robots["uno"]["authority_key"] = "due"
    elif error == "reordered":
        packet["work"][:2] = packet["work"][1::-1]
    elif error == "roles":
        robots["uno"]["resources"]["r"]["capture_history"][1]["http_status"] = 403
    else:
        owners.pop()
    with pytest.raises(ValueError):
        q.attach(context, owners, robots, packet, ROB)


def execution(reader, sample):
    q, collector, national = reader
    context, _, robots, packet = sample
    meta = packet["meta"]
    repo = dict(full_name=collector.REPO)
    shared = dict(status="completed", conclusion="success", head_branch="main", head_sha=REV)
    run = dict(shared, id=6, run_attempt=1, name=meta["flow"], event="workflow_run",
               repository=repo, head_repository=repo, path=".github/workflows/operational-queues.yml")
    src = dict(run, id=5, run_attempt=2, event="push", name="Reviewed edition preparation",
               path=".github/workflows/reviewed-successors.yml")
    step = dict(name=meta["step"], number=5, status="completed", conclusion="success",
                started_at=meta["started"], completed_at=meta["finished"])
    job = dict(shared, id=11, run_id=6, run_attempt=1, workflow_name=meta["flow"], name="reconcile",
               started_at=PREFIX+"01Z", completed_at=PREFIX+"10Z", steps=[step])
    lines = [PREFIX+"02.000Z " + REV, PREFIX+"06.000Z " + collector.TRIGGER]
    outputs = [f"robot_revision {ROB} selector {TAG}", f"archive_refresh_run 5 attempt 2 head {REV}",
               dict(selector=TAG, robot_revision=ROB), dict(publications=0),
               dict(queue_comparison=packet["comparison"])]
    outputs.extend(dict(edition_route=dict(item, private_draft="EXCLUDED")) for item in packet["work"])
    outputs.extend([dict(edition_pipeline=packet["summary"]), dict(mode="review_only", blocked=[], delivery_credit=None)])
    lines.extend(PREFIX+"07.000Z " + (o if isinstance(o, str) else json.dumps(o)) for o in outputs)
    lines += [PREFIX+"09.000Z " + json.dumps(dict(selector="earlier")), "EXCLUDED"]
    report = dict(checked_at=context["ciclo_robot"]["checked_at"], selector=TAG, robot_sha256=context["robot_sha256"])
    return dict(job=job, run=run, src=src, step=step, text="\n".join(lines), report=report,
                state=json.dumps(dict(robots=robots)).encode())


def check(job, e, **kwargs):
    def api(path):
        assert path == "runs/5/attempts/2"
        return e["src"]
    return job.reduce_job(e["job"], e["run"], e["text"], api, e["state"], e["report"], ROB, **kwargs)


def test_log_reduction_and_attempts(reader, sample, monkeypatch, tmp_path):
    q, c, _ = reader
    e = execution(reader, sample)
    assert check(c, e) == sample[-1]
    monkeypatch.setattr(c, "compare", lambda *_: (e["report"], None))
    (tmp_path / "ref").write_text(ROB + "\n")
    (tmp_path / "state.json").write_bytes(e["state"])
    paths = {"jobs/11": json.dumps(e["job"]), "runs/6/attempts/1": json.dumps(e["run"]),
             "runs/5/attempts/2": json.dumps(e["src"]), "jobs/11/logs": e["text"]}
    assert c.collect(tmp_path, 11, paths.__getitem__) == sample[-1]
    out = tmp_path / "reviewed.log"
    out.write_text(paths.pop("jobs/11/logs"))
    actual = c.collect(tmp_path, 11, paths.__getitem__, local_log=out)
    assert actual == sample[-1]
    assert "EXCLUDED" not in json.dumps(actual)


@pytest.mark.parametrize("target,field,value", [
    ("step", "status", "waiting"), ("step", "conclusion", "failure"), ("step", "name", "other"),
    ("step", "started_at", PREFIX+"08Z"), ("step", "completed_at", PREFIX+"06Z"),
    ("job", "conclusion", "skipped"), ("job", "run_attempt", 2), ("job", "workflow_name", "copy"),
    ("job", "head_sha", ROB), ("job", "name", "refresh"), ("job", "head_branch", "robot-state"),
    ("job", "completed_at", PREFIX+"07Z"), ("job", "run_id", 7), ("job", "id", True),
    ("run", "path", "elsewhere"), ("run", "event", "workflow_dispatch"), ("run", "run_attempt", True),
    ("run", "head_repository", dict(full_name="another/project")), ("run", "repository", dict(full_name="fork")),
    ("src", "name", "Other"), ("src", "event", "workflow_run"), ("src", "status", "in_progress"),
    ("src", "conclusion", "cancelled"), ("src", "head_branch", "elsewhere"), ("src", "id", 4),
    ("src", "run_attempt", 1), ("src", "head_sha", ROB), ("src", "path", "fork.yml"),
    ("report", "selector", "other"), ("report", "robot_sha256", "d" * 64),
])
def test_unverified_metadata_is_rejected(reader, sample, target, field, value):
    e = execution(reader, sample)
    e[target][field] = value
    with pytest.raises(ValueError):
        check(reader[1], e)


@pytest.mark.parametrize("before,after", [
    ("archive_refresh_run", "transform_run"), ("robot_revision ", "invalid "),
    ("attempt 2 head " + REV, "attempt 2 head " + ROB), (REV + "\n", ROB + "\n"),
    ("##[group]Run python", "unexpected trigger"), ('"publications": 0', '"publications": 1'),
    ('"mode": "review_only"', '"mode": "waiting"'), ('"blocked": []', '"blocked": ["gate"]'),
    ('"delivery_credit": null', '"delivery_credit": false'), ('"blocked": []', '"blocked": [], "blocked": []'),
    ('"edition_pipeline":', '"extra":'), ('"verified": false', '"verified": true'),
])
def test_unverified_log_is_rejected(reader, sample, before, after):
    e = execution(reader, sample)
    assert before in e["text"]
    e["text"] = e["text"].replace(before, after, 1)
    with pytest.raises((KeyError, ValueError)):
        check(reader[1], e)


@pytest.mark.parametrize("needle", ["##[group]", "archive_refresh_run", "robot_revision ", "edition_pipeline",
                                    "edition_route", "review_only", REV+"\n"])
def test_duplicate_records(reader, sample, needle):
    e = execution(reader, sample)
    row = next(r for r in e["text"].splitlines() if needle.strip() in r)
    e["text"] += "\n" + row
    with pytest.raises(ValueError):
        check(reader[1], e)
