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


def test_foggia_needs_complete_header_in_each_table(cells):
    e = cells.Evidence()
    header = ["N.", "Denominazione ditta", "Sede", "", "Cod. Fisc.", "", "Data iscrizione", "Scadenza", ""]
    row = ["1", "Synthetic", "Sede", "", "12345678903", "", "", "", ""]
    cells.grid(e, "foggia-listed", 1, [header, row])
    cells.grid(e, "foggia-listed", 2, [row])
    assert len(e.rows) == 1
    assert e.held == [((2, 1, 1), "layout")]
    with pytest.raises(ValueError):
        cells.grid(e, "foggia-listed", 3, [header, header])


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
    cells.grid(e, "foggia-listed", 1, [row, [""]*9, header, row])
    assert e.held == [((1, 1, 1), "layout")]
    assert e.counts == {"headers": 1, "prefix_rows": 2, "blank": 1}
    assert [r["position"] for r in e.rows] == [(1, 1, 4)]
    changed = list(header)
    changed[3], changed[4] = changed[4], changed[3]
    with pytest.raises(ValueError, match="Foggia header"):
        cells.grid(e, "foggia-listed", 2, [changed, row])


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
    cells.grid(e, "gorizia-applicants", 1, [[""]*4] + head + [row])
    cells.grid(e, "gorizia-applicants", 1, [row], 2)
    assert e.rows == [dict(position=(1, 1, 4), name_cell=row[0], fiscal_cell=row[2])]
    assert e.held == [((1, 2, 1), "layout")]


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


def test_pinned_readback_never_rewrites_the_first_snapshot(cells, monkeypatch):
    assert sum(value[1] for value in cells.RETAINED.values()) == 4096
    assert len(cells.RETAINED.keys() | cells.RETRY | cells.IMAGE_REVIEW) == 14
    source = "laquila-listed"
    raw = b"private synthetic"
    identity = dict(document_bytes=len(raw), document_sha256=sha256(raw).hexdigest(),
                    source_series_hypothesis=source)
    receipt = dict(payload_sha256="b"*64, capture_manifest_sha256="c"*64, capture_id="id")
    case = (1, {}, identity, "pdf_table", "ValueError")
    monkeypatch.setattr(cells.prior, "verified_input", lambda *args: (raw, receipt))
    obj = dict(schema_version=1, method="physical_cell_review_52385071265_v1",
               revision=cells.FIRST_REVISION, prior_revision=cells.prior.CODE,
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
    receipt["capture_id"] = "other"
    with pytest.raises(ValueError, match="Different receipt"):
        cells.recover(store, case, "d"*40)
    stored = b"changed"
    with pytest.raises(ValueError, match="Invalid private"):
        cells.recover(store, case, "d"*40)
