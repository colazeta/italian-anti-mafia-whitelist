"""Read both originals together. A physical review never assigns a date or approves publication."""
from __future__ import annotations

from datetime import date
from importlib import import_module

from . import rotating_coverage as rotation

READERS = {"oristano": "oristano", "reggio-calabria": "reggio", "rovigo": "rovigo",
           "savona": "savona", "venezia": "venezia", "vicenza": "vicenza"}
ROLES = ("listed", "applicant")

# Links to the December originals in the successful check on 13 December.
ORISTANO_PAGES = {
    "listed": ("iscritte", "6f97ac3621597bc9de8b8bdf9b02d3d4c4348866ac3cda91ae2b5d8101e5ccf2", 77869),
    "applicant": ("richiedenti-iscrizione", "475a24ae10e78c3d76f7436ea50655ebd576ea03e7175d3f38b1bbc6cdd822c9", 78079),
}

# The programmes all return different data structures. Project only named totals
# and document signals. Never copy a reader-provided dictionary or arbitrary label.
SCALARS = """
pages observations physical_rows header_rows blank_rows number_only_rows complete_ordinals
physical_profile_verified candidate_digest_verified primary_after_dec02 expiry_before_listing
candidates nonempty_accounted repeated_pair_occurrences repeated_display_occurrences
literal_pairs_in_multiple_sections identifier_shapes_with_multiple_names
names_with_multiple_identifier_shapes peer_exact_pair_hits
docbook_unresolved native_unresolved same_geometry exact_rows_same_position intersection_rows
header_within_capture pagination_matches grid_reconciled first_title_matches
xml_reconciled empty_worksheets effective_cells formula_cells error_cells declared_rows
declared_columns encoded_row_elements encoded_cell_elements explicit_tail_rows_format_only
row_partition_reconciled duplicate_identifier_occurrences distinct_caption_date_candidates hidden_rows caption_role_conflicts
"""
GROUPS = {
    "counts": """nonempty formula_cells repeated_cells headerless_sheets unresolved no_layout leading_context
        direct_candidates peer_candidates header_rows section_headings section_conflicts no_section_evidence
        leading_role_matched leading_role_conflict cross_role_status complex_candidate_rows
        identifier_unresolved multiple_identifier_tokens personal_shape numeric_shape
        role_in_title_rows physical_rows physical_cells footers_outside_table preheader_rows
        title_pages opposite_title_pages matching_page_numbers conflicting_page_numbers
        conflicting_header_pages other_margin_dates invalid_header_dates grid_pages provisional_pages
        empty_grid_rows outside_grid_identifiers column_headers identifier_words observed_rows
        reconciled_rows unresolved_rows distinct_identifiers invalid_cell_dates unexpected_date_rows
        dates_after_header inverted_dates repeated_identifier_rows""",
    "status_counts": "listed pending renewal_update_in_progress other_or_unknown",
    "native": """physical_rows physical_cells unresolved_rows candidate_rows outside_paragraphs
        outside_identifier_paragraphs outside_tabular_paragraphs authority_cue role_cue explicit_empty_cue
        date_conflict""",
    "review": """extra_identifier_occurrences repeated_different_names repeated_different_outcomes
        corporate_form_clue corporate_name_hold contact_clue other_field_code_clue identifier_code_clue
        expiry_date_unresolved calendar_cells_without_role unclassified_numeric unclassified_line_break
        invalid_eleven_digit_check inverted_first_period expiry_on_or_after_footer""",
    "text": "literal_authority",
    "pdfium": "available literal_authority",
    "pdfium_comparison": """available rows absent_boxes all_cells_match ordinal_matches
        name_matches identifier_matches outcome_matches""",
    "row_partition": "record_candidate header blank caption_candidate unresolved_single unresolved_multi",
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
            entry = rotation._entry(report, url, "landing", rotation.transform._capture_timestamp_utc(report["checked_at"]))
            if (not entry or url not in robot["landing_pages"]
                    or entry["state"]["sha256"] != digest or entry["state"]["byte_size"] != size):
                raise ValueError("Changed page")
            raw, proofs["role_page_"+role] = rotation._verify(store, entry)
            result[role] = _restricted(reader.inspect_landing(raw, role),
                "exact_attachment_links unbound_labels exact_label_date_matches notice_date_matches "
                "conflicting_or_inconclusive_dates dec09_anchor_corroborated dec09_notice_and_anchor_agree")
        except Exception:
            result[role] = {"unverified": True}
    return result


def _population(item):
    if "failure" in item:
        return {"unverified": True}
    result = _restricted(item, SCALARS)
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
    for name in ("header_date", "caption_date_candidate"):
        if item.get(name):
            result[name] = date.fromisoformat(item[name]).isoformat()
    if not result:
        raise ValueError("Missing physical review")
    return result


def inspect(robot, report, store, proofs, originals):
    key = robot["authority_key"]
    if key not in READERS:
        return {"state": "no_reader"}
    try:
        if set(originals) != set(ROLES):
            raise ValueError("Incomplete pair")
        reader = import_module("."+READERS[key]+"_intake", __package__)
        seen = reader.inspect_pair(originals)
        if seen.get("status") == "unverified":
            stage = seen.get("stage")
            if stage in {"originals","listed_document","listed_reconciliation","applicant_document","applicant_reconciliation"}:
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
        if key == "savona":
            for role in ROLES:
                comparison = result[role].get("pdfium_comparison", {})
                partial |= (comparison.get("available") is not True
                            or comparison.get("rows") != result[role].get("observations")
                            or comparison.get("all_cells_match") != comparison.get("rows")
                            or not comparison.get("rows"))
        return dict(state="partial" if partial else "diagnostic_only", **result)
    except Exception:
        return {"state": "unverified"}
