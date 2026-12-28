"""Private cross-reader checks against a synthetic PDF, with no external service."""
from hashlib import sha256
import json

import pytest

from test_reviewed_publication_isolation import script
from test_rotating_coverage import _fixture, LEFT, RIGHT, PAGE, AT
from white_list_archive.acquisition import single_pdf_intake as review

census = script("coverage_census")


def _synthetic(header, rows=12):
    # A single page containing a ruled four-column table, built without
    # adding a PDF authoring dependency to the production reader.
    lines = ["0.5 w"]
    for x in range(10, 611, 150):
        lines.append(f"{x} 60 m {x} {60+20*(rows+1)} l S")
    for i in range(rows + 2):
        lines.append(f"10 {60+20*i} m 610 {60+20*i} l S")
    for i, row in enumerate([header] + [("PRIVATE", f"{i:011}", "01/12/2026", "Test")
                                         for i in range(rows)]):
        for j, field in enumerate(row):
            lines.append(f"BT /F1 9 Tf {15+j*150} {67+20*(rows-i)} Td ({field}) Tj ET")
    stream = "\n".join(lines)
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 640 500] /Contents 4 0 R "
               "/Resources << /Font << /F1 5 0 R >> >> >>",
               f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    data = "%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{i} 0 obj\n{obj}\nendobj\n"
    start = len(data)
    data += "xref\n0 6\n0000000000 65535 f \n"
    data += "".join(f"{i:010} 00000 n \n" for i in offsets)
    return (data + f"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF").encode()


@pytest.mark.parametrize("role,day", [("listed", "Data iscrizione"), ("applicant", "Data richiesta")])
@pytest.mark.parametrize("problem", [None, "opposite", "repeat", "sha", "receipt", "stale", "label",
                                     "mime", "missing", "small", "future"])
def test_scoped_documentary_review_never_completes_the_pair(monkeypatch, role, day, problem):
    url = LEFT if role == "listed" else RIGHT
    extra = f'<a href="{url}">Elenco imprese iscritte</a>' if problem == "label" else ""
    if role == "applicant" and extra:
        extra = f'<a href="{url}">Elenco dei richiedenti</a>'
    args, _ = _fixture(monkeypatch, listed="Elenco imprese iscritte" if role == "listed" else "Manuale",
                       applicant="Elenco dei richiedenti" if role == "applicant" else "Manuale", extra=extra)
    report = args[0]["robots"]["prova"]
    report.update(discovered_documents=[url], document_observations={
        url: dict(first_seen_at=AT, last_seen_at=AT, landing_page=PAGE)})
    if problem == "opposite":
        day = "Data richiesta" if role == "listed" else "Data iscrizione"
    raw = _synthetic(("Denominazione", "Codice fiscale", day, "Settore"), 9 if problem == "small" else 12)
    if problem == "repeat":
        raw = raw.replace(b"(00000000000)", b"(00000000001)")
    if problem == "future":
        raw = raw.replace(b"01/12/2026", b"31/12/2026")
    digest = sha256(raw).hexdigest()
    pin = (role, PAGE, url, digest, len(raw), AT)
    monkeypatch.setitem(review.PINS, "prova", pin)
    meta = report["resources"][url]
    meta.update(sha256=digest, archived_sha256=digest, byte_size=len(raw), content_type="application/pdf")
    meta["capture_history"][0].update(sha256=digest, byte_size=len(raw))
    verify = census.rotation._verify

    def read(store, entry):
        source, proof = verify(store, entry)
        if entry["url"] != url:
            return source, proof
        if problem == "receipt":
            proof["byte_size"] += 1
        return (raw + b"!" if problem == "sha" else raw), proof

    monkeypatch.setattr(census.rotation, "_verify", read)
    if problem == "mime":
        meta["capture_history"][0]["content_type"] = "application/octet-stream"
    if problem == "stale":
        report["document_observations"][url]["last_seen_at"] = "2026-12-01"
    if problem == "missing":
        report["discovered_documents"].clear()
    result = census.inspect(report, args[4]["robots"][0], None, {})
    assert result["status"] == "partial_or_multiple"
    assert not any(token in json.dumps(result) for token in ["PRIVATE", "00000000001", url, "capture_id"])
    item = result["single_pdf"]
    if problem in {"label", "sha", "receipt", "stale", "mime", "missing"}:
        assert item == {"status": "unverified"}
    elif problem in {"opposite", "small", "future"}:
        assert item["threshold_met"] is False and "candidate_keys" not in item
    else:
        assert item["status"] == "diagnostic_only"
        assert item["role"] == role and item["pages"] == item["verified_headers"] == 1
        assert item["aligned_rows"] == item["bound_rows"] == 12
        assert item["candidate_keys"] == (10 if problem == "repeat" else 12)
        assert item["held_bound_rows"] + item["candidate_keys"] == item["bound_rows"]


def test_changed_non_key_cell_and_repeated_key_hold_both_readings():
    from collections import Counter
    from types import SimpleNamespace

    header = ("Denominazione", "Sede legale", "Data iscrizione", "Settore")
    row = ("PRIVATE", "Town", "01/12/2026", "Test")
    rows = [header, row, row]
    geometry = [SimpleNamespace(cells=[(j, i, j + 1, i + 1) for j in range(4)]) for i in range(3)]

    def read(x, lower, right, upper, errors):
        return "change" if (upper, x) == (1, 3) else rows[3-upper][x]

    counts, occurrences, verified = Counter(), Counter(), set()
    review._table(rows, geometry, 4, 3, SimpleNamespace(get_text_bounded=read), "listed",
                  "2026-12-11", counts, occurrences, verified)
    assert counts == {"verified_headers": 1, "bound_rows": 2, "aligned_rows": 1}
    assert len(verified) == 1 and occurrences[verified.pop()] == 2



def test_strict_pinned_reader_rejects_an_independent_opposite_header():
    from collections import Counter
    from types import SimpleNamespace

    header = ("Denominazione", "Sede legale", "Data iscrizione", "Settore")
    rows = [header, ("SYNTHETIC", "Town", "01/12/2026", "Test"),
            ("OTHER", "Town", "02/12/2026", "Test")]
    geometry = [SimpleNamespace(cells=[(j, i, j + 1, i + 1) for j in range(4)]) for i in range(3)]
    def read(x, lower, right, upper, errors):
        return ("Denominazione", "Sede legale", "Data richiesta", "Settore")[x] if upper == 1 else rows[3-upper][x]

    counts, occurrences, verified = Counter(), Counter(), set()
    review._table(rows, geometry, 4, 3, SimpleNamespace(get_text_bounded=read), "listed",
                  "2026-12-18", counts, occurrences, verified, strict_headers=True)
    assert not counts and not occurrences and not verified


def test_strict_pinned_reader_exact_bytes_and_first_observation():
    raw = _synthetic(("Denominazione", "Codice fiscale", "Data iscrizione", "Settore"))
    args = ("listed", raw, sha256(raw).hexdigest(), len(raw), "2026-12-18T10:42:39+00:00")
    result = review.profile_pinned(*args, strict_headers=True)
    assert result["status"] == "diagnostic_only"
    assert result["candidate_keys"] == result["bound_rows"] == 12
    assert "PRIVATE" not in repr(result)
    with pytest.raises(ValueError):
        review.profile_pinned("listed", raw+b"!", args[2], args[3], args[4], strict_headers=True)
    earlier = review.profile_pinned(*args[:4], "2026-11-30T00:00:00+00:00", strict_headers=True)
    assert earlier["threshold_met"] is False and "candidate_keys" not in earlier


def test_treviso_exact_header_alias_is_not_global(monkeypatch):
    from white_list_archive.acquisition import paired_intake
    # Actual Treviso vocabulary is known; synthetic PDF verifies behaviour.
    raw = _synthetic(("Ragione/denominazione sociale", "Codice fiscale", "Data iscrizione", "Settore"))
    digest = sha256(raw).hexdigest()
    first = "2026-12-28T13:35:44.017242+00:00"
    baseline = review.profile_pinned("listed", raw, digest, len(raw), first, strict_headers=True)
    assert baseline["verified_headers"] == 0 and not baseline["threshold_met"]
    monkeypatch.setitem(paired_intake.PAIRS["treviso"], "listed", (digest, len(raw)))
    result = review.profile_treviso_listed(raw, digest, len(raw), first)
    assert result["status"] == "diagnostic_only"
    assert result["candidate_keys"] == result["aligned_rows"] == 12
    assert result["header_diagnostics"] == {"shape_header_rows": 1, "shape_exact_name_alias": 1,
                                             "table_verified": 1, "verified_exact_name_alias": 1}
    assert "PRIVATE" not in repr(result) and "00000000001" not in repr(result)
    with pytest.raises(ValueError):
        review.profile_treviso_listed(raw, digest, len(raw), "2026-12-29T13:35:44.017242+00:00")
    with pytest.raises(ValueError):
        review.profile_treviso_listed(raw, "0"*64, len(raw), first)


def test_treviso_header_diagnosis_is_fail_closed_and_never_outputs_cells(monkeypatch):
    from white_list_archive.acquisition import paired_intake
    # No listing date role, despite the exact known name alias.
    raw = _synthetic(("Ragione/denominazione sociale", "Codice fiscale", "Data richiesta", "Settore"))
    digest = sha256(raw).hexdigest()
    first = "2026-12-28T13:35:44.017242+00:00"
    monkeypatch.setitem(paired_intake.PAIRS["treviso"], "listed", (digest, len(raw)))
    result = review.profile_treviso_listed(raw, digest, len(raw), first)
    assert not result["threshold_met"] and result["bound_rows"] == 0
    assert result["header_diagnostics"] == {"shape_header_rows": 1, "shape_missing_listing_date": 1,
                                             "shape_opposite_role": 1, "shape_exact_name_alias": 1,
                                             "table_missing_candidate_header": 1}
    assert "PRIVATE" not in repr(result) and "00000000001" not in repr(result)


def test_treviso_alias_does_not_override_mismatching_independent_header():
    from collections import Counter
    from types import SimpleNamespace
    header = ("Ragione/denominazione sociale", "Codice fiscale", "Data iscrizione", "Settore")
    rows = [header, ("SYNTHETIC", "00000000001", "01/12/2026", "Test")]
    geometry = [SimpleNamespace(cells=[(j, i, j + 1, i + 1) for j in range(4)]) for i in range(2)]

    def read(x, lower, right, upper, errors):
        return ("Denominazione", "Codice fiscale", "Data richiesta", "Settore")[x] if upper == 2 else rows[1][x]

    counts, occurrences, verified, diagnostics = Counter(), Counter(), set(), Counter()
    review._table(rows, geometry, 4, 2, SimpleNamespace(get_text_bounded=read), "listed",
                  "2026-12-28", counts, occurrences, verified, strict_headers=True,
                  column_reader=review._treviso_columns, header_diagnostics=diagnostics)
    assert not counts and not occurrences and not verified
    assert diagnostics["table_independent_header_mismatch"] == 1
    assert "verified_exact_name_alias" not in diagnostics


def test_treviso_residual_diagnosis_reconciles_exact_repetition_without_promotion(monkeypatch):
    from white_list_archive.acquisition import paired_intake
    raw = _synthetic(("Ragione/denominazione sociale", "Codice fiscale", "Data iscrizione", "Settore"))
    raw = raw.replace(b"(00000000000)", b"(00000000001)")
    digest = sha256(raw).hexdigest()
    first = "2026-12-28T13:35:44.017242+00:00"
    monkeypatch.setitem(paired_intake.PAIRS["treviso"], "listed", (digest, len(raw)))
    result = review.profile_treviso_listed(raw, digest, len(raw), first)
    assert result["candidate_keys"] == 10 and result["held_bound_rows"] == 2
    assert result["residual_diagnostics"] == {"bound_exact_candidate_rows": 12,
                                              "repeated_exact_payload_groups": 1,
                                              "repeated_exact_payload_rows": 2}
    assert "PRIVATE" not in repr(result) and "00000000001" not in repr(result)


def test_treviso_unbound_rows_are_only_clues_after_independent_cell_agreement():
    from collections import Counter
    from types import SimpleNamespace
    rows = [("3",), ("Data iscrizione",), ("PRIVATE",), ("Different",)]
    geometry = [SimpleNamespace(cells=[(0, i, 1, i + 1)]) for i in range(len(rows))]
    def read(x, lower, right, upper, errors):
        return "Other" if upper == 1 else rows[4-upper][x]
    counts, occurrences, verified = Counter(), Counter(), set()
    header_diagnostics, residual_diagnostics = Counter(), Counter()
    review._table(rows, geometry, 1, 4, SimpleNamespace(get_text_bounded=read), "listed",
                  "2026-12-28", counts, occurrences, verified, strict_headers=True,
                  column_reader=review._treviso_columns, header_diagnostics=header_diagnostics,
                  residual_diagnostics=residual_diagnostics, exact_payloads={}, page_number=3)
    assert not counts and not occurrences and not verified
    assert header_diagnostics["table_missing_candidate_header"] == 1
    assert residual_diagnostics == {"unbound_clue_page_number": 1, "unbound_clue_known_labels": 1,
                                    "unbound_unresolved": 1, "unbound_unaligned": 1}
    assert "PRIVATE" not in repr(residual_diagnostics)


def test_treviso_alternative_evidence_is_unique_and_keeps_bad_fields_unknown():
    header = ("ragione/denominazione sociale", "codice fiscale", "indirizzo", "data iscrizione")
    cols = review._treviso_columns(header)
    ceiling = "2026-12-28"
    evidence = [
        review._treviso_bound_key_evidence(("synthetic a", "00000000001", "via prova", "01/12/2050"), cols, ceiling, "date_range"),
        review._treviso_bound_key_evidence(("synthetic b", "invalid", "via due", "01/12/2026"), cols, ceiling, "identifier_shape"),
        review._treviso_bound_key_evidence(("synthetic c", "00000000002", "via tre", "01/12/2026"), cols, ceiling, None),
    ]
    assert evidence[0][3] is None
    assert evidence[1][1] == ""
    result = review._treviso_alternative_summary(evidence, 3)
    assert result == {"date_unresolved_unique_documentary_key_clue": 1,
                      "identifier_unresolved_unique_documentary_key_clue": 1}
    assert "synthetic" not in repr(result) and "00000000001" not in repr(result)
    assert review._treviso_alternative_summary(evidence, 4) == {"incomplete_bound_comparison": 1}
    repeated = evidence + [evidence[0], evidence[1]]
    assert review._treviso_alternative_summary(repeated, 5) == {"date_unresolved_held": 2,
                                                              "identifier_unresolved_held": 2}


def test_treviso_whole_row_geometry_does_not_promote_a_calendar_clue():
    from collections import Counter
    from types import SimpleNamespace
    rows = [("28/12/2026", None)]
    geometry = [SimpleNamespace(cells=[None, (0, 0, 2, 1)], bbox=(0, 0, 2, 1))]
    def read(x, lower, right, upper, errors):
        return "28/12/2026"
    counts, occurrences, verified = Counter(), Counter(), set()
    header_diagnostics, residual_diagnostics, margin_diagnostics = Counter(), Counter(), Counter()
    review._table(rows, geometry, 2, 1, SimpleNamespace(get_text_bounded=read), "listed",
                  "2026-12-28", counts, occurrences, verified, strict_headers=True,
                  column_reader=review._treviso_columns, header_diagnostics=header_diagnostics,
                  residual_diagnostics=residual_diagnostics, exact_payloads={}, page_number=1,
                  margin_diagnostics=margin_diagnostics)
    assert not counts and not occurrences and not verified
    assert residual_diagnostics == {"unbound_unaligned": 1}
    assert margin_diagnostics == {"whole_row_aligned_middle": 1, "whole_row_clue_calendar_only": 1}
    assert "28/12/2026" not in repr(margin_diagnostics)
