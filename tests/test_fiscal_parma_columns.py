"""Private, synthetic monitors for the Parma four-document readback."""
from copy import deepcopy
from io import BytesIO
import json
import logging
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import fiscal_parma_columns
    return fiscal_parma_columns


BASE = ("Sezione", "Denominazione", "Sede legale", "C.F. o P.IVA")
A = BASE + ("Presentazione istanza", "Esito")
L = BASE + ("Data iscrizione", "Data scadenza")
TEST = ("Sezione I", "Sintetica", "Indirizzo", "Esempio", "01/01/2026")
APPLY = TEST + ("in corso",)
LIST = TEST + ("01/01/2027",)


def _entry(sheet, cells, alter=None, missing=None, offset=0):
    boxes = tuple((offset+n*100, 0, offset+(n+1)*100, 30) if n != missing else None for n in range(len(cells)))
    sheet.observe(cells, boxes, lambda b: "Other" if boxes.index(b) == alter else cells[boxes.index(b)])


@pytest.mark.parametrize("cells,expected", [(A, "application"), (L, "registration"),
    (("SETTORE DI ATTIVITÀ", "Ragione sociale", "Sede", "Partita Iva/C.F.", "Data dell'istanza", "Stato"),
     "application"), (L[:5]+A[5:], None), (L[:5], None), (LIST, None), (APPLY, None)])
def test_whole_labels(check, cells, expected):
    assert check.profile(cells)[0] == expected


@pytest.mark.parametrize("index", range(6))
@pytest.mark.parametrize("failure", ("blank", "mismatch", "merged", "different", "digits"))
def test_six_fields_are_mandatory_and_conflict_stops_carry(check, index, failure):
    scan = check.Comparison()
    _entry(scan, A)
    _entry(scan, APPLY)
    bad = list(A)
    if failure in ("blank", "different", "digits"):
        bad[index] = {"blank": "", "different": "Esito ambiguo", "digits": bad[index]+" 2026"}[failure]
    _entry(scan, tuple(bad), index if failure == "mismatch" else None, index if failure == "merged" else None)
    _entry(scan, APPLY)
    result = scan.summary(1, 1, 4, 2)
    assert result["application_aligned"] == result["without_header"] == 1
    assert result["application_literal"] is None
    assert not any(v in json.dumps(result) for v in APPLY)


@pytest.mark.parametrize("case", ("empty", "auxiliary", "shift", "invalid", "date", "missing", "no-id", "names"))
def test_merged_trailing_blanks_do_not_extend_to_data_or_establish_identity(check, case):
    scan = check.Comparison()
    _entry(scan, L+("",), missing=6)
    row = LIST+("Annotazione",)
    params = {}
    if case == "empty":
        row, params = LIST+("",), {"missing": 6}
    if case == "auxiliary":
        params["alter"] = 6
    if case == "shift":
        params["offset"] = 1
    if case == "invalid":
        row = row[:5]+("31/02/2026",)
    if case == "date":
        row = row[:4]+("31/02/2026", row[5])
    if case == "missing":
        params["missing"] = 1
    if case == "no-id":
        row = row[:3]+("", *row[4:])
    for _ in range(12):
        _entry(scan, row, **params)
    result = scan.summary(1, 1, 13, 12)
    expected = 12 if case in ("names", "empty") else 0
    assert result["registration_literal"] == expected
    assert scan.sections["registration"].total() == expected
    if case == "names":
        assert scan.sections["registration"][row] == 12
    assert all(v not in json.dumps(result) for v in ["Annotazione", "Sintetica", "Esempio"])


def test_same_columns_do_not_prove_a_pair_between_editions_or_names(check):
    first, second = check.Comparison(), check.Comparison()
    _entry(first, L)
    _entry(second, A)
    assert check._overlap(first, second) is None
    for _ in range(12):
        _entry(first, LIST)
        _entry(second, APPLY)
    assert check._overlap(first, second) == 12
    _entry(second, APPLY[:3]+("Differente",)+APPLY[4:])
    assert check._overlap(first, second) is None
    for _ in range(9):
        _entry(second, APPLY[:3]+("Differente",)+APPLY[4:])
    assert check._overlap(first, second) == 12
    _entry(second, L)
    _entry(second, LIST)
    assert check._overlap(first, second) is None


def _pdf(header, values, n=10):
    import pymupdf as fitz

    with fitz.open() as pdf:
        for i in range(2):
            page = pdf.new_page(width=800, height=595)
            # The second page has no column headings and cannot inherit the first.
            rows = ([header] if i == 0 else []) + [values] * n
            for y in range(len(rows) + 1):
                page.draw_line((20, 20+y*20), (740, 20+y*20))
            for col in range(7):
                page.draw_line((20+col*120, 20), (20+col*120, 20+len(rows)*20))
            for j, cells in enumerate(rows):
                for k, v in enumerate(cells):
                    page.insert_text((23+k*120, 34+j*20), v, fontsize=8)
        return pdf.tobytes()


@pytest.mark.parametrize("header,values,profile", [(A, APPLY, "application"), (L, LIST, "registration")])
def test_real_grid_and_two_readers_no_page_transfer(check, header, values, profile):
    raw = _pdf(header, values)
    grid = check.original._inspect(raw, "applicant", "2026-03-01")
    snap = deepcopy(grid.physical)
    summary, private = check.analyse(raw, grid, (2, 2, 21, 20))
    assert snap == grid.physical
    assert grid.counts["sector_header_holds"] == 20
    assert summary[profile+"_literal"] == summary["without_header"] == 10
    assert private.keys[profile].total() == 10 and "Sintetica" not in repr(private)
    with pytest.raises(ValueError):
        check.analyse(raw, grid, (2, 2, 21, 19))


@pytest.mark.parametrize("change", ["baseline", "one_failed", "none"])
def test_summary_digest_binds_both_compared_roles_and_rejects_partial_result(check, monkeypatch, change):
    def prior(store, *, observer):
        for key in check.PINS:
            observer(*key, b"private", None)
        return {"source_edition_approved": change == "baseline"}

    def assess(raw, grid, pins):
        if change == "one_failed" and pins[0] == 28:
            raise RuntimeError("private message")
        return {"registration_literal": 0, "application_literal": 0,
                "registration_aligned": 0, "application_aligned": 0}, check.Comparison()

    monkeypatch.setattr(check.original, "run", prior)
    monkeypatch.setattr(check, "analyse", assess)
    monkeypatch.setattr(check, "BASELINE", check.original._digest({"source_edition_approved": False}))
    if change == "baseline":
        with pytest.raises(ValueError):
            check.run(None)
        return
    summary = check.run(None)
    assert summary["failed"] == (change == "one_failed")
    assert summary["inspected"] + summary["failed"] == 4
    assert not summary["population_complete"] and summary["official_date"] is None
    assert not summary["publications"] and not summary["bindings"] and not summary["archive_writes"]
    assert summary["candidate_common_literals"] is None and "private" not in json.dumps(summary)


@pytest.mark.parametrize("bad", ["event", "repository", "job", "ref", "head", "message", "old", "duplicate", "checkout", "none"])
def test_marker_and_parent_are_mandatory(check, tmp_path, monkeypatch, bad, capsys):
    from white_list_archive.storage import evidence
    head = "b" * 40
    path = tmp_path / "push.json"
    msg = check.MARKER
    if bad == "old":
        msg += " [population-links]"
    if bad == "message":
        msg = "anything" + msg
    if bad == "duplicate":
        msg += " " + msg
    ref = "refs/heads/main"
    path.write_text(json.dumps(dict(repository={"full_name": check.REPOSITORY}, ref=ref, after=head,
                                   head_commit=dict(id="a"*40 if bad == "head" else head, message=msg))))
    for k, v in dict(EVENT_PATH=path, EVENT_NAME="push", REF=ref, REPOSITORY=check.REPOSITORY,
                     JOB="review-914", SHA=head).items():
        monkeypatch.setenv("GITHUB_"+k, str(v))
    if bad in ("job", "ref", "repository", "event"):
        monkeypatch.setenv("GITHUB_"+("EVENT_NAME" if bad=="event" else bad.upper()), "other")
    monkeypatch.setattr(check.subprocess, "check_output",
                        lambda *a, **k: b"0"*40 if bad == "checkout" else head.encode())
    previous = logging.root.manager.disable
    config = Mock(side_effect=RuntimeError("private exception"))
    monkeypatch.setattr(evidence.StoreConfig, "from_env", config)
    assert check.main([]) == 1
    assert config.call_count == int(bad == "none")
    assert "private" not in capsys.readouterr().out
    assert previous == logging.root.manager.disable
