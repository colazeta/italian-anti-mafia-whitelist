"""Use actual, synthetic ruled PDFs. No archive or external service needed."""
from hashlib import sha256
import json

import pytest

from white_list_archive.acquisition import savona_intake as sv


def _pdf(role, *, title=None, footer="Aggiornato al 3 dicembre 2026 Pagina 1 di 1",
         ordinal="2", missing="", authority="Prefettura di Savona", last="Rinnovo scaduto"):
    listed = role == "listed"
    heading = title or ("Elenco ditte iscritte" if listed else "Elenco delle imprese richiedenti")
    headers = ["N.", "Ragione sociale", "Sede legale", "Attivita", "Partita IVA"]
    headers += (["Periodo 1 iscrizione Data iniziale", "Data finale", "Esito",
                 "Scadenza rinnovo", "Variazione organi"] if listed else ["Data istanza", "Esito"])
    rows = [headers, ["1", "PRIVATE A SRL", "Place", "Sector", "12345678903"] +
            (["01/01/2025", "01/01/2026", "Nulla osta", "", "private@email.test"] if listed else
             ["01/02/2026", "In istruttoria"])]
    if listed:
        rows.append([ordinal, "PRIVATE B SRL", "Place", "Sector", "12345678903", "31/02/2026",
                     "", last, "02/12/2026", "ABCDEF00A00A000A"])
    w = 20 + 110 * len(headers)
    body = [f"BT /F1 9 Tf 20 570 Td ({authority}) Tj ET",
            f"BT /F1 9 Tf 20 475 Td ({heading}) Tj ET",
            f"BT /F1 9 Tf 20 20 Td ({footer}) Tj ET"]
    bottom = 450 - 40 * len(rows)
    for h in [500, *range(450, bottom - 1, -40)]:
        body.append(f"20 {h} m {w} {h} l S")
    for x in range(20, w + 1, 110):
        top = 500 if x in (20, w) else 450
        body.append(f"{x} {bottom} m {x} {top} l S")
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            if text != missing:
                body.append(f"BT /F1 6 Tf {22 + 110 * j} {425 - 40 * i} Td ({text}) Tj ET")
    stream = ("\n".join(body) + "\n").encode()
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w+20} 600] ".encode() +
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream",
    )
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 6\n0000000000 65535 f \n"
    for off in offsets:
        pdf += f"{off:010d} 00000 n \n".encode()
    pdf += f"trailer << /Root 1 0 R /Size 6 >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(pdf)


def _pair(monkeypatch, **kwargs):
    originals = {"listed": _pdf("listed", **kwargs), "applicant": _pdf("applicant")}
    pins = tuple((role, "", sha256(raw).hexdigest(), len(raw)) for role, raw in originals.items())
    monkeypatch.setattr(sv.qa, "SAVONA_DECEMBER_SOURCES", pins)
    monkeypatch.setattr(sv, "_PROFILE", {"listed": (1, 10, 2, 2, 1), "applicant": (1, 7, 1, 1, 0)})
    monkeypatch.setattr(sv, "_OUTCOMES", {"nulla_osta": 1, "rinnovo_scaduto": 1})
    return originals


def test_private_rows_and_only_aggregate_results(monkeypatch):
    docs = _pair(monkeypatch)
    records, signals = sv._read(docs["listed"], "listed")
    assert [r.cells[0] for r in records] == ["1", "2"]
    assert records[0].cells[4] == records[1].cells[4]
    assert records[0].cells[1] != records[1].cells[1]
    assert records[0].row == 3 and records[1].row == 4 and records[1].page == 1
    assert "PRIVATE" not in repr(records)
    assert signals["text"]["literal_authority"] and signals["pdfium"]["literal_authority"]
    assert signals["pdfium_comparison"]["all_cells_match"] == 2
    assert signals["counts"]["footers_outside_table"] == 1
    report = sv.inspect_pair(docs)
    assert report["status"] == "diagnostic_only"
    listed, applicant = report["listed"], report["applicant"]
    assert listed["observations"] == 2 and applicant["observations"] == 1
    assert listed["counts"]["physical_cells"] == 40 and applicant["counts"]["physical_rows"] == 3
    assert listed["counts"]["footers_2026_12_03"] == applicant["counts"]["numbered_footers"] == 1
    assert report["shared_identifiers"] == 1
    assert listed["date_relations"]["first_start"] == {"before": 1, "unparsed": 1}
    assert listed["date_relations"]["renewal_expiry"] == {"before": 1, "blank": 1}
    assert applicant["date_relations"]["application"] == {"before": 1}
    assert listed["status_candidates"] == {"listed": 1, "expired_observed": 1}
    assert applicant["status_candidates"] == {"pending": 1}
    for key in ("repeated_different_names", "repeated_different_outcomes", "contact_clue", "other_field_code_clue"):
        assert listed["review"][key] == 1
    output = json.dumps(report)
    for s in ("PRIVATE", "12345678903", "private@email", "ABCDEF", "31/02", "approved", "Place",
              "Sector", "Prefettura", sha256(docs["listed"]).hexdigest()):
        assert s not in output


@pytest.mark.parametrize("changes", [
    {"ordinal": "1"}, {"ordinal": "3"}, {"footer": "Aggiornato al 2 dicembre 2026"},
    {"footer": "Aggiornato al 3 dicembre 2026 Pagina 2 di 2"},
    {"footer": ""}, {"title": "Elenco imprese richiedenti"}, {"title": "Unknown"},
    {"missing": "PRIVATE B SRL"}, {"missing": "Esito"}, {"last": "Private residual"},
])
def test_one_fault_with_matching_bytes_blocks_the_whole_diagnostic(monkeypatch, changes):
    result = sv.inspect_pair(_pair(monkeypatch, **changes))
    assert result["status"] == "unverified"
    assert result["stage"] in {"listed_document", "listed_reconciliation"}
    assert len(result) == 2


def test_cannot_inherit_an_authority_or_suppress_missing_ones(monkeypatch):
    result = sv.inspect_pair(_pair(monkeypatch, authority=""))
    assert not result["listed"]["text"]["literal_authority"]
    assert not result["listed"]["pdfium"]["literal_authority"]
    assert result["applicant"]["text"]["literal_authority"]


def test_never_use_unknown_role_or_raw_fields_as_an_outcome():
    row = ["", "", "", "", "", "In istruttoria", "Private residual"]
    assert sv._classify(row, [""] * 7, "applicant") == ("unbound", "other_or_unknown")
    assert sv._classify(row, [""] * 6 + ["Esito"], "applicant") == ("other", "other_or_unknown")
    assert sv._date_columns([""] * 5 + ["Data richiesta", "Data richiesta"], "applicant", {}) == {}


def test_both_pins_before_pdf_and_no_exception_text(monkeypatch):
    docs = _pair(monkeypatch)
    attempted = []

    def fail(*args):
        attempted.append(True)
        raise ValueError("private source detail")

    monkeypatch.setattr(sv, "_read", fail)
    for bad in (None, {}, {"listed": docs["listed"]}, dict(docs, extra=b""), dict(docs, applicant=b""),
                dict(docs, applicant=docs["applicant"][:-1] + b"X"),
                {"listed": docs["applicant"], "applicant": docs["listed"]}):
        assert sv.inspect_pair(bad) == {"status": "unverified", "stage": "originals"}
    assert not attempted
    assert sv.inspect_pair(docs) == {"status": "unverified", "stage": "listed_document"}


def test_private_reconciliation_keeps_both_populations_or_neither(monkeypatch):
    docs = _pair(monkeypatch)
    pair = sv._reconcile(docs)
    assert len(pair.observations["applicant"]) == 1 and len(pair.observations["listed"]) == 2
    assert "PRIVATE" not in repr(pair)
    old = sv._read

    def fail_on_second(raw, role, spec=None):
        if role == "applicant":
            raise ValueError("private content")
        return old(raw, role, spec)

    monkeypatch.setattr(sv, "_read", fail_on_second)
    partial = sv._reconcile(docs)
    assert partial.observations == {}
    assert partial.diagnostics == {"status": "unverified", "stage": "applicant_document"}


def test_spaced_authority_clue_is_not_a_literal_verification():
    clue = sv._authority("P r e f e t t u r a d i S a v o n a")
    assert clue["spaced_authority_clue"] and not clue["literal_authority"]
    assert sv._authority("Prefettura di Genova")["other_authority_clue"]


def test_second_reader_unavailable_has_no_implied_agreement(monkeypatch):
    def fail(*args):
        raise RuntimeError("PRIVATE")

    docs = _pair(monkeypatch)
    monkeypatch.setattr(sv, "_cross_check", fail)
    monkeypatch.setattr(sv, "_second_reading", fail)
    result = sv.inspect_pair(docs)
    for role in docs:
        assert result[role]["pdfium_comparison"] == result[role]["pdfium"] == {"available": False}
    assert "PRIVATE" not in repr(result)


def test_centred_glyphs_compare_but_never_fill_missing_content():
    class Layer:
        def count_chars(self):
            return 3
        def get_charbox(self, i):
            return (10*i, 1, 10*i+2, 4)
        def get_text_range(self, i, count, errors):
            return '123'[i]
    assert sv._glyph_check(Layer(), (0,0,20,10), 10, '12','123') == 'glyph_grid_only'
    assert sv._glyph_check(Layer(), (0,0,20,10), 10, '123','12') == 'glyph_bounded_only'
    assert sv._glyph_check(Layer(), (1,0,20,10), 10, '12','123') == 'glyph_ambiguous'


def test_document_date_requires_both_roles_pinned_and_all_margins():
    # The active intake can advance. Keep the historical fixture tied to its exact documents.
    pins = {role: dict(landing_url="https://prefettura.interno.gov.it/it/prefetture/savona/evidenza/white-list",
                       url="https://prefettura.interno.gov.it/sites/default/files/0/2026-12/" + filename,
                       sha256=digest, byte_size=size)
            for role, filename, digest, size in sv.qa.SAVONA_DECEMBER_SOURCES}
    physical = {r:dict(first_title_matches=True, footer_update_date='2026-12-03',
                       counts=dict(footers_outside_table=sv._PROFILE[r][0]),
                       text=dict(other_authority_clue=False),
                       pdfium=dict(available=True,other_authority_clue=False)) for r in pins}
    row = dict(authority='savona', status='distinct_labelled_pair', expected=1, pages=1,
               verified={k:[v['sha256']] for k,v in pins.items()}, links=dict.fromkeys(pins,1),
               intake=dict(status='receipts_verified', physical=physical))
    assert sv.documentary_date(row,pins)=='2026-12-03'
    physical['applicant']['counts']['footers_outside_table']-=1
    assert sv.documentary_date(row,pins) is None
    physical['applicant']['counts']['footers_outside_table']+=1
    row['verified']['listed']=row['verified']['applicant']
    assert sv.documentary_date(row,pins) is None


def test_real_pdfium_glyphs_on_synthetic_ruled_page(monkeypatch):
    from contextlib import closing
    raw = _pair(monkeypatch)['listed']
    rows, signals = sv._read(raw, 'listed')
    assert signals['footer_update_date'] == '2026-12-03'
    with sv.pypdfium2.PdfDocument(raw) as document:
        with closing(document[0]) as page, closing(page.get_textpage()) as layer:
            box = rows[0].bounds[4]
            assert sv._glyph_check(layer, box, page.get_height(), rows[0].cells[4],
                                   'unrelated') == 'glyph_grid_only'


def test_wording_requires_two_complete_outcome_readings_even_with_id_hold(monkeypatch):
    docs = _pair(monkeypatch)
    rows, signals = sv._read(docs['listed'], 'listed')
    comparison = dict(signals['pdfium_comparison'], identifier_matches=1, all_cells_match=1)
    assert sv._confirmed_wording(rows, comparison) == sv._OUTCOMES
    for field in ('outcome_matches', 'rows', 'ordinal_matches'):
        assert not sv._confirmed_wording(rows, dict(comparison, **{field:1}))
    assert not sv._confirmed_wording(rows[::-1], comparison)
    assert not sv._confirmed_wording(rows, {})


def test_successor_requires_the_whole_dated_pair_and_replays_both_versions(monkeypatch):
    from white_list_archive.acquisition import first_edition, first_delivery
    from white_list_archive.parsers import selective
    day = '2026-12-18'
    docs = {role: _pdf(role, footer="Aggiornato al 18 dicembre 2026 Pagina 1 di 1")
            for role in selective.ROLES}
    pins = tuple((role, role+'.pdf', sha256(raw).hexdigest(), len(raw)) for role, raw in docs.items())
    spec = sv.Edition(sv.date.fromisoformat(day), pins,
                      {'listed': (1, 10, 2, 2, 1), 'applicant': (1, 7, 1, 1, 0)},
                      {'nulla_osta': 1, 'rinnovo_scaduto': 1})
    monkeypatch.setattr(sv, 'DEC18', spec)
    assert sv.inspect_pair(docs)['listed']['footer_update_date'] == day
    report = first_edition.selective_review('savona', docs, day)
    assert report['listed']['partition'] == {'identity': 2}
    assert report['applicant']['partition'] == {'status': 1}
    request = first_delivery.selective_trial('savona', report, 'a'*40, {}, {'sources': []}, day)
    assert set(request['parser_versions'].values()) == {'2'}
    assert 'publication' not in request
    for cfg in request['config']['sources']:
        role = cfg['population_scope']
        records, _ = selective.read(docs[role], cfg)
        assert all(r['parser_version'] == '2' and not r['name'] for r in records)
        old = selective.config('savona', role, '2026-12-03')
        assert selective.version(old) == '1'
        with pytest.raises(ValueError):
            selective.read(docs[role], old)
    assert sv.inspect_pair(dict(docs, applicant=_pdf('applicant')))['stage'] == 'originals'
    with pytest.raises(ValueError):
        sv._read(_pdf('listed'), 'listed', spec)
    with pytest.raises(ValueError):
        selective.config('savona', 'listed', '2026-12-19')


def test_mixed_or_unverified_role_cannot_date_a_successor():
    from white_list_archive.parsers import selective
    day = '2026-12-18'
    pins = {}
    for role in selective.ROLES:
        cfg = selective.config('savona', role, day)
        pins[role] = dict(landing_url=cfg['source_page_url'], url=cfg['resource_url'], sha256=cfg['sha256'],
                          byte_size=next(n for r, _, _, n in sv.DEC18.sources if r == role))
    physical = {r:dict(first_title_matches=True,footer_update_date=day,
                       counts=dict(footers_outside_table=sv.DEC18.profile[r][0]),
                       text=dict(other_authority_clue=False),
                       pdfium=dict(available=True,other_authority_clue=False)) for r in pins}
    row = dict(authority='savona',status='distinct_labelled_pair',expected=1,pages=1,
               verified={k:[v['sha256']] for k,v in pins.items()},links=dict.fromkeys(pins,1),
               intake=dict(status='receipts_verified',physical=physical))
    assert sv.documentary_date(row,pins) == day
    physical['applicant']['footer_update_date'] = '2026-12-03'
    assert sv.documentary_date(row,pins) is None
    physical['applicant']['footer_update_date'] = day
    pins['listed']['sha256'] = selective.config('savona','listed')['sha256']
    assert sv.documentary_date(row,pins) is None


def test_dec23_exact_profile_and_historical_versions_are_distinct():
    from white_list_archive.parsers import selective
    spec = sv.edition("2026-12-23")
    assert spec == sv.DEC23
    assert spec.profile == {"listed": (110, 10, 437, 423, 1), "applicant": (8, 7, 29, 28, 0)}
    assert sum(spec.outcomes.values()) == 437
    assert sv.matched_edition({r: digest for r, _, digest, _ in spec.sources}) == spec
    for role, filename, digest, size in spec.sources:
        cfg = selective.config("savona", role, "2026-12-23")
        assert cfg["resource_url"].endswith("/" + filename) and cfg["sha256"] == digest
        assert cfg["expected_source_rows"] == spec.profile[role][2]
        assert selective.version(cfg) == "3"
        assert selective.version(selective.config("savona", role, "2026-12-18")) == "2"
        assert selective.version(selective.config("savona", role, "2026-12-03")) == "1"
    mixed = {"listed": spec.sources[0][2], "applicant": sv.DEC18.sources[1][2]}
    with pytest.raises(ValueError):
        sv.matched_edition(mixed)


def test_dec23_private_reconciliation_requires_binding_even_without_positive_heading(monkeypatch):
    from white_list_archive.acquisition import first_edition, first_delivery
    from white_list_archive.parsers import selective
    day = "2026-12-23"
    docs = {role: _pdf(role, footer="Aggiornato al 23 dicembre 2026 Pagina 1 di 1",
                       authority="Ministero dell Interno") for role in selective.ROLES}
    sources = tuple((role, role+".pdf", sha256(raw).hexdigest(), len(raw)) for role, raw in docs.items())
    spec = sv.Edition(sv.date.fromisoformat(day), sources,
                      {"listed": (1, 10, 2, 2, 1), "applicant": (1, 7, 1, 1, 0)},
                      {"nulla_osta": 1, "rinnovo_scaduto": 1})
    monkeypatch.setattr(sv, "DEC23", spec)
    p = sv.inspect_pair(docs)
    assert all(p[r]["pdfium"]["available"] and not p[r]["pdfium"]["literal_authority"]
               and not p[r]["pdfium"]["other_authority_clue"] for r in docs)
    bindings = [dict(authority_key="savona", population_scope=role, source_key="savona-"+("listed" if role == "listed" else "applicants"),
                     sha256=digest, byte_size=size,
                     url="https://prefettura.interno.gov.it/sites/default/files/0/2026-12/"+filename,
                     landing_url="https://prefettura.interno.gov.it/it/prefetture/savona/evidenza/white-list")
                for role, filename, digest, size in sources]
    physical = first_edition.inspect({"authority_key": "savona"}, {}, None, {}, docs)
    row = dict(authority="savona", status="distinct_labelled_pair", pages=1, expected=1,
               verified={v["population_scope"]: [v["sha256"]] for v in bindings},
               links=dict(listed=1, applicant=1), intake=dict(status="receipts_verified", physical=physical))
    pins = {v["population_scope"]: v for v in bindings}
    assert sv.documentary_date(row, pins) == day
    action, packet = first_delivery.route(row, {"authority_key": "savona", "capture_bindings": bindings},
                                          "a"*40, {"release_tag": "baseline"}, {"sources": []})
    assert action["next_action"] == "review_selective_trial"
    assert action["linked_pdf_update"] == day and packet["publication_approved"] is False
    assert set(packet["request"]["parser_versions"].values()) == {"3"}
    report = first_edition.selective_review("savona", docs, day)
    trial = first_delivery.selective_trial("savona", report, "a"*40, {}, {"sources": []}, day)
    assert set(trial["parser_versions"].values()) == {"3"}
    assert "publication" not in trial
    for cfg in trial["config"]["sources"]:
        rows, _ = selective.read(docs[cfg["population_scope"]], cfg)
        assert all(r["parser_version"] == "3" and not r["name"] for r in rows)
    # No official binding, wrong role, or unavailable/conflicting reader cannot date it.
    row["verified"]["applicant"] = []
    assert sv.documentary_date(row, pins) is None
    row["verified"]["applicant"] = [pins["applicant"]["sha256"]]
    for role in docs:
        item = physical[role]["pdfium"]
        item["other_authority_clue"] = True
        assert sv.documentary_date(row, pins) is None
        item["other_authority_clue"] = False
        item["available"] = False
        assert sv.documentary_date(row, pins) is None
        item["available"] = True
    assert sv.inspect_pair(dict(docs, applicant=_pdf("applicant")))["stage"] == "originals"
