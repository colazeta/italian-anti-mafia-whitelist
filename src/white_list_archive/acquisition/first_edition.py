"""Read both originals together. A physical review never assigns a date or approves publication."""
from __future__ import annotations

from collections import Counter
from threading import Lock
from datetime import date
from hashlib import sha256
import re
from importlib import import_module

from . import rotating_coverage as rotation
from . import paired_intake

READERS = {**dict.fromkeys(paired_intake.PAIRS, "paired"),
           "la-spezia": "la_spezia", "oristano": "oristano", "reggio-calabria": "reggio", "rovigo": "rovigo",
           "savona": "savona", "venezia": "venezia", "vicenza": "vicenza"}
ROLES = ("listed", "applicant")

# The census profiles different authorities in parallel. PDFium requires
# serial access, including the independent reading inside the private trial.
_PDFIUM = Lock()

# Links to the December originals in the successful check on 13 December.
ORISTANO_PAGES = {
    "listed": ("iscritte", "6f97ac3621597bc9de8b8bdf9b02d3d4c4348866ac3cda91ae2b5d8101e5ccf2", 77869),
    "applicant": ("richiedenti-iscrizione", "475a24ae10e78c3d76f7436ea50655ebd576ea03e7175d3f38b1bbc6cdd822c9", 78079),
}

# The programmes all return different data structures. Project only named totals
# and document signals. Never copy a reader-provided dictionary or arbitrary label.
SCALARS = """
trial_records trial_unknown_status trial_reconciled trial_context_confirmed trial_context_unresolved
trial_context_activity trial_context_institution trial_context_column trial_context_numeric
trial_context_repeated trial_context_caption trial_context_heading trial_context_notice
trial_context_company trial_context_section_word trial_context_legal trial_context_single_word
trial_context_empty trial_context_date trial_context_merged trial_peer_holds trial_identity_holds trial_date_holds trial_corporate_rows
residual_rows exact_overlap unheaded_tables missing_section_tables
pages observations physical_rows header_rows blank_rows number_only_rows complete_ordinals
physical_profile_verified candidate_digest_verified primary_after_dec02 expiry_before_listing
candidates nonempty_accounted repeated_pair_occurrences repeated_display_occurrences
literal_pairs_in_multiple_sections identifier_shapes_with_multiple_names
names_with_multiple_identifier_shapes peer_exact_pair_hits
docbook_missing docbook_timeout docbook_conversion docbook_bounds docbook_declaration
docbook_xml docbook_shape docbook_reconciliation docbook_io
docbook_unresolved native_unresolved same_geometry exact_rows_same_position intersection_rows
header_within_capture pagination_matches grid_reconciled first_title_matches
xml_reconciled empty_worksheets effective_cells formula_cells error_cells declared_rows
declared_columns encoded_row_elements encoded_cell_elements explicit_tail_rows_format_only
row_partition_reconciled duplicate_identifier_occurrences distinct_caption_date_candidates hidden_rows caption_role_conflicts
"""
GROUPS = {
    "section_memberships": "I II III IV V VI VII VIII IX X",
    "dated_intersection": """native_eligible_rows docbook_eligible_rows native_unique_keys
        docbook_unique_keys native_duplicate_rows docbook_duplicate_rows conflicting_keys common_dated_keys
        shared_variants divergent_variants one_reader_variants same_position_date_disagreements""",
    "rovigo_listing_review": """header_verified aligned_rows threshold_met candidate_keys
        held_native held_docbook""",
    "rovigo_ordered_review": """shared_candidates contiguous order_verified prefix_matches
        suffix_matches ambiguous_gap aligned_rows threshold_met candidate_keys held_native held_docbook""",
    "latina_application_review": "threshold_met candidate_keys held_or_repeated_keys",
    "flat_applicant_text": """native_candidates eligible_rows unique_anchors literal_rows overlaps
        all_text_in_order""",
    "grid": """pages tables tableless_pages multiple_table_pages authority_margin_pages population_margin_pages
        labelled_margin_dates other_margin_dates distinct_labelled_dates physical_rows physical_cells blank_rows header_shape_rows
        single_cell_rows multicell_identifier_shape_rows unresolved_multicell_rows
        residual_page_number_clue residual_column_or_status_label_clue residual_population_title_clue
        residual_calendar_shape_clue residual_unclassified residual_position_only
        residual_position_leading residual_position_trailing residual_position_interior""" + " " + " ".join(
        prefix + "_" + key for prefix in ("above", "below", "table_header")
        for key in ("unavailable", "role_clue", "role_conflict", "expected_long_edition_wording",
                    "expected_short_edition_wording", "expected_unlabelled",
                    "expected_administrative_or_publication", "other_edition_wording",
                    "other_unlabelled_or_administrative", "unparsed_date_shapes")),
    "confirmed_wording": "nulla_osta rinnovo nulla_osta_scaduto rinnovo_scaduto in_fase_di_rinnovo",
    "counts": """nonempty formula_cells repeated_cells headerless_sheets unresolved no_layout leading_context
        direct_candidates peer_candidates header_rows section_headings section_conflicts no_section_evidence
        leading_role_matched leading_role_conflict cross_role_status complex_candidate_rows
        identifier_unresolved multiple_identifier_tokens personal_shape numeric_shape
        role_in_title_rows physical_rows physical_cells footers_outside_table preheader_rows
        title_pages opposite_title_pages matching_page_numbers conflicting_page_numbers
        conflicting_header_pages other_margin_dates invalid_header_dates grid_pages provisional_pages
        empty_grid_rows outside_grid_identifiers column_headers identifier_words observed_rows
        reconciled_rows unresolved_rows distinct_identifiers invalid_cell_dates unexpected_date_rows
        grid_tables continuation_seed_blocked continuation_disagreement_rows protocol_like_date_rows
        exact_repetitions repeated_other_activity_rows repeated_changed_name_rows
        headerless_grid_rows inherited_header_rows inherited_reconciled_rows geometry_mismatch_rows
        continuation_blocked_rows failed_header failed_structure failed_identifier failed_name failed_dates
        failed_overlap invalid_date_field_rows incidental_date_rows labelled_date_rows start_after_header
        expiry_after_header merged_cell_rows numeric_check_failures missing_or_malformed_identifier_rows
        headers_with_listing headers_with_application headers_with_expiry headers_with_status
        headers_with_note unclassified_merged missing_identity_context
        both_tokens_have_distinct_explicit_cf_and_vat_labels identity_layouts labelled_peer_sheets
        dates_after_header inverted_dates repeated_identifier_rows""",
    "worksheet_review": """held_second_sheet held_headerless held_before_candidates held_after_candidates
        held_between_candidates held_no_candidates held_merged_only held_section_label held_note_label
        held_header_terms held_identifier_token held_role_title held_matches_context held_date peer_unmatched
        peer_absent_identifier peer_same_id_and_name_separately peer_same_id peer_same_name peer_format_only
        peer_new_pair peer_single_shape peer_multiple_tokens peer_has_ordinal peer_has_date peer_has_section
        peer_distinct_unmatched_pairs repeats_same_section repeats_across_sections repeats_section_unknown
        repeated_pairs_with_differing_dates repeated_pairs_with_differing_status peer_exact_same_dates
        peer_for_review_agreed_calendar peer_for_review_calendar_conflict
        peer_for_review_calendar_unconfirmed""",
    "status_counts": "listed pending renewal_update_in_progress other_or_unknown",
    "native": """physical_rows physical_cells unresolved_rows candidate_rows outside_paragraphs
        outside_identifier_paragraphs outside_tabular_paragraphs authority_cue role_cue explicit_empty_cue
        header_rows header_cells header_unmapped header_name header_identifier header_address
        header_sector header_status header_number header_listing_date header_application_date header_expiry_date
        residual_before residual_inside residual_after residual_single residual_number_only residual_section
        residual_identifier residual_name residual_date residual_header residual_width_change
        residual_filled_identity residual_missing_identity residual_structural residual_other
        residual_dec07 residual_dec11 residual_update_labels residual_date_fields residual_trailing_next_number
        header_footer_date_fields
        outside_dates outside_invalid_dates outside_date_short outside_update_labels outside_place_date
        outside_date_fields outside_dec07 outside_dec11 header_footer_paragraphs header_footer_dates
        header_footer_update_labels header_footer_dec07 header_footer_dec11 header_footer_unresolved
        date_conflict""",
    "review": """extra_identifier_occurrences repeated_different_names repeated_different_outcomes
        corporate_form_clue corporate_name_hold contact_clue other_field_code_clue identifier_code_clue
        expiry_date_unresolved calendar_cells_without_role unclassified_numeric unclassified_line_break
        invalid_eleven_digit_check inverted_first_period expiry_on_or_after_footer""",
    "text": "literal_authority other_authority_clue spaced_authority_clue territory_clue",
    "pdfium": "available literal_authority other_authority_clue spaced_authority_clue territory_clue",
    "pdfium_comparison": """available rows absent_boxes all_cells_match ordinal_matches
        name_matches identifier_matches outcome_matches identifier_spacing_only
        identifier_missing_extraction identifier_text_difference
        glyph_grid_only glyph_bounded_only glyph_ambiguous glyph_unavailable grid_checksum_valid
        bounded_checksum_valid same_character_inventory one_reader_contains_other""",
    "vicenza_review": """unbound_empty unbound_numeric unbound_sequence unbound_alpha_pair unbound_calendar
        unbound_other unbound_identifier unbound_activity_hint unbound_address_hint unbound_number_hint
        unbound_date_hint unbound_status_hint unbound_protocol_hint unbound_tax_hint unbound_other_hint
        secondary_office_columns listing_date_columns expiry_date_columns missing_dates invalid_dates
        inverted_dates title_role_matches
        title_update_labels title_date_conflicts""",
    "header_review": """headers exact_repeats conflicting_repeats name identifier identifier_hint address
        application_date sector ordinal status unknown_columns unlabelled_populated_columns""",
    "applicant_review": """no_identifier_column empty_identifier_cell rows_with_name rows_with_address
        rows_with_application_date rows_with_unbound_date rows_with_identifier_shape unknown_columns_with_values
        unsafe_rows dated_candidates address_candidates unresolved_without_identifier repeated_candidate_rows""",
    "single_review": """before_header after_header between_headers trailing merged name identifier address
        date sector status ordinal unknown title_hint section_hint number_only identifier_shape""",
    "row_partition": "application_without_identifier_candidate record_candidate header blank caption_candidate unresolved_single unresolved_multi",
    "field_counts": "missing_or_ambiguous_name missing_identifier multiple_identifiers conflicting_headers",
    "date_page_counts": "dec02_with_pagination " + " ".join(
        prefix+"_"+key for prefix in ("above","below","table_header")
        for key in ("dec02","dec02_update_label","dec02_population_title","conflicting_title_or_update")),
}


GROUPS["docbook"] = GROUPS["native"]


def _restricted(data, names):
    if not isinstance(data, dict):
        raise ValueError("Invalid metric container")
    selected = {}
    for key in names.split():
        if key in data:
            value = data[key]
            if type(value) not in (int, bool) or not 0 <= value <= 2_000_000:
                raise ValueError("Unrecognised count")
            selected[key] = value
    return selected


def _pages(reader, robot, report, store, proofs):
    result = {}
    for role, (suffix, digest, size) in ORISTANO_PAGES.items():
        url = ("https://prefettura.interno.gov.it/it/prefetture/oristano/"
               "white-list-elenco-imprese-" + suffix)
        try:
            checked = report["checked_at"]
            start = rotation.transform._capture_timestamp_utc(checked)
            if (start is None or report.get("last_successful_check_at") != checked
                    or report.get("status") not in ("baseline", "changed", "unchanged")
                    or url not in robot["landing_pages"]):
                raise ValueError("No current successful check")
            entry = rotation._entry(report, url, "landing", start)
            if not entry:
                raise ValueError("No bound landing receipt")
            current_digest, current_size = entry["state"]["sha256"], entry["state"]["byte_size"]
            raw, proof = rotation._verify(store, entry)
            if (len(raw) != current_size or sha256(raw).hexdigest() != current_digest
                    or proof.get("sha256") != current_digest):
                raise ValueError("Landing readback mismatch")
            # Wrapper bytes may change. The reader still requires the exact
            # pinned ODS link and independently checks the role/date notices.
            result[role] = _restricted(reader.inspect_landing(raw, role),
                "exact_attachment_links unbound_labels exact_label_date_matches notice_date_matches "
                "conflicting_or_inconclusive_dates dec09_anchor_corroborated dec09_notice_and_anchor_agree")
            result[role]["pinned_landing_matches"] = (current_digest, current_size) == (digest, size)
            if result[role].get("dec09_notice_and_anchor_agree") is not True:
                result[role]["unverified"] = True
            proofs["role_page_"+role] = proof
        except Exception:
            result[role] = {"unverified": True}
    return result


def _population(item):
    if "failure" in item:
        failure = {"unverified": True}
        if item.get("failure") == "bounded_read_failed" and "geometry" in item:
            failure["geometry"] = _restricted(item["geometry"], """
                xml_sheets encoded_row_elements encoded_cell_elements greatest_encoded_row
                greatest_encoded_column greatest_payload_marker_row greatest_payload_marker_column
                explicit_tail_rows_format_only out_of_policy_cell_elements cell_row_coordinate_conflicts
                cells_outside_row""")
        return failure
    result = _restricted(item, SCALARS)
    if result.get("trial_reconciled") is True:
        digest = item.get("trial_records_sha256")
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Missing complete trial fingerprint")
        result["trial_records_sha256"] = digest
    for group, fields in GROUPS.items():
        if group in item:
            subset = _restricted(item[group], fields)
            if subset:
                result[group] = subset
                if group in ("native", "docbook"):
                    labels = item[group].get("labelled_document_dates", [])
                    if type(labels) is not list or len(labels) > 3:
                        raise ValueError("Invalid date count")
                    subset["labelled_document_dates"] = [date.fromisoformat(d).isoformat() for d in labels]
    for name in ("header_date", "caption_date_candidate", "footer_update_date"):
        if item.get(name):
            result[name] = date.fromisoformat(item[name]).isoformat()
    if not result:
        raise ValueError("Missing physical review")
    return result


def inspect(robot, report, store, proofs, originals):
    if robot["authority_key"] in {"venezia", "savona"}:
        with _PDFIUM:
            return _inspect(robot, report, store, proofs, originals)
    return _inspect(robot, report, store, proofs, originals)


def _inspect(robot, report, store, proofs, originals):
    key = robot["authority_key"]
    if key not in READERS:
        return {"state": "no_reader"}
    try:
        if set(originals) != set(ROLES):
            raise ValueError("Incomplete pair")
        reader = import_module("."+READERS[key]+"_intake", __package__)
        seen = (reader.inspect_pair(originals, key) if key in paired_intake.PAIRS
                else reader.inspect_pair(originals))
        if seen.get("status") == "unverified":
            stage = seen.get("stage")
            if stage in {"originals","listed_document","listed_reconciliation","applicant_document","applicant_reconciliation"}:
                if key == "savona" and stage == "originals":
                    # Discover a profile only for the exact newly archived pair. It
                    # remains unverified for every delivery/selection gate.
                    from .savona_successor_probe import candidate_profile
                    candidate = candidate_profile(originals)
                    if candidate is not None:
                        return {"state": "unverified", "at": stage, "successor_probe": candidate}
                return {"state": "unverified", "at": stage}
            raise ValueError("Unverified")
        result = {role: _population(seen[role]) for role in ROLES}
        result.update(_restricted(seen, "same_header_date shared_identifiers cross_population_literal_pairs "
                                  "cross_role_identifier_overlap one_common_caption_date pair_reconciled"))
        if key == "oristano":
            result["pages"] = _pages(reader, robot, report, store, proofs)
        partial = any(result[role].get(flag) for role in ROLES
                      for flag in ("unverified", "native_unresolved", "docbook_unresolved"))
        partial |= any(page.get("unverified", False) for page in result.get("pages", {}).values())
        if key == "la-spezia":
            partial |= any(result[role].get("residual_rows") != 0 for role in ROLES)
        if key in {"teramo", "treviso"}:
            for role in ROLES:
                grid = result[role]["grid"]
                partial |= bool(grid.get("tableless_pages") or grid.get("unresolved_multicell_rows")
                                or grid.get("single_cell_rows") or not grid.get("multicell_identifier_shape_rows"))
        if key in {"rovigo", "latina"}:
            for role in ROLES:
                item = result[role]
                native = item.get("native", {})
                converted = item.get("docbook", {})
                partial |= (item.get("same_geometry") is not True
                            or not native.get("physical_rows")
                            or native.get("physical_rows") != item.get("exact_rows_same_position")
                            or native.get("candidate_rows") != converted.get("candidate_rows")
                            or native.get("unresolved_rows") != converted.get("unresolved_rows"))
        if key == "savona":
            for role in ROLES:
                comparison = result[role].get("pdfium_comparison", {})
                partial |= (comparison.get("available") is not True
                            or comparison.get("rows") != result[role].get("observations")
                            or comparison.get("all_cells_match") != comparison.get("rows")
                            or not comparison.get("rows"))
        if key in {"oristano", "savona", "venezia"}:
            try:
                day = result["listed"].get("footer_update_date") if key == "savona" else None
                if key == "venezia":
                    day = result["listed"].get("header_date")
                result["selective"] = selective_review(key, originals, day)
            except Exception as exc:
                import traceback
                frames = [f.lineno for f in traceback.extract_tb(exc.__traceback__)
                          if f.filename.endswith(("/selective.py", "/first_edition.py"))]
                result["selective"] = {"blocked": True, "code_lines": frames[-3:]}
        return dict(state="partial" if partial else "diagnostic_only", **result)
    except Exception:
        return {"state": "unverified"}


def selective_review(key, originals, day=None):
    from ..parsers.selective import config, read
    from ..publishing.companies import project
    from ..publishing.publication_handoff import records_digest
    records, sources, result = [], [], {}
    for role in ROLES:
        cfg = config(key, role, day)
        calendar_counts = Counter() if key == "venezia" else None
        calendar_context_counts = Counter() if key == "venezia" and role == "listed" else None
        if calendar_counts is None:
            rows, counts = read(originals[role], cfg)
        else:
            rows, counts = read(originals[role], cfg, calendar_counts=calendar_counts,
                                calendar_context_counts=calendar_context_counts)
            if sum(calendar_counts.values()) != counts.get("calendar", 0):
                raise ValueError("Incomplete Venezia calendar partition")
            if (calendar_context_counts is not None
                    and sum(calendar_context_counts.values()) != calendar_counts.get("both_dates_before_document", 0)):
                raise ValueError("Incomplete Venezia calendar context")
        records.extend(rows)
        sources.append({k: cfg[k] for k in ("source_key","authority_key","register_key",
                        "population_scope","reference_date","sha256","parser")})
        result[role] = dict(total=len(rows), partition=counts, records_sha256=records_digest(rows),
                            statuses=dict(Counter(r["source_status"] for r in rows)))
        if calendar_counts is not None:
            result[role]["calendar_hold_reasons"] = dict(calendar_counts)
        if calendar_context_counts is not None:
            result[role]["calendar_hold_context"] = dict(calendar_context_counts)
    meta = dict(record_count=len(records), source_count=2, sources=sources,
                authority_count=1, authority_counts={key:len(records)},
                register_count=1, register_counts={key+"-ordinary":len(records)},
                status_counts=dict(Counter(r["source_status"] for r in records)))
    for series in project(dict(meta=meta, records=records))["series"]:
        entry = result[series["population"]]
        entry["corporate"] = len(series["rows"])
        entry["held"] = entry["total"] - entry["corporate"]
    return result
