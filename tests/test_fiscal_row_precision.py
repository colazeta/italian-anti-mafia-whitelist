"""Private coordinates must conserve the exact previous observation partition."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json

import pytest


@pytest.fixture
def precision(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_row_precision
    return fiscal_row_precision


def fake(precision, monkeypatch, pages=("p1", "p2")):
    source = "genova-applicants"
    monkeypatch.setattr(precision, "PINS", {source: (3, 2, 101)})
    cfg = dict(source_key=source, sha256="d" * 64)
    records = [dict(record_locator=key, capture_sha256=cfg["sha256"],
                    parser_name="reader", parser_version="1") for key in ("first", "second", "old")]
    baseline = {r["record_locator"]: dict(positions=[pages[i]] if i < 2 else ["p1:t1:r2"],
                                         capture_sha256=cfg["sha256"], parser="reader", version="1",
                                         rule="source-replay-v1", precision="page" if i < 2 else "row")
                for i, r in enumerate(records)}
    refined = deepcopy(baseline)
    refined["first"].update(positions=[f"{pages[0]}:t2:r1"], precision="row", rule="grid-table-row-v1")
    refined["second"].update(positions=[f"{pages[1]}:x1-10:y100-200"],
                             precision="geometry", rule="grid-date-anchor-v1")
    first = precision.balance(cfg, records, baseline, {**refined, "first": baseline["first"]})
    monkeypatch.setattr(precision, "FIRST", {source: (0, 1, first["mapping_sha256"])})
    return cfg, records, baseline, refined


def test_pins_cover_all_25_routes_but_preserve_genova(precision):
    assert set(precision.PINS) == (precision.fields.SOURCES | set(precision.grid.SOURCES)
                                    | set(precision.profiles.PROFILES))
    assert Counter(precision._route(key).__module__ for key in precision.PINS) == {
        "fiscal_row_anchors": 10, "fiscal_grid_anchors": 8, "fiscal_page_profiles": 7}
    assert [sum(values) for values in zip(*precision.PINS.values())] == [13378, 13274, 23476769]
    assert [k for k, (n, p, _) in precision.PINS.items() if n != p] == ["genova-applicants"]
    with pytest.raises(ValueError):
        precision._route("unknown")


def test_conservation_and_digest_independent_of_order(precision, monkeypatch):
    cfg, records, baseline, refined = fake(precision, monkeypatch)
    result = precision.balance(cfg, records, baseline, refined)
    assert result["rows"] == result["geometry"] == result["prior_rows"] == 1
    assert result["previous"] == 2 and result["remaining_pages"] == 0
    assert precision.balance(cfg, records[::-1], baseline, dict(reversed(refined.items()))) == result
    assert not any(key in json.dumps(result) for key in ("first", "second", "reader", "p1:"))
    partial = precision.balance(cfg, records, baseline, {**refined, "first": baseline["first"]})
    assert result["mapping_sha256"] != partial["mapping_sha256"]
    assert partial["remaining_pages"] == 1 and not partial["rows"]
    summary = precision.validate({cfg["source_key"]: partial})["summary"]
    assert summary["prior_rows"] == summary["geometry"] == summary["remaining_pages"] == 1


@pytest.mark.parametrize("drift", [
    "digest", "parser", "version", "extra", "deleted", "keys", "repeated", "old", "new_page",
    "virtual", "zero", "wrong_rule", "unknown", "zero_box", "past", "not_row", "negative",
    "name_only", "not_list", "wrong_type", "pages", "duplicate_position", "missing", "invented",
])
def test_bad_proof_never_converts_a_page(precision, monkeypatch, drift):
    cfg, records, before, after = fake(precision, monkeypatch)
    first, second = after["first"], after["second"]
    if drift in {"digest", "parser", "version", "extra"}:
        first["capture_sha256" if drift == "digest" else drift] = "changed"
    elif drift == "deleted":
        after.pop("first")
    elif drift == "keys":
        before["other"] = before.pop("first")
    elif drift == "repeated":
        first["positions"] = ["p1:t1:r2"]
    elif drift == "old":
        after["old"]["positions"] = ["p1:t1:r8"]
    elif drift == "new_page":
        second["positions"] = ["p1:x0-1:y0-1"]
    elif drift in {"virtual", "zero", "not_row", "duplicate_position"}:
        first["positions"] = dict(virtual=["p1:t0:r4"], zero=["p1:t1:r0"],
                                  not_row=["p1:x11-22:y8-9"], duplicate_position=["p1:t1:r1"] * 2)[drift]
    elif drift in {"unknown", "wrong_rule"}:
        first["rule"] = "alien" if drift == "unknown" else second["rule"]
    elif drift in {"zero_box", "past", "negative", "name_only"}:
        second["positions"] = ["p2:" + dict(zero_box="x1-1:y1-2", past="x2-1:y1-2",
                                              negative="x-1-2:y3-4", name_only="label")[drift]]
    elif drift == "not_list":
        first["positions"] = tuple(first["positions"])
    elif drift == "wrong_type":
        second["precision"] = "page"
    elif drift == "pages":
        before["second"]["positions"].append("p3")
    elif drift == "missing":
        first["positions"] = []
    else:
        first["positions"] = ["p1:t1:r3", "p2:t1:r5"]
    with pytest.raises((ValueError, KeyError)):
        precision.balance(cfg, records, before, after)


def test_one_genova_observation_with_three_anchors_gets_one_credit(precision, monkeypatch):
    cfg, records, before, after = fake(precision, monkeypatch, ("p1", "p7"))
    after["second"].update(positions=["p7:t1:r2", "p7:x2-5:y1-3", "p7:t2:r3"], rule="genova-split-grids-v1")
    assert precision.balance(cfg, records, before, after)["geometry"] == 1
    after["second"]["positions"].pop()
    with pytest.raises(ValueError):
        precision.balance(cfg, records, before, after)


@pytest.mark.parametrize("defect", ["scope", "count", "rules", "rule_name", "bool", "negative",
                                    "status", "id", "message", "unmatched", "line"])
def test_worker_response_is_not_a_free_form_log(precision, monkeypatch, defect):
    cfg, records, before, after = fake(precision, monkeypatch)
    results = {cfg["source_key"]: precision.balance(cfg, records, before, after)}
    record = next(iter(results.values()))
    if defect == "scope":
        results["other"] = record
    elif defect == "count":
        record["previous"] += 1
    elif defect == "rules":
        record["rules"].clear()
    elif defect == "rule_name":
        record["rules"]["unknown"] = 1
    elif defect == "bool":
        record["geometry"] = True
    elif defect == "negative":
        record.update(geometry=-1, rows=3)
    elif defect == "id":
        record["mapping_sha256"] = "message"
    elif defect == "unmatched":
        record["remaining_pages"] += 1
    elif defect == "status":
        record["status"] = "partial"
    elif defect == "message":
        record["sample"] = "forbidden"
    else:
        record.clear()
        record.update(status="held", stage="input", lines=["forbidden"])
    with pytest.raises(ValueError, match="Unverified"):
        precision.validate(results)


def test_unreadable_secondary_check_preserves_pages_without_emitting_rows(precision, monkeypatch, tmp_path, capsys):
    cfg, records, before, after = fake(precision, monkeypatch)
    (tmp_path / cfg["sha256"]).write_bytes(b"0" * 101)
    monkeypatch.setattr(precision, "replay", lambda *args: before)

    def rejected(path, cfg, records, old):
        old.clear()
        print("private")
        raise ValueError("private")

    monkeypatch.setattr(precision, "_route", lambda _: rejected)
    outcome = precision._verify_one((tmp_path, cfg, records))
    assert outcome[1]["status"] == "held" and outcome[1]["stage"] == "refine"
    assert len(before) == 3 and precision.validate(dict([outcome]))["summary"] == dict(held_series=1, unverified=2)
    assert "private" not in repr(outcome) + repr(capsys.readouterr())


def test_credential_free_child_only_receives_verified_bytes(precision, monkeypatch, tmp_path):
    cfg, records, before, after = fake(precision, monkeypatch)
    good = b"x" * 101
    digest = sha256(good).hexdigest()
    stats = {cfg["source_key"]: precision.balance(cfg, records, before, after)}
    key = cfg["source_key"]
    monkeypatch.setattr(precision, "FIRST", {key: (1, 1, stats[key]["mapping_sha256"])})
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "do-not-inherit")
    monkeypatch.setattr(precision, "selection", lambda _: ({digest: 101}, None))
    requests = []

    def read(request):
        requests.append(request)
        return good

    def child(cmd, **kwargs):
        assert set(kwargs["env"]) == {"PATH", "PYTHONPATH", "HOME", "TMPDIR", "LANG"}
        directory = Path(cmd[-1])
        assert (directory / digest).read_bytes() == good
        assert kwargs["timeout"] == 600 and kwargs["check"]
        assert cmd[1] == "scripts/fiscal_row_precision.py"
        return SimpleNamespace(stdout=json.dumps(dict(series=stats)).encode())

    monkeypatch.setattr(precision.subprocess, "run", child)
    result = precision.run(SimpleNamespace(read_verified=read), tmp_path / "registry.json")
    assert requests == [dict(sha256=digest, byte_size=101)]
    assert result["originals"]["objects_verified"] == 1
    assert result["series"] == stats and result["summary"]["checked"] == 1


@pytest.mark.parametrize("defect", ["none", "failure", "held", "version", "marker", "malformed", "event",
                                    "ref", "job", "repository", "credentials", "originals", "partial"])
def test_protected_fiscal_review_requires_main_push_and_marker(precision, monkeypatch, tmp_path, capsys, defect):
    from white_list_archive.storage import evidence
    path = tmp_path / "event"
    path.write_text(json.dumps({"head_commit": dict(id="d" * 40 if defect == "version" else "c" * 40,
                                                   message="prefix[row-precision]" if defect == "marker"
                                                   else "Run [row-precision]")}))
    for k, v in dict(EVENT_PATH=str(path), EVENT_NAME="push", REF="refs/heads/main", JOB="protected-pairs",
                     SHA="c" * 40, REPOSITORY="colazeta/italian-anti-mafia-whitelist").items():
        monkeypatch.setenv("GITHUB_" + k, v)
    key = dict(event="EVENT_NAME", malformed="SHA").get(defect, defect.upper())
    if defect in {"event", "job", "ref", "repository", "malformed"}:
        monkeypatch.setenv("GITHUB_" + key, "wrong")
    calls = []

    def config():
        calls.append(True)
        if defect == "credentials":
            raise ValueError("private")
        return object()

    def evaluate(store, file):
        assert file == path
        print("private")
        if defect == "failure":
            raise SystemExit("private")
        return dict(summary=dict(checked=25, prior_rows=103 if defect == "partial" else 104,
                                 held_series=int(defect == "held")),
                    originals=dict(objects_requested=25, objects_verified=25,
                                   bytes_verified=1 if defect == "originals" else 23476769))

    monkeypatch.setattr(precision, "run", evaluate)
    monkeypatch.setattr(evidence.StoreConfig, "from_env", config)
    monkeypatch.setattr(evidence, "client_for", lambda _: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: object())
    assert precision.archive(path) == int(defect != "none")
    assert len(calls) == int(defect in {"none", "failure", "held", "credentials", "originals", "partial"})
    assert "private" not in repr(capsys.readouterr())


def test_no_schedule_or_credentials_for_page_readers():
    workflow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    job = workflow.split("  protected-pairs:", 1)[1].split("  review-914:", 1)[0]
    assert "github.event_name != 'pull_request'" in job
    assert "github.ref == 'refs/heads/main'" in job
    assert job.index("pdftotext") < job.index("EVIDENCE_BUCKET")
    assert job.count("contains(github.event.head_commit.message, '[row-precision]')") == 2
    assert job.count("python scripts/fiscal_row_precision.py --archive") == 1
    assert "scripts/fiscal_*.py" in workflow.split("  push:", 1)[1]
    assert "scripts/fiscal_*.py" in workflow.split("  push:", 1)[0]
