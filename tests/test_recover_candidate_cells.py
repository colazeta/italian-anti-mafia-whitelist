"""Private counterchecks, with synthetic-only fixtures and no network."""
from hashlib import sha256
import gzip
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def cells(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import recover_candidate_cells
    return recover_candidate_cells


def test_candidate_pair_requires_one_literal_checksum_and_unique_anchor(cells):
    e = cells.Evidence()
    e.add((1, 2), "Synthetic", "12345678903")
    assert len(e.rows) == 1
    for i, bad in enumerate((12345678903, "12345678900", "12345678903 / 12345678903",
                             "1234 5678903", "00000000000"), 3):
        e.add((1, i), "Synthetic", bad)
    assert len(e.held) == 5
    with pytest.raises(ValueError):
        e.add((1, 2), "Duplicate", "12345678903")
    with pytest.raises(ValueError):
        e.add((1, True), "Invalid", "12345678903")


def test_laquila_requires_initial_header_page_and_independent_date(cells):
    e = cells.Evidence()
    header = ["Ragione sociale", "Sede", "", "Codice fiscale", "", "Data iscrizione", "Scadenza", ""]
    row = ["Synthetic", "Sede", "", "12345678903", "", "01/01/2026", "", ""]
    cells.grid(e, "laquila-listed", 1, [header])
    cells.grid(e, "laquila-listed", 2, [row, row[:5] + ["31/02/2026", "", ""]])
    assert e.rows[0]["position"] == (2, 1, 1)
    assert e.held == [((2, 1, 2), "anchor")]
    e = cells.Evidence()
    cells.grid(e, "laquila-listed", 2, [row])
    assert not e.rows
    with pytest.raises(ValueError):
        cells.grid(e, "laquila-listed", 2, [header])
    assert cells.columns(["Ragione sociale", "CF", "P. IVA"]) is None


def test_arezzo_unrecognised_activity_is_never_promoted(cells):
    from docx import Document
    doc = Document()
    table = doc.add_table(rows=0, cols=6)
    for row in [["Ragione sociale", "Sede legale", "", "Codice fiscale", "Attività", "Data di presentazione"],
                ["Synthetic", "Seat", "", "12345678903", "unclassified", "01/01/2026"]]:
        for cell, value in zip(table.add_row().cells, row, strict=True):
            cell.text = value
    stream = io.BytesIO()
    doc.save(stream)
    e = cells.extract("arezzo-applicants", stream.getvalue())
    assert e.counts["unclassified_activities"] == 1
    assert e.rows == [dict(position=(1, 2), name_cell="Synthetic", fiscal_cell="12345678903")]


def test_images_never_generate_cells_or_dates(cells):
    for key in cells.IMAGE_REVIEW:
        e = cells.extract(key, b"")
        assert not e.rows and e.counts == {"image_review_required": 1}


def test_storage_is_separate_idempotent_and_requires_exact_readback(cells, monkeypatch):
    class AlreadyExists(Exception):
        response = {"Error": {"Code": "412"}}

    archive = {"operations/v1/candidate-extract/private": b"unchanged"}
    def put(**args):
        assert args["IfNoneMatch"] == "*" and args["Key"].startswith("history/v1/observations/")
        if args["Key"] in archive:
            raise AlreadyExists()
        archive[args["Key"]] = args["Body"]
    def get(**args):
        return {"Body": io.BytesIO(archive[args["Key"]])}
    store = SimpleNamespace(client=SimpleNamespace(put_object=put, get_object=get),
                            config=SimpleNamespace(bucket="test"))
    content = b"private synthetic"
    identity = dict(document_bytes=len(content), document_sha256=sha256(content).hexdigest(),
                    source_series_hypothesis="foggia-listed")
    case = (1, {}, identity, "pdf_table", "ValueError")
    receipt = dict(payload_sha256="b"*64, capture_manifest_sha256="c"*64, capture_id="private")
    monkeypatch.setattr(cells.prior, "verified_input", lambda *args: (content, receipt))
    evidence = cells.Evidence()
    evidence.add((1, 1, 2), "Private", "12345678903")
    monkeypatch.setattr(cells, "extract", lambda *args: evidence)
    first = cells.recover(store, case, "d"*40)
    assert first == cells.recover(store, case, "d"*40)
    assert "private" not in json.dumps(first).lower() and "12345678903" not in json.dumps(first)
    assert len(archive) == 2 and archive["operations/v1/candidate-extract/private"] == b"unchanged"
    key = "history/v1/observations/" + first["snapshot"] + ".json.gz"
    snap = json.loads(gzip.decompress(archive[key]))
    assert snap["refusal"] == receipt["payload_sha256"]
    assert snap["method"] == "physical_cell_review_52385071265_v3"
    assert snap["binding_approved"] is snap["publication_approved"] is snap["edition_verified"] is False
    archive[key] = gzip.compress(b"other")
    with pytest.raises(ValueError, match="readback"):
        cells.recover(store, case, "d"*40)
    assert gzip.decompress(archive[key]) == b"other"
    identity["document_sha256"] = "0"*64
    with pytest.raises(ValueError, match="Different capture"):
        cells.recover(store, case, "d"*40)
    assert len(archive) == 2


def test_protected_replay_does_not_replace_read_only_review(cells):
    workflow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    review, replay = workflow.split("  review-914:", 1)[1].split("  replay-916:", 1)
    assert "recover_candidate_cells" not in review
    assert "review_candidate_receipts.py" in review
    assert "[recover-52385071265]" in replay and "python scripts/recover_candidate_cells.py" in replay
    assert "python scripts/replay_structural_candidates.py" in replay
    assert "github.event_name == 'push'" in replay and "github.ref == 'refs/heads/main'" in replay
    assert "environment: evidence-archive" in replay and "fetch-depth: 0" in replay


def review(cells, evidence, key, page, rows, table_no=1, *, second=None, change=None):
    boxes = [[(j*100, i*20, j*100 + 100, i*20 + 20) for j in range(len(row))]
             for i, row in enumerate(rows)]
    if change:
        change(boxes)
    cells.checked_grid(evidence, key, page, table_no, rows, rows if second is None else second, boxes)


def test_foggia_needs_complete_header_in_each_table(cells):
    e = cells.Evidence()
    header = ["N.", "Denominazione ditta", "Sede", "", "Cod. Fisc.", "", "Data iscrizione", "Scadenza", ""]
    row = ["1", "Synthetic", "Sede", "", "12345678903", "", "", "", ""]
    review(cells, e, "foggia-listed", 1, [header, row])
    with pytest.raises(ValueError, match="Foggia header"):
        review(cells, e, "foggia-listed", 2, [row])
    assert len(e.rows) == 1
    with pytest.raises(ValueError, match="Independent"):
        cells.grid(e, "foggia-listed", 2, [header, row])
    with pytest.raises(ValueError):
        review(cells, e, "foggia-listed", 3, [header, header])


def test_table_headers_never_carry_into_another_grid(cells):
    e = cells.Evidence()
    cells.grid(e, "udine-listed", 1, [["Ditta", "CF"], ["Synthetic", "12345678903"]])
    cells.grid(e, "udine-listed", 1, [["Synthetic", "12345678903"]], 2)
    assert e.rows[0]["position"] == (1, 1, 2)
    assert e.held == [((1, 2, 1), "layout")]


def test_foggia_keeps_physical_prefix_separate(cells):
    header = ["N.", "Denominazione ditta", "Sede", "", "Cod. Fisc.", "", "Data iscrizione", "Scadenza", ""]
    row = ["1", "Synthetic", "Sede", "", "12345678903", "", "", "", ""]
    e = cells.Evidence()
    review(cells, e, "foggia-listed", 1, [row, [""]*9, header, row])
    assert e.held == [((1, 1, 1), "prefix")]
    assert (e.counts["headers"], e.counts["prefix_rows"], e.counts["blank"]) == (1, 2, 1)
    assert e.counts["confirmed_headers"] == 1
    assert [r["position"] for r in e.rows] == [(1, 1, 4)]
    changed = list(header)
    changed[3], changed[4] = changed[4], changed[3]
    with pytest.raises(ValueError, match="Foggia header"):
        review(cells, e, "foggia-listed", 2, [changed, row])


def test_adjacent_label_cells_require_one_local_fiscal_field(cells):
    e = cells.Evidence()
    name = ["Ragione\nSociale:", "Synthetic"]
    code = ["Codice fiscale:", "12345678903"]
    cells.grid(e, "ascoli-piceno-listed", 1, [name, code, name, ["Sede legale", "Seat"], code])
    cells.grid(e, "ascoli-piceno-listed", 2, [name, code, code, name])
    cells.grid(e, "ascoli-piceno-listed", 2, [code], 2)
    cells.grid(e, "ascoli-piceno-listed", 3, [name, ["Other", ""], code])
    assert [r["position"] for r in e.rows] == [(1, 1, 1, 2, 2, 2), (1, 1, 3, 2, 5, 2)]
    assert len(e.held) == 3
    with pytest.raises(ValueError):
        cells.grid(e, "ascoli-piceno-listed", 4, [name, code + ["extra"]])


def test_split_applicant_header_does_not_cross_a_grid(cells):
    e = cells.Evidence()
    head = [["Ragione", "Sede", "Codice", "Data"], ["sociale", "", "fiscale", "domanda"]]
    row = ["Synthetic", "Sede", "12345678903", ""]
    review(cells, e, "gorizia-applicants", 1, [[""]*4] + head + [row])
    review(cells, e, "gorizia-applicants", 1, [row], 2)
    assert e.rows == [dict(position=(1, 1, 4), name_cell=row[0], fiscal_cell=row[2],
                           fiscal_cell_raw=row[2], columns=[1, 3], header=[2, 2],
                           rectangles=[(0, 60, 100, 80), (200, 60, 300, 80)])]
    assert e.held == [((1, 2, 1), "missing_header")]


def work_bytes(extra=lambda sheet: None):
    import openpyxl
    from white_list_archive.parsers import sassari_openxml as s
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Title"])
    sheet.append(["Impresa", "Sede legale", "Codice fiscale / partita IVA",
                  *s._ACTIVITY_HEADER_TOKENS, "Data presentazione istanza",
                  "Data inizio iscrizione o permanenza", "Data scadenza iscrizione o permanenza",
                  "Note", "Scadenza iscrizione precedente"])
    sheet.append(["Synthetic", "Seat", "12345678903"])
    sheet.append(["Synthetic", "Seat", "=12345678903"])
    sheet.append(["Synthetic", "Seat", 12345678903])
    sheet["XFD1048576"].number_format = "00000000000"
    book.create_sheet("Empty")
    extra(sheet)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_only_blank_formatting_can_exceed_workbook_dimensions(cells):
    e = cells.extract("sassari-combined", work_bytes())
    assert e.rows == [dict(position=(1, 3), name_cell="Synthetic", fiscal_cell="12345678903")]
    assert [pos for pos, _ in e.held] == [(1, 4), (1, 5)]
    for address in ("A12001", "BM3"):
        with pytest.raises(ValueError, match="outside table"):
            cells.extract("sassari-combined", work_bytes(lambda s: s.__setitem__(address, "more")))
    with pytest.raises(ValueError, match="ambiguous"):
        cells.extract("sassari-combined", work_bytes(lambda s: s.parent.copy_worksheet(s)))
    with pytest.raises(ValueError, match="ambiguous"):
        cells.extract("sassari-combined", work_bytes(lambda s: setattr(s, "sheet_state", "hidden")))


def test_previous_batches_are_pinned_separately(cells):
    assert sum(v[1] for k, v in cells.RETAINED.items() if k not in cells.SECOND) == 4096
    assert sum(value[1] for value in cells.RETAINED.values()) == 4864
    assert len(cells.RETAINED) == len({v[0] for v in cells.RETAINED.values()}) == 10
    assert len(cells.RETAINED.keys() | cells.RETRY | cells.IMAGE_REVIEW) == 14
    assert cells.RETRY == {"gorizia-applicants", "foggia-listed"}


@pytest.mark.parametrize("source,version", [("laquila-listed", 1), ("sassari-combined", 2), ("ascoli-piceno-listed", 2)])
def test_pinned_readback_never_rewrites_prior_snapshots(cells, monkeypatch, source, version):
    raw = b"private synthetic"
    identity = dict(document_bytes=len(raw), document_sha256=sha256(raw).hexdigest(),
                    source_series_hypothesis=source)
    receipt = dict(payload_sha256="b"*64, capture_manifest_sha256="c"*64, capture_id="id")
    case = (1, {}, identity, "pdf_table", "ValueError")
    monkeypatch.setattr(cells.prior, "verified_input", lambda *args: (raw, receipt))
    obj = dict(schema_version=1, method=f"physical_cell_review_52385071265_v{version}",
               revision=cells.FIRST_REVISION if version == 1 else cells.SECOND_REVISION,
               prior_revision=cells.prior.CODE,
               job=cells.prior.WINDOWS[1][0], hypothesis=source, refusal="b"*64,
               capture_manifest_sha256="c"*64, capture_id="id", document_sha256=identity["document_sha256"],
               publication_approved=False, edition_verified=False, binding_approved=False,
               cells=[{"name_cell": "Private"}], held=[])
    stored = json.dumps(obj).encode()
    digest = sha256(stored).hexdigest()
    monkeypatch.setitem(cells.RETAINED, source, (digest, 1, 0))

    def get(Bucket, Key):
        assert Key == f"history/v1/observations/{digest}.json.gz" and Bucket == "test"
        return {"Body": io.BytesIO(gzip.compress(stored))}

    store = SimpleNamespace(client=SimpleNamespace(get_object=get), config=SimpleNamespace(bucket="test"))
    result = cells.recover(store, case, "d"*40)
    assert result["reused"] and result["retained_pairs"] == 1
    assert "Private" not in json.dumps(result)
    for bad in (dict(method=f"physical_cell_review_52385071265_v{3-version}"),
                dict(revision=cells.FIRST_REVISION if version != 1 else cells.SECOND_REVISION),
                dict(schema_version=True), dict(held=[1]), dict(cells=[]), dict(publication_approved=True)):
        stored = json.dumps(obj | bad).encode()
        digest = sha256(stored).hexdigest()
        monkeypatch.setitem(cells.RETAINED, source, (digest, 1, 0))
        with pytest.raises(ValueError, match="Different receipt"):
            cells.recover(store, case, "d"*40)
    stored = json.dumps(obj).encode()
    digest = sha256(stored).hexdigest()
    monkeypatch.setitem(cells.RETAINED, source, (digest, 1, 0))
    receipt["capture_id"] = "other"
    with pytest.raises(ValueError, match="Different receipt"):
        cells.recover(store, case, "d"*40)
    stored = b"changed"
    with pytest.raises(ValueError, match="Invalid private"):
        cells.recover(store, case, "d"*40)


def test_private_grid_checks_raw_literal_placement_and_ambiguity(cells):
    header = ["N.", "Ragione sociale", "Sede", "P. IVA / C.F.", "Attivita", "Data istanza"]
    row = ["1", "Synthetic Srl", "Place", "C.F.: 12345678903", "", ""]
    e = cells.Evidence()
    key = "gorizia-applicants"
    review(cells, e, key, 1, [header, row, row])
    assert len(e.rows) == 2 and e.rows[0]["fiscal_cell_raw"] == row[3]
    assert e.rows[1]["fiscal_cell"] == "12345678903"
    assert e.rows[1]["columns"] == [2, 4]
    assert "Synthetic" not in json.dumps(e.counts) and row[3] not in json.dumps(e.counts)
    for i, (col, value, reason) in enumerate((
        (1, "Synthetic Srl in corso", "name_label_or_status"),
        (1, "Impresa iscritta", "name_label_or_status"),
        (1, "Synthetic SRL Altro SPA", "name_multiple"),
        (1, "Synthetic SRL VIA Prova", "name_mixed_or_unreadable"),
        (1, "email@example.test", "name_mixed_or_unreadable"),
        (2, "12345678903", "additional_identifier"),
        (3, "12345678903 / 12345678903", "fiscal_multiple"),
        (3, "12345678900", "fiscal_checksum"),
        (3, "1234\n5678903", "fiscal_interrupted"),
        (3, "12345678903 altro", "fiscal_mixed"),
        (3, None, "fiscal_absent"),
    ), 2):
        bad = row.copy()
        bad[col] = value
        review(cells, e, key, i, [header, bad])
        assert e.held[-1] == ((i, 1, 2), reason)
    assert len(e.rows) == 2


def test_grid_counterchecks_must_agree_and_never_switch_columns(cells):
    header = ["N.", "Ragione sociale", "Sede", "Cod. Fisc.", "", "Data istanza"]
    row = ["1", "Synthetic", "Place", "12345678903", "", ""]
    key = "gorizia-applicants"
    for r, col, value, reason in [(0, 3, "P. IVA", "header_readers"),
                                  (1, 1, "Different", "name_readers"),
                                  (1, 3, "12345678900", "fiscal_readers")]:
        e = cells.Evidence()
        other = [header.copy(), row.copy()]
        other[r][col] = value
        review(cells, e, key, 1, [header, row], second=other)
        assert not e.rows and e.held == [((1, 1, 2), reason)]
    for box in (None, (310, 20, 400, 40), (300, 20, 400, 60), (200, 20, 400, 40)):
        e = cells.Evidence()
        review(cells, e, key, 1, [header, row], change=lambda b: b[1].__setitem__(3, box))
        assert not e.rows and e.held == [((1, 1, 2), "geometry")]
    e = cells.Evidence()
    for i, head in enumerate((["N.", "Ragione sociale", "", "", "", "Data domanda"],
                              header[:4] + ["P. IVA", "Data domanda"],
                              header[:5] + ["Data iscrizione"]), 1):
        review(cells, e, key, i, [head, row])
    review(cells, e, key, 4, [header, row, header, row])
    review(cells, e, key, 5, [header, row[:3]+["", "12345678903", ""]])
    assert not e.rows and len(e.held) == 11


def vector_grids(tables, edges=None):
    """ASCII PDF core font only. Both real readers must locate the same physical cells."""
    pages = " ".join(f"{4+2*i} 0 R" for i in range(len(tables)))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{pages}] /Count {len(tables)} >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for rows in tables:
        height = len(rows)*18 + 20
        parts = []
        for i, row in enumerate(rows):
            xs = edges(i) if edges else [10+120*j for j in range(len(row)+1)]
            for j, value in enumerate(row):
                x, y = xs[j], height-28-i*18
                parts.append(f"{x} {y} {xs[j+1]-x} 18 re S\n")
                if value:
                    parts.append(f"BT /F1 8 Tf {x+4} {y+6} Td ({value}) Tj ET\n")
        content = "".join(parts)
        objects += [
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1100 {height}] /Contents {len(objects)+2} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>",
            f"<< /Length {len(content)} >>\nstream\n{content}endstream",
        ]
    pdf = "%PDF-1.4\n"
    offsets = ["0000000000 65535 f "]
    for i, obj in enumerate(objects, 1):
        offsets.append(f"{len(pdf):010d} 00000 n ")
        pdf += f"{i} 0 obj\n{obj}\nendobj\n"
    end = len(pdf)
    pdf += f"xref\n0 {len(offsets)}\n" + "\n".join(offsets)
    return (pdf + f"\ntrailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{end}\n%%EOF\n").encode("ascii")


def test_two_pdf_engines_on_both_frozen_grid_sizes(cells):
    header = ["N.", "Denominazione ditta", "Sede", "", "Cod. Fisc.", "", "Data iscrizione", "Scadenza", ""]
    row = ["1", "Synthetic Srl", "Place", "", "C.F. 12345678903", "", "", "", "in corso"]
    grids = [[row]*5 + [header] + [row]*(14+int(i < 6)) for i in range(24)]
    e = cells.extract("foggia-listed", vector_grids(grids))
    assert e.counts["held_prefix"] == 120 and e.counts["confirmed_headers"] == 24
    assert len(e.rows) == e.counts["fiscal_labelled"] == 342
    assert e.rows[-1]["position"] == (24, 1, 20)
    head = ["", "Ragione sociale", "Sede", "", "P. IVA / C.F.", "Data istanza", ""]
    applicant = ["", "Synthetic Srl", "", "", "12345678903", "", ""]
    without_code = ["", "Synthetic Srl", "", "", "", "", ""]
    first = [head] + [applicant]*3 + [without_code]*33 + [[""]*7]*9
    second = [["", "Synthetic Srl", "", "12345678903", "", ""]]*3 + [without_code[:6]]*15 + [[""]*6]*8
    e = cells.extract("gorizia-applicants", vector_grids([first, second]))
    assert len(e.rows) == 3 and e.counts["valid_number_confirmed"] == 6
    assert e.counts["held_fiscal_absent"] == 33 and e.counts["held_missing_header"] == 18
    assert e.counts["blank"] == 17 and len(e.held) == 51
    with pytest.raises(ValueError, match="Frozen grid"):
        cells.extract("gorizia-applicants", vector_grids([first, second[:-1]]))


def test_foggia_intersection_requires_the_full_partition_dates_and_four_readings(cells):
    head = ["N.", "Denominazione", "Sede", "Cod. Fisc.", "Data iscrizione", "Scadenza", "Note"]
    row = ["1", "Synthetic Srl", "Place", "C.F. / P. IVA: 12345678903", "01.01.2026", "01.01.2027", ""]
    expired = row[:5]+["01.01.2025", ""]
    # Two distinct left edges in each of two columns lead to nine slots
    # under pdfplumber. Seven actual rectangles remain in each physical row.
    def edges(i):
        x = [10+120*j for j in range(8)]
        if i == 5:
            x[1] -= 5
            x[3] -= 5
        return x

    grids = [[row]*5 + [head, expired] + [row]*(13+int(i < 6)) for i in range(24)]
    e = cells.extract("foggia-listed", vector_grids(grids, edges))
    assert e.counts["held_prefix"] == 120 and e.counts["held_geometry_dates"] == 24
    assert len(e.rows) == e.counts["retained_intersections"] == 318
    assert e.rows[0]["header_columns"] == [2, 5] and e.rows[0]["columns"] == [3, 6]
    assert e.rows[0]["position"] == (1, 1, 8)
    assert e.rows[0]["fiscal_cell"] == "12345678903" and e.rows[0]["fiscal_cell_raw"] == row[3]
    boxes = [[(0, 0, 95, 10), (95, 0, 200, 10), None, (200, 0, 300, 10), (300, 0, 400, 10)],
             [(0, 10, 100, 20), None, (100, 10, 200, 20), (200, 10, 300, 20), (300, 10, 400, 20)]]
    values = ["Name", None, "12345678903", "01.01.2026", "01.01.2027"]
    result = cells._intersection(boxes, 0, 1, (5, 0, 1, 3, 4), values, values, lambda rect: ("Name", "Other"))
    assert result == ("geometry_intersection", None)
    for readings in ((), ("Name",), ("Name", "Name", "Name")):
        result = cells._intersection(boxes, 0, 1, (5, 0, 1, 3, 4), values, values, lambda rect: readings)
        assert result == ("geometry_intersection", None)
    boxes[0][:2] = [(0, 0, 90, 10), (90, 0, 200, 10)]
    result = cells._intersection(boxes, 0, 1, (5, 0, 1, 3, 4), values, values, lambda rect: ("Name", "Name"))
    assert result == ("geometry", None)


def trusted_push(monkeypatch, tmp_path):
    path = tmp_path / "event.json"
    path.write_text(json.dumps({"head_commit": {"id": "a"*40, "message": "[recover-52385071265]"}}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
    monkeypatch.setenv("GITHUB_JOB", "replay-916")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("GITHUB_SHA", "a"*40)
    return path


@pytest.mark.parametrize("env,value", [
    ("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_JOB", "fiscal"), ("GITHUB_REF", "refs/heads/other"),
    ("GITHUB_SHA", "b"*40), ("GITHUB_EVENT_PATH", "no-input"), ("marker", "[images-52385071265]"),
])
def test_private_recovery_only_on_requested_revision(cells, monkeypatch, tmp_path, capsys, env, value):
    path = trusted_push(monkeypatch, tmp_path)
    if env == "marker":
        path.write_text(json.dumps({"head_commit": {"id": "a"*40, "message": value}}))
    else:
        monkeypatch.setenv(env, value)
    monkeypatch.setattr(cells.prior, "StoreConfig", SimpleNamespace(from_env=lambda: pytest.fail("store access")))
    assert cells.main() == 1
    assert capsys.readouterr().out == "candidate_cells unavailable\n"


def test_aggregate_requires_both_reused_batches(cells, monkeypatch, capsys, tmp_path):
    trusted_push(monkeypatch, tmp_path)
    names = sorted(cells.RETAINED.keys() | cells.RETRY | cells.IMAGE_REVIEW)
    cases = [(1, {}, dict(source_series_hypothesis=n), "", "") for n in names]
    monkeypatch.setattr(cells.prior, "cohort", lambda: cases)
    monkeypatch.setattr(cells.prior, "StoreConfig", SimpleNamespace(from_env=lambda: None))
    monkeypatch.setattr(cells.prior, "client_for", lambda cfg: None)
    monkeypatch.setattr(cells.prior, "EvidenceStore", lambda *args: None)

    def simulate(store, case, revision):
        name = case[2]["source_series_hypothesis"]
        if name in cells.RETAINED:
            return dict(reused=True, retained_pairs=cells.RETAINED[name][1])
        return dict(retained_pairs=0)

    monkeypatch.setattr(cells, "recover", simulate)
    assert cells.main() == 0
    line = capsys.readouterr().out.splitlines()[-1]
    assert json.loads(line.split(" ", 1)[1]) == dict(attempted=14, failures=0, promotions=0,
                                                     reused_pairs=4864, new_pairs=0)
    monkeypatch.setitem(cells.RETAINED, "sassari-combined", ("x", 511, 9))
    assert cells.main() == 1
