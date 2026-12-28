from pathlib import Path
import json
import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_workbooks
    return depth_workbooks


def test_bindings(check):
    for key in ("latina", "novara", "vicenza", "terni", "mantova"):
        pins = check.pins(key)
        assert len(pins) == len(check.PAIRS[key]) == (2 if key in ("vicenza", "latina", "novara") else 1)
        assert all(len(p["sha256"]) == 64 and 0 < p["byte_size"] < 1200000 for p in pins)
    assert check.pins("vicenza")[1]["sha256"] == check.OBSERVATIONS["vicenza"]["sha256"]


def test_vicenza_historical_replay_is_independent_of_current_capture_binding(check):
    from depth_vicenza import PINS
    from white_list_archive.acquisition.vicenza_intake import _DEC28
    source = Path(__file__).parents[1] / "data/source_registry/reviewed_capture_bindings.json"
    current = {row["population_scope"]: (row["sha256"], row["byte_size"])
               for row in json.loads(source.read_text())["bindings"] if row["authority_key"] == "vicenza"}
    assert current == _DEC28
    historical = check.pins("vicenza")
    assert [(p["sha256"], p["byte_size"]) for p in historical] == [PINS["listed"], PINS["applicant"]]
    assert all(p["sha256"] not in {digest for digest, _ in current.values()} for p in historical)
    assert historical[0]["url"].endswith("antimafia-white_list-imprese_iscritte_3.xlsx")
    assert historical[1]["url"].endswith("antimafia-white-list-imprese-richiedenti_5.xlsx")


def test_report_is_closed(check, monkeypatch, capsys):
    counts = dict(listed=123, listed_rows=200, applicant_rows=30)
    assert check.validate(dict(counts, name="private", unknown=12)) == counts
    for value in (True, "private", 10001, -1):
        with pytest.raises(ValueError):
            check.validate(dict(counts, listed=value))
    with pytest.raises(ValueError):
        check.checked(b"", check.pins("mantova")[0])

    def fail(*args):
        print("private")
        raise ValueError("private")

    monkeypatch.setattr(check, "analyze", fail)
    assert check.main(["terni", "."]) == 0
    out, err = capsys.readouterr()
    assert "private" not in err + out and '"refused": 20' in out
    monkeypatch.setattr(check, "process", fail)
    assert check.main(["mantova"]) == 1
    out, err = capsys.readouterr()
    assert "private" not in err + out and "blocked" in out


def test_terni_diagnostics_not_approval(check, tmp_path, monkeypatch):
    import depth_terni
    monkeypatch.setattr(check, "pins", lambda key: [])
    monkeypatch.setattr(depth_terni, "diagnostics", lambda: dict(listed=50, listed_rows=55, applicant_rows=25))
    result = check.analyze("terni", tmp_path)
    assert not result["candidate"] and "applicant" not in result["counts"]


def test_all_ragusa_members(check):
    pins = check.pins("ragusa")
    assert len(set(check.PAIRS["ragusa"])) == len(pins) == 11
    assert len({p["sha256"] for p in pins}) == len({p["url"] for p in pins}) == 11
    assert pins[-1]["sha256"] == check.OBSERVATIONS["ragusa"]["sha256"]
    assert pins[-1]["url"] == check.OBSERVATIONS["ragusa"]["url"]


def test_new_replays_bound_to_prior_role_and_originals(check):
    for key, n, pos in (("la-spezia", 2, 1), ("trieste", 10, 0), ("monza-e-della-brianza", 1, 0),
                        ("rieti", 2, 1), ("siena", 2, 0)):
        pins = check.pins(key)
        assert len(pins) == len(set(check.PAIRS[key])) == n
        assert len({p["sha256"] for p in pins}) == len({p["url"] for p in pins}) == n
        for field in ("sha256", "byte_size", "url"):
            assert pins[pos][field] == check.OBSERVATIONS[key][field]


def test_page_change_cannot_grant_delivery_credit(check, monkeypatch, tmp_path):
    import depth_nuoro
    values = dict.fromkeys(check.PAGE_COUNTS, 1)
    assert check.pins("nuoro")[0]["url"] == check.pins("nuoro")[1]["url"]
    assert check.pins("nuoro")[0]["sha256"] != check.pins("nuoro")[1]["sha256"]
    monkeypatch.setattr(depth_nuoro, "diagnostics", lambda: values)
    monkeypatch.setattr(check, "pins", lambda _: [])
    result = check.analyze("nuoro", tmp_path)
    assert not result["candidate"] and result["counts"] == values
    for changes in ({"listed": 20}, {"raw": "private"}, {"links_before": True}):
        with pytest.raises(ValueError):
            check.validate(values | changes, "nuoro")


def test_cohorts_and_rovigo_pin(check, monkeypatch, tmp_path):
    import depth_rieti
    current, old = check.pins("rieti-26"), check.pins("rieti")
    assert current[-1]["sha256"] == old[-1]["sha256"]
    assert len({p["sha256"] for p in current + old}) == 4
    assert check.pins("rovigo")[0]["sha256"] == check.OBSERVATIONS["rovigo"]["sha256"]
    measures = dict(listed_rows=40, applicant_rows=30, listed=22, applicant=12)
    monkeypatch.setattr(depth_rieti, "diagnostics_26", lambda: measures)
    monkeypatch.setattr(check, "pins", lambda _: [])
    result = check.analyze("rieti-26", tmp_path)
    assert not result["candidate"] and result["counts"] == measures



def test_vicenza_28_diagnostic_never_approves_current_pair(check, monkeypatch, tmp_path):
    import depth_vicenza as vi
    expected = check.pins("vicenza-28")
    assert [(p["sha256"], p["byte_size"]) for p in expected] == [vi.PINS_28["listed"], vi.PINS_28["applicant"]]
    assert check.PAIRS["vicenza-28"] != check.PAIRS["vicenza"]
    monkeypatch.setattr(check, "pins", lambda key: [])
    monkeypatch.setattr(vi, "profile_28", lambda: dict(listed=400, listed_rows=1201, applicant_rows=95, applicant=95))
    result = check.analyze("vicenza-28", tmp_path)
    assert result["counts"]["applicant"] == 95 and not result["candidate"]
