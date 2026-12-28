"""Simulate inaccessible URLs and previously captured evidence without network access."""
from datetime import datetime
import io
import json
from pathlib import Path

import pytest

AT = "2026-12-28T13:00:00Z"
PRIOR = "2026-12-27T13:00:00Z"
NOW = datetime.fromisoformat("2026-12-28T14:00:00Z")


@pytest.fixture
def ops(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import operational_queues
    return operational_queues


def resource(role, url, sha, at=AT):
    event = dict(capture_id="private-id", sha256=sha, byte_size=100,
                 source_key="a-listed" if role == "source" else "a-robot-discovery",
                 http_status=200, captured_at=at)
    return dict(last_checked_at=at, resolved_url=url, sha256=sha, archived_sha256=sha,
                role=role, byte_size=100, capture_ids=["private-id"], capture_history=[
                    dict(event, capture_id="previous", captured_at="2026-12-26T14:00:00Z"), event])


@pytest.fixture
def partial():
    robot = dict(authority_key="a", landing_pages=["private-hub", "private-refused"],
                 sources=[dict(source_key="a-listed", url="private-source", approved_sha256="b"*64)])
    report = dict(authority_key="a", status="partial", checked_at=AT,
                  errors=[dict(url="private-refused", stage="acquisition", error="HTTPError", http_status=403)],
                  captured_urls=["private-hub", "private-source", "private-doc"],
                  discovered_documents=["private-doc"],
                  document_observations={"private-doc": dict(landing_page="private-hub", last_seen_at=AT)},
                  resources={"private-doc": resource("candidate", "private-doc", "c"*64),
                             "private-hub": resource("landing", "private-hub", "d"*64),
                             "private-source": resource("source", "private-source", "b"*64)})
    return report, robot


def test_access_denial_kept_separate_from_archived_documents(ops, partial, capsys):
    report, robot = partial
    out = io.StringIO()
    ops.report_partial_recovery(out, {"a":report}, [robot], NOW)
    log = capsys.readouterr().out
    issue = json.loads(log)["partial_diagnostic"]
    assert issue["issues"][0]["http"] == 403
    assert issue["recovery"]["forbidden"] == 1
    assert issue["recovery"]["same_as_approved"] == 1
    assert issue["recovery"]["hub_candidates_repeated"] == 1
    assert "private" not in out.getvalue() + log
    assert report["status"] == "partial"


@pytest.mark.parametrize("change", ["wrong_key","stale_hub","duplicate","same_time","redirect",
                                    "missing_id","future","wrong_size","refused","missing_link"])
def test_unconfirmed_candidates_never_get_credit(ops, partial, change):
    report, robot = partial
    doc = report["resources"]["private-doc"]
    first, last = doc["capture_history"]
    if change == "wrong_key":
        last["source_key"] = "other-robot-discovery"
    elif change == "stale_hub":
        report["resources"]["private-hub"]["last_checked_at"] = PRIOR
    elif change == "duplicate":
        first["capture_id"] = last["capture_id"]
    elif change == "same_time":
        first["captured_at"] = AT
    elif change == "redirect":
        doc["resolved_url"] = "other"
    elif change == "missing_id":
        doc["capture_ids"] = []
    elif change == "future":
        last["captured_at"] = "2027-01-01T00:00:00Z"
    elif change == "wrong_size":
        first["byte_size"] += 1
    elif change == "refused":
        report["errors"].append(dict(url="private-doc", http_status=403))
    else:
        report["document_observations"].clear()
    assert ops.partial_recovery(report, robot, NOW)["hub_candidates_repeated"] == 0


@pytest.mark.parametrize("pending", [True, False])
def test_transport_failure_cannot_redate_archived_source(ops, partial, pending):
    report, robot = partial
    report["captured_urls"] = []
    report["errors"] = [dict(stage="acquisition", error="URLError", url="private-hub")]
    if pending:
        report["pending_urls"] = ["private-source"]
    else:
        report["errors"].append(dict(stage="acquisition", error="URLError", url="private-source"))
    report["resources"]["private-source"] = resource("source", "private-source", "e"*64, PRIOR)
    row = ops.partial_recovery(report, robot, NOW)
    assert row["transport"] == 2 - int(pending)
    assert row["pending_sources"] == int(pending)
    assert row["prior_distinct_repeated"] == 1
    assert not row["captured_sources"] and not row["same_as_approved"]
    robot["sources"][0]["approved_sha256"] = "e"*64
    assert not ops.partial_recovery(report, robot, NOW)["prior_distinct_repeated"]
