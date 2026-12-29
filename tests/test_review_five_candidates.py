"""Frozen lookups, synthetic documents and a get-only store. No external traffic."""
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest


@pytest.fixture
def five(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import review_five_candidates
    return review_five_candidates


def job(source, position=0):
    authority, role = source.rsplit("-", 1)
    cfg = dict(source_key=source, authority_key=authority, register_key=authority+"-ordinary",
               population_scope="listed_and_applicant" if role == "combined" else role,
               parser="catania_listed_2026_11" if authority == "catania" else source.replace("-", "_"))
    suffix = "xlsx" if authority in ("sassari", "catania") else "pdf"
    raw = b"private"
    capture = dict(capture_id=f"private-{position}", captured_at="2026-12-28T13:14:58+00:00",
                   content_type="application/pdf", reference_date=None, source_key=authority+"-robot-discovery",
                   byte_size=len(raw), sha256=sha256(raw).hexdigest(), http_status=200)
    return dict(authority_key=authority, config=cfg, capture=capture, url=f"private-{position}.{suffix}",
                queue="historical" if position % 3 == 2 else "current_check")


def test_cohort_checks_reuses_all_lookups_and_exact_five(five, monkeypatch):
    monkeypatch.setattr(five.queue, "_implementation", lambda code: "synthetic")
    groups, keys, reused, trace = [], [], [], []
    for shard, n in enumerate((646, 216, 359, 213)):
        group = []
        for i in range(18):
            source, stage, _ = five.TARGETS.get((shard, i), ("unused-listed", "", ""))
            j = job(source, 18*shard+i)
            group.append(j)
            key = five.queue._key(five.queue._identity(j, five.CODE))
            keys.append(key)
            if i < 12:
                reused.append(key)
            if stage:
                trace.append([shard, i, key, j["capture"]["capture_id"], j["queue"], source, stage, five.error_type(stage)])
        groups.append(group+[None]*(n-18))
    monkeypatch.setattr(five, "read", lambda *args: {})
    monkeypatch.setattr(five.queue, "select_candidate_jobs", lambda *args, shard, shards: (groups[shard], []))
    monkeypatch.setattr(five.queue, "_scheduled_jobs", lambda group, *args: iter(group))
    for k, v in (("REUSES", reused), ("LOOKUPS", keys), ("FIVE", trace)):
        monkeypatch.setattr(five, k, five.queue._digest(v))
    cases = five.cohort()
    assert len(cases) == 5 and cases[2][3]["parser_hypothesis"] == "catania_candidate_listed"
    groups[0][15]["capture"]["capture_id"] = "other"
    with pytest.raises(ValueError, match="cohort"):
        five.cohort()
    groups[0][15]["capture"]["capture_id"] = "private-15"
    groups[3][0]["url"] = "changed.pdf"
    with pytest.raises(ValueError, match="cohort"):
        five.cohort()


@pytest.mark.parametrize("drift", ["none", "revision", "stage", "receipt", "approval", "clock", "naive",
                                    "content", "capture", "date", "mime", "late_capture"])
def test_verify_requires_frozen_receipt_and_original(five, monkeypatch, drift):
    j = job("ancona-combined")
    monkeypatch.setattr(five.queue, "_implementation", lambda code: "synthetic")
    ident = five.queue._identity(j, five.CODE)
    manifest = j["capture"].copy()
    if drift == "capture":
        manifest["capture_id"] = "different"
    if drift == "date":
        manifest["reference_date"] = "2026-12-28"
    if drift == "mime":
        manifest["content_type"] = "other"
    if drift == "late_capture":
        manifest["captured_at"] = j["capture"]["captured_at"] = "2026-12-28T22:00:00Z"
    proof = dict(identity=ident, code_revision=five.CODE if drift != "revision" else "0"*40,
                 capture_manifest_sha256=five.queue._digest(manifest), capture_id=manifest["capture_id"],
                 review_status="quarantined_candidate_extraction", records=[], qa_flags=[],
                 diagnostics={"stage": "registered_reader" if drift != "stage" else "header_pdf"},
                 error_type="RuntimeError", publication_approved=drift == "approval")
    proof["payload_sha256"] = five.queue._digest(proof) if drift != "receipt" else "0"*64
    when = datetime(2026, 12, 28, 21, 58, 22 if drift == "clock" else 23,
                    tzinfo=None if drift == "naive" else timezone.utc)
    client = SimpleNamespace(head_object=lambda **kwargs: {"LastModified": when},
                             get_object=lambda **kwargs: {"Body": BytesIO(json.dumps(proof).encode())})
    store = SimpleNamespace(config=SimpleNamespace(bucket="test"), client=client)
    raw = b"private" if drift != "content" else b"altered"
    monkeypatch.setattr(five.queue, "_verified_capture", lambda *args: (manifest, {}, raw))
    if drift == "none":
        assert five.verified_bytes(store, 1, 13, j, ident) == raw
    else:
        with pytest.raises(ValueError):
            five.verified_bytes(store, 1, 13, j, ident)


def workbook(header, rows, extra=lambda book: None):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Foglio1"
    sheet.append(["Title"])
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    extra(book)
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()


def test_catania_anchors_are_literal_and_separate_from_expiry_formulas(five):
    labels = five.catania_candidate.HEADERS["listed"]
    header = [labels.get(i, "ATTIVITA") for i in range(8)]
    row = ["Synthetic Srl", "Place", "", 1, "12345678903", "", "=1+1"]
    raw = workbook(header, [row[:4], row, row[:4]+[12345678903], row[:4]+["=1"],
                            row[:4]+["12345678900"], row[:3]+[None, row[4]]])
    result = five.reproduce(job("catania-listed"), raw, five.TARGETS[0, 15])
    assert result["reader"] == "catania_candidate" and result["error"] == "ValueError"
    measured = five.measure("catania-listed", raw)
    assert measured["pairs"] == 1 and measured["examined"] == 6 and measured["held"] == 5
    assert measured["profile"]["formula_cells"] == 2
    assert measured["reasons"] == dict(missing_identifier=1, missing_or_nonliteral=2, fiscal=1, missing_sector=1)
    assert "Synthetic" not in json.dumps(measured) and row[4] not in json.dumps(measured)
    for invalid in [workbook(header, [header, row]), workbook(header, [row], lambda b: b.create_sheet()),
                    workbook(header, [row], lambda b: b.active.__setitem__("M9", "Out of bounds"))]:
        with pytest.raises(ValueError):
            five.measure("catania-listed", invalid)


def test_combined_workbook_never_turns_a_status_or_formula_into_a_pair(five):
    from white_list_archive.parsers import sassari_openxml as s
    header = ["Impresa", "Sede legale", "Codice fiscale / partita IVA",
              *s._ACTIVITY_HEADER_TOKENS, "Data presentazione istanza",
              "Data inizio iscrizione o permanenza", "Data scadenza iscrizione o permanenza",
              "Note", "Scadenza iscrizione precedente"]
    rows = [["Synthetic", "Place", "12345678903"], ["Synthetic in corso", "Place", "12345678903"],
            ["Synthetic", "Place", "=1"]]
    result = five.measure("sassari-combined", workbook(header, rows))
    assert result["pairs"] == 1 and result["examined"] == 3
    assert result["reasons"] == dict(mixed_name=1, nonliteral_or_missing=1)
    merged = workbook(header, rows[:1], lambda b: b.active.merge_cells("C3:D3"))
    assert five.measure("sassari-combined", merged)["reasons"] == dict(hidden_or_merged=1)


def test_hidden_or_merged_excel_cells_never_count_and_do_not_affect_other_rows(five):
    labels = five.catania_candidate.HEADERS["listed"]
    header = [labels.get(i, "ATTIVITA") for i in range(8)]
    row = ["Synthetic Srl", "Place", "", 1, "12345678903"]

    def layout(book):
        book.active.merge_cells("E3:F3")
        book.active.row_dimensions[4].hidden = True

    raw = workbook(header, [row]*3 + [row[:3]+["unreviewed", row[4]]], layout)
    result = five.measure("catania-listed", raw)
    assert result["pairs"] == 1 and result["held"] == 3
    assert result["reasons"] == dict(hidden_or_merged=2, outside_contract=1)
    raw = workbook(header, [row], lambda b: setattr(b.active.column_dimensions["A"], "hidden", True))
    with pytest.raises(ValueError, match="Hidden"):
        five.measure("catania-listed", raw)


def pdf_bytes(commands, pages=1):
    """Minimal vector PDF, no optional rendering library or company data."""
    kids = " ".join(f"{n+5} 0 R" for n in range(pages))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               f"<< /Length {len(commands)} >>\nstream\n{commands}endstream"]
    objects.extend(["<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1800 750] /Contents 4 0 R "
                    "/Resources << /Font << /F1 3 0 R >> >> >>"] * pages)
    body = "%PDF-1.4\n"
    offsets = ["0000000000 65535 f "]
    for i, obj in enumerate(objects, 1):
        offsets.append(f"{len(body):010d} 00000 n ")
        body += f"{i} 0 obj\n{obj}\nendobj\n"
    end = len(body)
    body += f"xref\n0 {len(offsets)}\n" + "\n".join(offsets)
    return (body + f"\ntrailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{end}\n%%EOF\n").encode("ascii")


def test_viterbo_two_readers_one_label_one_page_and_distinct_dates(five):
    lines = [(20, 700, r"Ditta/Societ\340 1 di 1"), (20, 650, "RagioneSociale"), (130, 650, "Synthetic Srl"),
             (20, 620, "Indirizzo"), (20, 550, "Codice Fiscale o P.I: 12345678903"),
             (20, 490, "Data Prima Iscrizione 01/01/2026"), (20, 460, "Scadenza 01/01/2027")]
    commands = "".join(f"BT /F1 8 Tf {x} {y} Td ({v}) Tj ET\n" for x, y, v in lines)
    raw = pdf_bytes(commands)
    assert five.measure("viterbo-listed", raw)["pairs"] == 1
    diagnosis = five.reproduce(job("viterbo-listed"), raw, five.TARGETS[0, 17])
    assert diagnosis["reader"] == "candidate_pdf_tables" and diagnosis["first_reader"] == "viterbo_pages"
    for altered, reason in [(commands.replace("01/01/2027", "31/02/2026"), "invalid_dates"),
                            (commands.replace("1 di 1", "2 di 1"), "page_marker"),
                            (commands.replace("Prima Iscrizione", "Richiesta Iscrizione"), "request_marker"),
                            (commands.replace("12345678903", "12345678903 12345678903"), "multiple_identifiers"),
                            (commands.replace("01/01/2027", "31/12/2025"), "invalid_dates")]:
        result = five.measure("viterbo-listed", pdf_bytes(altered))
        assert not result["pairs"] and result["reasons"] == {reason: 1}


def test_ancona_literal_rows_never_receive_an_inferred_status(five):
    header = five.ancona_combined._HEADER
    row = ["Synthetic Srl", "Place", "", "12345678903", "03/01/2026", "", "", "", ""]
    lines = []
    for i, cells in enumerate([header, row, row[:4]+[""]*4+["12/11/2026"], [""]*9, row[:3]+[""]*6]):
        for j, v in enumerate(cells):
            x, y = 10+j*190, 680-i*25
            lines.append(f"{x} {y} 190 25 re S\n")
            if v:
                lines.append(f"BT /F1 6 Tf {x+4} {y+8} Td ({v}) Tj ET\n")
    raw = pdf_bytes("".join(lines))
    result = five.measure("ancona-combined", raw)
    assert result["pairs"] == 2 and result["held"] == 1
    assert result["profile"]["blank"] == 1 and result["profile"]["table_rows"] == 5
    assert result["profile"]["listing_fields"] == result["profile"]["request_field"] == 1
    assert "Synthetic" not in json.dumps(result) and "status" not in json.dumps(result)
    with pytest.raises(ValueError):
        five.measure("ancona-combined", raw.replace(b"ragione sociale", b"ragione ignota "))


def test_bergamo_verifies_only_the_bound_tableless_document(five, monkeypatch):
    raw = pdf_bytes(" ", pages=139)
    with pytest.raises(ValueError):
        five.measure("bergamo-listed", raw)
    monkeypatch.setattr(five, "BERGAMO", sha256(raw).hexdigest())
    result = five.measure("bergamo-listed", raw)
    assert result["profile"]["tableless_pages"] == 139
    assert result["pairs"] is result["held"] is None and result["reader_review"] == 990
    raw = pdf_bytes(" ", pages=138)
    monkeypatch.setattr(five, "BERGAMO", sha256(raw).hexdigest())
    with pytest.raises(ValueError):
        five.measure("bergamo-listed", raw)


def test_readback_or_reader_failure_isolated_and_never_promoted(five, monkeypatch):
    def readback(store, shard, index, *rest):
        if index == 12:
            raise RuntimeError("private")
        return b"private"

    def replay(job, raw, target):
        if target[0] == "catania-listed":
            raise ValueError("private")
        return {"line": 10}

    def profile(source, raw):
        if source == "ancona-combined":
            raise ValueError("private")
        return {"pairs": 1}

    monkeypatch.setattr(five, "verified_bytes", readback)
    monkeypatch.setattr(five, "reproduce", replay)
    monkeypatch.setattr(five, "measure", profile)
    cases = [(s, i, {}, {}) for s, i in five.TARGETS]
    with pytest.raises(ValueError, match="targets"):
        five.audit(None, cases[:-1]+cases[:1])
    result = five.audit(None, cases)
    assert result["verified"] == 4 and result["reproduced"] == 3 and result["measured"] == 2
    assert result["writes"] == result["promotions"] == 0
    assert "private" not in json.dumps(result)
    assert [r["hold"] for r in result["outcomes"] if "hold" in r] == [
        "receipt_or_original", "reproduction", "physical_review"]


def test_main_requires_protected_job_and_all_five_measures(five, monkeypatch, tmp_path, capsys):
    from white_list_archive.storage import evidence
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_JOB", "review-914")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("GITHUB_SHA", "d"*40)
    event = tmp_path / "event.json"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    event.write_text(json.dumps({"head_commit": {"id": "d"*40, "message": "[other]"}}))
    calls = []
    monkeypatch.setattr(five, "check_readers", lambda: calls.append(1))
    assert five.main() == 1 and not calls
    event.write_text(json.dumps({"head_commit": {"id": "d"*40, "message": "[five-52393971951]"}}))
    for key, value in (("GITHUB_REF", "refs/heads/other"), ("GITHUB_EVENT_NAME", "pull_request"),
                       ("GITHUB_SHA", "e"*40), ("GITHUB_JOB", "replay-916")):
        with monkeypatch.context() as patch:
            patch.setenv(key, value)
            assert five.main() == 1 and not calls
    monkeypatch.setattr(evidence, "StoreConfig", SimpleNamespace(from_env=lambda: None))
    monkeypatch.setattr(evidence, "client_for", lambda cfg: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda *args: None)
    monkeypatch.setattr(five, "cohort", lambda: [])
    report = dict(verified=5, reproduced=5, measured=4, writes=0, promotions=0)
    monkeypatch.setattr(five, "audit", lambda *args: print("private") or report)
    assert five.main() == 1
    report["measured"] = 5
    assert five.main() == 0
    report["writes"] = 1
    assert five.main() == 1
    report["writes"], report["promotions"] = 0, 1
    assert five.main() == 1
    assert "private" not in capsys.readouterr().out
