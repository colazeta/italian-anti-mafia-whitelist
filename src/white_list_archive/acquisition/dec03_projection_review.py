"""Exact December source-only candidate projection, never a public release.

The four whole-physical-profile pins are independent protected #391/#392
receipts. Candidate digests include every projected contract value but do
not approve an edition, parser binding, privacy or publication intent.
"""
from collections import Counter
from datetime import datetime
import re

from white_list_archive.acquisition.dec03_landing_review import PINS
from white_list_archive.acquisition.reggio_archive_census import (
    content_profile, source_date, source_identifier_shape, unknown_outcome_review_cue,
)
from white_list_archive.parsers import catanzaro_tables as cz
from white_list_archive.parsers.multi_prefecture_tables import _record
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest

# Original SHA is also checked against the exact landing attachment pin.
# Values: original SHA, whole physical profile SHA, physical data rows, groups.
REVIEW_PINS = {
    ("reggio-calabria", "listed"): (
        "446975a169f90c9d0200be0eaa73965e4d8cec0a4cbef3a40a2f96491c12893b",
        "b56cef6519d4a47b6d14612c4999cec1a9b722abb904c11038beb08adcebc9ab", 554, 554),
    ("reggio-calabria", "applicant"): (
        "d559adfd3b22549b9f617186f7e8b7330af15ae243c86b31180d969ba7e4374c",
        "fa58d2356f85b6375b52c95c3152009c83fd25bfec9531ba403dfde15161348e", 681, 681),
    ("catanzaro", "listed"): (
        "3d49fab86c02f2fb1919bdff6face3ba38915e6c63ed931545902616dfdf6a5b",
        "35f5c7733315b41dfe009fbe496c3185fca25f54e600b9cac6ce9e60a009fa3e", 1596, 636),
    ("catanzaro", "applicant"): (
        "9b2dd56852019eeaca5d68365ecb0953b893d909792a871b6a573efbf0c4bd31",
        "ffb5be1041b1d0b96be01e300353d8dca28f5cf5d6a00453268a795f090fb4c3", 262, 262),
}


def _calendar(value):
    if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", value):
        return ""
    try:
        return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return ""


def _date_form(value, kind, review):
    date = _calendar(value)
    prior = {"listing": cz._REVIEWED_LISTING_DATE_RAW,
             "expiry": cz._REVIEWED_EXPIRY_DATE_RAW,
             "application": cz._REVIEWED_APPLICANT_DATE_RAW}[kind]
    label = ("calendar" if date else "blank" if not value else
             "previous_exception_form_requires_review" if value in prior else
             "new_exception_form_requires_review")
    review[f"{kind}:{label}"] += 1
    return date


def _configuration(authority, population):
    landing, attachments = PINS[authority]
    pin = next(p for p in attachments if p[0] == population)
    # #392 protected job 144218932791: explicit human-readable attachment
    # date matches for both Catanzaro populations only. Reggio stays unknown.
    reference_date = pin[4] if authority == "catanzaro" else ""
    return {
        "source_key": authority + ("-listed" if population == "listed" else "-applicants"),
        "authority_key": authority,
        "authority_name": "Prefettura di " + ("Catanzaro" if authority == "catanzaro" else "Reggio Calabria"),
        "register_key": authority + "-ordinary",
        "register_name": "White List ordinaria",
        "population_scope": population,
        "reference_date": reference_date,
        "source_page_url": landing[0],
        "resource_url": pin[1],
        "sha256": pin[2],
    }


def _finish(record, parser, identifiers):
    record["parser_name"] = parser
    record["parser_version"] = "1"
    record["identifiers"] = identifiers
    return public_record(record)


def _project_rows(cfg, rows):
    """Private in-memory records only; caller returns aggregate counts/digest."""
    authority = cfg["authority_key"]
    listed = cfg["population_scope"] == "listed"
    parser = authority.replace("-", "_") + ("_listed" if listed else "_applicants") + "_december_review_candidate"
    review, outcome_review = Counter(), Counter()
    records = []
    physical = [(p, r) for p, r, _, _ in rows]
    if len(set(physical)) != len(physical):
        raise ValueError("Duplicate candidate physical locator")

    if authority == "reggio-calabria":
        for p, r, _, cells in rows:
            ordinal, name, office, secondary, identifier, *values = cells
            cues = Counter()
            content_profile(cells, cfg["population_scope"], cues)
            fields = {"physical_locator": f"page {p} row {r}"}
            if listed:
                listing, expiry, activities, outcome = values
                status = ("listed" if not outcome else "renewal_update_in_progress"
                          if cues["outcome_renewal_or_update"] else "other_or_unknown")
                dates = {"listing_date": source_date(listing), "expiry_date": source_date(expiry),
                         "primary_date_label": "Data iscrizione"}
                fields.update(listing_date_raw_variants=[listing],
                              expiry_date_raw_variants=[expiry] if expiry else [])
            else:
                activities, application, outcome = values
                status = "pending" if cues["outcome_instruction"] else "other_or_unknown"
                dates = {"application_date": source_date(application),
                         "primary_date_label": "Data presentazione istanza"}
                fields["application_date_raw"] = application
            if status == "other_or_unknown":
                outcome_review[unknown_outcome_review_cue(outcome)] += 1
            review.update({k: v for k, v in cues.items() if "_date_" in k})
            record = _record(cfg, int(ordinal), name=name, office=office, secondary=secondary,
                             identifier_raw=identifier, activities=[activities] if activities else [],
                             status=status, outcome_raw=outcome, source_fields=fields, **dates)
            identifiers = [identifier.upper()] if cues["identifier_standard_shape"] else []
            records.append(_finish(record, parser, identifiers))

    elif authority == "catanzaro" and listed:
        groups = {}
        for p, r, section, cells in rows:
            name, office, secondary, identifier, listing, expiry, note = cells
            listing_date = _date_form(listing, "listing", review)
            expiry_date = _date_form(expiry, "expiry", review)
            # Same source grouping as the independently reconciled family;
            # raw notes remain distinct within a group, never canonical identity.
            key = (cz._normalise_text(name), cz._normalise_address(office),
                   cz._normalise_address(secondary), cz._normalise_text(identifier),
                   cz._date_key(listing, listing_date), cz._date_key(expiry, expiry_date), cz._status(note))
            group = groups.setdefault(key, [])
            if section in {item[2] for item in group}:
                raise ValueError("Duplicate source section in candidate group")
            group.append((p, r, section, cells, listing_date, expiry_date))
        for group in groups.values():
            _, _, _, first, listing_date, expiry_date = group[0]
            name, office, secondary, identifier, _, _, _ = first
            notes = cz._unique([item[3][6] for item in group if item[3][6]])
            labels = [unknown_outcome_review_cue(note) for note in notes]
            outcome_review.update(labels)
            # Preserve ambiguous wording as an unresolved provisional status;
            # even a procedure cue is not an approved legal interpretation.
            status = ("listed" if not notes else "renewal_update_in_progress"
                      if all(label == "procedure_wording_review" and
                             cz._status(note) == "renewal_update_in_progress"
                             for note, label in zip(notes, labels, strict=True))
                      else "other_or_unknown")
            sections = [f"Sezione {n}" for n in sorted(item[2] for item in group)]
            record = _record(cfg, len(records) + 1, name=name, office=office, secondary=secondary,
                             identifier_raw=identifier, activities=sections, status=status,
                             outcome_raw=" · ".join(notes), listing_date=listing_date,
                             expiry_date=expiry_date, primary_date_label="Data iscrizione",
                             source_fields={
                                 "sections": sections,
                                 "physical_locators": [f"p{item[0]}:r{item[1]}" for item in group],
                                 "registered_office_variants": cz._unique([item[3][1] for item in group]),
                                 "secondary_office_variants": cz._unique([item[3][2] for item in group]),
                                 "listing_date_raw_variants": cz._unique([item[3][4] for item in group]),
                                 "expiry_date_raw_variants": cz._unique([item[3][5] for item in group]),
                                 "notes": notes,
                             })
            records.append(_finish(record, parser, cz._strict_identifiers(identifier)))

    elif authority == "catanzaro":
        for p, r, _, cells in rows:
            name, office, identifier, activities, application = cells
            record = _record(cfg, len(records) + 1, name=name, office=office,
                             identifier_raw=identifier, activities=[activities] if activities else [],
                             status="pending", application_date=_date_form(application, "application", review),
                             primary_date_label="Data presentazione istanza",
                             source_fields={"physical_locator": f"p{p}:r{r}",
                                            "application_date_raw": application,
                                            "requested_activities_source": activities})
            records.append(_finish(record, parser, cz._strict_identifiers(identifier)))
    else:
        raise ValueError("Unsupported candidate authority")

    if len({r["record_locator"] for r in records}) != len(records):
        raise ValueError("Duplicate provisional observation locator")
    return records, review, outcome_review



# Conservative lexical review cues, not identity or personal-data determinations.
# Treat even a matching corporate identifier as a source token only.
_CF_CUE = re.compile(r"(?<![A-Z0-9])[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z](?![A-Z0-9])", re.I)
_EMAIL_CUE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_DIGITS11_CUE = re.compile(r"(?<!\d)\d{11}(?!\d)")


def _review_record_fields(records):
    """Count review signals at observation denominator; emit no source values.

    A zero signal count is not clearance. Separate identifiers from free text
    and avoid conflating token coverage, source identity and privacy.
    """
    identifiers, outcomes, dates, text_cues = Counter(), Counter(), Counter(), Counter()
    for record in records:
        raw = record["identifier_field_raw"]
        tokens = record["identifiers"]
        identifiers["records"] += 1
        identifiers["raw_present" if raw.strip().strip("*").strip() else "raw_blank"] += 1
        identifiers["structured_token_present" if tokens else "structured_token_absent"] += 1
        if raw.strip().strip("*").strip() and not tokens:
            identifiers["raw_present_without_structured_token"] += 1
        if len(tokens) > 1:
            identifiers["multiple_structured_tokens"] += 1
        if any(len(token) == 16 for token in tokens):
            identifiers["sixteen_character_token_requires_privacy_review"] += 1
        if any(len(token) == 11 for token in tokens):
            identifiers["eleven_digit_token"] += 1

        fields = record["source_fields"]
        notes = fields.get("notes", []) or ([record["outcome_raw"]] if record["outcome_raw"] else [])
        labels = {unknown_outcome_review_cue(note) for note in (notes or [""])}
        if record["source_status"] == "other_or_unknown":
            outcomes["unresolved_observations"] += 1
            if len(labels) > 1:
                outcomes["unresolved_mixed_cues"] += 1
            for label in labels:
                outcomes["unresolved_with_" + label] += 1
        for field, structured, raw_values in (
            ("listing", "observed_listing_date", fields.get("listing_date_raw_variants", [])),
            ("expiry", "observed_expiry_date", (fields["expiry_date_raw_variants"] or [""]) if "expiry_date_raw_variants" in fields else []),
            ("application", "application_date", [fields["application_date_raw"]] if "application_date_raw" in fields else []),
        ):
            if not raw_values:
                continue
            dates[field + ":observations_with_raw_field"] += 1
            if not record[structured]:
                dates[field + (":unparsed_nonblank" if any(v.strip() for v in raw_values)
                               else ":source_blank")] += 1
        # Review only fields carrying source text, including grouped variants;
        # count at most once per field/cue/observation (not occurrence counts).
        for field, values in (
            ("name", [record["name"]]),
            ("office", [record["registered_office"], *fields.get("registered_office_variants", [])]),
            ("secondary_office", [record["secondary_office"], *fields.get("secondary_office_variants", [])]),
            ("outcome_or_notes", [record["outcome_raw"], *notes]),
            ("activities", record["requested_activities"]),
            ("raw_identifier", [raw]),
        ):
            for cue, pattern in (("cf_like", _CF_CUE), ("email_like", _EMAIL_CUE), ("eleven_digit_like", _DIGITS11_CUE)):
                if any(pattern.search(v) for v in values):
                    text_cues[field + ":" + cue] += 1
    return {
        "structured_identifier_review_counts": dict(identifiers),
        "unresolved_observation_cue_counts": dict(outcomes),
        "grouped_date_review_counts": dict(dates),
        "source_text_lexical_review_cues": dict(text_cues),
        "lexical_scan_is_privacy_approval": False,
    }


def review_projection(authority, population, original_sha, physical_profile_sha, rows):
    """Only exact frozen candidate identities; no individual values leave this function."""
    pin = REVIEW_PINS.get((authority, population))
    if pin is None or original_sha != pin[0]:
        return None
    if physical_profile_sha != pin[1] or len(rows) != pin[2]:
        raise ValueError("Candidate physical profile differs from independent receipt")
    cfg = _configuration(authority, population)
    if cfg["sha256"] != original_sha:
        raise ValueError("Candidate attachment identity differs")
    records, date_review, outcome_review = _project_rows(cfg, rows)
    if len(records) != pin[3]:
        raise ValueError("Candidate logical denominator differs from independent receipt")
    shapes = Counter()
    for record in records:
        raw = record["identifier_field_raw"]
        if authority == "catanzaro":
            # Preserve raw marker/compound shape; a strict token is not proof
            # of entity type or permission to expose the value.
            raw = raw.lstrip("*").strip()
        shapes[source_identifier_shape(raw)] += 1
    return {
        "candidate_observations": len(records),
        "physical_data_rows_mapped": len(rows),
        "candidate_records_sha256": records_digest(records),
        "candidate_status_counts": dict(Counter(r["source_status"] for r in records)),
        "date_review_counts": dict(date_review),
        "outcome_review_cues": dict(outcome_review),
        "identifier_shape_review": dict(shapes),
        **_review_record_fields(records),
        "proposed_reference_date": cfg["reference_date"] or None,
        "reference_date_approved": False,
        "parser_binding_approved": False,
        "public_contract_shape_verified": True,
        "privacy_approved": False,
        "public_release_eligible": False,
    }
