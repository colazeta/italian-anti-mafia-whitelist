import pytest
from pathlib import Path


@pytest.mark.parametrize("name, expected", [
    ("S.R.L. ALFA SCAVI", "SRL"), ("S.P.A. BETA", "SPA"),
    ("ALFA SRL CON SOCIO UNICO", "SRL"), ("ALFA SRL IN LIQUIDAZIONE", None),
    ("ALFA SRL DI BETA", None), ("SRL BETA SPA", None), ("SPA DI ALFA", None),
    ("ALFA SRL 2024", None), ("ALFA S.A.S. DI BETA", None),
])
def test_internal_form_without_rewriting_source(monkeypatch, name, expected):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    from form_review import internal
    _, form = internal(name)
    if expected:
        assert form[:2] == (expected, "")
    else:
        assert form is None
