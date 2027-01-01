"""Safety and regression tests for automatic private extraction of new source URLs."""
from __future__ import annotations

from collections import Counter
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from white_list_archive.acquisition import candidate_extract as c

HASH_OLD = "a" * 64
HASH_NEW = "b" * 64
SHA_CODE = "c" * 40
LANDING = "https://prefettura.interno.gov.it/it/prefetture/catania/white-list"
OLD_LIST = "https://prefettura.interno.gov.it/sites/default/files/18/2026-11/white-list-iscritti-aggiornato-06-novembre-2026.xlsx"
OLD_APPLICANTS = "https://prefettura.interno.gov.it/sites/default/files/18/2026-11/white-list-richiedenti-aggiornato-06-novembre-2026.xlsx"
NEW_LIST = "https://prefettura.interno.gov.it/sites/default/files/18/2026-11/white-list-iscritti-aggiornato-13-novembre-2026.xlsx"
NEW_APPLICANTS = "https://prefettura.interno.gov.it/sites/default/files/18/2026-11/white-list-richiedenti-aggiornato-13-novembre-2026.xlsx"


def _capture(sha=HASH_NEW, when="2026-11-13T12:00:00Z", source="catania-robot-discovery"):
    return {
        "source_key": source, "capture_id": "synthetic-capture-01",
        "sha256": sha, "byte_size": 200, "captured_at": when,
    }


def _fixture():
    listed = {
        "authority_key": "catania", "source_key": "catania-listed",
        "population_scope": "listed", "parser": "catania_listed_2026_11",
        "resource_url": OLD_LIST, "sha256": HASH_OLD,
        "reference_date": "2026-11-06", "expected_source_rows": 100,
    }
    applicants = {
        "authority_key": "catania", "source_key": "catania-applicants",
        "population_scope": "applicant", "parser": "catania_applicants_2026_11",
        "resource_url": OLD_APPLICANTS, "sha256": HASH_OLD,
        "reference_date": "2026-11-06",
    }
    state = {
        "schema_version": 1, "robots": {"catania": {
            "population_mapping_reviewed": True,
            "resources": {
                OLD_LIST: {"role": "source", "capture_history": [_capture()]},
                NEW_LIST: {"role": "candidate", "capture_history": [_capture()]},
                NEW_APPLICANTS: {"role": "candidate", "capture_history": [_capture()]},
            },
        }},
    }
    catalog = {
        "schema_version": 1,
        "robots": [{"authority_key": "catania",
                    "allowed_hosts": ["prefettura.interno.gov.it"],
                    "landing_pages": [LANDING]}],
    }
    return state, {"sources": [listed, applicants]}, catalog


def test_new_document_urls_route_to_unique_review_hypotheses_only():
    state, cfg, robots = _fixture()
    jobs, deferred = c.select_candidate_jobs(state, cfg, robots)
    assert not deferred
    assert {j["url"]: j["config"]["parser"] for j in jobs} == {
        NEW_LIST: "catania_listed_2026_11",
        NEW_APPLICANTS: "catania_applicants_2026_11",
    }
    assert {j["capture"]["source_key"] for j in jobs} == {"catania-robot-discovery"}
    assert all(j["capture"]["sha256"] == HASH_NEW for j in jobs)
    assert all(j["url"] not in {OLD_LIST, OLD_APPLICANTS} for j in jobs)


def test_does_not_bind_unknown_or_malicious_candidates():
    state, cfg, robots = _fixture()
    docs = state["robots"]["catania"]["resources"]
    docs["https://evil.example/white-list-iscritti.xlsx"] = {
        "role": "candidate", "capture_history": [_capture()]
    }
    docs["https://prefettura.interno.gov.it/sites/default/files/18/modello-white-list.xlsx"] = {
        "role": "candidate", "capture_history": [_capture()]
    }
    docs["https://prefettura.interno.gov.it/sites/default/files/18/white-list-iscritti.pdf"] = {
        "role": "candidate", "capture_history": [_capture()]
    }
    jobs, deferred = c.select_candidate_jobs(state, cfg, robots)
    assert len(jobs) == 2
    assert len(deferred) == 1
    assert deferred[0]["reason"] == "no_unique_parser_hypothesis"


def test_missing_or_wrong_capture_identity_cannot_be_extracted():
    state, cfg, robots = _fixture()
    source = state["robots"]["catania"]["resources"][NEW_LIST]
    source["capture_history"] = [_capture(source="catania-listed")]
    jobs, deferred = c.select_candidate_jobs(state, cfg, robots)
    assert len(jobs) == 1
    assert deferred == [{"authority_key": "catania", "candidate_url": NEW_LIST,
                         "reason": "missing_verified_discovery_capture"}]
    source["capture_history"] = [_capture(when="2026-11-13T12:00:00")]
    jobs, deferred = c.select_candidate_jobs(state, cfg, robots)
    assert len(jobs) == 1
    assert deferred == [{"authority_key": "catania", "candidate_url": NEW_LIST,
                         "reason": "missing_verified_discovery_capture"}]


def test_capture_chronology_uses_utc_not_lexicographic_order():
    state, cfg, robots = _fixture()
    item = state["robots"]["catania"]["resources"][NEW_LIST]
    older = {**_capture("e"*64, "2026-11-13T15:00:00+05:00"),
             "capture_id": "older"}
    newer = {**_capture("f"*64, "2026-11-13T12:00:00+00:00"),
             "capture_id": "newer"}
    item["capture_history"] = [newer, older]
    jobs, _ = c.select_candidate_jobs(state, cfg, robots)
    assert next(j for j in jobs if j["url"] == NEW_LIST)["capture"]["sha256"] == "f"*64


def test_ambiguous_parser_selection_never_promotes_a_candidate():
    state, cfg, robots = _fixture()
    cfg["sources"].append({
        **cfg["sources"][0], "source_key": "catania-other-listed",
        "parser": "another_listed_parser",
    })
    jobs, deferred = c.select_candidate_jobs(state, cfg, robots)
    assert len(jobs) == 1
    assert jobs[0]["source_key_hypothesis"] == "catania-applicants"
    assert deferred == [{"authority_key": "catania", "candidate_url": NEW_LIST,
                         "reason": "no_unique_parser_hypothesis"}]


class MissingObject(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


class ObjectExists(Exception):
    response = {"Error": {"Code": "PreconditionFailed"}}


class FakeClient:
    def __init__(self):
        self.objects = {}
        self.writes = 0

    def get_object(self, *, Bucket, Key):
        if Key not in self.objects:
            raise MissingObject()
        return {"Body": BytesIO(self.objects[Key])}

    def put_object(self, *, Bucket, Key, Body, ContentType, IfNoneMatch):
        assert Bucket == "protected"
        assert IfNoneMatch == "*"
        if Key in self.objects:
            raise ObjectExists()
        self.objects[Key] = Body
        self.writes += 1


def _store():
    return SimpleNamespace(client=FakeClient(), config=SimpleNamespace(bucket="protected"))


def test_archived_bytes_are_parsed_once_and_rows_stay_in_private_store(monkeypatch):
    state, cfg, robots = _fixture()
    jobs, _ = c.select_candidate_jobs(state, cfg, robots)
    job = next(j for j in jobs if j["url"] == NEW_LIST)
    store = _store()
    seen = []

    def verify(storage, entry):
        seen.append(("verified", entry["state"]["source_key"]))
        data = b"synthetic Excel contents"
        return ({
            "source_key": "catania-robot-discovery",
            "capture_id": "synthetic-capture-01",
            "sha256": HASH_NEW,
        }, {"receipt": "verified"}, data)

    class Batch:
        records = [
            {"parser_name": "catania_candidate_listed",
             "parser_version": "1", "source_status": "listed",
             "source_key": "catania-listed", "reference_date": "",
             "capture_sha256": HASH_NEW, "source_row_ordinal": 1,
             "name": "Private fixture firm", "identifiers": ["12345678901"]}
        ]
        diagnostics = {"public_records": 1, "sector_rows": 1, "dropped_date_rows": 0}

    monkeypatch.setattr(c, "_verified_capture", verify)
    from white_list_archive.parsers import catania_candidate
    monkeypatch.setattr(catania_candidate, "parse_candidate_xlsx", lambda path, parse_cfg: (
        seen.append(("parsed", parse_cfg["reference_date"])) or Batch()
    ))
    monkeypatch.setattr(c, "_implementation", lambda rev: "objects:" + "1" * 64)
    first = c.extract_one(job, store=store, code_revision=SHA_CODE)
    assert first["status"] == "extracted_candidate_for_review"
    assert first["records"] == 1
    assert first["qa_flags"] == ["source_row_count_changed"]
    assert seen == [("verified", "catania-robot-discovery"), ("parsed", "")]
    assert store.client.writes == 1

    key, = store.client.objects
    payload = json.loads(store.client.objects[key])
    assert payload["records"][0]["name"] == "Private fixture firm"
    assert payload["identity"]["source_reference_date"] is None
    assert payload["identity"]["publication_approved"] is False
    assert payload["identity"]["capture_source_key"] == "catania-robot-discovery"
    assert payload["records"][0]["source_key"] == "catania-robot-discovery"
    assert payload["records"][0]["resource_url"] == NEW_LIST
    assert payload["records"][0]["record_locator"] == "catania-robot-discovery:" + HASH_NEW + ":1"
    assert payload["review_status"] == "unapproved_candidate_extraction"
    assert payload["identity"]["parser_hypothesis"] == "catania_candidate_listed"

    second = c.extract_one(job, store=store, code_revision="d" * 40)
    assert second["status"] == "reused_candidate_extraction"
    assert payload["code_revision"] == SHA_CODE
    assert store.client.writes == 1
    assert seen == [("verified", "catania-robot-discovery"), ("parsed", "")]



def test_incompatible_verified_candidate_is_quarantined_once_then_reused(monkeypatch):
    state, cfg, robots = _fixture()
    job = next(j for j in c.select_candidate_jobs(state, cfg, robots)[0]
               if j["url"] == NEW_LIST)
    store = _store()
    verifies = []
    def verify(storage, entry):
        verifies.append(entry["state"]["capture_id"])
        return ({
            "source_key": "catania-robot-discovery",
            "capture_id": "synthetic-capture-01",
            "sha256": HASH_NEW,
        }, {"receipt": "verified"}, b"synthetic malformed workbook")

    monkeypatch.setattr(c, "_verified_capture", verify)
    from white_list_archive.parsers import catania_candidate
    attempted = []
    def fail_parser(path, cfg):
        attempted.append(path)
        raise ValueError("Unrecognised column layout: includes private values")

    monkeypatch.setattr(catania_candidate, "parse_candidate_xlsx", fail_parser)
    first = c.extract_one(job, store=store, code_revision=SHA_CODE)
    assert first["status"] == "quarantined"
    assert first["error_type"] == "ValueError"
    assert first["private_readback"] is True
    assert store.client.writes == 1
    staged = json.loads(next(iter(store.client.objects.values())))
    assert staged["records"] == []
    assert staged["review_status"] == "quarantined_candidate_extraction"
    assert staged["publication_approved"] is False
    assert "private values" not in json.dumps(staged)
    second = c.extract_one(job, store=store, code_revision=SHA_CODE)
    assert second["status"] == "reused_candidate_quarantine"
    assert second["private_readback"] is True
    assert len(verifies) == 1 and len(attempted) == 1
    assert store.client.writes == 1
    assert c._key(c._identity(job, "d" * 40)) != c._key(c._identity(job, SHA_CODE))


def test_conflicting_existing_candidate_is_rejected_instead_of_overwritten():
    state, cfg, robots = _fixture()
    job = c.select_candidate_jobs(state, cfg, robots)[0][0]
    store = _store()
    identity = c._identity(job, SHA_CODE)
    key = c._key(identity)
    store.client.objects[key] = b'{"identity":{"fabricated":"yes"},"records":[]}'
    with pytest.raises(ValueError, match="Conflicting or damaged"):
        c._read_existing(store, key, identity)
    assert store.client.writes == 0


def test_private_report_cannot_expose_company_identifiers_or_promote_publication():
    aggregate = {"schema_version": 1, "shard": 0, "shards": 4,
                 "candidate_files": 1, "extracted": 1, "reused": 0,
                 "quarantined": 0, "blocked": 0, "deferred": 0,
                 "private_readback_verified": 1,
                 "source_quality_flags": 0, "publications": 0,
                 "outcomes": [{"source_key": "catania-listed",
                               "company_name": "Private fixture firm",
                               "tax_identifier": "12345678901"}]}
    public = c._public(aggregate)
    assert public["extracted"] == 1
    assert public["publications"] == 0
    assert "Private fixture firm" not in json.dumps(public)
    assert "12345678901" not in json.dumps(public)
    assert "outcomes" not in public


def test_candidate_extraction_is_wired_to_trusted_main_transform_and_never_pages():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/transform-reviewed-captures.yml").read_text()
    assert "candidate_extract" in workflow
    assert "--robot-catalog data/source_registry/prefecture_robots.json" in workflow
    assert "steps.load-capture-index.outcome == 'success'" in workflow
    assert "if: ${{ always()" in workflow
    assert "environment: evidence-archive" in workflow
    assert "Retain aggregate candidate-extraction status only" in workflow
    assert "actions/deploy-pages" not in workflow


def test_priority_rotates_across_authorities_and_retains_all_ages():
    jobs = [{"authority_key": str(i), "serial": j}
            for i in range(13) for j in range(18)]
    visits = set()
    for day in range(3):
        ordered = list(c._fair_queue(jobs, day))
        assert sorted(map(id, ordered)) == sorted(map(id, jobs))
        first = ordered[:6]
        assert len({j["authority_key"] for j in first}) == 6
        assert sorted(j["serial"] for j in first) == [0, 0, 0, 0, 17, 17]
        visits.update(j["authority_key"] for j in first)
    assert len(visits) == 13
    assert list(c._fair_queue([], 0)) == []


def _at_latest_check():
    return {
        "role": "candidate", "capture_history": [_capture()],
        "last_checked_at": "2026-11-13T12:59:00+01:00",
        "capture_ids": ["synthetic-capture-01"],
        "sha256": HASH_NEW, "archived_sha256": HASH_NEW, "byte_size": 200,
    }


@pytest.mark.parametrize("mismatch", [
    {"last_checked_at": "2026-11-13T11:58:00Z"},
    {"last_checked_at": "2026-11-13T11:59:00"},
    {"capture_ids": []}, {"capture_ids": None}, {"capture_ids": ["different"]},
    {"sha256": HASH_OLD}, {"archived_sha256": HASH_OLD}, {"byte_size": 199},
])
def test_current_queue_needs_matching_check_and_capture_but_never_changes_identity(mismatch):
    state, cfg, robots = _fixture()
    robot = state["robots"]["catania"]
    robot["checked_at"] = "2026-11-13T11:59:00Z"
    item = robot["resources"][NEW_LIST] = _at_latest_check()

    def candidate():
        jobs, deferred = c.select_candidate_jobs(state, cfg, robots)
        assert not deferred
        assert next(job for job in jobs if job["url"] == NEW_APPLICANTS)["queue"] == "historical"
        return next(job for job in jobs if job["url"] == NEW_LIST)

    current = candidate()
    assert current["queue"] == "current_check"
    item.update(mismatch)
    historical = candidate()
    assert historical["queue"] == "historical"
    assert c._identity(historical, SHA_CODE) == c._identity(current, SHA_CODE)
    assert c._identity(current, SHA_CODE)["source_reference_date"] is None


def test_both_queues_rotate_all_authorities_within_their_reserved_tours():
    jobs = [{"authority_key": str(i), "queue": queue}
            for queue in ("current_check", "historical") for i in range(12)]
    seen = {key: set() for key in ("current_check", "historical")}
    for day in range(6):
        used = Counter()
        all_jobs = []
        for job in c._scheduled_jobs(jobs, day, used):
            all_jobs.append(job)
            if used.total() < 6:
                used[job["queue"]] += 1
                seen[job["queue"]].add(job["authority_key"])
        assert used == {"current_check": 4, "historical": 2}
        assert sorted(map(id, jobs)) == sorted(map(id, all_jobs))
        assert len(seen["current_check"]) == min(12, 4 * (day + 1))
        assert len(seen["historical"]) == 2 * (day + 1)


@pytest.mark.parametrize("current,history,cached_current,cached_history,expected", [
    (8, 8, 1, 0, (4, 2)), (0, 9, 0, 0, (0, 6)), (1, 8, 0, 0, (1, 5)),
    (8, 0, 0, 0, (6, 0)), (8, 1, 0, 0, (5, 1)), (2, 1, 0, 0, (2, 1)),
    (8, 8, 8, 0, (0, 6)), (8, 8, 0, 8, (6, 0)), (8, 8, 6, 7, (2, 1)),
])
def test_cli_budgets_attempts_after_reuse_and_transfers_unused_slots(
        tmp_path, monkeypatch, current, history, cached_current, cached_history, expected):
    from white_list_archive.storage import evidence

    state, cfg, robots = _fixture()
    robot = state["robots"]["catania"]
    robot["checked_at"] = "2026-11-13T11:59:00Z"
    robot["resources"] = {
        NEW_LIST.replace("13-novembre", f"serie-{i:02}"): (
            _at_latest_check() if i < current else
            {"role": "candidate", "capture_history": [_capture()]}
        ) for i in range(current + history)
    }
    args = []
    for option, content in (("state", state), ("source-config", cfg), ("robot-catalog", robots),
                            ("report", {}), ("public-report", {})):
        file = tmp_path / option
        file.write_text(json.dumps(content))
        args += ["--" + option, str(file)]

    store = _store()
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: store.config)
    monkeypatch.setattr(evidence, "client_for", lambda settings: store.client)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: store)
    hits = Counter()

    def simulate(job, **kwargs):
        queue = job["queue"]
        hits[queue] += 1
        if queue == "current_check" and hits[queue] <= cached_current:
            return {"status": "reused_candidate_quarantine", "private_readback": True}
        if queue == "historical" and hits[queue] <= cached_history:
            return {"status": "reused_candidate_extraction", "private_readback": True}
        raise OSError("private infrastructure failure")

    monkeypatch.setattr(c, "extract_one", simulate)
    assert c.main(args + ["--code-revision", SHA_CODE]) == 1
    raw = (tmp_path / "public-report").read_text()
    out = json.loads(raw)
    assert (out["current_check_files"], out["historical_files"]) == (current, history)
    assert (out["current_check_attempts"], out["historical_attempts"]) == expected
    assert out["new_attempts"] == out["unverified_attempts"] == sum(expected)
    assert out["deferred"] + hits.total() == out["candidate_files"] == current + history
    assert out["publications"] == 0
    assert "https" not in raw and "private infrastructure" not in raw and "catania" not in raw


def test_private_candidate_fingerprint_covers_code_and_keeps_producing_revision(tmp_path, monkeypatch):
    from test_interpretation_code import _code_repository
    from white_list_archive.parsers import catania_candidate

    commit = _code_repository(tmp_path)
    for name in c._EXTRA_PATHS:
        path = tmp_path / name
        if not path.suffix:
            path = path / "fixture.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test-only implementation")
    a = commit()
    (tmp_path / "README.md").write_text("New operating note")
    b = commit()
    parser = tmp_path / "src/white_list_archive/parsers/fixture.py"
    parser.write_text("changed parser")
    updated = commit()
    worker = tmp_path / c._EXTRA_PATHS[0]
    worker.write_text("changed candidate worker")
    changed_worker = commit()
    worker.unlink()
    incomplete = commit()
    impl = c._implementation
    monkeypatch.setattr(c, "_implementation", lambda rev: impl(rev, tmp_path))
    assert c._implementation(a).startswith("objects:")
    assert c._implementation(a) == c._implementation(b)
    assert c._implementation(b) != c._implementation(updated)
    assert c._implementation(updated) != c._implementation(changed_worker)
    for rev in (incomplete, SHA_CODE):
        assert c._implementation(rev) == "commit:" + rev
    with pytest.raises(ValueError):
        c._implementation("HEAD")

    job = next(item for item in c.select_candidate_jobs(*_fixture())[0] if item["url"] == NEW_LIST)
    store = _store()
    calls = []

    def archive(storage, entry):
        calls.append(entry["state"]["capture_id"])
        return entry["state"], {}, b"private"

    def reject(path, cfg):
        raise ValueError("unapproved")

    monkeypatch.setattr(c, "_verified_capture", archive)
    monkeypatch.setattr(catania_candidate, "parse_candidate_xlsx", reject)
    assert c.extract_one(job, store=store, code_revision=a)["status"] == "quarantined"
    assert c.extract_one(job, store=store, code_revision=b)["status"] == "reused_candidate_quarantine"
    assert len(calls) == store.client.writes == 1
    key, = store.client.objects
    original = json.loads(store.client.objects[key])
    assert original["code_revision"] == a
    assert original["publication_approved"] is False
    assert original["identity"]["source_reference_date"] is None
    for changed in [dict(job, config=dict(job["config"], threshold=2)),
                    dict(job, capture=dict(job["capture"], sha256=HASH_OLD)),
                    dict(job, capture=dict(job["capture"], byte_size=10)),
                    dict(job, url=NEW_APPLICANTS)]:
        assert c._key(c._identity(changed, b)) != key
    assert c.extract_one(job, store=store, code_revision=updated)["status"] == "quarantined"
    assert len(calls) == store.client.writes == 2
    for field, value in (("diagnostics", {"extra": True}), ("code_revision", changed_worker),
                         ("publication_approved", True), ("capture_id", "")):
        corrupt = dict(original, **{field: value})
        if field != "diagnostics":
            corrupt.pop("payload_sha256")
            corrupt["payload_sha256"] = c._digest(corrupt)
        store.client.objects[key] = json.dumps(corrupt).encode()
        with pytest.raises(ValueError, match="provenance"):
            c.extract_one(job, store=store, code_revision=b)
    assert len(calls) == store.client.writes == 2


def test_candidate_io_errors_are_retryable(monkeypatch):
    from white_list_archive.parsers import catania_candidate

    def io_error(*args):
        raise OSError("private infrastructure failure")

    store = _store()
    job = next(item for item in c.select_candidate_jobs(*_fixture())[0] if item["url"] == NEW_LIST)
    monkeypatch.setattr(c, "_verified_capture", io_error)
    with pytest.raises(OSError):
        c.extract_one(job, store=store, code_revision=SHA_CODE)
    monkeypatch.setattr(c, "_verified_capture", lambda store, entry: (entry["state"], {}, b"private"))
    monkeypatch.setattr(catania_candidate, "parse_candidate_xlsx", io_error)
    with pytest.raises(OSError):
        c.extract_one(job, store=store, code_revision=SHA_CODE)
    assert store.client.writes == 0


def test_real_cli_moves_past_unchanged_quarantines_without_expanding_public_data(tmp_path, monkeypatch, capsys):
    from white_list_archive.storage import evidence
    from white_list_archive.parsers import catania_candidate

    state, cfg, robots = _fixture()
    docs = state["robots"]["catania"]["resources"]
    for ix in range(10):
        docs[NEW_LIST.replace("13-novembre", f"serie-{ix:02}-novembre")] = {
            "role": "candidate", "capture_history": [_capture(f"{ix:064x}")],
        }
    args = []
    for option, content in (("state", state), ("source-config", cfg), ("robot-catalog", robots),
                            ("report", {}), ("public-report", {})):
        file = tmp_path / option
        file.write_text(json.dumps(content))
        args += ["--" + option, str(file)]

    store = _store()
    monkeypatch.setattr(evidence.StoreConfig, "from_env", lambda: store.config)
    monkeypatch.setattr(evidence, "client_for", lambda settings: store.client)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: store)
    monkeypatch.setattr(c, "_implementation", lambda rev: "objects:" + "1" * 64)
    monkeypatch.setattr(c, "_verified_capture", lambda store, entry: (entry["state"], {}, b"private"))
    seen = []

    def reject(path, cfg):
        seen.append(cfg["resource_url"])
        raise ValueError("sensitive source details")

    monkeypatch.setattr(catania_candidate, "parse_candidate_xlsx", reject)
    for i, (new, reused, remaining) in enumerate(((6, 0, 6), (6, 6, 0), (0, 12, 0))):
        assert c.main(args + ["--code-revision", str(i + 1) * 40]) == 1
        console = capsys.readouterr().out
        assert "https" not in console and "sensitive" not in console
        triage, = [json.loads(line.split(" ", 1)[1]) for line in console.splitlines()
                   if line.startswith("transform_triage ")]
        assert triage["report_verified"] is True and triage["lane"] == "unbound"
        assert all(f["stage"] == "catania_sheet" for f in triage["failures"])
        for reason, count in (("new_extraction_refusal", new), ("prior_extraction_refusal", reused)):
            assert sum(f["count"] for f in triage["failures"] if f["reason"] == reason) == count
        raw = (tmp_path / "public-report").read_text()
        out = json.loads(raw)
        assert out["candidate_files"] == 12
        assert out["new_attempts"] == out["fresh_quarantines"] == new
        assert out["reused_quarantines"] == reused
        assert out["quarantined"] == out["private_readback_verified"] == new + reused
        assert out["deferred"] == remaining
        assert out["unverified_attempts"] == out["publications"] == 0
        assert out["attempted_authorities"] == int(new > 0)
        assert "https" not in raw and "sensitive" not in raw and "catania" not in raw
    assert len(seen) == len(set(seen)) == 12


def test_malformed_xlsx_is_quarantined_once_by_the_actual_reader(monkeypatch):
    store = _store()
    job = next(item for item in c.select_candidate_jobs(*_fixture())[0] if item["url"] == NEW_LIST)
    reads = []

    def archive(storage, entry):
        reads.append(entry["state"]["capture_id"])
        return entry["state"], {}, b"invalid XLSX archive"

    monkeypatch.setattr(c, "_verified_capture", archive)
    first = c.extract_one(job, store=store, code_revision=SHA_CODE)
    assert first["error_type"] == "BadZipFile"
    assert first["status"] == "quarantined" and first["private_readback"]
    assert c.extract_one(job, store=store, code_revision=SHA_CODE)["status"] == "reused_candidate_quarantine"
    assert len(reads) == store.client.writes == 1


def test_interrupted_candidate_write_reuses_receipt_without_reparsing(monkeypatch):
    from botocore.exceptions import ReadTimeoutError
    from white_list_archive.parsers import catania_candidate
    from white_list_archive.acquisition import transform_resilience

    job = next(j for j in c.select_candidate_jobs(*_fixture())[0] if j["url"] == NEW_LIST)
    store = _store()
    calls = Counter()
    sleeps = []
    put = store.client.put_object

    def write(**kwargs):
        calls["put"] += 1
        put(**kwargs)
        raise ReadTimeoutError(endpoint_url="private")

    def verify(storage, entry):
        calls["read"] += 1
        if calls["read"] == 1:
            raise ReadTimeoutError(endpoint_url="private")
        return entry["state"], {}, b"synthetic"

    def parse(path, cfg):
        calls["parser"] += 1
        row = dict(parser_name="catania_candidate_listed", parser_version="1",
                   source_key="catania-listed", reference_date="", capture_sha256=HASH_NEW,
                   source_row_ordinal=1)
        return SimpleNamespace(records=[row, row.copy()], diagnostics={})

    monkeypatch.setattr(c, "retry_io", lambda op, progress:
                        transform_resilience.retry_io(op, progress, sleep=sleeps.append))
    monkeypatch.setattr(c, "_verified_capture", verify)
    monkeypatch.setattr(catania_candidate, "parse_candidate_xlsx", parse)
    monkeypatch.setattr(store.client, "put_object", write)
    first = c.extract_one(job, store=store, code_revision=SHA_CODE)
    assert first["status"] == "quarantined" and first["stage"] == "record_contract"
    assert first["private_readback"] and first["error_type"] == "ValueError"
    assert c.extract_one(job, store=store, code_revision=SHA_CODE)["status"] == "reused_candidate_quarantine"
    assert calls == {"put": 2, "read": 2, "parser": 1}
    assert sleeps == [1, 1] and store.client.writes == 1
    assert json.loads(next(iter(store.client.objects.values())))["records"] == []


@pytest.mark.parametrize("stage", ["candidate_persistence", "candidate_lookup"])
def test_candidate_io_exhaustion_and_permanent_refusal(stage):
    from botocore.exceptions import ClientError
    from white_list_archive.acquisition.transform_resilience import retry_io

    for status, expected in ((503, [1, 2]), (403, [])):
        delays = []
        def fail():
            raise ClientError({"ResponseMetadata": {"HTTPStatusCode": status}}, "request")
        with pytest.raises(ClientError):
            retry_io(fail, {"stage": stage}, sleep=delays.append)
        assert delays == expected


def test_measured_review_moves_only_one_verified_hypothesis_then_expires():
    day = c.datetime(2026, 12, 31).toordinal()
    def job(key):
        authority, series, digest = key
        return dict(authority_key=authority, source_key_hypothesis=series,
                    capture={"sha256": digest}, queue="historical")

    high, low = [job(k) for k in c._REVIEW_WINDOWS][:2]
    other = dict(high, source_key_hypothesis="catania-applicants")
    jobs = [other, high, low]
    # The measured job is in the middle even on days when rotation reverses.
    # Frozen receipt lookups must preserve the order from before the priority.
    for offset in (-3, -2, -1, 3):
        replay = day + offset
        assert list(c._review_order(jobs, replay, 2)) == list(c._fair_queue(jobs, replay, 2))
    for offset in (0, 1, 2):
        active = day + offset
        expected = [high] + [j for j in c._fair_queue(jobs, active, 2) if j is not high]
        assert list(c._review_order(jobs, active, 2)) == expected
    assert list(c._review_order([other], day, 2)) == [other]
