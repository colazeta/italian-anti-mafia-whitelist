"""Regression fixtures for the four-original Novara comparison; no source rows."""
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture
def mod(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import novara_current_pair
    return novara_current_pair


HEADER = ("Ragione sociale", "Sede legale", "Sede secondaria", "Codice fiscale / partita IVA",
          "Data di iscrizione", "Data scadenza", "Aggiornamento in corso")
ROW = ("Synthetic name", "Common seat", "", "01234567890",
       datetime(2026, 6, 3), datetime(2027, 6, 3), "")
PDF_ROW = ("Synthetic\nname", "Common seat", None, "01234567890", "03/06/2026", "03/06/2027", None)


def test_pins_are_distinct(mod):
    pins = [mod.LANDING, *(p for formats in mod.PINS.values() for p in formats.values())]
    assert len({p[1] for p in pins}) == len({p[2] for p in pins}) == 5
    with pytest.raises(ValueError):
        mod.checked(b"wrong", pins[0])


def test_count_full_rows_preserves_multiplicity_and_other_cells(mod):
    a, metrics = mod.bound_rows([([HEADER, ROW, ROW], set())], "listed")
    b, _ = mod.bound_rows([([HEADER, PDF_ROW], set())], "listed")
    assert metrics["verified_headers"] == 1 and metrics["bound_rows"] == 2
    assert sum((a & b).values()) == 1
    changed = (*PDF_ROW[:-1], "Different note")
    c, _ = mod.bound_rows([([HEADER, changed], set())], "listed")
    assert not (a & c)
    no_header, stats = mod.bound_rows([([PDF_ROW], set())], "listed")
    assert not no_header and stats["unbound_or_masked"] == 1
    masked, stats = mod.bound_rows([([HEADER, ROW], {2})], "listed")
    assert not masked and stats["unbound_or_masked"] == 1


def test_role_evidence_counts_exact_targets_and_hidden_anchors(mod):
    anchors = []
    for role, formats in mod.PINS.items():
        name = "Elenco imprese iscritte" if role == "listed" else "Elenco imprese richiedenti"
        for fmt, pin in formats.items():
            anchors.append(f'<a href="{pin[0]}">{name}</a>')
    report = mod.role_evidence(("<html><body>"+"".join(anchors)+"</body></html>").encode())
    assert report["mode"] == "strict" and not report["certified"]
    assert all(v["primary_exact"] == v["independent_visible"] == 1
               for role in report["links"].values() for v in role.values())
    hidden = ("<html><body>"+anchors[0].replace("<a ", "<a hidden ")+"".join(anchors[1:])+"</body></html>").encode()
    assert mod.role_evidence(hidden)["links"]["listed"]["xlsx"]["independent_visible"] == 0


def test_receipts_before_any_data_screen_and_partial_failure(mod, monkeypatch):
    blobs = {role:{fmt:f"{role}-{fmt}".encode() for fmt in formats}
             for role, formats in mod.PINS.items()}
    landing_raw = b"landing"
    def pin(raw):
        return ("https://example.test", raw.decode(), sha256(raw).hexdigest(),
                len(raw), "2026-12-28T13:00:00+00:00", "text/html")
    monkeypatch.setattr(mod,"LANDING",pin(landing_raw))
    monkeypatch.setattr(mod,"PINS",{role:{fmt:pin(raw) for fmt,raw in formats.items()} for role,formats in blobs.items()})
    monkeypatch.setattr(mod,"role_evidence",lambda raw: {"certified":False})
    seen = []
    def load(p):
        seen.append(p[1]); return p[1].encode(), "receipt"
    def compare(role, spreadsheet, pdf, detail):
        assert len(seen) == 5
        if role == "listed":
            raise ValueError("private content")
        return {"matching_full_rows":12}
    monkeypatch.setattr(mod,"compare",compare)
    out = mod.run(load)
    assert out["roles"]["listed"] == {"comparison":"unverified"}
    assert out["roles"]["applicant"]["matching_full_rows"] == 12
    assert out["publications"] == 0 and not out["population_binding_approved"]
    assert not out["official_edition_date_approved"] and "private content" not in repr(out)


def test_current_grid_keeps_old_geometry_and_exact_pin(mod, monkeypatch):
    import depth_novara as reader
    from test_depth_novara import workbook, listing
    sample = workbook(listing())
    monkeypatch.setitem(reader.CURRENT_PINS,"listed",(sha256(sample).hexdigest(),len(sample)))
    rows, masked, formulas, _ = reader._grid(sample, "listed", current=True)
    assert len(rows) == 110 and not masked and not formulas
    with pytest.raises(ValueError):
        reader._grid(sample+b"!", "listed", current=True)


def test_exact_workbook_signature_recovers_line_breaks_not_different_headers(mod):
    # Physical PDF header can break a single word; the body text cannot be
    # used to infer missing columns. All seven header cells must match.
    header = ("Denominazione", "Sede legale", "Altra sede", "Codice fiscale / partita IVA",
              "Oggetto", "Data istanza", "Note")
    row = ("Synthetic request", "Common seat", "", "01234567890", "scope", "03/06/2026", "")
    folded = tuple(v.replace("Denominazione","Denomina\nzione") for v in header)
    confirmed = mod.workbook_headers([header], set(), "applicant")
    keys, metrics = mod.bound_rows([([folded,row], set())], "applicant", confirmed)
    assert metrics["exact_workbook_header_matches"] == 1 and sum(keys.values()) == 1
    broken = (*folded[:-1], "Different field")
    keys, metrics = mod.bound_rows([([broken,row], set())], "applicant", confirmed)
    assert not keys and metrics["unresolved_header_shared_cells_6"] == 1


def test_strict_group_screen_never_accepts_unmatched_or_applicant_overlap(mod):
    from test_depth_novara import key
    valid = (*ROW[:3], key(100), *ROW[4:])
    matched, _ = mod.bound_rows([([HEADER,valid],set())],"listed")
    applicant = ("Other request", "Other seat", "", key(101), "scope", "03/06/2026", "")
    details = {
        "listed":{fmt+"_rows":[HEADER,valid] for fmt in ("xlsx","pdf")},
        "applicant":{fmt+"_rows":[applicant] for fmt in ("xlsx","pdf")},
    }
    for fmt in ("xlsx","pdf"):
        details["listed"][fmt+"_keys"]=matched
        details["applicant"][fmt+"_keys"]={}
    result=mod.strict_group_screen(details)
    assert result["strict_diagnostic_groups"] == 1 and not result["non_linkability_approved"]
    details["listed"]["pdf_rows"].append(valid)
    assert not mod.strict_group_screen(details).get("strict_diagnostic_groups")
    details["listed"]["pdf_rows"].pop()
    details["applicant"]["pdf_rows"].append(("unknown",key(100)))
    assert not mod.strict_group_screen(details).get("strict_diagnostic_groups")
