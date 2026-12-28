from hashlib import sha256
import json
from pathlib import Path

import pytest

from white_list_archive.parsers import successor_candidates as reader
from white_list_archive.semantic import brescia_replay as audit


def test_taranto_semantic_boundary(monkeypatch):
    folder = Path("data/publication")
    trial = json.loads((folder / "archive_trials/taranto-2026-12-18-rcb6684e66ff7aa35.json").read_bytes())
    series = [dict(s, presences=s["expected_source_rows"], digest_basis="semantic",
                   sha256=s["semantic_sha256"]) for s in trial["config"]["sources"]]
    assert sorted(s["presences"] for s in series) == [228, 400]
    monkeypatch.setattr(audit.presences, "exports", lambda folder: {"presenze.json": json.dumps(dict(series=series))})
    series[0]["sha256"] = "0"*64
    with pytest.raises(ValueError, match="Current scope"):
        audit.taranto_pair(None)


def test_physical_candidates_keep_separate_rows_and_no_decision(tmp_path, monkeypatch):
    path = tmp_path / "source.pdf"
    path.write_bytes(b"synthetic")
    cfg = dict(authority_key="belluno", register_key="belluno-ordinary",
               population_scope="listed_and_applicant", source_key="belluno-combined",
               authority_name="Belluno", register_name="White List", reference_date="",
               resource_url="https://example.test/a.pdf", source_page_url="https://example.test/",
               sha256=sha256(path.read_bytes()).hexdigest())
    class Page:
        def extract_tables(self):
            return [[["Nome", "", code, "", "", "", "", ""] for code in
                     ("01234567897", "01234567897", "123", "")]]
    monkeypatch.setattr(reader, "physical", lambda path, area: reader.page_rows(Page(), area))
    batch = reader.parse(path, cfg)
    assert len(batch.records) == len(batch.diagnostics["held_positions"]) == 2
    assert len({r["record_locator"] for r in batch.records}) == 2
    assert not batch.diagnostics["publication_approved"]
    for row in batch.records:
        assert row["source_status"] == "other_or_unknown"
        assert not row["reference_date"] and not row["identifiers"]
    for change in (dict(population_scope="listed"), dict(authority_key="asti"),
                   dict(reference_date="2026-09-11"), dict(sha256="0"*64)):
        with pytest.raises(ValueError):
            reader.parse(path, dict(cfg, **change))


def test_ruled_fiscal_columns_require_repeated_corroboration():
    table = [["1", "Prima", "Comune", "01234567897"],
             ["2", "Seconda", "Comune", "12345678903"]]
    assert list(reader.ruled(table[:1])) == []
    assert len(list(reader.ruled(table))) == 2
    table[1][3] = "01234567898"
    assert not list(reader.ruled(table))


def test_palermo_keeps_both_cells_and_checks_layout():
    table = [["1", "Prima", "Comune", "", "", "01234567897", "12345678903"] + [""]*11]
    assert list(reader.palermo_grid([(1, 1, table)])) == [([1, 1, 1], "Prima", table[0][5:7])]
    table[0].pop()
    assert not list(reader.palermo_grid([(1, 1, table)]))


def test_possible_form_is_not_inferred_from_empty_rows():
    text = "Il sottoscritto ____ dichiara di aver indicato il codice fiscale. " + "testo " * 34 + "firma"
    assert reader.form_clues(text)
    for extra in (" Sezione", " 01234567897", " elenco delle imprese", " RSSMRA85T10A562S"):
        assert not reader.form_clues(text + extra)
    assert not reader.form_clues(text.replace("firma", ""))
    assert not reader.form_clues(text.replace("____", ""))
    assert not reader.form_clues("")
