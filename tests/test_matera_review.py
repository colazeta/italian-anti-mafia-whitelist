from pathlib import Path
import io
import json

import openpyxl
import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import matera_review
    return matera_review


def sample(audit):
    cfg, = [s for s in json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
            if s["source_key"] == "matera-listed"]
    book = openpyxl.Workbook()
    tab = book.active
    tab.title = "Prova-20260928"
    tab.append(["Prefettura competente", "", "Codice fiscale", "Ragione sociale", "Stato iscrizione"])
    tab.append(["MT", "", '="01234567897"', "Impresa A", "ISCRITTA"])
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue(), cfg


def test_xml_and_openpyxl_crosscheck_by_cell(audit, monkeypatch):
    raw, cfg = sample(audit)
    rows, profile = audit.inspect(raw, "listed", cfg)
    assert profile["cf_valid"] == profile["source_listed"] == 1
    assert profile["sheets"][0]["date_hints"] == ["20260928"]
    item = rows[0]["source_fields"]["confirmed"]
    assert item["columns"] == ["A", "C", "D", "E"] and item["fiscal"] == "01234567897"
    assert item["sheet"] == 1 and item["row"] == 2
    grid = dict(audit.xml_sheets(raw))[1]
    monkeypatch.setattr(audit, "xml_sheets", lambda _: [(1, dict(grid, D2="Different"))])
    with pytest.raises(ValueError, match="Row or column"):
        audit.inspect(raw, "listed", cfg)


def test_other_population_not_automatically_new(audit):
    raw, cfg = sample(audit)
    rows, _ = audit.inspect(raw, "listed", cfg)
    selected = dict(listed=[dict(name="Altro", identifiers=["12345678903"])], applicant=[])
    groups = dict(listed=rows, applicant=[])
    def result():
        counts, hypotheses, journal = audit.compare(groups, selected)
        assert counts["listed"]["first"]["unseen"] == 1
        return journal[0]["result"], len(hypotheses)
    assert result() == ("absent", 1)
    base = dict(name="Impresa A", identifiers=["01234567897"], identifier_field_raw="01234567897",
                record_locator="prior", source_status="renewal_update_in_progress")
    selected["applicant"] = [base]
    assert result() == ("other", 0)
    selected["applicant"] = [dict(base,name="Altro")]
    assert result() == ("review", 0)
    selected["applicant"] = [base,base]
    assert result() == ("review", 0)
    selected["applicant"] = []
    groups["applicant"] = rows
    assert result() == ("absent", 2)
    selected["applicant"] = [base]
    selected["listed"] = [dict(base,source_status="listed",record_locator="other")]
    counts, hypotheses, journal = audit.compare(groups,selected)
    assert counts["codes"]["current_both"] == counts["codes"]["previous_both"] == 1
    assert counts["codes"]["shared"] == 1 and not hypotheses
    assert [r["result"] for r in journal] == ["both","both"]


def test_links_distinct_from_sheet_dates_and_local_exclusion(audit):
    labels = audit.Labels()
    labels.feed(f'<a href="{audit.PINS["listed"][0]}">Iscritte aggiornato al 30 settembre 2026</a>'
                '<a href="/elsewhere">Domande 31/10/2026</a>')
    assert audit.signals(labels.links["listed"])["label_dates"] == ["2026-09-30"]
    assert not audit.signals(labels.links["applicant"])["linked"]
    series = {("matera",): dict(presences=1), ("palermo",): dict(presences=2)}
    counts = audit.national.compare([], {}, series, area="matera")
    assert counts["outside_presences"] == counts["outside_not_detailed"] == 2


def test_private_hold_is_tied_to_its_original_cell(audit):
    raw, cfg = sample(audit)
    doc = openpyxl.load_workbook(io.BytesIO(raw))
    doc.active.append(["MT", "", "", "Impresa A", "IN AGGIORNAMENTO"])
    stream = io.BytesIO()
    doc.save(stream)
    held = []
    rows, profile = audit.inspect(stream.getvalue(),"listed",cfg,held=held)
    assert len(rows) == profile["held"] == len(held) == 1
    assert held[0]["row"] == 3 and held[0]["status"] == "update"
    assert held[0]["columns"][1] == "C" and not held[0]["fiscal"]
    assert "Impresa" not in str(profile)


def test_shifted_cells_keep_literal_provenance_and_skip_expressions(audit):
    raw, cfg = sample(audit)
    doc = openpyxl.load_workbook(io.BytesIO(raw))
    doc.active.append(["MT", "Other", "Impresa A", '="01234567897"', "IN AGGIORNAMENTO",
                       "=1+2", 12345678903])
    stream = io.BytesIO()
    doc.save(stream)
    held = []
    rows, profile = audit.inspect(stream.getvalue(),"listed",cfg,held=held)
    assert "literal_cells" not in rows[0]["source_fields"]["confirmed"]
    assert len(held) == profile["held"] == 1
    cells = held[0]["literal_cells"]
    assert cells["D"] == "01234567897" and cells["C"] == "Impresa A"
    assert "F" not in cells and cells["G"] == "12345678903"
