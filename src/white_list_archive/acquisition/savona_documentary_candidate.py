"""Review-only accounting for the exact Savona pair of 18 December.

This does not authenticate a receipt: the caller must obtain it from the
trusted protected job. It never writes a selection or authorizes distribution.
"""
from .savona_intake import DEC18, documentary_date
from ..publishing.presences import FIELDS, PARTIAL, _provenance, fingerprint

STEM = "savona-2026-12-18"
TRIAL_SHA = "626133ef2d1a5c2eb2d9846b40d8465e8edb3891e66e1aefd4d5e28b367b5741"
DAY = "2026-12-18"
LANDING = "https://prefettura.interno.gov.it/it/prefetture/savona/evidenza/white-list"


def _require(condition):
    if not condition:
        raise ValueError("Savona documentary candidate evidence mismatch")


def _counts(actual, expected):
    return (set(actual) >= set(expected)
            and all(type(actual[k]) is int and actual[k] == v for k, v in expected.items()))


def candidate(receipt, trial, selected):
    """Compare the two complete document populations to the currently selected pair.

    Source positions are not unique companies or current active registrations.
    Expired wording and applicants with unbound outcomes remain separate from
    company-level status. Even fully verified geometry needs a reuse decision.
    """
    try:
        _require(fingerprint(trial) == TRIAL_SHA)
        _require(PARTIAL[STEM] == (TRIAL_SHA, {"savona-listed": 135, "savona-applicants": 0}))
        _require(receipt["delivery"]["trial_sha256"] == TRIAL_SHA
                 and receipt["delivery"]["linked_pdf_update"] == DAY)
        pins = {
            role: dict(landing_url=LANDING, url="https://prefettura.interno.gov.it/sites/default/files/0/2026-12/" + filename,
                       sha256=digest, byte_size=size)
            for role, filename, digest, size in DEC18.sources
        }
        _require(documentary_date(receipt, pins) == DAY)
        _require(_counts(receipt, {"pages": 1, "expected": 1})
                 and set(receipt["links"]) == set(pins)
                 and _counts(receipt["links"], {"listed": 1, "applicant": 1}))
        physical = receipt["intake"]["physical"]
        _require(physical["state"] == "partial" and set(physical) ==
                 set(pins) | {"selective", "shared_identifiers", "state"}
                 and set(physical["selective"]) == set(pins))
        sources = {s["population_scope"]: s for s in trial["config"]["sources"]}
        _require(set(sources) == set(pins))
        expected_selected, totals = [], {}
        for role, n, matched in (("listed", 438, 437), ("applicant", 28, 28)):
            s = sources[role]
            key = s["source_key"]
            _require(s["sha256"] == pins[role]["sha256"] and s["expected_source_rows"] == n)
            p, q = physical[role], physical["selective"][role]
            pages, width = DEC18.profile[role][:2]
            _require(_counts(p, {"observations": n})
                     and _counts(p["counts"], dict(footers_outside_table=pages,
                         header_rows=pages, preheader_rows=pages, role_in_title_rows=pages,
                         physical_rows=n+2*pages, physical_cells=width*(n+2*pages))))
            a = p["pdfium_comparison"]
            _require(a["available"] is True and _counts(a, dict(rows=n, ordinal_matches=n,
                     all_cells_match=matched, name_matches=n, identifier_matches=matched)))
            if role == "listed":
                _require(_counts(a, {"outcome_matches": n})
                         and p["confirmed_wording"] == DEC18.outcomes
                         and _counts(p["confirmed_wording"], DEC18.outcomes)
                         and set(p["confirmed_wording"]) == set(DEC18.outcomes))
                _require(q["partition"] == {"candidate": 225, "identity": 20, "reader": 1, "status": 192}
                         and _counts(q["partition"], {"candidate": 225, "identity": 20, "reader": 1, "status": 192}))
            else:
                _require(q["partition"] == {"status": 28} and _counts(q["partition"], {"status": 28}))
            retained = PARTIAL[STEM][1][key]
            change = trial["changes"][key]
            _require(_counts(q, dict(total=n, corporate=retained, held=n-retained))
                     and q["records_sha256"] == change["records_sha256"]
                     and q["statuses"] == change["statuses"]
                     and sum(q["partition"].values()) == n)
            expected_selected.append(dict({k:s[k] for k in FIELDS[:-1]}, presences=retained,
                                          coverage="corporate_only", **_provenance(s)))
            totals[role] = dict(document_positions=n, already_selected=retained,
                                additional_document_positions=n-retained)
        _require(len(selected) == 2 and sorted(selected, key=lambda x:x["source_key"])
                 == sorted(expected_selected, key=lambda x:x["source_key"]))
        _require(all(type(s["presences"]) is int for s in selected))
    except (AttributeError, KeyError, TypeError, IndexError, ValueError):
        raise ValueError("Savona documentary candidate evidence mismatch") from None
    return dict(authority="savona", edition_date=DAY, trial_sha256=TRIAL_SHA,
                populations=totals, document_positions=466, already_selected=135,
                additional_document_positions=331,
                listed_document_wording=dict(positive=166, expired=204, renewal_in_progress=68),
                applicants_outcome_unbound=28, status="documentary_candidate",
                distribution=False, publication_approved=False, integral_approved=False)
