"""Synthetic, network-free checks for the one-off archive review."""
import io
import json
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import review_candidate_receipts
    return review_candidate_receipts


@pytest.fixture
def sample(review):
    identity = dict(source_series_hypothesis="example-listed", capture_source_key="example-robot-discovery",
                    implementation="synthetic")
    job = dict(url="private", capture={})
    manifest = dict(capture_id="private", source_key=identity["capture_source_key"])
    proof = dict(identity=identity, code_revision=review.CODE, capture_id="private",
                 capture_manifest_sha256=review.queue._digest(manifest),
                 review_status="quarantined_candidate_extraction", error_type="ValueError",
                 records=[], qa_flags=[], diagnostics={"stage": "header_pdf"}, publication_approved=False)
    return (0, job, identity, "header_pdf", "ValueError"), proof, manifest


@pytest.mark.parametrize("drift", ["none", "time", "revision", "stage", "receipt", "manifest", "status"])
def test_failed_proof_never_calls_reader_or_assigns_hypothesis(review, sample, monkeypatch, drift):
    case, proof, manifest = sample
    modified = datetime(2026, 12, 28, 21, 12, 29 if drift == "time" else 30, tzinfo=timezone.utc)
    if drift == "revision":
        proof["code_revision"] = "0" * 40
    if drift == "stage":
        proof["diagnostics"]["stage"] = "registered_reader"
    if drift == "manifest":
        manifest["capture_id"] = "other"
    if drift == "status":
        proof["publication_approved"] = True
    proof["payload_sha256"] = review.queue._digest(proof) if drift != "receipt" else "0" * 64
    client = SimpleNamespace(
        head_object=lambda **kwargs: {"LastModified": modified},
        get_object=lambda **kwargs: {"Body": io.BytesIO(json.dumps(proof).encode())})
    store = SimpleNamespace(client=client, config=SimpleNamespace(bucket="synthetic"))
    monkeypatch.setattr(review.queue, "_implementation", lambda code: "synthetic")
    monkeypatch.setattr(review.queue, "_verified_capture", lambda *args: (manifest, {}, b"private"))
    calls = []
    monkeypatch.setattr(review, "diagnose", lambda *args: calls.append(1) or {"empty_batch": True})
    result = review.audit(store, [case])
    assert result["verified"] == result["inspected"] == len(calls) == int(drift == "none")
    assert ("hypothesis" in result["outcomes"][0]) == (drift == "none")
    assert result["promotions"] == 0 and "private" not in json.dumps(result)


def test_failed_reader_does_not_expose_exception_or_stop_next_case(review, sample, monkeypatch):
    monkeypatch.setattr(review, "verified_bytes", lambda *args: b"private")

    def fail(*args):
        raise RuntimeError("private")

    monkeypatch.setattr(review, "diagnose", fail)
    result = review.audit(None, [sample[0], sample[0]])
    assert result["verified"] == 2 and result["inspected"] == 0
    assert "private" not in json.dumps(result)


def test_probe_requires_unambiguous_headers_and_counts_held_rows(review, monkeypatch, tmp_path):
    import pdfplumber
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(b"synthetic")
    table = [["Ragione sociale", "CF", "Data iscrizione", "Scadenza"],
             ["private", "00000000000", "01/01/2026", "31/12/2026"],
             ["private", "", "01/01/2026", "31/12/2026"]]
    page = SimpleNamespace(width=200, height=800, chars=[1], images=[],
                           extract_tables=lambda: [table], close=lambda: None)
    monkeypatch.setattr(pdfplumber, "open", lambda _: nullcontext(SimpleNamespace(pages=[page])))
    cfg = dict(source_key="example-listed", authority_key="example", authority_name="synthetic",
               register_key="example-ordinary", register_name="synthetic", population_scope="listed",
               reference_date="", source_page_url="", resource_url="", sha256="0" * 64)
    result = review.grid_probe(path, cfg)
    assert result["strict_grid_candidates"] == result["strict_grid_held"] == 1
    assert "private" not in json.dumps(result)
    table.append(["Ragione sociale", "CF", "Data domanda"])
    assert "strict_grid_candidates" not in review.grid_probe(path, cfg)


def test_review_stays_in_existing_protected_job(review):
    workflow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    job = workflow.split("  review-914:", 1)[1].split("  replay-916:", 1)[0]
    assert "environment: evidence-archive" in job and "fetch-depth: 0" in job
    assert "github.event_name == 'push'" in job and "github.ref == 'refs/heads/main'" in job
    assert "[review-52385071265]" in job and "python scripts/review_candidate_receipts.py" in job
    assert "python scripts/review_quarantines_914.py" in job
    assert sum(map(len, review.HOLDS)) == 14
