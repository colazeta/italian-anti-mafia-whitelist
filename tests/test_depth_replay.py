from pathlib import Path
import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_replay
    return depth_replay


def test_independent_receipts(check):
    proof = [cid for key in check.SIZES for _, cid, _ in check.receipts(key)]
    assert len(set(proof)) == len(proof) == 166
    assert check.bundle([b"x", b"yz"]) != check.bundle([b"xy", b"z"])
    assert check.bundle([b"x", b"y"]) != check.bundle([b"y", b"x"])


def test_order_and_identity(check, monkeypatch):
    urls = [check.tables._hash(str(i).encode()) for i in range(6)]
    parts = [b"a", b"b", b"c"] * 2
    monkeypatch.setattr(check.tables, "survey", lambda key, get: [get(str(i)) for i in range(6)])
    check.verify_order("sondrio", parts, urls)
    with pytest.raises(ValueError):
        check.verify_order("sondrio", parts, urls[::-1])
    with pytest.raises(ValueError):
        check.verify_order("sondrio", [*parts[:-1], b"d"], urls)


@pytest.mark.parametrize("error", ["pin", "date", "bytes", "digest", "redirect"])
def test_failed_readback_never_accepted(check, monkeypatch, tmp_path, error):
    manifest = dict(resource_url="a", resolved_url="a", byte_size=1, captured_at="2026-12-26",
                    sha256=check.tables._hash(b"x"))
    receipt = {"catalogue_record_sha256": "proof"}
    if error == "pin":
        receipt["catalogue_record_sha256"] = ""
    if error == "date":
        manifest["captured_at"] = "2026-12-25"
    if error == "bytes":
        manifest["byte_size"] = 2
    if error == "digest":
        manifest["sha256"] = "wrong"
    if error == "redirect":
        manifest["resolved_url"] = "b"
    monkeypatch.setattr(check, "load_catalogued_capture", lambda *a, **k: (manifest, receipt))
    store = type("Store", (), {"read_verified": lambda self, m: b"x"})()
    with pytest.raises(ValueError):
        check.restore(store, tmp_path, (0, ("source", "id", "proof")))
    assert not list(tmp_path.iterdir())


def test_boundary(check, monkeypatch, capsys):
    candidate = dict(listed_rows=40, listed=25, listed_sha256="b" * 64, private="excluded")
    assert "private" not in check.safe("varese", candidate)
    for count in (9, False, 41):
        with pytest.raises(ValueError):
            check.safe("varese", dict(candidate, listed=count))
    with pytest.raises(KeyError):
        check.safe("salerno", candidate)

    def fail(*args):
        print("PRIVATE")
        raise ValueError("PRIVATE")

    monkeypatch.setattr(check, "run", fail)
    assert check.main(["sondrio"]) == 1
    out, err = capsys.readouterr()
    assert "PRIVATE" not in out + err and "blocked" in out


def test_six_cohort_incomplete_readback_is_visible(check, monkeypatch, capsys):
    from documentary_six import SOURCES
    outcomes = {key: {"digest":"b" * 64, "rows":20, "names":19, "size":500} for key in SOURCES}
    outcomes["la-spezia"] = dict(digest="31a579a5bdf209b4e6cb3790339eae6e5d0c183fb0c0709acf31325fe754ad42",
                                 rows=13, names=13, size=4125)
    monkeypatch.setattr(check,"run",lambda *_: {"six_sources":outcomes})
    assert check.main(["salerno"]) == 0
    outcomes[SOURCES[1]] = {"unverified":"retention"}
    assert check.main(["salerno"]) == 1
    assert "retention" in capsys.readouterr().out
    outcomes.pop(SOURCES[1])
    assert check.main(["salerno"]) == 1


@pytest.mark.parametrize("change", [{"digest": "a" * 64}, {"names": 12}, {"rows": 13.0},
                                    {"size": 4126}, {"unexpected": "PRIVATE"}])
def test_la_spezia_receipt_drift(check, monkeypatch, capsys, change):
    from documentary_six import SOURCES
    outcomes = {key: {} for key in SOURCES}
    receipt = dict(digest="31a579a5bdf209b4e6cb3790339eae6e5d0c183fb0c0709acf31325fe754ad42",
                   rows=13, names=13, size=4125)
    outcomes["la-spezia"] = {**receipt, **change}
    monkeypatch.setattr(check, "run", lambda *_: {"six_sources": outcomes})
    assert check.main(["salerno"]) == 1
    output = capsys.readouterr().out
    assert "projection_receipt" in output and "PRIVATE" not in output


def test_application_screen_only_counts_explicit_corporate_matches(check):
    from documentary_six import project, screen_la_spezia
    pairs = [("Zetarco Srl", "2026-10-15")] + [("Alfa Beta", "2026-11-03")] * 12
    entries = project("la-spezia", pairs)
    assert screen_la_spezia(entries) == dict(corporate_candidates=1, withheld=12, approved=False)
    entries[0][2]["form"] = "SPA"
    assert screen_la_spezia(entries)["corporate_candidates"] == 0
    for field, value in [("listed", "2026-11-03"), ("identifier", "PRIVATE"),
                         ("status", "documented_listing"), ("position", "wrong")]:
        changed = project("la-spezia", pairs)
        changed[0][2][field] = value
        with pytest.raises(ValueError):
            screen_la_spezia(changed)
    with pytest.raises(ValueError):
        screen_la_spezia(entries[:-1])


@pytest.mark.parametrize("name, form, reason", [
    ("Zetarco Srl", "SRL", "candidate"),
    ("Zetarco Srl", "SPA", "form_or_text_mismatch"),
    ("Zetarco Sas", "", "other_legal_suffix"),
    ("Zetarco", "", "no_supported_suffix"),
    ("Zetarco di Qerpo Srl", "SRL", "link_marker"),
    ("Zetarco Qerpo Srl", "SRL", "multiple_unclassified_words"),
    ("Q Zetarco Srl", "SRL", "initial"),
    ("", "", "missing_name"),
])
def test_spezia_diagnostic(check, name, form, reason):
    from documentary_six import spezia_reason
    assert spezia_reason(name, form) == reason


def test_spezia_no_audit_for_unbound_projection(check):
    from documentary_six import spezia_audit
    with pytest.raises(ValueError):
        spezia_audit([], b"", None)


def test_uniform_research_records(check):
    from documentary_six import project, research_applications
    pairs = [("Zetarco Srl", "2026-10-15")] + [("Alfa Beta", "2026-11-03")] * 12
    entries = project("la-spezia", pairs)
    data = research_applications(entries, pairs)
    assert data["domande"] == [dict(denominazione=n, data_domanda=d) for n, d in pairs]
    for altered in (pairs[:-1], pairs[::-1], [("", pairs[0][1])] + pairs[1:]):
        with pytest.raises(ValueError):
            research_applications(entries, altered)


def test_mixed_identifier_fields(check):
    from documentary_six import linkage_fields
    number = "01234567897"
    single = linkage_fields(number)
    assert single["numero_11"] == number and single["controllo_numero"] is True
    assert single["cf_alfanumerico"] is None
    pair = "ZZZZZZ00A00Z000Z/ " + number
    both = linkage_fields(pair)
    assert both["cf_alfanumerico"] == pair[:16] and both["numero_11"] == number
    assert both["campo_originale"] == pair
    assert linkage_fields("01234567898")["controllo_numero"] is False
    for value in ("", "123", number + "/" + number):
        result = linkage_fields(value)
        assert result["campo_originale"] == value and result["numero_11"] is None
        assert result["controllo_numero"] is None


def test_siena_research_binds_raw_fields_without_filtering_names(check):
    from documentary_six import siena_research
    pairs = [(f"Fixture {i}", "2026-10-12") for i in range(14)]
    fields = ["01234\n567897", "ZZZZZZ00A00Z000Z", "01234567898", None] + ["unknown"] * 10
    rows = [(*pair, cell) for pair, cell in zip(pairs, fields, strict=True)]
    records = siena_research(pairs, rows)["iscrizioni"]
    assert [r["campo_originale"] for r in records] == fields
    assert [r["denominazione"] for r in records] == [p[0] for p in pairs]
    assert records[0]["numero_11"] == "01234567897"
    assert records[1]["cf_alfanumerico"] == fields[1]
    assert records[2]["controllo_numero"] is False
    assert records[3]["numero_11"] is None
    for invalid in (rows[::-1], rows[:-1], [rows[1]] + rows[1:]):
        with pytest.raises(ValueError):
            siena_research(pairs, invalid)


def test_trieste_section_one_tax_cells(check):
    from documentary_six import trieste_research
    pairs = [(f"Fixture {i}", "2026-10-12") for i in range(39)]
    def number(i):
        stem = f"01234567{i:02d}"
        digits = list(map(int, stem))
        total = sum(digits[::2]) + sum(sum(divmod(2*n, 10)) for n in digits[1::2])
        return stem + str(-total % 10)
    rows = [(*pair, number(i)) for i, pair in enumerate(pairs)]
    data = trieste_research(pairs, rows)
    assert data["sezione"] == "I"
    assert [(r["denominazione"], r["data_iscrizione"], r["campo_originale"])
            for r in data["iscrizioni"]] == rows
    assert all(r["numero_11"] == r["campo_originale"] and r["cf_alfanumerico"] is None
               for r in data["iscrizioni"])
    for bad in (rows[::-1], rows[:-1], [(*pairs[0], number(1))] + rows[1:],
                [(*pairs[0], number(0)[1:])] + rows[1:], [(*pairs[0], "01234567898")] + rows[1:]):
        with pytest.raises(ValueError):
            trieste_research(pairs, bad)


def test_isernia_research_exact_scope_and_field_alignment(check):
    from documentary_six import listing_research
    pairs = [(f"Fixture {i}", "2026-10-12") for i in range(42)]
    cells = ["01234567897", "ZZZZZZ00A00Z000Z", "01234567898", None] + ["unknown"] * 38
    rows = [(*pair, cell) for pair, cell in zip(pairs, cells, strict=True)]
    data = listing_research("isernia", pairs, rows)
    assert data["prefettura"] == "Isernia" and "/11/2026-11/" in data["fonte"]
    records = data["iscrizioni"]
    assert [(r["denominazione"], r["data_iscrizione"], r["campo_originale"]) for r in records] == rows
    assert records[0]["numero_11"] == cells[0] and records[0]["controllo_numero"] is True
    assert records[1]["cf_alfanumerico"] == cells[1]
    assert records[2]["controllo_numero"] is False
    assert records[3]["numero_11"] is None and records[3]["cf_alfanumerico"] is None
    for bad in (rows[::-1], rows[:-1], [rows[1]] + rows[1:]):
        with pytest.raises(ValueError):
            listing_research("isernia", pairs, bad)
    with pytest.raises(ValueError):
        listing_research("siena", pairs, rows)


def test_verbano_applications_preserve_identifiers_and_dates(check):
    from documentary_six import verbano_research
    pairs = [(f"Fixture {i}", "2025-07-12") for i in range(73)]
    rows = []
    for i, pair in enumerate(pairs):
        stem = f"01234567{i:02d}"
        digits = list(map(int, stem))
        total = sum(digits[::2]) + sum(sum(divmod(2*n, 10)) for n in digits[1::2])
        rows.append((*pair, stem + str(-total % 10)))
    data = verbano_research(pairs, rows)
    assert "iscrizioni" not in data and data["osservazione"] == "2026-12-26"
    records = data["domande"]
    assert [(r["denominazione"], r["data_domanda"], r["campo_originale"]) for r in records] == rows
    assert all(r["numero_11"] == r["campo_originale"] and r["cf_alfanumerico"] is None
               and "data_iscrizione" not in r for r in records)
    for invalid in (rows[::-1], rows[:-1], [(*pairs[0], rows[1][2])] + rows[1:],
                    [(*pairs[0], rows[0][2][1:])] + rows[1:], [(*pairs[0], "01234567898")] + rows[1:]):
        with pytest.raises(ValueError):
            verbano_research(pairs, invalid)
    late = (pairs[0][0], "2025-08-13")
    with pytest.raises(ValueError):
        verbano_research([late] + pairs[1:], [(*late, rows[0][2])] + rows[1:])


def test_vercelli_row_positions_and_identifiers(check):
    from documentary_six import listing_research
    from check_vercelli_observation import _count
    rows = []
    for i in range(85):
        stem = f"01234567{i:02d}"
        digits = list(map(int, stem))
        total = sum(digits[::2]) + sum(sum(divmod(2*n, 10)) for n in digits[1::2])
        rows.append((f"Fixture{i}", "Seat", "", stem + str(-total % 10), "I", "",
                     "01/12/2026", "", "01/12/2027", ""))
    rows.insert(3, ("",) * 10)
    pairs, indices = [], []
    assert _count(rows, selected=pairs, positions=indices) == 85
    assert indices == [i for i in range(86) if i != 3]
    selected = [(*pair, rows[i][3]) for pair, i in zip(pairs, indices, strict=True)]
    data = listing_research("vercelli", pairs, selected)
    assert data["prefettura"] == "Vercelli"
    assert [(r["denominazione"], r["data_iscrizione"], r["campo_originale"])
            for r in data["iscrizioni"]] == selected
    for invalid in (selected[::-1], selected[:-1], [(*pairs[0], selected[1][2])] + selected[1:],
                    [(*pairs[0], selected[0][2][1:])] + selected[1:]):
        with pytest.raises(ValueError):
            listing_research("vercelli", pairs, invalid)
