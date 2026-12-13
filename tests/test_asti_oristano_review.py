import json

from white_list_archive.acquisition import asti_oristano_review as review


def test_oristano_historical_and_new_links_do_not_imply_current_capture():
    old = review.OLD_ODS[0][1]
    new = review.HOST + "/sites/default/files/69/2026-12/next.ods"
    raw = (f'<a href="{old}">Elenco imprese iscritte</a>'
           f'<a href="{new}">Elenco imprese richiedenti PRIVATE TEXT</a>'
           f'<a href="{new}">Elenco imprese iscritte</a>'
           '<a href="https://invalid.example/sites/default/files/69/next.ods">Iscritte</a>'
           '<a href="/sites/default/files/70/next.ods">Iscritte</a>'
           f'<a href="{new}?private=1">Iscritte</a>').encode()
    private, summary = review.oristano_links(raw, review.ORISTANO_LANDINGS[0][0])
    assert len(private) == summary["ods_links"] == 2
    assert summary["previous_ods_links"] == summary["other_ods_links"] == 1
    assert summary["listed_role_links"] == summary["unresolved_role_links"] == 1
    assert summary["applicant_role_links"] == 0
    assert "PRIVATE TEXT" not in repr(private)
    assert "https://" not in json.dumps(summary)


def test_current_pin_mismatch_does_not_read(monkeypatch):
    state = {"robots": {"asti": {"authority_key": "asti", "status": "changed",
                               "checked_at": "2026-12-12T19:53:36Z",
                               "last_successful_check_at": "2026-12-12T19:53:36Z"}}}
    monkeypatch.setattr(review.rotating_coverage, "_entry",
                        lambda *args: {"state": {"sha256": "0"*64, "byte_size": 1}})
    monkeypatch.setattr(review, "_verify", lambda *args: (_ for _ in ()).throw(AssertionError()))
    import pytest
    with pytest.raises(ValueError, match="Exact current pin"):
        review.read_current(state, None, "asti", "landing", review.ASTI_LANDING)


def test_failed_readbacks_and_marker_do_not_certify(monkeypatch):
    monkeypatch.setenv("GITHUB_JOB", "transform")
    assert review.run_if_selected({}, None, {}, review.REVISION, "workflow_run", lambda **kw: True) is None
    bad = review.run_if_selected({}, None, {}, "0"*40, "push", lambda **kw: True)
    assert not review.complete(bad)
    assert bad["publications"] == bad["database_writes"] == 0
    private, result = review.audit({"schema_version": 1, "robots": {}}, None, {})
    assert not private and not review.complete({**result, "report_verified": True})
    assert result["oristano"]["pages_verified"] == 0
    assert not result["edition_approved"]


def test_asti_census_classifies_physical_geometry_not_parser_anchors():
    cells = ["Fixture", "Fixture office", "", "00000000000", "01/12/2026", "", ""]
    boxes = [(20,0,145,10), (145,0,240,10), (240,0,380,10), (380,0,510,10),
             (510,0,610,10), (610,0,685,10), (685,0,825,10)]
    assert review._listed_row_class(cells, boxes) == "dated_complete"
    merged = list(boxes)
    merged[3] = (240,0,510,10)
    assert review._listed_row_class(cells, merged) == "dated_incomplete"
    pending = list(cells)
    pending[4], pending[6] = "", "In istruttoria"
    assert review._listed_row_class(pending, boxes) == "pending_complete"
    assert review._listed_row_class([""]*7, boxes) == "empty"
    assert review._listed_row_class(["Sezione IV"]+[""]*6, boxes) == "section_label"
    assert review._listed_row_class(["Ragione sociale", "Sede legale"]+[""]*5, boxes) == "header"


def test_asti_applicant_header_requires_all_seven_roles():
    header = ["Ragione sociale", "Sede legale", "Sede secondaria", "Codice fiscale / partita IVA",
              "Attività", "Data presentazione istanza", "Esito"]
    assert review._applicant_header(header)
    assert not review._applicant_header(header[:-1])
    assert not review._applicant_header(header[:5]+["Data scadenza", "Esito"])
    assert not review._applicant_header([""]*7)


def test_census_has_existing_protected_push_trigger_and_distinct_marker(monkeypatch):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/transform-reviewed-captures.yml").read_text()
    push = workflow.split("  workflow_run:", 1)[0].split("  push:", 1)[1]
    assert "'src/white_list_archive/acquisition/asti_oristano_review.py'" in push
    monkeypatch.setenv("GITHUB_JOB", "transform")
    bad = review.run_if_selected({}, None, {}, "0"*40, "push",
                                 lambda marker: marker == review.CENSUS_MARKER)
    assert bad["report_verified"] is False
    assert review.run_if_selected({}, None, {}, review.REVISION, "workflow_run",
                                  lambda marker: marker == review.CENSUS_MARKER) is None
