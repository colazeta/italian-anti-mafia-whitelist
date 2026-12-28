import copy
import json
from pathlib import Path

import pytest

from white_list_archive.acquisition.savona_documentary_candidate import candidate, TRIAL_SHA
from white_list_archive.acquisition.savona_intake import DEC18
from white_list_archive.publishing.presences import FIELDS, _provenance

ROOT = Path(__file__).resolve().parents[1]



# The historical candidate was conditional on the old selected pair. It may
# be reproduced in a historical fixture, but must never promote the new pair.
@pytest.fixture(autouse=True)
def historical_selection(monkeypatch):
    from white_list_archive.acquisition import savona_documentary_candidate as module
    monkeypatch.setattr(module, "PARTIAL", {module.STEM: (TRIAL_SHA, {"savona-listed": 135, "savona-applicants": 0})})

def fixture():
    trial = json.loads((ROOT / "data/publication/archive_trials/savona-2026-12-18.json").read_text())
    receipt = dict(authority="savona", status="distinct_labelled_pair", pages=1, expected=1,
                   delivery=dict(trial_sha256=TRIAL_SHA, linked_pdf_update="2026-12-18"),
                   links=dict(listed=1, applicant=1), verified={}, intake=dict(
                       status="receipts_verified", physical=dict(state="partial", selective={}, shared_identifiers=0)))
    chosen = []
    for s in trial["config"]["sources"]:
        role = s["population_scope"]
        pages, width, n, *_ = DEC18.profile[role]
        listed = role == "listed"
        matched = n-1 if listed else n
        retained = 135 if listed else 0
        receipt["verified"][role] = [s["sha256"]]
        p = dict(observations=n, counts=dict(footers_outside_table=pages, header_rows=pages,
                 preheader_rows=pages, role_in_title_rows=pages, physical_rows=n+2*pages,
                 physical_cells=width*(n+2*pages)), first_title_matches=True,
                 footer_update_date="2026-12-18", pdfium=dict(available=True, other_authority_clue=False),
                 text=dict(other_authority_clue=False), pdfium_comparison=dict(available=True,
                 rows=n, ordinal_matches=n, all_cells_match=matched, name_matches=n, identifier_matches=matched))
        if listed:
            p.update(confirmed_wording=DEC18.outcomes.copy())
            p["pdfium_comparison"]["outcome_matches"] = n
        receipt["intake"]["physical"][role] = p
        c = trial["changes"][s["source_key"]]
        receipt["intake"]["physical"]["selective"][role] = dict(total=n, corporate=retained, held=n-retained,
                partition=dict(candidate=225, identity=20, reader=1, status=192) if listed else dict(status=28),
                records_sha256=c["records_sha256"], statuses=copy.deepcopy(c["statuses"]))
        chosen.append(dict({k:s[k] for k in FIELDS[:-1]}, presences=retained, coverage="corporate_only", **_provenance(s)))
    return receipt, trial, chosen


def test_replacement_is_not_addition_or_approval():
    r,t,s = fixture()
    original = copy.deepcopy((r,t,s))
    result = candidate(r,t,s)
    assert (r,t,s) == original
    assert result["document_positions"] == 466
    assert result["already_selected"] == 135
    assert result["additional_document_positions"] == 331
    assert result["populations"] == dict(listed=dict(document_positions=438, already_selected=135,
        additional_document_positions=303), applicant=dict(document_positions=28, already_selected=0,
        additional_document_positions=28))
    assert result["listed_document_wording"] == dict(positive=166, expired=204, renewal_in_progress=68)
    assert result["applicants_outcome_unbound"] == 28
    assert not result["distribution"] and not result["publication_approved"] and not result["integral_approved"]


@pytest.mark.parametrize("mutate", [
    lambda r,t,s: r["verified"].update(applicant=["a"*64]),
    lambda r,t,s: r["links"].update(applicant=True),
    lambda r,t,s: r["intake"]["physical"]["applicant"]["pdfium_comparison"].update(ordinal_matches=27),
    lambda r,t,s: r["intake"]["physical"]["listed"]["pdfium_comparison"].update(outcome_matches=437),
    lambda r,t,s: r["intake"]["physical"]["listed"]["pdfium_comparison"].update(all_cells_match=438),
    lambda r,t,s: r["intake"]["physical"]["listed"]["confirmed_wording"].update(nulla_osta_scaduto=127),
    lambda r,t,s: r["intake"]["physical"]["applicant"].update(footer_update_date="2026-12-17"),
    lambda r,t,s: r["intake"]["physical"]["listed"]["counts"].update(physical_rows=657),
    lambda r,t,s: r["intake"]["physical"]["selective"]["listed"]["partition"].update(reader=True),
    lambda r,t,s: r["intake"]["physical"]["selective"]["listed"].update(records_sha256="b"*64),
    lambda r,t,s: t["trial"].update(expansion_authorities=["other"]),
    lambda r,t,s: s[0].update(presences=438),
    lambda r,t,s: s[0].update(sha256="c"*64),
    lambda r,t,s: s.pop(),
    lambda r,t,s: s.append(copy.deepcopy(s[0])),
])
def test_changed_inputs_fail_closed(mutate):
    r,t,s = fixture()
    mutate(r,t,s)
    with pytest.raises(ValueError, match="evidence mismatch"):
        candidate(r,t,s)
