from pathlib import Path
import pytest


def test_reggio_request_column(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import reggio_calabria_fiscal as rc
    header = ["N", "Ragione sociale", "Sede", "", "Codice fiscale / P.IVA", "", "Data", ""]
    rc.verify_header([[[header]]])
    assert rc.fields([""]*4 + ["01234567897 / RSSMRA85T10A562S"], [4])["identifiers"] == [
        "01234567897", "RSSMRA85T10A562S"]
    for column in ("CF", ""):
        header[3] = column
        if not column:
            header[4] = ""
        with pytest.raises(ValueError):
            rc.verify_header([[[header]]])


def test_failure_report_excludes_exception_text(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import review_quarantines_914 as audit
    try:
        raise ValueError("private content")
    except ValueError as exc:
        assert audit.refusal(exc) == {"error": "ValueError", "at": []}
    assert sum(audit.HELD) == 17
