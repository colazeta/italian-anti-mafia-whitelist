import json
from hashlib import sha256

import pytest

from test_savona_intake import _pdf
from white_list_archive.acquisition import first_edition, savona_successor_probe as probe


def pin(monkeypatch, listed=None, applicant=None):
    footer = "Aggiornato al 23 dicembre 2026 Pagina 1 di 1"
    originals = {
        "listed": listed if listed is not None else _pdf("listed", footer=footer),
        "applicant": applicant if applicant is not None else _pdf("applicant", footer=footer),
    }
    monkeypatch.setattr(probe, "PINS", {role: (sha256(raw).hexdigest(), len(raw), width)
                        for (role, raw), width in zip(originals.items(), (10, 7), strict=True)})
    return originals


def test_new_profile_keeps_unverified_while_counting_actual_synthetic_geometry(monkeypatch):
    docs = pin(monkeypatch)
    result = first_edition.inspect({"authority_key": "savona"}, {}, None, {}, docs)
    assert result["state"] == "unverified" and result["at"] == "originals"
    candidate = result["successor_probe"]
    a, b = [candidate["profiles"][role] for role in ("listed", "applicant")]
    assert a["footer_candidate"] == b["footer_candidate"] == "2026-12-23"
    assert (a["document_positions"], b["document_positions"]) == (2, 1)
    assert a["dual_read"]["all_cells_match"] == 2 and b["dual_read"]["all_cells_match"] == 1
    assert a["eleven_digit_fields"] == 2 and a["extra_identifier_occurrences"] == 1
    assert a["wording"] == {"nulla_osta": 1, "rinnovo_scaduto": 1}
    assert all(candidate[k] is False for k in
               ("publication_approved", "integral_approved", "profile_approved", "distribution"))
    for private in ("PRIVATE", "12345678903", "private@email", "ABCDEF00", "Place", "Sector"):
        assert private not in json.dumps(candidate)


@pytest.mark.parametrize("change,stage", [
    ({"footer": "Aggiornato al 25 dicembre 2026 Pagina 1 di 1"}, "footer_date"),
    ({"footer": "Aggiornato al 22 dicembre 2026 Pagina 1 di 1"}, "footer_date_disagreement"),
    ({"footer": "Aggiornato al 23 dicembre 2026 Pagina 2 di 2"}, "footer_numbering"),
    ({"title": "Elenco imprese richiedenti"}, "population_title"),
    ({"authority": "Prefettura di Torino"}, "authority_readback"),
    ({"ordinal": "1"}, "row_geometry"),
])
def test_bad_structure_reports_only_stage_and_never_admits(monkeypatch, change, stage):
    args = {"footer": "Aggiornato al 23 dicembre 2026 Pagina 1 di 1", **change}
    docs = pin(monkeypatch, listed=_pdf("listed", **args))
    got = probe.candidate_profile(docs)
    assert got["failure_stages"] == {"pair" if stage == "footer_date_disagreement" else "listed": stage}
    assert "profiles" not in got and "unconfirmed_authority_physical_census" not in got
    assert all(got[k] is False for k in ("distribution", "publication_approved", "integral_approved", "profile_approved"))
    if stage == "authority_readback":
        assert not got["authority_checks"]["listed"]["conflict_excluded"]
    physical = first_edition.inspect({"authority_key": "savona"}, {}, None, {}, docs)
    assert physical == {"state": "unverified", "at": "originals", "successor_probe": got}



@pytest.mark.parametrize("clue", ["exact_authority_clue", "unavailable", "not_found", "conflicting_role_clue"])
def test_missing_text_authority_never_promotes_but_balances_physical_rows(monkeypatch, clue):
    docs = pin(monkeypatch)
    real = probe.sv._second_reading
    def no_positive(raw, page, boundary):
        got = real(raw, page, boundary)
        return dict(got, literal_authority=False, spaced_authority_clue=False)
    monkeypatch.setattr(probe.sv, "_second_reading", no_positive)
    monkeypatch.setattr(probe.sv.qa, "_savona_december_optical_authority", lambda *_: clue)
    got = probe.candidate_profile(docs)
    assert got["failure_stages"] == {"listed": "authority_readback", "applicant": "authority_readback"}
    assert "profiles" not in got
    assert all(got[k] is False for k in ("distribution", "publication_approved", "integral_approved", "profile_approved"))
    assert all(v["optical_clue"] == clue and v["conflict_excluded"] and not v["both_positive"]
               for v in got["authority_checks"].values())
    if clue == "conflicting_role_clue":
        assert "unconfirmed_authority_physical_census" not in got
    else:
        assert got["unconfirmed_authority_physical_census"]["listed"]["document_positions"] == 2
        assert got["unconfirmed_authority_physical_census"]["applicant"]["document_positions"] == 1
    assert all(value not in repr(got) for value in ("PRIVATE", "12345678903", "private@email"))


def test_failed_independent_reader_does_not_attempt_optical_or_rows(monkeypatch):
    docs = pin(monkeypatch)
    def fail(*args):
        raise ValueError("private source details")
    monkeypatch.setattr(probe.sv, "_second_reading", fail)
    monkeypatch.setattr(probe.sv.qa, "_savona_december_optical_authority", lambda *_: pytest.fail("must stop"))
    got = probe.candidate_profile(docs)
    assert not got["authority_checks"]["listed"]["pdfium_available"]
    assert "unconfirmed_authority_physical_census" not in got and "private source details" not in repr(got)

def test_both_roles_are_checked_and_exception_text_is_not_emitted(monkeypatch):
    docs = pin(monkeypatch)
    def fail(raw, role, width, stage):
        stage[0] = "authority_readback" if role == "listed" else "dual_reader"
        raise ValueError("PRIVATE SOURCE VALUE")
    monkeypatch.setattr(probe, "_discover", fail)
    got = probe.candidate_profile(docs)
    assert got["failure_stages"] == {"listed": "authority_readback", "applicant": "dual_reader"}
    assert "PRIVATE SOURCE VALUE" not in repr(got)


def test_unbound_bytes_never_reach_reader(monkeypatch):
    docs = pin(monkeypatch)
    def fail(*args):
        raise AssertionError("must not reach reader")
    monkeypatch.setattr(probe, "_discover", fail)
    for bad in ({}, {"listed": docs["listed"]}, dict(docs, applicant=docs["applicant"][:-1]+b"X")):
        assert probe.candidate_profile(bad) is None


@pytest.mark.parametrize("failed_profile", [False, True, "missing_positive"])
def test_successor_receipt_never_produces_a_trial_or_linked_edition(monkeypatch, failed_profile):
    from white_list_archive.acquisition import first_delivery
    docs = pin(monkeypatch, listed=_pdf("listed", authority="Prefettura di Torino") if failed_profile is True else None)
    if failed_profile == "missing_positive":
        real = probe.sv._second_reading
        monkeypatch.setattr(probe.sv, "_second_reading", lambda *args: dict(real(*args), literal_authority=False, spaced_authority_clue=False))
        monkeypatch.setattr(probe.sv.qa, "_savona_december_optical_authority", lambda *_: "exact_authority_clue")
    physical = first_edition.inspect({"authority_key": "savona"}, {}, None, {}, docs)
    base = "https://prefettura.interno.gov.it"
    bindings = [
        dict(authority_key="savona", population_scope=role, source_key="savona-"+role,
             sha256=spec[0], byte_size=spec[1], url=base+"/unreviewed-"+role+".pdf",
             landing_url=base+"/it/prefetture/savona/evidenza/white-list")
        for role, spec in probe.PINS.items()
    ]
    row = dict(authority="savona", status="distinct_labelled_pair", pages=1, expected=1,
               verified={role: [spec[0]] for role, spec in probe.PINS.items()},
               links=dict(listed=1, applicant=1), intake=dict(status="receipts_verified", physical=physical))
    action, packet = first_delivery.route(row, dict(authority_key="savona", capture_bindings=bindings),
                                          "a"*40, {"release_tag": "selected"}, {"sources": []})
    assert action["next_action"] == "repeat_physical_verification"
    assert packet["publication_approved"] is False
    assert "request" not in packet and "linked_pdf_update" not in action
    assert "trial_sha256" not in action
