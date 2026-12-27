"""Private replay using strictly synthetic originals, withholding mismatches."""
from hashlib import sha256
from pathlib import Path
import runpy

from white_list_archive.acquisition import rovigo_intake as word


def test_replay_checks_both_exact_originals_and_total(monkeypatch, tmp_path, capsys):
    main = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "check_rovigo_observation.py"))["main"]
    originals = {"listed": b"synthetic A", "applicant": b"synthetic B"}
    pins = {k: (sha256(v).hexdigest(), len(v)) for k, v in originals.items()}
    monkeypatch.setattr(word, "_DEC21_PINS", pins)
    paths = [tmp_path / "private-A.doc", tmp_path / "private-B.doc"]
    for path, data in zip(paths, originals.values(), strict=True):
        path.write_bytes(data)
    header = ("Denominazione", "Sede legale", "Codice fiscale", "Data iscrizione",
              "Settore", "", "", "")
    rows = [header, *(("TEST", "Town", f"{i:011}", "01/01/2020", "", "", "", "") for i in range(10))]
    missed = ("OMITTED", "Town", "99999999999", "01/01/2020", "", "", "", "")
    monkeypatch.setattr(word, "_native", lambda raw: (
        [("prefix",), header, missed, *rows[1:]], ["Ditte iscritte"]))
    monkeypatch.setattr(word, "_docbook", lambda raw: (rows, ["Ditte iscritte"]))
    assert main(paths + ["10"]) == 0
    assert capsys.readouterr().out == "rovigo listed candidate_keys 10\n"
    for args in [paths + ["11"], paths[::-1], [paths[0], tmp_path / "private-missing.doc"]]:
        assert main(args) == 1
        output = capsys.readouterr()
        assert not output.out and output.err == "Rovigo listing review unavailable or mismatched\n"
    rows.pop()
    assert main(paths) == 1
    assert not capsys.readouterr().out
