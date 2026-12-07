from types import SimpleNamespace

from white_list_archive.acquisition.caserta_heading_context import APPLICANT, audit, heading_context


def test_a_candidate_date_is_not_itself_edition_evidence():
    result = heading_context("Elenco richiedenti 07.12.2026")
    assert result["candidate_date_occurrences"] == 1
    assert result["mentions_applicant_role"]
    assert not result["candidate_date_labelled_as_edition"]
    assert not result["mentions_authority"]


def test_other_date_does_not_match_and_conflicting_headings_do_not_count():
    result = heading_context("Anteriore al 19/11/2026")
    assert result["other_date_occurrences"] == 1
    assert result["candidate_date_occurrences"] == 0
    assert heading_context("Aggiornato al 7 dicembre 2026")["candidate_date_labelled_as_edition"]
    assert not heading_context("Aggiornato al 7 dicembre 2026 e 4/12/2026")["candidate_date_labelled_as_edition"]
    assert heading_context("Nessuna data qui") is None


def test_exact_production_pin_is_still_checked_before_scan():
    calls = []

    def store_read(digest):
        calls.append(digest)
        return b"not original"

    result = audit(SimpleNamespace(read_digest_verified=store_read),
                   scanner=lambda _: (_ for _ in ()).throw(AssertionError()))
    assert calls == [APPLICANT[2]]
    assert not result["attachment_readback_verified"]
    assert not result["public_release_eligible"] and result["public_promotions"] == 0
