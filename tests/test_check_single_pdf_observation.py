"""Exercise the private CLI on a synthetic complete PDF."""
from hashlib import sha256
from pathlib import Path
import runpy

import pytest

from test_single_pdf_intake import _synthetic


@pytest.mark.parametrize("role,day", [("listed", "Data iscrizione"), ("applicant", "Data richiesta")])
def test_private_replay_checks_exact_pdf_and_count(monkeypatch, tmp_path, capsys, role, day):
    check = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "check_single_pdf_observation.py"))
    main = check["main"]
    raw = _synthetic(("Denominazione", "Codice fiscale", day, "Settore"))
    path = tmp_path / "secret.pdf"
    path.write_bytes(raw)
    monkeypatch.setitem(check["REVIEWED"], "prova", 12)
    monkeypatch.setitem(check["pdf"].PINS, "prova", (
        role, None, None, sha256(raw).hexdigest(), len(raw), "2026-12-26T00:00:00+00:00"))
    assert main(["prova", path, "12"]) == 0
    assert capsys.readouterr().out == f"prova {role} candidate_keys 12\n"
    for args in (["prova", path, "11"], ["unknown", path], ["prova", tmp_path/"unavailable"]):
        assert main(args) == 1
        output = capsys.readouterr()
        assert not output.out and output.err == "PDF review unavailable or mismatched\n"
    path.write_bytes(raw[:-1] + b"!")
    assert main(["prova", path]) == 1
    assert not capsys.readouterr().out
