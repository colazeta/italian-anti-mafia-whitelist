"""Bounded Avellino/Livorno follow-up: no population or edition approval."""
from copy import deepcopy
import json
from pathlib import Path

from white_list_archive.acquisition import avellino_livorno_review as followup
from test_rotating_coverage import _fixture, LEFT, RIGHT


def test_exact_pins_and_ambiguous_labels_are_only_clues(monkeypatch):
    args, reads = _fixture(monkeypatch, listed="elenco_iscritti.pdf",
                           applicant="Elenco dei richiedenti")
    state, store, _, _, catalog, _ = args
    pins = {"prova": (("listed", "2" * 64, 120, "2026-12-11"),
                      ("applicant", "3" * 64, 120, "2026-12-11"))}
    def scan(raw, authority, role):
        assert raw == b"private source row"
        return {"pages": 1}
    private, result = followup.audit(state, store, catalog, pins=pins, scanner=scan)
    assert result["originals_verified"] == result["profiles_completed"] == 2
    assert len(private["prova"]) == len(reads) == 3
    rows = result["results"][0]["results"]
    assert rows[0]["landing_exact_anchors"] == 1
    assert rows[0]["population_label_matches"] == 0
    assert rows[1]["population_label_matches"] == 1
    assert result["edition_approved"] is result["population_census_approved"] is False
    assert result["privacy_approved"] is False and result["publications"] == 0
    assert all(value not in json.dumps(result) for value in (LEFT, RIGHT, "private source", "capture_id"))


def test_failed_original_and_missing_or_duplicate_pin_do_not_erase_other_source(monkeypatch):
    args, reads = _fixture(monkeypatch)
    state, store, _, _, catalog, _ = args
    resources = state["robots"]["prova"]["resources"]
    resources[RIGHT + "-alias.pdf"] = deepcopy(resources[RIGHT])
    pins = {"prova": (("listed", "2" * 64, 120, None),
                      ("applicant", "3" * 64, 120, None))}
    private, result = followup.audit(state, store, catalog, pins=pins,
                                    scanner=lambda *args: {"pages": 1})
    assert result["originals_verified"] == result["profiles_completed"] == 1
    assert RIGHT not in reads and RIGHT + "-alias.pdf" not in reads
    assert "listed" in private["prova"] and "applicant" not in private["prova"]
    assert result["results"][0]["results"][1]["landing_exact_anchors"] is None


def test_profile_reports_line_clues_without_text_or_absence_inference(monkeypatch):
    class Page:
        def extract_text(self):
            return "Elenco imprese iscritte\nElenco dei richiedenti\nPrivate synthetic row"
        def close(self):
            pass
    class PDF:
        pages = [Page()]
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
    monkeypatch.setattr(followup.pdfplumber, "open", lambda *args: PDF())
    result = followup.profile_pdf(b"%PDF-synthetic", "livorno", "listed")
    assert result == {"pages": 1, "pages_with_text": 1, "listed_heading_pages": 1,
                      "applicant_heading_pages": 1, "combined_heading_pages": 0}
    assert "Private" not in json.dumps(result)


def test_one_shot_requires_trusted_job_and_frozen_revision_and_verified_receipt(monkeypatch):
    saved = []
    monkeypatch.setattr(Path, "read_text", lambda *args, **kw: "{}")
    monkeypatch.setattr(followup, "audit", lambda *args: ({"private": 1}, {"publications": 0}))
    monkeypatch.setattr(followup.transform, "persist_operational_report",
                        lambda store, out: saved.append(out))
    selected = lambda *, marker: marker == followup.MARKER
    monkeypatch.setenv("GITHUB_JOB", "static-and-db")
    assert followup.run_if_selected({}, None, followup.REVISION, "push", selected) is None
    monkeypatch.setenv("GITHUB_JOB", "transform")
    assert followup.run_if_selected({}, None, followup.REVISION, "workflow_run", selected) is None
    assert not followup.run_if_selected({}, None, "1" * 40, "push", selected)["report_verified"]
    assert not saved
    assert followup.run_if_selected({}, None, followup.REVISION, "push", selected)["report_verified"]
    assert saved[0]["proofs"] == {"private": 1}
    def fail(*args):
        raise RuntimeError("private secret")
    monkeypatch.setattr(followup.transform, "persist_operational_report", fail)
    result = followup.run_if_selected({}, None, followup.REVISION, "push", selected)
    assert result["report_verified"] is False and "private secret" not in json.dumps(result)
