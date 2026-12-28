from pathlib import Path
import json
import pytest


def test_lucca_selection(monkeypatch):
    from white_list_archive.semantic import brescia_replay as audit
    path = Path("data/publication/archive_trials/lucca-2026-12-15.json")
    series = [dict(s, presences=s["expected_source_rows"]) for s in json.loads(path.read_bytes())["config"]["sources"]]
    assert sorted(s["presences"] for s in series) == [107, 356]
    series[0]["sha256"] = "0"*64
    monkeypatch.setattr(audit.presences, "exports", lambda folder: {"presenze.json": json.dumps(dict(series=series))})
    with pytest.raises(ValueError, match="Current scope"):
        audit.lucca_pair(None)


def test_separate_series_and_date_clues(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import review_national_balance as audit
    code = "01234567897"
    one = dict(name="Esempio S.r.l.", identifiers=[code], requested_activities=["I"])
    two = dict(one, requested_activities=["II"])
    def check(same, other=()):
        return audit.adjudicate(code, "esempio srl", same, other, {"esempio srl"}, False)
    assert check([one, two]) == "sector_match"
    assert check([one, one]) == "repeated_match"
    assert check([one]) == "spelling_match"
    assert check([], [one]) == "other_series"
    assert check([dict(one, name="Different")]) == "prior_conflict"
    assert audit.edition(["Ultima modifica: 01/12/2026"], "2026-09-10", "2026-12-28") == "later_marker"
    for text in ("", "01/12/2026", "Ultima modifica: 29/12/2026"):
        assert audit.edition([text], "2026-09-10", "2026-12-28") == "uncertain"
