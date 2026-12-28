import json
from pathlib import Path

import pytest

from white_list_archive.parsers.candidate_pdf_tables import explicit_header
from white_list_archive.semantic import brescia_replay as audit


def test_cagliari_scope_and_binding(monkeypatch):
    from white_list_archive.parsers import december_pairs
    folder = Path("data/publication")
    trial = json.loads((folder / "archive_trials/cagliari-2026-12-13.json").read_bytes())
    sources = trial["config"]["sources"]
    series = [dict(s, presences=trial["changes"][s["source_key"]]["count"]) for s in sources]
    assert {s["population_scope"]: s["presences"] for s in series} == {"listed": 806, "applicant": 31}
    monkeypatch.setattr(audit.presences, "exports", lambda folder: {"presenze.json": json.dumps(dict(series=series))})
    for source in sources:
        with pytest.raises(ValueError, match="Unbound PDF"):
            december_pairs.require_binding(source, b"wrong")
    series[0]["presences"] += 1
    with pytest.raises(ValueError, match="Current scope"):
        audit.cagliari_pair(None)
    series.pop()
    with pytest.raises(ValueError, match="Unexpected Cagliari"):
        audit.cagliari_pair(None)


def test_combined_headers_do_not_mix_populations():
    common = ["Ragione sociale / denominazione", "C.F. e/o P. IVA"]
    listed = common + ["Data iscrizione nella White List", "Scadenza della validità"]
    request = "Data presentazione istanza di iscrizione in White List"
    assert explicit_header(listed, "listed") == (4, 0, 1, 2, 3)
    assert explicit_header(common + [request], "applicant") == (3, 0, 1, 2, None)
    for role in ("listed", "applicant"):
        assert not explicit_header(listed + [request], role)
        assert not explicit_header(listed + ["CF"], role)
