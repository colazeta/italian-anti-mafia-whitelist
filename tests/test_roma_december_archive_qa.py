from hashlib import sha256
import json

from white_list_archive.acquisition import roma_december_archive_qa as qa


def _digest(obj):
    return sha256(obj).hexdigest()


def _fixtures():
    pages, pins = {}, []
    for role, noun in [("listed", "iscritte"), ("applicant", "richiedenti iscrizione")]:
        landing = f"https://example.test/{role}"
        attachment = f"https://example.test/{role}.pdf"
        html = (
            f'<a href="{attachment}">Elenco imprese {noun} aggiornato al 4 dicembre 2026</a>'
        ).encode()
        # Unclassified private source text must never appear in the report.
        pdf = f"synthetic SOURCE-VALUE-{role}".encode()
        pages.update({_digest(html): html, _digest(pdf): pdf})
        pins.append((role, (landing, _digest(html), len(html)),
                     (attachment, _digest(pdf), len(pdf))))
    return pages, pins


class _Store:
    def __init__(self, data):
        self.data = data

    def read_digest_verified(self, key):
        return self.data[key]


def test_title_candidate_date_requires_explicit_association_and_expected_role():
    fields = qa.FIELDS
    title = "Prefettura di Roma\nElenco imprese richiedenti iscrizione"
    expected = qa.printed_flags(title + "\nAggiornato al 04.12.2026", "", "applicant")
    assert expected == dict(zip(fields, (True, True, False, True, False), strict=True))
    assert qa.printed_flags(title + " al 4 dicembre 2026", "", "applicant")[fields[3]]
    assert qa.printed_flags(title, "valore data 04/12/2026", "applicant")[fields[4]]
    assert not qa.printed_flags(title + "\nRiga 1 04/12/2026", "", "applicant")[fields[3]]
    assert not qa.printed_flags(title + "\nAggiornato al 24/12/2026", "", "applicant")[fields[3]]
    assert not qa.printed_flags(title + "\nAggiornato al 04/12/20260", "", "applicant")[fields[3]]
    assert not qa.printed_flags(title + " al 04/12/2026", "", "listed")[fields[3]]
    assert not qa.printed_flags(
        title + " al 04/12/2026\nElenco imprese iscritte", "", "applicant"
    )[fields[3]]


def test_exact_role_associations_use_independent_landing_and_pdf_pins_and_approve_nothing():
    data, pins = _fixtures()
    report = qa.audit(_Store(data), pins, lambda _pdf, _: {"pdf_pages": 2})
    assert [r["population"] for r in report["results"]] == ["listed", "applicant"]
    assert all(r["matching_landing_role_verified"] for r in report["results"])
    assert all(r["explicit_candidate_date_label_matches"] == 1 for r in report["results"])
    assert report["review_only"]
    assert not any(report[k] for k in ("edition_reference_date_approved",
                                      "privacy_approved", "publication_approved"))
    assert "SOURCE-VALUE" not in json.dumps(report)


def test_same_size_wrong_bytes_and_read_failure_never_inherit_other_role():
    data, pins = _fixtures()
    data[pins[0][1][1]] = b"X" * pins[0][1][2]
    del data[pins[1][2][1]]
    report = qa.audit(_Store(data), pins, lambda _pdf, _: {"pdf_pages": 1})
    listed, applicant = report["results"]
    assert not listed["landing_readback_verified"]
    assert listed["landing_error_type"] == "ValueError"
    assert listed["attachment_readback_verified"]
    assert applicant["landing_readback_verified"]
    assert not applicant["attachment_readback_verified"]
    assert not any(r["matching_landing_role_verified"] for r in report["results"])


def test_source_pins_distinct_by_role_and_do_not_accept_earlier_date_as_candidate():
    assert len({sha for _, land, pdf in qa.PINS for _, sha, _ in (land, pdf)}) == 4
    assert qa.CANDIDATE_DATE == "2026-12-04"
    assert not qa.printed_flags("Elenco imprese iscritte al 14/09/2026", "", "listed")[
        "candidate_date_on_title_or_labeled_following_line_pages"
    ]


def test_job_uses_existing_protected_read_only_lane():
    from pathlib import Path

    yml = Path(".github/workflows/transform-reviewed-captures.yml").read_text()
    block = yml.split("name: Check archived Roma December field gates", 1)[1]
    block = block.split("      # Exact archived ODS only", 1)[0]
    assert "matrix.shard == 2 && !cancelled()" in block
    assert "github.event_name == 'push' || github.event_name == 'workflow_dispatch'" in block
    assert "timeout-minutes: 2" in block
    assert "available" not in block
    assert "run: python -m white_list_archive.acquisition.roma_december_field_qa --candidate-exceptions" in block


def _word(text, x, top):
    return {"text": text, "x0": x, "top": top}


def test_footer_slot_ignores_row_dates_rejects_duplicate_and_needs_companion_clock():
    pattern = qa.FOOTER_DATES[1]
    words = [_word("04/12/2026", 480, 200), _word("04/12/2026", 510, 560),
             _word("17:22:23", 545, 560)]
    assert qa._footer_point(words, (0, 0, 600, 600), pattern) == ((.85, 560/600), True)
    assert qa._footer_point(words[0:2], (0, 0, 600, 600), pattern)[1] is False
    assert qa._footer_point(words + [_word("04/12/2026", 590, 570)],
                            (0, 0, 600, 600), pattern) == (None, False)
    assert qa._footer_point(words[0:1], (0, 0, 600, 600), pattern) == (None, False)


def test_same_slot_checks_all_pages_in_both_roles_not_just_average():
    old, new = [(.8, .96), (.802, .961)], [(.803, .96)] * 3
    assert qa._same_footer_slot(old, new, 2, 3)
    assert not qa._same_footer_slot(old, new, 2, 4)
    assert not qa._same_footer_slot(old, [(.7, .96), (.9, .96), (.8, .96)], 2, 3)
    assert not qa._same_footer_slot(old, [(.8, .925)] * 3, 2, 3)


def test_baseline_and_candidate_are_exact_and_audit_exposes_no_layout_values():
    data, pins = _fixtures()
    baselines = {}
    for role, _, _ in pins:
        raw = f"synthetic BASELINE SECRET {role}".encode()
        digest = _digest(raw)
        data[digest] = raw
        baselines[role] = (digest, len(raw), 2, 3)
    del data[baselines["applicant"][0]]

    def census(raw, role, pattern):
        assert raw in data.values()
        return ({"pages": 2, "row_signature_starts": 3, "no_row_signature_pages": 0,
                 "nearby_clock_pages": 2, "single_footer_date_pages": 2}, [(.812345, .967891)] * 2)

    report = qa.audit_footer(_Store(data), pins, baselines, census)
    listed, applicant = report["results"]
    assert listed["same_footer_slot"] and listed["baseline_geometry_reproduced"]
    assert listed["both_have_sibling_footer_clock_on_all_pages"]
    assert applicant["september_error_type"] == "KeyError"
    assert applicant["december_readback_verified"]
    assert not applicant["same_footer_slot"]
    dumped = json.dumps(report)
    for value in ("SOURCE-VALUE", "SECRET", "0.812345", "0.967891"):
        assert value not in dumped
    assert report["review_only"] and not any(
        value for key, value in report.items() if key.endswith("_approved"))


def test_field_audit_counts_vocabulary_dates_and_identifier_shapes_without_values():
    from collections import Counter
    from white_list_archive.acquisition import roma_december_field_qa as fields

    words = [
        _word("PRIVATE NAME", 45, 80), _word("01234567890", 330, 80),
        _word("29/02/2026", 430, 80), _word("I", 660, 80),
        _word("AGGIORNAMENTO IN CORSO", 726, 80),
        _word("CONTINUATION CLUE", 45, 108), _word("01/12/2026", 430, 108),
        _word("OTHER NAME", 45, 150), _word("01234567890", 330, 150),
        _word("UNKNOWN NOTE", 726, 150), _word("Z", 660, 150),
    ]
    counts, occurrences = Counter(), Counter()
    fields.scan_page(words, "listed", counts, occurrences)
    assert counts["row_starts"] == 2
    assert counts["note_reviewed_update"] == counts["note_unclassified"] == 1
    assert counts["section_recognised"] == counts["section_nonempty_unrecognised"] == 1
    assert counts["identifier_eleven_shape"] == 2
    assert counts["name_date_alignment_without_start"] == 1
    assert sum(occurrences.values()) - len(occurrences) == 1
    assert "UNKNOWN NOTE" not in repr(counts)
    assert "01234567890" not in repr(counts)
    assert fields._day("29/02/2026") == "unparseable"
    assert fields._day("29/02/2024") == "calendar"


def test_field_gate_keeps_baseline_independent_and_redacts_a_failed_archive_read():
    from white_list_archive.acquisition import roma_december_field_qa as fields

    data, pins = _fixtures()
    baselines = {}
    markers = {}
    for role, _, (_, current_sha, _) in pins:
        raw = f"synthetic BASELINE PRIVATE {role}".encode()
        digest = _digest(raw)
        data[digest] = raw
        markers[raw] = (fields.BASELINE_PDFS[role][2:], fields.BASELINE_VOCABULARY[role])
        markers[data[current_sha]] = (fields.DECEMBER_GEOMETRY[role], (0, 0, 0))
        baselines[role] = (digest, len(raw), *fields.BASELINE_PDFS[role][2:])
    del data[pins[1][2][1]]

    def scanner(raw, role):
        (pages, rows), (updates, empty, bad) = markers[raw]
        return dict(pages=pages, row_starts=rows, note_reviewed_update=updates,
                    core_evidence_empty=empty, date_unparseable=bad, note_unclassified=0)

    report = fields.audit(_Store(data), pins=pins, baselines=baselines, scanner=scanner)
    listed, applicant = report["results"]
    assert listed["baseline_vocabulary_and_geometry_reproduced"] and listed["candidate_geometry_reproduced"]
    assert applicant["baseline_vocabulary_and_geometry_reproduced"]
    assert applicant["december_error_type"] == "KeyError"
    assert not applicant["candidate_geometry_reproduced"]
    assert not any(v for key, v in report.items() if key.endswith("_approved"))
    assert "PRIVATE" not in json.dumps(report)


def test_exception_classifier_does_not_infer_outcome_or_fuzzily_classify_headers():
    from white_list_archive.acquisition import roma_december_field_qa as fields

    assert fields._exception_category("NOTE") == "exact_header_word"
    assert fields._exception_category("NOTE: INTEGRAZIONE") == "unclassified"
    assert fields._exception_category("DINIEGO ANNULLATO") == "administrative_term_without_outcome_inference"
    assert fields._exception_category("RINNOVO IN CORSO") == "explicit_update_wording_clue"
    assert fields._exception_category("IN ISTRUTTORIA.") == "explicit_procedural_wording_clue"


def test_candidate_exception_audit_fails_closed_on_a_bad_pin():
    from white_list_archive.acquisition import roma_december_field_qa as fields

    data, pins = _fixtures()
    del data[pins[1][2][1]]
    report = fields.audit_candidate_exceptions(
        _Store(data), pins, lambda _raw, _: {"geometry_matches_prior_receipt": True})
    listed, applicant = report["results"]
    assert listed["candidate_readback_verified"]
    assert applicant["error_type"] == "KeyError"
    assert not applicant["candidate_readback_verified"]
    assert report["scope"] == fields.EXCEPTION_SCOPE
    assert not any(v for k, v in report.items() if k.endswith("_approved"))
    assert "SOURCE-VALUE" not in json.dumps(report)
