import hashlib
from pathlib import Path
import pytest


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import rebind_la_spezia
    return rebind_la_spezia


def test_exact_two_roles_four_captures(module):
    assert set(module.PAIRS) == {"listed", "applicant"}
    assert len({p[0] for _, *pins in module.PAIRS.values() for p in pins}) == 4
    for url, old, new in module.PAIRS.values():
        assert url.startswith("https://prefettura.interno.gov.it/")
        assert old[1] != new[1] and old[2] == new[2]
        assert old[3].startswith("2026-12-26") and new[3].startswith("2026-12-28")
        with pytest.raises(ValueError):
            module.checked(b"wrong", new)


def test_drift_never_promotes(module, monkeypatch):
    monkeypatch.setattr(module, "compare", lambda role, *_: role == "listed")
    def never(*args):
        pytest.fail("A changed population must not inherit the historical screen")
    monkeypatch.setattr(module, "diagnostics", never)
    result = module.run(lambda *_: (b"private", "receipt"))
    assert not result["exact_pair_equal"] and "counts" not in result
    assert result["publications"] == 0 and not result["edition_approved"]


def test_continuity_remains_historical(module, monkeypatch):
    monkeypatch.setattr(module, "compare", lambda *_: True)
    monkeypatch.setattr(module, "diagnostics", lambda *_: dict(
        listed=65, applicant=13, listed_rows=349, listed_repetitions=38, listed_excluded_rows=246))
    result = module.run(lambda *_: (b"private", "receipt"))
    assert result["exact_pair_equal"] and result["counts"]["listed"] == 65
    assert result["screen_observed_on"] == "2026-12-26"
    assert result["diagnostic_only"] and not result["status_approved"] and result["publications"] == 0


@pytest.mark.parametrize("difference", ["date", "markup", "cells", "sections"])
def test_any_material_difference_rejects_pair(module, monkeypatch, difference):
    old, new = b"old", b"new"
    pins = [(str(i), hashlib.sha256(raw).hexdigest(), len(raw), f"2026-12-{26 + i}T00:00:00+00:00")
            for i, raw in enumerate((old, new))]
    monkeypatch.setattr(module, "explicit_update_date",
                        lambda raw, _: "2026-12-20" if difference == "date" and raw == new else module.baseline.PAGE_UPDATED)
    for name, stage in (("grid", "markup"), ("_grids", "cells"), ("review_source_content", "sections")):
        monkeypatch.setattr(module, name, lambda raw, *_, stage=stage: [raw] if difference == stage else [])
    assert not module.compare("listed", old, new, *pins)
