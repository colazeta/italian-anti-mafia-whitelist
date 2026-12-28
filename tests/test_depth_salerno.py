"""Synthetic Salerno collections only. No external traffic or original records."""
from html import escape
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_salerno as m
    return m


def key(i):
    seed = f"01{i:05}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(seed))
    return seed + str(-total % 10)


def listing(i):
    return [f"PRIVATE & test {i}", "Comune di prova", "", key(i), "01-08-2026", "01-08-2027", ""]


def application(m, i, sections=()):
    record = listing(i)
    status = "Iscritta in White List fino al " + record[5] if sections else ""
    return [key(i), *record[:3], "15-06-2026", status, ". ".join(m._SECTIONS[n - 3] for n in sections or [3])]


def reconcile(m, sectors, applicants):
    return m._reconcile([[tuple(row) for row in table] for table in sectors],
                        [tuple(row) for row in applicants])


def test_identity_per_sector_and_not_per_application(reader):
    m = reader
    sector = [[listing(1)], [listing(1), listing(2)]]
    requests = [application(m, 1, [3, 4]), application(m, 2, [4]), application(m, 3)]
    result = reconcile(m, sector, requests)
    assert result == dict(listed=2, applicant=1, listed_rows=3, applicant_rows=3,
                          section_i=1, listed_repetitions=1, listed_excluded_rows=0,
                          applicant_excluded_rows=0)


@pytest.mark.parametrize(("column", "bad"), [
    (0, "Other"), (1, "Other"), (2, "Other"), (3, key(1).lstrip("0")), (4, "03-08-2026"),
    (5, "23-04-2027"), (6, "X"),
])
def test_bad_row_in_another_section_disqualifies_the_whole_identity(reader, column, bad):
    m = reader
    mismatched = listing(1)
    mismatched[column] = bad
    result = reconcile(m, [[listing(1)], [mismatched]], [application(m, 1, [3, 4])])
    assert result["listed"] == result["applicant"] == 0
    assert result["listed_excluded_rows"] == 2


@pytest.mark.parametrize(("column", "bad"), [
    (0, "01234567890"), (1, ""), (2, "-"), (4, "12-05-2027"), (4, "01-07-2011"),
    (4, "31-02-2026"), (4, "01/05/2026"), (5, "In Aggiornamento"), (5, " "),
    (5, "Iscritta in White List fino al 01-08-2027"), (6, "Other"), (6, ""),
    (6, "Noli a caldo. Noli a caldo"),
])
def test_first_application_requires_explicit_date_identifiers_sections_and_empty_status(reader, column, bad):
    row = application(reader, 1)
    row[column] = bad
    assert reconcile(reader, [], [row])["applicant"] == 0


@pytest.mark.parametrize("kind", ["update", "expiry", "name", "date", "section", "repeated", "short",
                                   "alternate", "also_listed", "same_sector"])
def test_reject_ambiguous_evidence_even_in_excluded_records(reader, kind):
    m = reader
    sectors = [[listing(1)]]
    requests = [application(m, 1, [3])]
    if kind == "update":
        requests[0][5] = "In Aggiornamento"
    if kind == "expiry":
        requests[0][5] = "Iscritta in White List fino al 02-08-2027"
    if kind == "name":
        requests[0][1] = "A different name"
    if kind == "date":
        requests[0][4] = "04-09-2026"
    if kind == "section":
        requests[0][6] = m._SECTIONS[3]
    if kind == "repeated":
        requests.append(application(m, 1))
    if kind == "short":
        other = application(m, 2)
        other[0] = key(1).lstrip("0")
        requests.append(other)
    if kind == "alternate":
        other = application(m, 2)
        other[1] = "Private.TEST.1"
        requests.append(other)
    if kind == "also_listed":
        requests[0][5] = ""
    if kind == "same_sector":
        sectors[0].append(listing(1))
    result = reconcile(m, sectors, requests)
    assert result["listed"] == result["applicant"] == 0


def document(m, rows, number, is_page):
    parts = ['<title>Prefettura di Salerno - White List</title><h4>Prefettura di Salerno</h4>']
    if is_page:
        parts.extend(f"<h5>{title}</h5>" for title in m._APPLICANT_TITLE)
        action, field = "elencorichiedenti.php", ""
        header, dates, n = m._APPLICANT_HEADER, (4,), m._APPLICATIONS
        for label, page in (("Prima", 1), ("1", 1), ("2", 2), ("Ultima", 2)):
            active = "active" if label == str(number) else ""
            parts.append(f'<li class="{active}"><a href="?action=getfirms&amp;page={page}">{label}</a></li>')
    else:
        section = m._SECTIONS[number - 3]
        parts.append(f"<h5>Sezione {m._NUMERALS[number - 3]}: <strong>{escape(section)}</strong></h5>")
        action, field = "elencoditteiscritte.php", f'<input name="settore" value="{number}">'
        header, dates, n = m._HEADER, (4, 5), len(rows)
    parts.append(f'<form action="{action}"><input name="action" value="search">{field}'
                 f'<input name="query" value=""></form><p>L’elenco contiene {n} righe</p>')
    parts.append('<table class="table table-sm"><thead><tr>')
    parts.extend(f'<th scope="col">{escape(title)}</th>' for title in header)
    parts.append("</tr></thead><tbody>")
    for row in rows:
        parts.append("<tr>")
        for j, value in enumerate(row):
            style = ' style="width: 100px;"' if j in dates else ""
            parts.append(f'<td{style}>{escape(value)}</td>')
        parts.append("</tr>")
    return ("".join(parts) + "</tbody></table>").encode()


@pytest.fixture
def sample(reader, monkeypatch):
    m = reader
    monkeypatch.setattr(m, "_PAGES", 2)
    monkeypatch.setattr(m, "_APPLICATIONS", 51)
    monkeypatch.setattr(m, "_SECTOR_ROWS", (10,) * 10)
    sectors = [document(m, [listing(i) for i in range(10)], number, False) for number in range(3, 13)]
    apps = [application(m, i, range(3, 13)) for i in range(10)] + [application(m, i) for i in range(10, 51)]
    return sectors, [document(m, apps[:40], 1, True), document(m, apps[40:], 2, True)]


def test_all_rows_jointly_reconciled_without_raw_output(reader, sample, capsys):
    values = reader.review(*sample)
    assert values == dict(listed=10, applicant=41, listed_rows=100, applicant_rows=51,
                          listed_repetitions=90, listed_excluded_rows=0, section_i=10,
                          applicant_excluded_rows=0)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("change", ["order", "page", "missing", "extra", "drift", "query", "total",
                                    "hidden", "minority", "reader", "trailing"])
def test_fail_closed_on_drift_or_small_groups(reader, sample, change, capsys, monkeypatch):
    sectors, pages = sample
    if change == "order":
        sectors.reverse()
    if change == "page":
        pages.reverse()
    if change == "missing":
        pages.pop()
    if change == "extra":
        sectors.append(sectors[0])
    if change == "drift":
        pages[0] = pages[0].replace(b"Data prima istanza", b"Data di aggiornamento")
    if change == "query":
        pages[0] = pages[0].replace(b'value=""', b'value="PRIVATE"')
    if change == "total":
        pages[1] = pages[1].replace(b"51 righe", b"52 righe")
    if change == "hidden":
        sectors[0] = sectors[0].replace(b"<tr>", b"<tr hidden>", 1)
    if change == "minority":
        sectors[0] = sectors[0].replace(b"01-08-2027", b"02-08-2027", 1)
    if change == "reader":
        monkeypatch.setattr(reader._Reader, "close", lambda self: self.rows[-1].__setitem__(1, "PRIVATE"))
    if change == "trailing":
        pages[-1] = pages[-1].replace(b"<td>", b"<td><a></a>", 1)
    with pytest.raises(ValueError, match="^Salerno collection verification failed$"):
        reader.review(sectors, pages)
    assert capsys.readouterr() == ("", "")


def test_balance_excluded_occurrences(reader):
    audit = {}
    changed = listing(1)
    changed[6] = 'PRIVATE'
    result = reader._reconcile([[tuple(changed), tuple(listing(2))]],
                               [tuple(application(reader, 1, [3]))], audit)
    assert result['listed_excluded_rows'] == 2
    assert audit == {'sector_update': 1, 'sector_unmatched': 1, 'request_update': 1}



@pytest.mark.parametrize("end, expected", [
    ("02-08-2027", "documented"), ("26-12-2026", "documented"),
    ("25-12-2026", "historical"), ("31-02-2027", None), ("01-08-2026", None),
])
def test_documentary_period_deduplicates_without_rewriting_snapshot(reader, end, expected):
    record = listing(1)
    record[5] = end
    app = application(reader, 1, [3, 4])
    app[5] = "Iscritta in White List fino al " + end
    audit = {}
    sectors = [[tuple(record)], [tuple(record)]]
    result = reader._reconcile(sectors, [tuple(app)], audit)
    assert result["listed"] == 0
    assert audit.pop("sector_dates") == 2 and audit.pop("request_dates") == 1
    assert audit == ({"request_" + expected: 1, "sector_" + expected: 2} if expected else {})
    app[4] = "02-08-2026"
    audit = {}
    reader._reconcile(sectors, [tuple(app)], audit)
    assert audit == {"sector_dates": 2, "request_dates": 1}


def test_salerno_position_proof_keeps_roles_and_source_ordinal(reader):
    positions, stats = [], {}
    requests = [application(reader, 1, [3, 4]), application(reader, 2), application(reader, 3)]
    requests[1][4] = "31-02-2020"
    result = reader._reconcile([[tuple(listing(1))], [tuple(listing(1))]],
                               [tuple(x) for x in requests], positions=positions, diagnostics=stats)
    assert result["listed"] == result["applicant"] == result["listed_repetitions"] == 1
    assert stats == {"listed_ready": 1, "applicant_ready": 1, "first_date": 1}
    listed, first = (entry[2] for entry in positions)
    assert listed["sections"] == ["I", "II"] and listed["expiry"] == "2027-08-01"
    assert first["application"] == "2026-06-15" and first["listed"] == first["expiry"] == ""
    assert first["status"] == "documented_request" and first["position"].endswith("/3")
    assert "Comune di prova" not in repr(positions)


def test_salerno_review_keeps_mixed_names_out_and_accounts_for_conflicts(reader):
    requests = [application(reader, i, [3]) for i in range(1, 5)]
    records = [listing(i) for i in range(1, 5)]
    requests[0][5] = ""
    requests[1][5] = requests[1][5][:-1] + "8"
    requests[2][5] = "PRIVATE"
    requests[3][1] = records[3][0] = "Rossi PEC x@example.it"
    positions, stats = [], {}
    reader._reconcile([[tuple(x) for x in records]], [tuple(x) for x in requests],
                      positions=positions, diagnostics=stats)
    assert not positions
    assert stats == {"status_blank": 1, "status_expiry_differs": 1, "status_other": 1, "listed_review": 1,
                     "hold_contact_or_digits": 1, "hint_unclassified": 1, "update_empty": 1}


def test_salerno_diagnostics_are_lexical_and_bounded(reader):
    assert reader._review_reason("ALFA\u00a0SRL", key(1)) == "spacing"
    assert reader._review_reason("ALFA PEC", key(1)) == "mixed_marker"
    assert reader._review_reason("VIA ROMA 20", key(1)) == "via"
    assert reader._status_family("IN AGGIORNAMENTO") == "update"
    assert reader._status_family("istanza di rinnovo") == "renewal"
    assert reader._status_family("PRIVATE") == "unclassified"


def test_salerno_spacing_projection_requires_clean_boundaries(reader):
    positions, stats = [], {}
    requests = [application(reader, i) for i in range(1, 4)]
    requests[0][1] = "ALFA\u00a0SRL"
    requests[1][1] = "BETA\nPEC"
    requests[2][1] = "GAMMA\u200bSRL"
    reader._reconcile([], requests, positions=positions, diagnostics=stats, spacing=True)
    assert len(positions) == 1 and positions[0][2]["name"] == "ALFA SRL"
    assert requests[0][1] == "ALFA\u00a0SRL" and stats["applicant_review"] == 2
    assert not positions[0][2]["listed"]


def test_contextual_application_only(reader):
    row = application(reader, 21)
    for name, count in (("TEST TEL SRL", 1), ("TEST TEL 123456 SRL", 0)):
        row[1] = name
        entries = []
        reader._reconcile([], [tuple(row)], positions=entries, contextual=True)
        assert len(entries) == count
        if entries:
            assert entries[0][2]["status"] == "documented_request"
            assert entries[0][2]["name"] == name


def test_repeated_name_needs_exact_edition_and_dates(reader):
    from small_editions import corroborate
    base = dict(source_key="test-listed",reference_date="2026-09-11",name="o",source_status="listed",
                identifiers=[key(13)],identifier_field_raw=key(13),observed_listing_date="2026-01-02")
    other = dict(base,name="TEST SRL")
    assert corroborate(base,[base,other]) == "TEST SRL"
    assert not corroborate(base,[base,dict(other,reference_date="2026-08-01")])
    assert not corroborate(base,[base,dict(other,observed_listing_date="2026-01-01")])
    assert not corroborate(base,[base,other,dict(other,name="ALT SRL")])


def test_reviewed_editions_keep_exact_key_and_strip_address(reader):
    from small_editions import reviewed_cell
    assert reviewed_cell("brindisi-listed", "SER…VIZI PER L'AMBIENTE SRL") == ("SER…VIZI PER L'AMBIENTE SRL","SRL")
    assert reviewed_cell("lucca-listed", "SER…VIZI PER L'AMBIENTE SRL") is None
    assert reviewed_cell("brindisi-listed", "SER…VIZI PER L'AMBIENTE SRL TEL 00000") is None


def test_cross_edition_compare(reader):
    from cagliari_last import compare, KEY
    base = dict(source_key=KEY, reference_date="2026-09-11",name="@TEST SRL",source_status="listed",
                identifiers=[key(13)],identifier_field_raw=key(13),observed_listing_date="2026-01-02")
    new = dict(base,reference_date="2026-12-13",name="@Test   srl")
    assert compare(base,new) == "verified"
    assert compare(base,dict(new,name="TEST SRL")) == "different_text"
    assert compare(base,dict(new,observed_listing_date="2026-01-03")) == "listing_date"
    assert compare(base,dict(new,identifiers=[])) == "identity"


def test_cagliari_punctuation_is_not_a_name_transfer(reader):
    from cagliari_last import review_residual, KEY
    base = dict(source_key=KEY, reference_date="2026-09-11",name="@TEST SRL",source_status="listed",
                identifiers=[key(13)],identifier_field_raw=key(13),observed_listing_date="2026-01-02")
    new = dict(base,reference_date="2026-12-13",name="Test S.R.L.")
    assert review_residual(base,new) == "punctuation"
    assert review_residual(base,dict(new,name="OTHER S.R.L.")) == "different_text"
    assert review_residual(base,dict(new,observed_listing_date="2026-01-03")) == "listing_date"
    assert review_residual(base,dict(new,identifiers=[])) == "identity"


def test_cagliari_proprietor_order(reader):
    from cagliari_last import verified_tokens, KEY
    base = dict(source_key=KEY, reference_date="2026-09-11",name="@TEST di Alfa Beta",source_status="listed",
                identifiers=[key(13)],identifier_field_raw=key(13),observed_listing_date="2026-01-02")
    new = dict(base,reference_date="2026-12-13",name="@Test di Beta Alfa")
    assert verified_tokens(base,new)
    for name in ("@Test di Beta Alfa TEL", "Mail@Test di Beta Alfa", "@Test di Gamma Alfa", "Other di Beta Alfa"):
        assert not verified_tokens(base,dict(new,name=name))
    assert not verified_tokens(base,dict(new,identifiers=[]))


def test_avellino_counts_only_aligned_columns(reader):
    from avellino_bands import counts
    words = [dict(x0=265, top=20, text="0"*11),dict(x0=278, top=40, text="1"*11),
             dict(x0=620, top=22, text="01/10/2026"),dict(x0=710, top=40, text="01/10/2026")]
    assert counts(words,260,320,600,675) == dict(codes=2,dates=1,aligned=1)


def test_avellino_alignment_is_bijective(reader):
    from avellino_bands import aligned_index
    date = dict(top=12)
    assert aligned_index([dict(top=10)], [date], date) == 0
    assert aligned_index([dict(top=10),dict(top=14)], [date], date) is None
    assert aligned_index([dict(top=10)], [date,dict(top=8)], date) is None
    assert aligned_index([dict(top=20)], [date], date) is None


def test_six_cohorts_preserve_roles_without_codes(reader):
    from documentary_six import project,SOURCES,OBSERVATIONS
    assert sum(OBSERVATIONS[key]["count"] for key in SOURCES)==266
    for key in SOURCES:
        pairs = [("ALFA SRL","2025-01-02")]*OBSERVATIONS[key]["count"]
        row = project(key,pairs)[0][2]
        assert bool(row["application"]) == (OBSERVATIONS[key]["role"]=="applicant")
        assert bool(row["listed"]) != bool(row["application"])
        assert not row["source_codes"] and not row["identifier"]
        with pytest.raises(ValueError):
            project(key,pairs[:-1])


def test_fiscal_cohort_keeps_exact_code_once_and_excludes_conflicts(reader):
    m = reader
    sector = [[tuple(listing(1)), tuple(listing(2))], [tuple(listing(1))]]
    requests = [tuple(application(m, 1, [3, 4])), tuple(application(m, 2, [4])),
                tuple(application(m, 3))]
    rows = []
    m._reconcile(sector, requests, research=rows)
    assert [(r["ordinal"], r["role"], r["identifier_field_raw"], r["listing_cell"])
            for r in rows] == [(1, "listed", key(1), key(1)), (3, "applicant", key(3), None)]
    assert rows[0]["sectors"] == [3, 4]
    assert rows[0]["identifier_field_raw"].startswith("0")


def test_corrupt_salerno_history_fails_closed(reader):
    import gzip
    import io
    from types import SimpleNamespace
    import salerno_fiscal
    client = SimpleNamespace(get_object=lambda **kwargs: {"Body": io.BytesIO(gzip.compress(b"{}"))})
    with pytest.raises(ValueError, match="history mismatch"):
        salerno_fiscal.restore(SimpleNamespace(client=client, config=SimpleNamespace(bucket="test")))
