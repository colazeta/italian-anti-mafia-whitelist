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


def test_columns_and_unlabelled_tokens():
    from white_list_archive.semantic.fiscal_pairs import headings, read_fields
    cf, vat = "RSSMRA85T10A562S", "01234567897"
    assert headings([""]*5 + ["Codice\nFiscale", "P. IVA"]) == ([5], [6])
    assert headings([""]*5 + ["CF / P. IVA", "P. IVA"]) != ([5], [6])
    fields, checks, shape = read_fields([cf, vat], True)
    assert (fields, checks, shape) == ({"cf": cf, "vat": vat}, {"cf": "pass", "vat": "pass"}, "dual")
    assert read_fields(["12345678903", vat], True)[2] == "dual"
    assert read_fields([vat, vat], True)[2] == "equal"
    assert read_fields([cf, ""], True)[2] == "single"
    assert read_fields([cf, "123456789"], True)[2] == "partial"
    assert read_fields([cf, "01234567898"], True)[1]["vat"] == "check"
    assert read_fields([vat, cf], True)[1]["vat"] == "format"
    assert read_fields(["", ""], True)[2] == "empty"
    fields, _, kind = read_fields([f"CF/PI {cf}/{vat}"], False)
    assert kind == "mixed_pair" and set(fields) == {"mixed_16", "mixed_11"}
    assert read_fields([f"CF/PI {cf}/0 1234567897"], False)[2] == "untyped"
    assert read_fields([f"CF/PI {vat}/12345678903"], False)[2] == "untyped"


def test_reconcile_only_intact_rows_without_inferring_events(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import reconcile_successors as prior
    from white_list_archive.semantic.fiscal_pairs import read_fields

    cf, vat = "RSSMRA85T10A562S", "01234567897"
    selected = dict(name="Example", record_locator="a", identifiers=[cf, vat])
    candidate = dict(name="Example", record_locator="b", identifier_field_raw=cf + " / " + vat)
    other = dict(name="Else", record_locator="x", identifiers=["12345678903"])
    def run(base, elsewhere=(), verified=True, pair=(cf, vat)):
        fields, checks, shape = read_fields(pair, True)
        obj = dict(values=fields, checks=checks, shape=shape, confirmed=verified)
        counts = prior.compare_fiscal_fields([candidate], base, elsewhere, {"b": obj}, ["b"], [])
        assert counts["reviewed"] == counts["previous_held"] == 1
        assert cf not in str(counts) and vat not in str(counts)
        assert counts["held_outcome_" + obj["outcome"]] == 1
        return obj["outcome"]

    assert run([selected]) == "same_series"
    assert run([selected], verified=False) == "reader_review"
    assert run([selected], pair=(cf, "123")) == "field_review"
    assert run([selected, selected]) == "repeated_prior"
    assert run([dict(selected, identifiers=[cf]), dict(selected, identifiers=[vat])]) == "prior_conflict"
    assert run([dict(selected, name="Other")]) == "prior_conflict"
    assert run([other], [selected]) == "other_series"
    assert run([other]) == "absent_local"
    assert run([dict(other, name="Example")]) == "name_conflict"
    assert run([selected], [dict(selected, name="Different")]) == "prior_conflict"


def test_bind_to_actual_cells_and_reject_cross_row_alignment():
    from white_list_archive.semantic.fiscal_pairs import inside
    words = [(1, 1, 25, 9, "first"), (31, 1, 55, 9, "other"), (1, 11, 25, 19, "second")]
    assert inside((0, 0, 30, 10), words) == "FIRST"
    assert inside((0, 10, 30, 20), words) == "SECOND"
    assert inside(None, words) is None


def test_recheck_independent_pdf_grid():
    fitz = pytest.importorskip("fitz")
    from white_list_archive.semantic.fiscal_pairs import recheck
    doc = fitz.open()
    page = doc.new_page(width=1000, height=180)
    for i in range(19):
        page.draw_line((5+55*i, 15), (5+55*i, 105))
    for j in range(4):
        page.draw_line((5, 15+30*j), (995, 15+30*j))
    item = dict(name="Example", record_locator="one", source_fields=dict(
        physical_position=[1, 1, 2], fiscal_cells=["01234567897", "12345678903"]))
    for n, cells in enumerate([["No", "Name", "Office", "", "", "CF", "P. IVA"],
                               ["1", "Example", "Office", "", "", "01234567897", "12345678903"],
                               ["2", "Another", "Office", "", "", "", "123"]]):
        for i, value in enumerate(cells):
            page.insert_text((7+55*i, 30+30*n), value, fontsize=6)
    data = doc.tobytes()
    doc.close()
    held = [([1,1,1], "review"), ([1,1,3], "review")]
    decisions, refused, counts = recheck(data, "palermo-applicants", [item], held)
    assert decisions["one"]["confirmed"] and decisions["one"]["shape"] == "dual"
    assert len(refused) == 2 and counts["suspended_header"] == counts["suspended_invalid"] == 1
    assert counts["ordinal_words"] == counts["grid_ordinals"] == 2
    with pytest.raises(ValueError, match="Nonunique"):
        recheck(data, "palermo-applicants", [item, item], held)
    item["source_fields"]["fiscal_cells"].reverse()
    with pytest.raises(ValueError, match="disagree"):
        recheck(data, "palermo-applicants", [item], held)
