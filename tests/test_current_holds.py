"""Network-free checks of the read-only, interleaved candidate review."""
from contextlib import nullcontext
from datetime import datetime
from hashlib import sha256
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import review_current_holds
    return review_current_holds


def test_frozen_interleaving_and_hold_scope(check):
    assert [r[2] for r in check.SCHEDULE] == [12, 12, 7, 16]
    assert [len(r[-1]) for r in check.SCHEDULE] == [6] * 4
    assert [len(x) for x in check.HOLDS] == [3, 4, 5, 1]
    assert check.HOLDS[2][4] == check.HOLDS[2][5] == ("udine-listed", "header_pdf")
    assert len({k for d in check.HOLDS for k, _ in d.values()}) == 12


def test_lookup_digest_binds_reuses_capture_ids_and_attempts(check, monkeypatch):
    source = lambda shard, i: check.HOLDS[shard].get(i, ("other",))[0]
    jobs = [[dict(config={"parser": "synthetic"}, queue="current_check" if i not in fresh[2:4] else "historical",
                  source=source(shard, i), capture=dict(http_status=200, capture_id=f"row-{shard}-{i}"))
             for i in range(total)] for shard, (total, current, n, fresh) in enumerate(check.SCHEDULE)]
    for s, (total, current, n, _) in enumerate(check.SCHEDULE):
        for j in jobs[s][current+2:]:
            j["queue"] = "historical"
    monkeypatch.setattr(check, "read", lambda *args: {})
    monkeypatch.setattr(check.queue, "select_candidate_jobs", lambda *a, shard, shards: (jobs[shard], []))
    monkeypatch.setattr(check.queue, "_scheduled_jobs", lambda group, *args: iter(group))
    monkeypatch.setattr(check.queue, "_identity", lambda job, rev: dict(source_series_hypothesis=job["source"],
                        parser_hypothesis="synthetic", key=job["capture"]["capture_id"]))
    monkeypatch.setattr(check.queue, "_key", lambda identity: identity["key"])
    ordered = [[j["capture"]["capture_id"], j["capture"]["capture_id"], j["queue"], i in fresh, i in check.HOLDS[s]]
               for s, (_, _, n, fresh) in enumerate(check.SCHEDULE) for i, j in enumerate(jobs[s][:n])]
    monkeypatch.setattr(check, "LOOKUPS", check.queue._digest(ordered))
    assert len(check.cohort()) == 13
    jobs[0][0]["capture"]["capture_id"] = "changed reuse"
    with pytest.raises(ValueError, match="lookup drift"):
        check.cohort()


def proof_case(check, monkeypatch, drift="none"):
    raw = b"private synthetic"
    identity = dict(document_bytes=len(raw), document_sha256=sha256(raw).hexdigest(),
                    source_series_hypothesis="fermo-applicants", capture_source_key="fermo-robot-discovery",
                    implementation="synthetic")
    job = dict(url="private", queue="current_check",
               capture=dict(capture_id="private synthetic", content_type="synthetic", reference_date=None,
                            captured_at="2026-12-29T00:48:00Z"))
    manifest = dict(job["capture"], source_key=identity["capture_source_key"])
    proof = dict(identity=identity, code_revision=check.CODE, capture_id=manifest["capture_id"],
                 capture_manifest_sha256=check.queue._digest(manifest), review_status="quarantined_candidate_extraction",
                 error_type="ValueError", records=[], qa_flags=[], diagnostics={"stage": "header_sheet"},
                 publication_approved=False)
    when = {"before": "2026-12-29T01:03:48Z", "after": "2026-12-29T01:04:13Z",
            "naive": "2026-12-29T01:04:00", "day": "2026-12-28T01:04:00Z"}.get(drift, "2026-12-29T02:03:49+01:00")
    if drift == "revision":
        proof["code_revision"] = "0"*40
    if drift == "stage":
        proof["diagnostics"]["stage"] = "header_pdf"
    if drift == "error":
        proof["error_type"] = "RuntimeError"
    if drift == "manifest":
        manifest["capture_id"] = "private other"
    if drift == "status":
        proof["publication_approved"] = True
    if drift == "time":
        manifest["captured_at"] = "2026-12-29T00:49:00Z"
        proof["capture_manifest_sha256"] = check.queue._digest(manifest)
    if drift == "mime":
        manifest["content_type"] = "other"
        proof["capture_manifest_sha256"] = check.queue._digest(manifest)
    if drift == "date":
        manifest["reference_date"] = "2026-12-29"
        proof["capture_manifest_sha256"] = check.queue._digest(manifest)
    if drift == "flags":
        proof["qa_flags"] = ["other"]
    if drift == "bytes":
        raw = raw.upper()
    if drift == "length":
        raw += b"!"
    proof["payload_sha256"] = check.queue._digest(proof) if drift != "receipt" else "0"*64
    client = SimpleNamespace(
        head_object=lambda **kwargs: {"LastModified": datetime.fromisoformat(when)},
        get_object=lambda **kwargs: {"Body": io.BytesIO(json.dumps(proof).encode())})
    monkeypatch.setattr(check.queue, "_implementation", lambda code: "synthetic")
    monkeypatch.setattr(check.queue, "_identity", lambda *args: identity)
    monkeypatch.setattr(check.queue, "_verified_capture", lambda *args: (manifest, {}, raw))
    store = SimpleNamespace(client=client, config=SimpleNamespace(bucket="synthetic"))
    return store, (2, 0, job, identity, "header_sheet")


@pytest.mark.parametrize("drift", ["none", "revision", "before", "after", "day", "naive", "stage",
                                    "error", "manifest", "time", "bytes", "length", "receipt", "status",
                                    "mime", "date", "flags"])
def test_failed_proof_never_calls_reader(check, monkeypatch, drift):
    store, case = proof_case(check, monkeypatch, drift)
    calls = []
    monkeypatch.setattr(check, "assess", lambda *args: calls.append(1) or dict(inspection="measured"))
    result = check.audit(store, [case])
    assert result["verified"] == result["reproduced"] == result["measured"] == len(calls) == int(drift == "none")
    assert ("hypothesis" in result["outcomes"][0]) == (drift == "none")
    assert result["promotions"] == result["writes"] == 0
    assert "private" not in json.dumps(result)


def test_failed_document_isolated_and_logs_redacted(check, monkeypatch, capsys):
    store, case = proof_case(check, monkeypatch)
    monkeypatch.setattr(check, "cohort", lambda: [case, case])
    state = iter([True, False])

    def inspect(*args):
        print("private")
        if next(state):
            raise RuntimeError("private")
        return dict(inspection="unconfirmed_layout")
    monkeypatch.setattr(check, "assess", inspect)
    result = check.run(store)
    assert result["verified"] == 2 and result["reproduced"] == 1 and result["measured"] == 0
    out, err = capsys.readouterr()
    assert "private" not in out + err + json.dumps(result)


def book(source, change=lambda sheet: None):
    import openpyxl
    from white_list_archive.parsers import sassari_openxml as s
    obj = openpyxl.Workbook()
    sheet = obj.active
    if source == "fermo-applicants":
        sheet["A3"] = "Elenco delle imprese richiedenti l'iscrizione nell'elenco dei fornitori"
        head = ["N.", "Ragione sociale", "Sede legale", "C.F./P.I.", "Data presentazione",
                "Settori di attivita'", "Note"]
        row = 9
        prefix = [1, "Synthetic", "Seat"]
    elif source == "firenze-listed":
        head = ["Denominazione", "Sede legale", "Sede secondaria", "Codice fiscale",
                "Data iscrizione", "Data scadenza"]
        row = 5
        prefix = ["Synthetic", "Seat", None]
    else:
        head = ["Impresa", "Sede legale", "Codice fiscale / partita IVA",
                *s._ACTIVITY_HEADER_TOKENS, "Data presentazione istanza",
                "Data inizio iscrizione o permanenza", "Data scadenza iscrizione o permanenza",
                "Note", "Scadenza iscrizione precedente"]
        row = 2
        prefix = ["Synthetic", "Seat"]
    for i, value in enumerate(head, 1):
        sheet.cell(row, i, value)
    for code in ("12345678903", "12345678900", 12345678903, "=12345678903"):
        sheet.append([*prefix, code])
    sheet["XFD1048576"].number_format = "00000000000"
    change(sheet)
    out = io.BytesIO()
    obj.save(out)
    return out.getvalue()


@pytest.mark.parametrize("source,row", [("fermo-applicants", 10), ("firenze-listed", 6), ("sassari-combined", 3)])
def test_bounded_workbooks_require_visible_unambiguous_literal_data(check, source, row):
    out = check.workbook(source, book(source))
    assert [r["position"] for r in out.rows] == [(1, row)] and len(out.held) == 3
    with pytest.raises(ValueError):
        check.workbook(source, book(source, lambda sheet: setattr(sheet["XFD1048576"], "value", "private")))
    with pytest.raises((ValueError, RuntimeError)):
        check.workbook(source, book(source, lambda sheet: setattr(sheet["D" + str(row-1)], "value", "wrong")))


def test_no_cross_page_or_wrong_role_credit(check):
    out = check.cells.Evidence()
    cfg = dict(authority_key="perugia", population_scope="listed")
    header = ["Ragione sociale", "CF", "Data iscrizione", "Scadenza"]
    row = ["Synthetic", "12345678903", "01/01/2026", "31/12/2026"]
    check._table(out, cfg, 1, 1, [row, header, row, row[:3] + ["01/01/2025"], [""]*4, row])
    check._table(out, cfg, 2, 1, [row])
    check._table(out, cfg, 2, 2, [["Ragione sociale", "CF", "Data domanda"], row])
    assert [r["position"] for r in out.rows] == [(1, 1, 3)]
    assert len(out.held) == 6 and out.counts["rows"] == 9


def test_pdf_size_gate_is_unchanged_and_larger_private_probe_is_bounded(check, monkeypatch):
    import pdfplumber
    page = SimpleNamespace(width=100, height=800, chars=[], images=[1], extract_tables=lambda: [], close=lambda: None)
    monkeypatch.setattr(pdfplumber, "open", lambda _: nullcontext(SimpleNamespace(pages=[page])))
    cfg = dict(source_key="trento-listed", authority_key="trento", population_scope="listed")
    raw = b"%PDF-" + b"0"*check.pdf.MAX_BYTES
    out = check.pdf_evidence(cfg, raw)
    assert out.counts["over_reader_bytes"] == out.counts["image_pages"] == out.counts["tableless_pages"] == 1
    assert out.counts["pages_without_pairs"] == 1 and not out.rows
    with pytest.raises(ValueError):
        check.pdf_evidence(cfg, b"%PDF-" + b"0"*8_000_000)
    assert check.pdf.MAX_BYTES == 2_500_000


def test_stage_reproduction_requires_known_exact_reader(check, monkeypatch):
    job = dict(url="https://example.invalid/synthetic.pdf")
    monkeypatch.setattr(check, "diagnose", lambda *_: dict(reason="empty_batch"))
    assert check.reproduce(job, b"%PDF-", "record_contract") == dict(reason="empty_batch")
    with pytest.raises(ValueError):
        check.reproduce(job, b"%PDF-", "header_pdf")
    monkeypatch.setattr(check, "diagnose", lambda *_: dict(error="ValueError", at=["candidate_sheet_headers@1"]))
    with pytest.raises(ValueError):
        check.reproduce(job, b"%PDF-", "header_pdf")


def _page(tokens):
    words = [dict(x0=x, x1=x+10, top=y, bottom=y+5, text=v) for x, y, v in tokens]
    return SimpleNamespace(height=600, extract_words=lambda **kwargs: words)


def test_positioned_applicant_does_not_inherit_missing_dates(check):
    out = check.cells.Evidence()
    a = [(20, 72, "Synthetic"), (180, 72, "Seat"), (335, 72, "12345678903"), (450, 72, "12/12/2026")]
    b = [(x, y+80, value) for x, y, value in a[:-1]]
    check._positioned(out, "roma-applicants", _page(a + b), 3)
    assert [r["position"] for r in out.rows] == [(3, 1)]
    assert out.held == [((3, 2), "anchor")]


def test_udine_rejects_multiple_codes_and_reversed_dates(check):
    out = check.cells.Evidence()
    items = [(70, 72, "Synthetic"), (280, 72, "Seat"), (520, 72, "12345678903"),
             (640, 72, "12/12/2026"), (730, 72, "12/12/2027")]
    for p, values in enumerate((items, items+[(560, 72, "12345678903")],
                                items[:-1]+[(730, 72, "12/12/2025")]), 1):
        check._positioned(out, "udine-listed", _page(values), p)
    assert [r["position"] for r in out.rows] == [(1, 1)]
    assert out.held == [((2, 1), "anchor"), ((3, 1), "anchor")]


def test_viterbo_requires_one_form_number_and_applicant_label(check):
    out = check.cells.Evidence()
    page = _page([(10, 78, "RagioneSociale"), (90, 78, "Synthetic"), (10, 108, "Indirizzo")])
    labels = "Codice Fiscale/pIVA 12345678903 Data Richiesta Iscrizione 09/12/2026"
    page.extract_text = lambda **kwargs: "Ditta/Società 1 di 2 " + labels
    check._viterbo(out, page, 1, 2)
    page.extract_text = lambda **kwargs: "Ditta/Società 2 di 2 " + labels + " Scadenza 12/12/2027"
    check._viterbo(out, page, 2, 2)
    assert [r["position"] for r in out.rows] == [(1,)]
    assert out.held == [((2,), "applicant_labels")]


def test_avellino_rejects_unanchored_or_ambiguous_rows(check):
    out = check.cells.Evidence()
    items = [(150, 72, "Synthetic"), (270, 72, "12345678903"), (350, 72, "Seat"),
             (460, 72, "III"), (630, 72, "10/10/2026")]
    check._avellino(out, _page(items), 7)
    check._avellino(out, _page(items[:3]+items[4:]), 8)
    assert [r["position"] for r in out.rows] == [(7, 1)]
    assert out.held == [((8, 1), "anchor")]
    with pytest.raises(ValueError, match="Ambiguous"):
        check._avellino(out, _page(items + [(650, 73, "11/12/2026")]), 9)


@pytest.mark.parametrize("source,stage", [("fermo-applicants", "header_sheet"), ("firenze-listed", "header_sheet"),
                                          ("sassari-combined", "registered_reader")])
def test_full_xlsx_reproduction_never_exposes_fields(check, source, stage):
    raw = book(source)
    cfg, = [s for s in json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
            if s["source_key"] == source]
    job = dict(config=cfg, authority_key=cfg["authority_key"], capture=dict(sha256=sha256(raw).hexdigest()),
               url="https://example.invalid/synthetic.xlsx")
    result = check.assess(job, raw, stage)
    assert result["pairs"] == 1 and result["held"] == 3 and result["inspection"] == "measured"
    assert "12345678903" not in json.dumps(result) and "Synthetic" not in json.dumps(result)


def test_fermo_empty_ordinals_and_formula_outside_contract_are_separate(check):
    def edit(sheet):
        sheet["A14"] = 5
        sheet["P11"] = "=1+1"
    result = check.workbook("fermo-applicants", book("fermo-applicants", edit))
    assert result.counts["ordinal_only"] == result.counts["outside_contract"] == 1
    assert len(result.seen) == 4 and len(result.rows) == 1
    assert ((1, 11), "outside_or_unresolved") in result.held


def test_perugia_rechecks_exact_document_and_entire_grid(check, monkeypatch):
    from white_list_archive.acquisition import late_november_pdf_preflight as prior
    raw = b"%PDF- synthetic"
    monkeypatch.setitem(prior.PINS, "perugia", [("applicant", sha256(raw).hexdigest(), len(raw))])
    data = dict(physical_widths={"7": 1300}, counts=dict(
        pages=187, population_header_clue_pages=187, tables=186, tableless_pages=1,
        multiple_table_pages=0, physical_rows=1300, physical_cells=9100, header_shape_rows=1,
        blank_rows=22, single_cell_rows=43, multicell_identifier_shape_rows=1064,
        unresolved_multicell_rows=170))
    monkeypatch.setattr(prior, "scan_pdf", lambda *args: data)
    check._perugia_profile(raw)
    with pytest.raises(ValueError):
        check._perugia_profile(raw.upper())
    data["counts"]["population_header_clue_pages"] = 186
    with pytest.raises(ValueError):
        check._perugia_profile(raw)


@pytest.mark.parametrize("source,stage", [("avellino-listed", "header_pdf"), ("perugia-listed", "header_pdf"),
                                          ("roma-applicants", "header_pdf"), ("udine-listed", "header_pdf"),
                                          ("trento-listed", "header_pdf"), ("viterbo-applicants", "header_pdf"),
                                          ("parma-operational", "record_contract")])
def test_image_only_page_never_supplies_literal_cells(check, source, stage):
    from PIL import Image
    stream = io.BytesIO()
    Image.new("RGB", (140, 200), "white").save(stream, format="PDF")
    raw = stream.getvalue()
    cfg, = [s for s in json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
            if s["source_key"] == source]
    job = dict(config=cfg, authority_key=cfg["authority_key"], capture=dict(sha256=sha256(raw).hexdigest()),
               url="https://example.invalid/synthetic.pdf")
    result = check.assess(job, raw, stage)
    assert result["inspection"] == "measured" and result["pairs"] == 0
    assert result["profile"]["image_pages"] == result["profile"]["pages_without_pairs"] == 1


@pytest.mark.parametrize("drift", [
    "none", "revision", "branch", "event", "job", "marker", "argument", "config",
    "writes", "promotions", "missing", "other", "held", "error", "length",
])
@pytest.mark.parametrize("align", [False, True])
def test_archive_cli_guards_and_separate_results(check, drift, align, monkeypatch, tmp_path, capsys):
    import paired_edition_alignment as pairs
    from white_list_archive.storage import evidence
    args = ["--alignment"] if align else []
    marker = "[compare-52418353699]" if align else "[review-52421045221]"
    event = tmp_path / "event.json"
    revision = "d" * 40
    event.write_text(json.dumps({"head_commit": {
        "id": revision if drift != "revision" else "0" * 40, "message": marker if drift != "marker" else "",
    }}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_SHA", revision)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push" if drift != "event" else "pull_request")
    monkeypatch.setenv("GITHUB_JOB", "review-914" if drift != "job" else "fiscal")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main" if drift != "branch" else "refs/heads/dev")
    config_calls = []

    def config():
        config_calls.append(1)
        if drift == "config":
            raise ValueError("never log")
        return object()

    def audit(store):
        print("never log")
        if drift == "error":
            raise ValueError("never log")
        if align:
            result = dict(state_revision=pairs.STATE, scope="paired_edition_alignment",
                          results={name: {"comparison": "unverified"} for name in pairs.PINS},
                          completed_reads=4, publications=0, approvals=0)
            if drift == "held":
                result["results"][next(iter(pairs.PINS))] = {}
            field = dict(writes="publications", promotions="approvals", other="state_revision",
                         missing="completed_reads")
        else:
            result = dict(run=52421045221, attempt=1, reproduced=13, verified=13, measured=13,
                          outcomes=[{"inspection": "measured"} for _ in range(13)], promotions=0, writes=0)
            if drift == "held":
                result["outcomes"][1] = {}
            field = dict(writes="writes", promotions="promotions", other="run", missing="verified")
        if drift in field:
            result[field[drift]] = 1
        if drift == "length":
            result["large"] = "never log" * 2000
        return result

    monkeypatch.setattr(evidence.StoreConfig, "from_env", config)
    monkeypatch.setattr(evidence, "client_for", lambda cfg: None)
    monkeypatch.setattr(evidence, "EvidenceStore", lambda client, cfg: object())
    monkeypatch.setattr(pairs if align else check, "run", audit)
    assert check.main(["--wrong"] if drift == "argument" else args) == int(drift != "none")
    assert bool(config_calls) == (drift not in {"revision", "branch", "event", "job", "marker", "argument"})
    out, err = capsys.readouterr()
    assert "never log" not in out + err
    if drift == "none":
        assert out.startswith("paired_edition_alignment " if align else "candidate_review_52421045221 ")


def test_requested_archives_run_without_changing_other_reviews():
    import re
    import subprocess
    workflow = Path(".github/workflows/national-fiscal-audit.yml").read_text()
    review, replay = workflow.split("  review-914:", 1)[1].split("  replay-916:", 1)
    replay = replay.split("  balance-922:", 1)[0]
    for part in (review, replay):
        assert "environment: evidence-archive" in part
        assert "github.event_name == 'push'" in part and "github.ref == 'refs/heads/main'" in part
        assert "fetch-depth: 0" in part and "persist-credentials: false" in part
    assert review.index("command -v pdftotext") < review.index("AWS_ACCESS_KEY_ID")
    assert replay.index("command -v antiword") < replay.index("AWS_ACCESS_KEY_ID")

    def calls(part, tags, fail="unused"):
        run = part.rsplit("        run: |", 1)[1]
        # Replace GitHub predicate values and the interpreter only. Exercise the
        # actual job routing under bash -e with a synthetic failing first check.
        pattern = r"\$\{\{ contains\(github.event.head_commit.message, '\[([\w-]+)\]'\) \}\}"
        shell = re.sub(pattern, lambda m: "true" if m[1] in tags else "false", run)
        assert "$" + "{{" not in shell
        for tag in tags:
            assert f"[{tag}]" in part.split("runs-on:", 1)[0]
        stub = 'python() { echo "$*"; [[ "$*" != *"$FAIL"* ]]; }\n'
        p = subprocess.run(["bash", "-e", "-c", stub + shell], capture_output=True, text=True, env={"FAIL": fail})
        return p.returncode, p.stdout.strip().splitlines()

    pair = "scripts/review_current_holds.py --alignment"
    holds = "scripts/review_current_holds.py"
    assert calls(review, {"review-914"}) == (0, ["scripts/review_quarantines_914.py"])
    assert calls(review, {"review-52385071265"}) == (0, ["scripts/review_candidate_receipts.py"])
    assert calls(review, {"compare-52418353699"}) == (0, [pair])
    assert calls(review, {"review-52421045221"}) == (0, [holds])
    assert calls(review, {"compare-52418353699", "review-52421045221"}, "--alignment") == (1, [pair, holds])
    assert calls(replay, {"word-52393971951"}) == (0, ["scripts/review_word_candidates.py"])
    assert calls(replay, {"chieti-word-history"}) == (0, ["scripts/recover_chieti_history.py"])
    assert calls(replay, {"chieti-bel"}) == (0, ["scripts/recover_chieti_history.py --bel"])
    assert calls(replay, {"recover-52385071265"}) == (0, ["scripts/recover_candidate_cells.py"])
    assert calls(replay, {"recover-grids-52385071265"}) == (0, ["scripts/recover_candidate_grids.py"])
    assert calls(replay, {"images-52385071265"}) == (0, ["scripts/image_candidate_evidence.py"])
    assert calls(replay, {"replay-916"}) == (0, ["scripts/replay_structural_candidates.py"])
    five = "scripts/review_five_candidates.py"
    links = "scripts/fiscal_notice_links.py"
    assert calls(review, {"five-52393971951"}) == (0, [five])
    assert calls(review, {"notice-links-52385071265"}) == (0, [links])
    for fail in (five, links):
        assert calls(review, {"five-52393971951", "notice-links-52385071265"}, fail) == (1, [five, links])
    population = "scripts/fiscal_pending_roles.py"
    recovery = "scripts/recover_current_holds.py"
    assert calls(review, {"retain-52421045221"}) == (0, [recovery])
    assert calls(review, {"population-links"}) == (0, [population])
    for fail in (population, recovery):
        assert calls(review, {"retain-52421045221", "population-links"}, fail) == (1, [population, recovery])
    probes = {
        "campobasso-applicant-history": "scripts/recover_campobasso_applicants.py",
        "campobasso-headers": "scripts/recover_campobasso_headers.py",
        "udine-grid": "scripts/fiscal_udine_grid.py",
        "pdf-dates": "scripts/fiscal_pdf_dates.py",
        "long-pdf-grids": "scripts/fiscal_long_pdf_grids.py",
        "brindisi-holds": "scripts/fiscal_brindisi_holds.py",
        "matera-scope": "scripts/fiscal_matera_scope.py",
        "seven-positions": "scripts/fiscal_seven_positions.py",
        "original-evidence": "scripts/fiscal_originals.py",
        "grosseto-grid": "scripts/fiscal_grosseto_grid.py",
        "dated-candidates": "scripts/fiscal_dated_candidates.py",
        "udine-terms": "scripts/fiscal_udine_terms.py",
        "parma-columns": "scripts/fiscal_parma_columns.py",
        "cuneo-roles": "scripts/fiscal_cuneo_roles.py",
        "prato-roles": "scripts/fiscal_prato_roles.py",
        "prato-reconciliation": "scripts/fiscal_prato_reconciliation.py",
        "parma-headings": "scripts/fiscal_parma_headings.py",
        "cuneo-continuations": "scripts/fiscal_cuneo_continuations.py",
        "grosseto-notes": "scripts/fiscal_grosseto_notes.py",
        "milano-recovery": "scripts/fiscal_milano_recovery.py",
        "seven-cells": "scripts/fiscal_seven_positions.py --cells",
        "quarantine-balance": "scripts/fiscal_quarantine_balance.py",
        "udine-overlap": "scripts/fiscal_udine_overlap.py",
        "roma-positions": "scripts/fiscal_roma_positions.py",
    }
    for tag, script in probes.items():
        assert calls(review, {tag}) == (0, [script])
        assert calls(review, set(probes), script) == (1, list(probes.values()))
    assert review.index("PyMuPDF==1.26.6") < review.index("AWS_ACCESS_KEY_ID")
    assert workflow.count("- 'scripts/recover_current_holds.py'") == 2
    for filename in (".github/workflows/reviewed-successors.yml", "scripts/operational_queues.py"):
        text = Path(filename).read_text()
        assert all("scripts/"+s+".py" in text for s in ("recover_current_holds", "fiscal_parma_population",
                                                         "fiscal_pending_roles"))
