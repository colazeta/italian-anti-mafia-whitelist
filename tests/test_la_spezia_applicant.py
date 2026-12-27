from hashlib import sha256

import pytest

from white_list_archive.acquisition.la_spezia_applicant import inspect_applicant
from white_list_archive.acquisition.la_spezia_archive_preflight import _HEADER_CONTRACTS

HEADER = "<tr>" + "".join("<th>" + x + "</th>" for x in _HEADER_CONTRACTS["applicant"]) + "</tr>"
ROW = "<tr><td>Example</td><td>Town</td><td></td><td></td><td>activity</td><td>01/12/2026</td><td></td></tr>"


def source(rows=ROW):
    return ("<!doctype html><html><body><h1>imprese hanno richiesto iscrizione</h1><table>"
            + HEADER + rows + "</table></body></html>").encode()


def inspect(raw, **overrides):
    args = dict(digest=sha256(raw).hexdigest(), size=len(raw), observed="2026-12-21")
    args.update(overrides)
    return inspect_applicant(raw, **args)


def test_one_count_no_values_or_approvals():
    r = inspect(source())
    assert r == dict(physical_rows=2, header_rows=1, unique_dated_documentary_candidates=1,
                     held_invalid=0, held_duplicate=0, distribution=False,
                     edition_approved=False, status_approved=False, privacy_approved=False)
    assert "Example" not in repr(r)


@pytest.mark.parametrize("rows,invalid,duplicate", [
    (ROW + ROW, 0, 1),
    (ROW + ROW.replace("01/12/2026", "31/12/2026"), 1, 0),
    (ROW + ROW.replace("Town", ""), 1, 0),
    (ROW + ROW.replace("01/12/2026", "31/02/2026"), 1, 0),
])
def test_hold_duplicate_and_unverified(rows, invalid, duplicate):
    r = inspect(source(rows))
    assert r["unique_dated_documentary_candidates"] == 1
    assert (r["held_invalid"], r["held_duplicate"]) == (invalid, duplicate)
    assert r["physical_rows"] == 1 + 1 + invalid + duplicate


@pytest.mark.parametrize("raw", [
    source(ROW.replace("<td>Example", '<td colspan="2">Example')),
    source(ROW.replace("<td>Example", "<td hidden>Example")),
    source(ROW.replace("<td>Example", "<td style='display:none'>Example")),
    source(ROW.replace("<td>Town</td>", "")),
    source().replace(b"imprese hanno richiesto iscrizione", b"elenco imprese iscritte"),
    source().replace(b"ragione sociale", b"nome"),
])
def test_unsupported_layout_refused(raw):
    with pytest.raises(ValueError):
        inspect(raw)


@pytest.mark.parametrize("overrides", [
    {"digest": "0"*64}, {"size": 1}, {"observed": "20261221"},
])
def test_unbound_input_refused(overrides):
    with pytest.raises(ValueError):
        inspect(source(), **overrides)


def test_protected_drift_summary_uses_exact_bound_bytes_without_promotion():
    from white_list_archive.acquisition.intake_evidence import _table_review
    raw = source()
    captured = "2026-12-21T21:57:10.348576Z"
    state = {"sha256": sha256(raw).hexdigest(), "byte_size": len(raw), "captured_at": captured, "http_status": 200}
    base = _table_review(raw, "applicant", captured, 2)
    assert "independent_applicant_review" not in base
    bound = _table_review(raw, "applicant", captured, 2, verified_capture=state)
    assert bound["status"] == "diagnostic_only" and not bound["edition_approved"]
    assert bound["independent_applicant_review"]["unique_dated_documentary_candidates"] == 1
    assert not bound["independent_applicant_review"]["distribution"]
    for bad in (dict(state, sha256="0"*64), dict(state, captured_at="2026-12-20T00:00:00Z"),
                dict(state, http_status=403), dict(state, byte_size=len(raw)+1)):
        held = _table_review(raw, "applicant", captured, 2, verified_capture=bad)
        assert held["independent_applicant_review"] == {"status": "unverified", "distribution": False}
        assert held["status"] == "diagnostic_only"
        assert not held["edition_approved"]
