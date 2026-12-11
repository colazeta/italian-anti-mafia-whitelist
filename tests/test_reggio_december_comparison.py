"""Only synthetic margin text and row values are used here."""
from collections import Counter
import json
from types import SimpleNamespace

import pytest

from white_list_archive.acquisition import reggio_december_comparison as compare


def test_margin_date_does_not_transfer_from_a_row_or_filename_or_other_population():
    flags = compare._margin_flags("Prefettura di Reggio Calabria\nElenco ditte iscritte\n"
                                  "Aggiornato al 2 dicembre 2026", "Pag. 2 di 7", "applicant", 2, 7)
    assert flags["authority_above_table"] and flags["dec02_update_label"]
    assert not flags["dec02_near_population_title"]
    assert flags["exact_footer_pagination"] and not flags["dec02_with_exact_footer_pagination"]
    flags = compare._margin_flags("Elenco delle richieste\nAggiornato al 02/12/2026",
                                  "02/12/2026 Pagina 2/7", "applicant", 2, 7)
    assert flags["dec02_near_population_title"] and flags["dec02_with_exact_footer_pagination"]
    flags = compare._margin_flags("Elenco ditte iscritte\n02/12/2026",
                                  "12/12/2026 Pagina 5/7", "listed", 2, 7)
    assert not flags["dec02_near_population_title"] and not flags["dec02_below_table"]
    assert not flags["exact_footer_pagination"] and not flags["dec02_update_label"]
    assert not compare._margin_flags("", "02-dic-2026.pdf", "applicant", 1, 1)["dec02_update_label"]


def test_strict_margin_excludes_touching_and_overlapping_text_and_reports_counts_only():
    rows = [(1, 5, "Prefettura di Reggio Calabria"), (8, 10, "Aggiornato al 02/12/2026"),
            (30, 40, "Elenco delle richieste 02/12/2026"), (80, 95, "02/12/2026"),
            (90, 92, "02/12/2026"), (96, 99, "PRIVATE TEXT Pag. 1 di 1")]
    def filtered(predicate):
        return SimpleNamespace(extract_text=lambda: "\n".join(
            text for top, bottom, text in rows if predicate(dict(top=top, bottom=bottom))))
    page = SimpleNamespace(pdf=SimpleNamespace(pages=[None]), bbox=(0, 0, 100, 100), filter=filtered)
    probe = SimpleNamespace(population="applicant", margins=Counter())
    compare.Comparison.current_table(probe, 1, page, SimpleNamespace(bbox=(1, 10, 99, 90)), [])
    assert probe.margins["exact_footer_pagination"] == probe.margins["authority_above_table"] == 1
    assert not any(n for k, n in probe.margins.items() if "dec02" in k)
    assert "PRIVATE" not in json.dumps(probe.margins)
    with pytest.raises(ValueError, match="margin bounds"):
        compare.Comparison.current_table(probe, 1, page, SimpleNamespace(bbox=(1, 100, 99, 90)), [])


def test_counts_keep_duplicate_and_corrected_contexts_separate():
    row = ("1", "PRIVATE NAME", "Office", "", "012345", "bad", "bad", "", "PRIVATE NOTE")
    fixed = ("2", *row[1:5], "01/12/2026", *row[6:])
    earlier = [row, ("2", *row[1:])]
    later = [("3", *row[1:]), fixed, ("4", "OTHER", *row[2:])]
    result = compare._comparison(earlier, later, "listed")
    assert result["data_rows"] == {"common": 1, "november_unmatched": 1, "december_unmatched": 2}
    assert result["malformed_dates"] == {"common": 3, "november_unmatched": 1, "december_unmatched": 2}
    assert result["unknown_outcomes"]["common"] == result["raw_only_identifiers"]["common"] == 2
    assert result["blank_activities"]["december_unmatched"] == 1
    assert "PRIVATE" not in json.dumps(result) and "012345" not in json.dumps(result)
    applicants = [("1", "PRIVATE NAME", "", "", "ABCDEF12G34H567I", "", "bad", "istruttoria"),
                  ("2", "PRIVATE", "Office", "", "", "Work", "", "")]
    result = compare._comparison([], applicants, "applicant")
    for key in ("sixteen_character_identifiers", "blank_identifiers", "blank_dates", "malformed_dates",
                "blank_offices", "blank_activities", "unknown_outcomes"):
        assert result[key]["december_unmatched"] == 1
    assert "ABCDEF" not in json.dumps(result)


def test_comparison_requires_both_originals_both_outputs_and_complete_pages(monkeypatch):
    from white_list_archive.acquisition import dec03_projection_review as projection
    digest = compare.sha256(b"current").hexdigest()
    with pytest.raises(ValueError, match="original mismatch"):
        compare.Comparison("listed", b"unreviewed", b"current", digest)
    monkeypatch.setattr(compare, "PINS", (("listed", compare.sha256(b"prior").hexdigest(), 5),))
    monkeypatch.setitem(projection.REVIEW_PINS, ("reggio-calabria", "listed"), (digest,))
    with pytest.raises(ValueError, match="original mismatch"):
        compare.Comparison("listed", b"prior", b"altered", digest)
    probe = compare.Comparison("listed", b"prior", b"current", digest)
    row = ("1", "PRIVATE", "office", "", "012345", "bad", "", "activity", "other")
    probe.prior_table(1, None, None, [row])
    monkeypatch.setitem(compare._DIGESTS, "listed", (compare.records_digest(probe.records), "pinned"))
    meta = {"candidate_records_sha256": "pinned", "candidate_status_counts": {"other_or_unknown": 1}}
    rows = [(1, 1, None, row)]
    with pytest.raises(ValueError, match="projection or page"):
        probe.finish(rows, meta, 1)
    probe.margins.update(pages_checked=1)
    with pytest.raises(ValueError, match="projection or page"):
        probe.finish(rows, dict(meta, candidate_records_sha256="drift"), 1)
    with pytest.raises(ValueError, match="denominator"):
        probe.finish(rows, dict(meta, candidate_status_counts={}), 1)
    result = probe.finish(rows, meta, 1)
    assert result["both_candidate_digests_verified"] and result["context_counts"]["data_rows"]["common"] == 1
    assert not any(result[k] for k in ("edition_date_approved", "privacy_approved", "public_release_eligible"))
    assert "PRIVATE" not in json.dumps(result)


def test_local_dates_exclude_filenames_hidden_text_nearby_links_and_shared_containers():
    pairs = [("listed", "https://example.invalid/listed"), ("applicant", "https://example.invalid/apps")]
    listed = '<a href="/listed">Elenco ditte iscritte</a>'
    apps = '<a href="/apps">Elenco richiedenti</a>'
    cases = f"""<div>Aggiornato al 2 dicembre 2026 {listed}{apps}</div>
        <div>{listed}<b hidden>Aggiornato al 2 dicembre 2026</b>PRIVATE</div>
        <div>{listed}02-dic-2026.pdf</div>
        <div>{listed}Richiedenti aggiornati al 02/12/2026</div>
        <div>{apps}Aggiornato al 02/12/2026</div>
        <div>{apps}<a href="/other">link</a>Aggiornato al 02/12/2026</div>"""
    result = compare.local_dates(cases.encode(), "https://example.invalid/", pairs)
    assert result["listed"]["eligible_link_contexts"] == result["listed"]["conflicting_link_contexts"] == 1
    assert result["listed"]["dec02_in_local_text"] == result["listed"]["dec02_local_update_label"] == 0
    assert result["applicant"]["dec02_in_local_text"] == result["applicant"]["dec02_local_update_label"] == 1
    assert "PRIVATE" not in json.dumps(result)
    assert not compare._margin_flags("", "02-dic-2026.pdf", "listed", 1, 1)["dec02_below_table"]


def test_scanner_leaves_existing_projection_unchanged_and_checks_only_designated_push(monkeypatch):
    from contextlib import nullcontext
    from white_list_archive.acquisition import dec03_family_census as family
    from white_list_archive.acquisition import dec03_projection_review as projection
    from white_list_archive.acquisition import dec10_candidate_readback as trigger

    key = ("reggio-calabria", "listed")
    header = ["N.", "Ragione Sociale", "Sede legale", "Sede secondaria",
              "Codice fiscale", "Data iscrizione", "Scadenza", "Attività", "Esito"]
    records = [["1", "PRIVATE", "Office", "", "01234567890", "02/12/2026", "", "A", ""],
               ["2", "SECOND", "", "", "012345", "01/12/2026", "bad", "", "other"]]
    table = SimpleNamespace(bbox=(1, 10, 99, 90), extract=lambda: [header, *records])
    page = SimpleNamespace(width=100, height=100, bbox=(0, 0, 100, 100),
                           find_tables=lambda: [table], close=lambda: None,
                           filter=lambda predicate: SimpleNamespace(extract_text=lambda: ""))
    page.pdf = SimpleNamespace(pages=[page])
    monkeypatch.setattr(family.pdfplumber, "open", lambda stream: nullcontext(page.pdf))
    monkeypatch.setattr(trigger, "selected_from_environment", lambda marker: False)
    first, second = (compare.sha256(raw).hexdigest() for raw in (b"old", b"new"))
    monkeypatch.setitem(family.CURRENT_PHYSICAL_COUNTS, key, (1, 3))
    profile = family._scan(b"old", b"new", *key, second)
    monkeypatch.setitem(projection.REVIEW_PINS, key, (second, profile["whole_physical_profile_sha256"], 2, 2))
    cfg = dict(projection._configuration(*key), sha256=second)
    monkeypatch.setattr(projection, "_configuration", lambda *args: cfg)
    baseline = family._scan(b"old", b"new", *key, second)
    assert "reggio_comparison" not in baseline
    old = [compare.candidate_record(r, "listed", first, 1, i) for i, r in enumerate(records, 2)]
    monkeypatch.setattr(compare, "PINS", (("listed", first, 3),))
    monkeypatch.setitem(compare._DIGESTS, "listed", (compare.records_digest(old),
                        baseline["candidate_projection_review"]["candidate_records_sha256"]))
    monkeypatch.setattr(trigger, "selected_from_environment", lambda marker: marker == compare.MARKER)
    extended = family._scan(b"old", b"new", *key, second)
    result = extended.pop("reggio_comparison")
    assert result["context_counts"]["data_rows"]["common"] == 2
    assert extended == baseline and "PRIVATE" not in json.dumps(result)
    records[0][1] = "DRIFT"
    with pytest.raises(ValueError, match="intact physical profile"):
        family._scan(b"old", b"new", *key, second)
