"""Private, read-only discovery. One exact link cannot imply a full edition."""
import json
from pathlib import Path
from uuid import uuid4

import pytest

from white_list_archive.acquisition import rotating_coverage as rotation

HOST = "prefettura.interno.gov.it"
PAGE = "https://" + HOST + "/it/prefetture/prova/white-list"
LEFT = "https://" + HOST + "/files/sample1.pdf"
RIGHT = "https://" + HOST + "/files/sample2.pdf"
AT = "2026-12-11T12:00:00+00:00"
REV = "1" * 40


def _fixture(monkeypatch, *, listed="Elenco imprese iscritte", applicant="Elenco dei richiedenti",
             extra="", second_page=False):
    first = f'<a href="{LEFT}">{listed}</a>'
    second = f'<a href="{RIGHT}">{applicant}</a>'
    pages = [PAGE]
    html = {PAGE: first + extra}
    if second_page:
        pages.append(PAGE + "-other")
        html[pages[1]] = second
    else:
        html[PAGE] += second
    resources = {}
    for i, url in enumerate([*pages, LEFT, RIGHT]):
        capture = {"capture_id": str(uuid4()), "captured_at": AT, "source_key": "prova-robot-discovery",
                   "byte_size": 120, "http_status": 200, "sha256": str(i + 1) * 64,
                   "content_type": "text/html" if url in pages else "application/pdf"}
        resources[url] = {"role": "landing" if url in pages else "candidate", "capture_history": [capture],
                          "capture_ids": [capture["capture_id"]], "last_checked_at": AT, "resolved_url": url,
                          "byte_size": capture["byte_size"], "sha256": capture["sha256"],
                          "archived_sha256": capture["sha256"]}
    snap = {"authority_key": "prova", "status": "changed", "checked_at": AT,
            "last_successful_check_at": AT, "resources": resources, "captured_urls": list(resources)}
    state = {"schema_version": 1, "robots": {"prova": snap}}
    catalogue = {"schema_version": 1, "robots": [{"authority_key": "prova", "allowed_hosts": [HOST],
                                                  "landing_pages": pages, "sources": []}]}
    ledger = {"selected_publication": {"release_tag": "stable", "registry_sha256": "a" * 64,
                                       "authority_count": 0, "source_count": 0, "source_presences": 0},
              "prefectures": [{"authority_key": "prova", "selected_public_sources": [],
                               "selected_public_source_presences": 0}]}
    selector = {"release_tag": "stable", "files": {"registry.json": {"sha256": "a" * 64}}}
    reads = []

    def verify(store, entry):
        reads.append(entry["url"])
        state = entry["state"]
        proof = {k: state[k] for k in ("capture_id", "sha256", "byte_size")}
        return html.get(entry["url"], "private source row").encode(), proof

    monkeypatch.setattr(rotation, "_verify", verify)
    return (state, None, ledger, selector, catalogue, REV), reads


@pytest.mark.parametrize("split", [False, True])
def test_one_exact_pair_across_official_pages_stays_unapproved(monkeypatch, split):
    args, reads = _fixture(monkeypatch, second_page=split)
    private, result = rotation.review(*args)
    assert len(private["prova"]) == len(reads) == 3 + split
    assert result["two_capture_hints"] == result["pairs_for_review"] == 1
    assert result["results"][0]["status"] == "pair_for_review"
    assert result["results"][0]["track"] == "expansion"
    assert result["approvals"] == result["publications"] == result["database_writes"] == 0
    assert all(value not in json.dumps(result) for value in (LEFT, RIGHT, "private source", "capture_id",
                                                             "imprese", "attachment_sha256"))


@pytest.mark.parametrize("kind", ["changed_date", "stale", "partial", "wrong_role", "wrong_source",
                                  "wrong_size", "duplicate_capture", "shared_bytes", "foreign", "bad_status",
                                  "repeated_anchor", "combined", "filename", "one_population", "missing"])
def test_missing_or_unreliable_evidence_cannot_be_a_pair(monkeypatch, kind):
    args, reads = _fixture(monkeypatch, **{
        "repeated_anchor": dict(extra=f'<a href="{LEFT}">Iscritti</a>'),
        "combined": dict(listed="Elenco iscritti e richiedenti"),
        "filename": dict(listed="elenco_iscritti.pdf"),
        "one_population": dict(applicant="Documento"),
        "foreign": dict(applicant="Documento",
                        extra='<a href="https://invalid.example/elenco.pdf">Richiedenti</a>'),
    }.get(kind, {}))
    report = args[0]["robots"]["prova"]
    resource = report["resources"][RIGHT]
    item = resource["capture_history"][0]
    if kind == "changed_date":
        report["last_successful_check_at"] = "2026-12-10T12:00:00Z"
    elif kind == "stale":
        item["captured_at"] = "2026-12-01T12:00:00Z"
    elif kind == "partial":
        report["status"] = "partial"
    elif kind == "wrong_role":
        resource["role"] = "source"
    elif kind == "wrong_source":
        item["source_key"] = "other-robot-discovery"
    elif kind == "wrong_size":
        item["byte_size"] = rotation.MAX_ATTACHMENT + 1
    elif kind == "duplicate_capture":
        resource["capture_history"].append(dict(item))
    elif kind == "shared_bytes":
        item["sha256"] = report["resources"][LEFT]["capture_history"][0]["sha256"]
        resource["sha256"] = resource["archived_sha256"] = item["sha256"]
    elif kind == "bad_status":
        item["http_status"] = 403
    elif kind == "missing":
        del report["resources"][RIGHT]
    _, result = rotation.review(*args)
    assert result["pairs_for_review"] == 0
    assert all("invalid.example" not in url for url in reads)
    if kind in ("one_population", "foreign"):
        assert result["results"][0]["status"] == "single_population_link"
        assert result["results"][0]["attachments_verified"] == 1


def test_readback_failure_has_no_credit_or_error_text(monkeypatch):
    args, reads = _fixture(monkeypatch)
    original = rotation._verify

    def broken(store, entry):
        if entry["url"] == RIGHT:
            raise RuntimeError("private source row")
        return original(store, entry)

    monkeypatch.setattr(rotation, "_verify", broken)
    private, result = rotation.review(*args)
    assert result["pairs_for_review"] == 0 and result["results"][0]["attachments_verified"] == 1
    assert result["results"][0]["status"] == "archive_or_page_unverified"
    assert "private source" not in json.dumps(result) and "applicant" not in private["prova"]


def test_published_scope_is_monitored_separately_and_requires_an_unselected_input(monkeypatch):
    args, reads = _fixture(monkeypatch)
    ledger = args[2]
    ledger["selected_publication"].update(authority_count=1, source_count=1, source_presences=12)
    public = [{"sha256": "f" * 64}]
    ledger["prefectures"][0].update(selected_public_sources=public, selected_public_source_presences=12)
    _, result = rotation.review(*args)
    assert result["missing_authorities"] == 0 and result["update_hints"] == 1
    assert result["results"][0]["track"] == "update"
    public[0]["sha256"] = args[0]["robots"]["prova"]["resources"][RIGHT]["capture_history"][0]["sha256"]
    _, result = rotation.review(*args)
    assert result["results"][0]["status"] == "previously_selected_input"
    assert result["pairs_for_review"] == 0


def test_rotation_covers_the_entire_gap_and_includes_complex_layouts():
    for total in (0, 1, 3, 5, 11, 32, 106):
        gaps = [str(n) for n in range(total)]
        seen = set()
        for day in range(99, 99 + (total + rotation.BASE - 1) // rotation.BASE):
            group = rotation._window(gaps, day, rotation.BASE)
            assert len(group) == len(set(group)) <= rotation.BASE
            seen.update(group)
        assert sorted(seen) == sorted(gaps)


def test_wrong_release_or_unknown_roster_cannot_trigger_reads(monkeypatch):
    args, reads = _fixture(monkeypatch)
    args[3]["release_tag"] = "unselected"
    with pytest.raises(ValueError):
        rotation.review(*args)
    args[3]["release_tag"] = "stable"
    args[0]["robots"]["extra"] = {}
    with pytest.raises(ValueError):
        rotation.review(*args)
    assert reads == []


def test_only_regular_sweeps_and_marked_commissioning_run_and_require_private_readback(monkeypatch):
    args, reads = _fixture(monkeypatch)
    saved = []
    inputs = {"national_coverage.json": args[2], "public_snapshot.json": args[3],
              "prefecture_robots.json": args[4]}
    monkeypatch.setattr(Path, "read_text", lambda path, **kw: json.dumps(inputs[path.name]))
    monkeypatch.setattr(rotation.transform, "persist_operational_report", lambda store, out: saved.append(out))

    def run(event, approved=False):
        return rotation.run_if_selected(args[0], None, REV, event,
                                        lambda marker: approved and marker == rotation.MARKER)

    # A main push is visible to every CI job. The commissioning title
    # alone must never add a second JSON document to an ordinary CLI run.
    monkeypatch.setenv("GITHUB_JOB", "static-and-db")
    assert run("push", True) is None
    assert run("workflow_run") is None
    monkeypatch.setenv("GITHUB_JOB", "transform")
    for revision in ("", "main", None):
        assert rotation.run_if_selected(args[0], None, revision, "push", lambda **kw: True) is None
    for event in ("schedule", "push", "workflow_dispatch", "pull_request"):
        assert run(event) is None
    assert not reads and not saved
    assert run("push", True)["report_verified"]
    assert run("workflow_run")["report_verified"]
    assert len(saved) == 2 and "proofs" in saved[0]

    def reject(*args):
        raise RuntimeError("protected location")

    monkeypatch.setattr(rotation.transform, "persist_operational_report", reject)
    out = run("workflow_run")
    assert out["report_verified"] is False
    assert "pairs_for_review" not in out and "protected" not in json.dumps(out)


def test_rechecked_unchanged_landing_page_preserves_the_original_time(monkeypatch):
    args, reads = _fixture(monkeypatch)
    report = args[0]["robots"]["prova"]
    report["captured_urls"].remove(PAGE)
    past = "2026-09-10T18:00:00Z"
    report["resources"][PAGE]["capture_history"][0]["captured_at"] = past
    private, out = rotation.review(*args)
    assert reads == [PAGE, LEFT, RIGHT]
    assert out["pairs_for_review"] == out["results"][0]["retained_pages"] == 1
    assert private["prova"]["page_0"]["captured_at"] == past
    assert private["prova"]["page_0"]["checked_at"] == AT


@pytest.mark.parametrize("kind", ["sha256", "archived_sha256", "byte_size", "capture_ids", "last_checked_at",
                                  "resolved_url", "duplicate", "changed", "future"])
def test_stale_or_inconsistent_page_cannot_supply_a_current_link(monkeypatch, kind):
    args, reads = _fixture(monkeypatch)
    report = args[0]["robots"]["prova"]
    report["captured_urls"].remove(PAGE)
    page = report["resources"][PAGE]
    page["capture_history"][0]["captured_at"] = "2026-09-10T18:00:00Z"
    if kind == "duplicate":
        page["capture_history"] *= 2
    elif kind == "changed":
        report["captured_urls"].append(PAGE)
    elif kind == "future":
        page["capture_history"][0]["captured_at"] = "2027-01-03T12:00:00Z"
    else:
        page[kind] = None
    private, out = rotation.review(*args)
    assert out["pairs_for_review"] == 0 and not private["prova"] and not reads


def test_rotation_matches_the_protected_job_and_frozen_index_contract():
    workflow = (Path(__file__).resolve().parents[1] /
                ".github/workflows/transform-reviewed-captures.yml").read_text()
    job = workflow.split("\n  transform:\n", 1)[1]
    assert "environment: evidence-archive" in job
    assert "ROBOT_STATE_REVISION: ${{ needs.freeze-inputs.outputs.robot_state_revision }}" in job
    assert "python -m white_list_archive.acquisition.release_readiness" in job


@pytest.mark.parametrize("change", [None, "authority", "url", "digest", "size", "mime",
                                    "resource_mime", "redirect", "bad_status", "stale"])
def test_teramo_oversize_exception_is_exact_and_still_requires_capture_integrity(change):
    url = rotation.TERAMO_LISTED_URL
    digest = rotation.TERAMO_LISTED_SHA256
    size = rotation.TERAMO_LISTED_BYTES
    assert size > rotation.MAX_ATTACHMENT
    authority = "teramo"
    if change == "authority":
        authority = "other"
    if change == "url":
        url += "?different=1"
    if change == "digest":
        digest = "f" * 64
    if change == "size":
        size += 1
    item = dict(source_key=authority+"-robot-discovery", capture_id=str(uuid4()),
                sha256=digest, byte_size=size, captured_at=AT, http_status=200,
                content_type="application/pdf")
    resource = dict(role="candidate", resolved_url=url, last_checked_at=AT,
                    capture_history=[item], capture_ids=[item["capture_id"]],
                    sha256=digest, archived_sha256=digest, byte_size=size,
                    content_type="application/pdf")
    report = dict(authority_key=authority, checked_at=AT, resources={url: resource},
                  captured_urls=[url])
    if change == "mime":
        item["content_type"] = "application/octet-stream"
    if change == "resource_mime":
        resource["content_type"] = "application/octet-stream"
    if change == "redirect":
        resource["resolved_url"] = url + "?redirect=1"
    if change == "bad_status":
        item["http_status"] = 403
    if change == "stale":
        item["captured_at"] = "2026-12-10T12:00:00+00:00"
    start = rotation.transform._capture_timestamp_utc(AT)
    result = rotation._entry(report, url, "candidate", start)
    assert bool(result) == (change is None)
