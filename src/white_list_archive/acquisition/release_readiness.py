"""Read-only release triage from genuine archived inputs, independent of quarantines.

This bounded first cohort uses existing mutable HTML parser families. It prepares
review metadata; it cannot approve editions, change selection or publish records.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from html.parser import HTMLParser
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from . import auto_transform as transform
from . import taranto_field_review

COHORT = ("biella", "como", "taranto")
MONTHS = {name: index for index, name in enumerate((
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"), 1)}
WEEKDAYS = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
# Exact reviewed official warning/authority/title/legal preamble cells. These
# hashes cover headings only, never company records; unknown prose still fails.
BIELLA_PREAMBLE_SHA256 = frozenset(["0cf4bb49c1a2dfc0e02126979884069b938a3552e95ce33bdb4e038eddcdbaf2","69536ae260595da143d3fe65e4ff9e5b28a6110a5d64644878e9c7721be67bb9","8fa0480e97e1061defc89f1e4efc6e96fa3c77f193d0b8c460eeb7b0308d7cd2","be629af2cb637c38d2a44817e213e40c70e1e34c40e6831f95f53caa2b177e99","c9579067f05f8ce4f9f632d464ecbb79e443a290541f111ab8810e7b50a3225b","e6d8ca4d8ba443bc1c9e1909a46e3d388357b11ce2342623695c597eea4ba3db"])


class _VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.suppressed = 0
    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}: self.suppressed += 1
    def handle_endtag(self, tag):
        if tag in {"script", "style"}: self.suppressed = max(0, self.suppressed - 1)
    def handle_data(self, text):
        if not self.suppressed: self.parts.append(text)


def explicit_update_date(raw: bytes, captured_at: str) -> str:
    """Require one explicit page-update date; capture time never supplies a date."""
    parser = _VisibleText()
    parser.feed(raw.decode("utf-8"))
    parser.close()
    text = " ".join(" ".join(parser.parts).split()).casefold()
    weekdays = "|".join(WEEKDAYS)
    # Inspect every declaration, including unsupported date formats. Looking
    # only for successful matches would silently ignore a conflicting label.
    labels = list(re.finditer(r"\bultimo aggiornamento", text))
    pattern = re.compile(r"\s*:?\s*(?:(" + weekdays +
                         r")\s+)?([0-9]{1,2})\s+([a-z]+)\s+([0-9]{4})"
                         r"(?![\w/-]|\.[0-9])")
    values = set()
    for index, label in enumerate(labels):
        end = labels[index + 1].start() if index + 1 < len(labels) else len(text)
        found = pattern.match(text, label.end(), end)
        if found is None:
            raise ValueError("Unrecognised explicit source update declaration")
        weekday, day, month, year = found.groups()
        if month not in MONTHS: raise ValueError("Unrecognised explicit source month")
        declared = date(int(year), MONTHS[month], int(day))
        if weekday and WEEKDAYS[declared.weekday()] != weekday:
            raise ValueError("Conflicting explicit source weekday")
        values.add(declared.isoformat())
    instant = transform._capture_timestamp_utc(captured_at)
    if len(values) != 1 or instant is None or next(iter(values)) > instant.date().isoformat():
        raise ValueError("Missing, ambiguous or future explicit source update date")
    return next(iter(values))


def biella_complete_physical_rows(path: Path, population: str) -> int:
    """Census every nonempty row, including widths the legacy parser skips."""
    from white_list_archive.parsers import biella_html as family
    tables = family._tables(path)
    if population == "listed":
        table = family._find_listed_table(tables)
        header = family._LISTED_HEADER
        width = 7
        title = family._LISTED_TITLE
    elif population == "applicant":
        table = family._find_applicant_table(tables)
        header = family._APPLICANT_HEADER
        width = 8
        title = family._APPLICANT_TITLE
    else:
        raise ValueError("Unknown Biella population")
    candidates = 0
    awaiting_activity = False
    for row in table:
        cleaned = [family._clean(v) for v in row]
        if not any(cleaned): continue
        first, rest = cleaned[0], cleaned[1:]
        folded = family._row_fold(row)
        if not any(rest) and hashlib.sha256(first.encode()).hexdigest() in BIELLA_PREAMBLE_SHA256:
            continue
        if first == title and not any(rest): continue
        if first.casefold() == "prefettura di biella" and not any(rest): continue
        if population == "listed" and first.casefold().startswith("sezione ") and not any(rest):
            awaiting_activity = True
            continue
        if awaiting_activity and len(row) == 1 and first:
            awaiting_activity = False
            continue
        if len(row) == width and folded[:7] == header: continue
        if len(row) != width or not first or not cleaned[3]:
            raise ValueError("Unclassified nonempty Biella physical row")
        candidates += 1
    if awaiting_activity or not candidates:
        raise ValueError("Incomplete Biella section or no physical observations")
    return candidates


class ComoCensusError(ValueError):
    """Safe structural diagnostics, never source cell values."""
    def __init__(self, message, values):
        super().__init__(message)
        self.metadata = {'row_width': len(values), 'nonempty_cells': sum(bool(v) for v in values),
                         'first_cell_sha256': hashlib.sha256(values[0].encode()).hexdigest(),
                         'is_authority_heading': values[0].casefold() == 'prefettura di como'}


# Literal official headings, legal reference, portal notice and sector legend,
# independently inspected on both official pages; no company observation hashes.
COMO_PREAMBLE_SHA256 = frozenset({
    '8d95bab7879bdce11aaf6614a9c2ebed8730c8b52ecabf1b8939d21457dda29f',
    '61154f2a8bab2dfcb2aa6c0c0ea46874317214043ddb4af4c83858d4e736dd71',
    'cf7aad8af439460d0672e2fe4394175c4ff860c6227a7083d2d4bea58931e304',
    '5b0541c7234d00ba6e603c9a72c71286b90ae93ee04652f77edb546d8d3aebc6',
    'aa32ba55c30505bf47cbb265b8bd91dcc80cf4c8aa2ced23d765438aa8311f37',
})


def como_complete_physical_rows(path: Path, population: str) -> int:
    """Classify every nonempty row, including rows the family would skip."""
    from white_list_archive.parsers import como_html as family
    if population not in {"listed", "applicant"}:
        raise ValueError("Unknown Como population")
    applicant = population == "applicant"
    title = family._APPLICANT_TITLE if applicant else family._LISTED_TITLE
    header = family._APPLICANT_HEADER if applicant else family._LISTED_HEADER
    label = "numero aziende in fase iscrizione:" if applicant else "numero aziende iscritte:"
    table = family._find_table(family._tables(path), applicant=applicant)
    rows, summaries, headers = 0, 0, 0
    for row in table:
        values = [family._clean(value) for value in row]
        if not any(values):
            continue
        if not headers and values[0].casefold() == title.casefold() and not any(values[1:]):
            continue
        # Both independently pinned November originals have these two-cell
        # authority captions (SHA2565cd7775c... and089e6344...). Empty tails only.
        if not headers and len(values) == 2 and values[0].casefold() in {
                'prefettura di como', 'ufficio territoriale del governo'} and not values[1]:
            continue
        if not headers and not any(values[1:]) and hashlib.sha256(values[0].encode()).hexdigest() in COMO_PREAMBLE_SHA256:
            continue
        if len(values) == 8 and family._fold(values) == header:
            if headers:
                raise ComoCensusError('Repeated Como table header', values)
            headers += 1
            continue
        if len(values) == 8 and values[0].casefold() == label:
            if headers or not values[1].isdigit() or any(values[2:]):
                raise ComoCensusError("Unclassified Como source counter", values)
            summaries += 1
            continue
        if headers != 1 or len(values) != 8 or not values[0] or not any(values[1:]):
            raise ComoCensusError("Unclassified nonempty Como physical row", values)
        rows += 1
    if not rows or summaries != 1:
        raise ValueError("Incomplete Como physical source census")
    return rows


def taranto_complete_physical_rows(path: Path, population: str) -> int:
    return len(taranto_evidence_rows(path, population))


def taranto_evidence_rows(path: Path, population: str) -> list[list[str]]:
    """Independent fail-closed census of the complete Taranto evidence table.

    This deliberately examines raw physical cells instead of using the family
    parser's _find_rows output, which may discard content before its header.
    An unexpected caption, header, row width or incomplete row is a review gate.
    """
    from white_list_archive.parsers import taranto_html as family
    if population not in {"listed", "applicant"}:
        raise ValueError("Unknown Taranto population")
    header = family._LISTED_HEADER if population == "listed" else family._APPLICANT_HEADER
    width = len(header)
    selected = []
    for table in family._tables(path):
        for row in table:
            values = [family._clean(value) for value in row]
            if values and values[0].casefold() == header[0] and family._fold(row) != header:
                raise ValueError("Unreviewed Taranto table header drift")
        positions = [index for index, row in enumerate(table) if family._fold(row) == header]
        if positions:
            if len(positions) != 1:
                raise ValueError("Repeated Taranto evidence table header")
            selected.append((table, positions[0]))
    if len(selected) != 1:
        raise ValueError("Missing or ambiguous Taranto evidence table")
    table, header_index = selected[0]
    if any(any(family._clean(value) for value in row) for row in table[:header_index]):
        raise ValueError("Unreviewed Taranto pre-header physical row")
    rows = []
    for row in table[header_index + 1:]:
        values = [family._clean(value) for value in row]
        if not any(values):
            continue
        if len(values) != width or not values[0] or not any(values[1:]) or family._fold(row) == header:
            raise ValueError("Unclassified nonempty Taranto physical row")
        rows.append(values)
    if not rows:
        raise ValueError("No complete Taranto physical observations")
    return rows



# Fixed pair: review only, not an approved publication profile.
# Three separately read-back, byte-distinct originals for the same official update.
# These are finite comparison inputs only, never approved publication hashes.
_BIELLA_DELTA_SHAS = frozenset({
    "60fa8903200505d0621f17685fb9520ed129cdf71cdd8bb582e132743fad23ca",
    "3291b2d7614d961ec2c9ed16fb211ce11132f9ec09659b20c7f85508d802413e",
    "a16b3558ea56d4770efaea46973036a4da1fa8dbc53f33a664aec07c8a46e379",
})
_BIELLA_REPLAY_SHA = "60fa8903200505d0621f17685fb9520ed129cdf71cdd8bb582e132743fad23ca"
_BIELLA_DELTA_DATE = "2026-11-25"
_BIELLA_DELTA_BYTES = 204481
# Bind bytes and the source-stated update date as a tuple, never independently.
# December receipt: Transform Robot Candidates 47723059973, job 146314989176.
_BIELLA_DECEMBER_PAIR = (
    "463c4c6563753484d01ae52c304fa16338572abea52724b8e7072ac630c75af8", 204277, "2026-12-04",
)
_BIELLA_REVIEW_PAIRS = frozenset({
    *((sha, _BIELLA_DELTA_BYTES, _BIELLA_DELTA_DATE) for sha in _BIELLA_DELTA_SHAS),
    _BIELLA_DECEMBER_PAIR,
})
_BIELLA_DELTA_COUNTERS = frozenset({
    "old_observations", "new_observations", "old_only_text_keys", "new_only_text_keys",
    "shared_text_keys", "shared_keys_changed_multiplicity", "shared_keys_changed_status",
    "shared_keys_changed_values", "old_unmatched_observations", "new_unmatched_observations",
    "old_identifier_shape_rows", "new_identifier_shape_rows",
    "old_other_field_shape_rows", "new_other_field_shape_rows",
    "shared_keys_changed_substantive_values", "shared_keys_locator_only_changes",
    "old_unmatched_cf_value_occurrences", "new_unmatched_cf_value_occurrences",
    "old_unmatched_cf_placement_occurrences", "new_unmatched_cf_placement_occurrences",
})
# Broad shape clue, including omocodia-like values; never a verified tax code.
_CF_SHAPE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{6}[A-Za-z0-9]{2}[A-Za-z][A-Za-z0-9]{2}[A-Za-z][A-Za-z0-9]{3}[A-Za-z](?![A-Za-z0-9])")


def _contains_cf_shape(value):
    if isinstance(value, str):
        return bool(_CF_SHAPE.search(value))
    if isinstance(value, list):
        return any(_contains_cf_shape(item) for item in value)
    if isinstance(value, dict):
        return any(_contains_cf_shape(item) for item in value.values())
    return False


# Fixed public-contract field families. Compare values only inside the protected
# worker; output counts of groups, not values, keys, paths, or individual hashes.
_BIELLA_FIELD_FAMILIES = {
    "identity": frozenset({"name", "identifier_field_raw", "identifiers"}),
    "address": frozenset({"registered_office", "secondary_office"}),
    "activities": frozenset({"requested_activities", "requested_activities_raw"}),
    "status_dates": frozenset({"source_status", "outcome_raw", "application_date",
        "application_dates", "observed_listing_date", "decision_date",
        "registration_date", "observed_expiry_date", "primary_date", "primary_date_label"}),
    "source_text": frozenset({"source_fields"}),
}
_BIELLA_FIELD_COUNTERS = frozenset(
    f"shared_keys_changed_field_family_{family}"
    for family in (*_BIELLA_FIELD_FAMILIES, "other")
) | {"shared_keys_changed_only_cross_field_association"}


def _biella_field_family_delta(old, new, ignored):
    """Marginal whole-family comparisons, not record linkage or privacy clearance.

    Shared textual-key multiplicity changes also affect family multisets. Keep
    their separate count in the enclosing delta. Correlated changes with equal
    marginals remain visible through the cross-family association counter.
    """
    def grouped(rows):
        result = {}
        for row in rows:
            key = (row["name"], row["identifier_field_raw"])
            values = {k: v for k, v in row.items() if k not in ignored}
            if "source_fields" in values:
                values["source_fields"] = {
                    k: v for k, v in values["source_fields"].items()
                    if k not in {"physical_locator", "physical_locators"}}
            result.setdefault(key, []).append(values)
        return result

    def encoded(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)

    known = frozenset().union(*_BIELLA_FIELD_FAMILIES.values())
    def family_values(rows, family):
        return Counter(encoded({
            k: v for k, v in row.items()
            if (k not in known if family == "other" else k in _BIELLA_FIELD_FAMILIES[family])
        }) for row in rows)

    a, b = grouped(old), grouped(new)
    counts = dict.fromkeys(_BIELLA_FIELD_COUNTERS, 0)
    for key in a.keys() & b.keys():
        if Counter(map(encoded, a[key])) == Counter(map(encoded, b[key])):
            continue
        # A pure multiplicity difference is visible in every family. Do not
        # interpret that as a distinct changed value in each field.
        changed = False
        for family in (*_BIELLA_FIELD_FAMILIES, "other"):
            if family_values(a[key], family) != family_values(b[key], family):
                counts[f"shared_keys_changed_field_family_{family}"] += 1
                changed = True
        if not changed:
            counts["shared_keys_changed_only_cross_field_association"] += 1
    return counts


def biella_observation_delta(old, new):
    """Compare exact documentary text keys and multisets; never resolve entities."""
    ignored = {"record_locator", "source_row_ordinal", "reference_date", "capture_sha256"}
    def grouped(rows):
        groups = {}
        for row in rows:
            key = (row["name"], row["identifier_field_raw"])
            value = json.dumps({k: v for k, v in row.items() if k not in ignored},
                               sort_keys=True, ensure_ascii=False)
            entries = groups.setdefault(key, (Counter(), Counter()))
            entries[0][value] += 1
            entries[1][row["source_status"]] += 1
        return groups
    a, b = grouped(old), grouped(new)
    shared = a.keys() & b.keys()

    def substantive(rows):
        groups = {}
        for row in rows:
            key = (row["name"], row["identifier_field_raw"])
            values = {k: v for k, v in row.items() if k not in ignored}
            if "source_fields" in values:
                values["source_fields"] = {
                    k: v for k, v in values["source_fields"].items()
                    if k not in {"physical_locator", "physical_locators"}}
            groups.setdefault(key, Counter())[json.dumps(
                values, sort_keys=True, ensure_ascii=False)] += 1
        return groups

    sa, sb = substantive(old), substantive(new)

    def cf_occurrences(rows):
        values, placements = Counter(), Counter()
        def visit(value, path, key):
            if isinstance(value, str):
                for match in _CF_SHAPE.finditer(value):
                    token = match.group()
                    values[token] += 1
                    placements[(key, path, token)] += 1
            elif isinstance(value, dict):
                for field, child in value.items():
                    if path == ("source_fields",) and field in {
                            "physical_locator", "physical_locators"}:
                        continue
                    visit(child, path + (field,), key)
            elif isinstance(value, list):
                for child in value:
                    visit(child, path + ("[]",), key)
        for row in rows:
            key = (row["name"], row["identifier_field_raw"])
            for field, value in row.items():
                if field not in ignored:
                    visit(value, (field,), key)
        return values, placements

    av, ap = cf_occurrences(old)
    bv, bp = cf_occurrences(new)
    def unmatched(left, right):
        return sum(sum((values[0] - right.get(key, (Counter(), Counter()))[0]).values())
                   for key, values in left.items())
    result = {
        "old_observations": len(old), "new_observations": len(new),
        "old_only_text_keys": len(a.keys() - b.keys()), "new_only_text_keys": len(b.keys() - a.keys()),
        "shared_text_keys": len(shared),
        "shared_keys_changed_multiplicity": sum(sum(a[k][0].values()) != sum(b[k][0].values()) for k in shared),
        "shared_keys_changed_status": sum(a[k][1] != b[k][1] for k in shared),
        "shared_keys_changed_values": sum(a[k][0] != b[k][0] for k in shared),
        "shared_keys_changed_substantive_values": sum(sa[k] != sb[k] for k in shared),
        "shared_keys_locator_only_changes": sum(a[k][0] != b[k][0] and sa[k] == sb[k] for k in shared),
        "old_unmatched_cf_value_occurrences": sum((av - bv).values()),
        "new_unmatched_cf_value_occurrences": sum((bv - av).values()),
        "old_unmatched_cf_placement_occurrences": sum((ap - bp).values()),
        "new_unmatched_cf_placement_occurrences": sum((bp - ap).values()),
        "old_unmatched_observations": unmatched(a, b), "new_unmatched_observations": unmatched(b, a),
    }
    result.update(_biella_field_family_delta(old, new, ignored))
    for label, rows in (("old", old), ("new", new)):
        identifier_fields = {"identifier_field_raw", "identifiers"}
        result[label + "_identifier_shape_rows"] = sum(
            _contains_cf_shape({k: v for k, v in row.items() if k in identifier_fields}) for row in rows)
        result[label + "_other_field_shape_rows"] = sum(
            _contains_cf_shape({k: v for k, v in row.items() if k not in identifier_fields | ignored}) for row in rows)
    return result


_BIELLA_DISPOSITION_FIELDS = ("identity", "address", "activities", "status_dates")
_BIELLA_DISPOSITION_COUNTERS = frozenset(
    f"december_distinct_values_changed_{field}" for field in _BIELLA_DISPOSITION_FIELDS
) | {
    "december_singleton_outcome_states_changed",
    "december_multi_observation_outcome_multiset_changed",
    "december_singleton_listing_expiry_order_new_conflicts",
    "december_singleton_listing_expiry_order_unresolved_missing_date",
}


def _biella_december_disposition_counts(old, new):
    """Sort December exceptions without inferring identity or printing source values."""
    def grouped(rows):
        out = {}
        for row in rows:
            out.setdefault((row["name"], row["identifier_field_raw"]), []).append(row)
        return out

    def distinct(rows, field):
        return {json.dumps({k: row[k] for k in _BIELLA_FIELD_FAMILIES[field] if k in row},
                           sort_keys=True, ensure_ascii=False) for row in rows}

    def listing_order(row):
        start, end = row.get("observed_listing_date"), row.get("observed_expiry_date")
        if not (start and end):
            return "missing"
        return "ordered" if start <= end else "reversed"

    a, b = grouped(old), grouped(new)
    counts = dict.fromkeys(_BIELLA_DISPOSITION_COUNTERS, 0)
    for key in a.keys() & b.keys():
        left, right = a[key], b[key]
        for field in _BIELLA_DISPOSITION_FIELDS:
            if distinct(left, field) != distinct(right, field):
                counts[f"december_distinct_values_changed_{field}"] += 1
        left_status = Counter(r["source_status"] for r in left)
        right_status = Counter(r["source_status"] for r in right)
        if len(left) != 1 or len(right) != 1:
            if left_status != right_status:
                counts["december_multi_observation_outcome_multiset_changed"] += 1
            continue
        if left_status != right_status:
            counts["december_singleton_outcome_states_changed"] += 1
        if right[0].get("population_scope") == "listed" and (
                left_status != right_status or distinct(left, "status_dates") != distinct(right, "status_dates")):
            before, after = listing_order(left[0]), listing_order(right[0])
            if after == "reversed" and before != "reversed":
                counts["december_singleton_listing_expiry_order_new_conflicts"] += 1
            if after == "missing":
                counts["december_singleton_listing_expiry_order_unresolved_missing_date"] += 1
    return counts


# Editorial cross-check: unlike the applicant parser, no substring is
# sufficient to accept a renewal marker. New wording remains reviewable, not
# rejected or automatically promoted. All output is an allowlisted aggregate.
_BIELLA_EDITORIAL_STATUS = {
    "listed": {"": "listed", "in aggiorn.to": "renewal_update_in_progress",
               "aggiornamento": "renewal_update_in_progress"},
    "applicant": {"": "pending", "in lavorazione": "pending", "iscritto": "listed",
                  "iscritta": "listed", "in aggiorn.to": "renewal_update_in_progress",
                  "in aggiornamento": "renewal_update_in_progress",
                  "aggiorn.to": "renewal_update_in_progress",
                  "aggiornamento": "renewal_update_in_progress"},
}
_BIELLA_EDITORIAL_COUNTERS = frozenset({
    "december_editorial_changed_groups",
    "december_editorial_unrecognised_marker_groups",
    "december_editorial_mapping_disagreement_groups",
    "december_editorial_activity_projection_disagreement_groups",
    "december_editorial_new_identifier_or_contact_clue_groups",
})
_BIELLA_CONTACT_CLUE = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+|(?<!\d)\d{11}(?!\d)")


def _biella_december_editorial_counts(old, new):
    """Review exact new status/date and activity variants, not inferred transitions."""
    def grouped(rows):
        out = {}
        for row in rows:
            key = row["population_scope"], row["name"], row["identifier_field_raw"]
            out.setdefault(key, []).append(row)
        return out

    def variant(row):
        return json.dumps({k: row[k] for k in (
            _BIELLA_FIELD_FAMILIES["status_dates"] | _BIELLA_FIELD_FAMILIES["activities"]
        ) if k in row}, sort_keys=True, ensure_ascii=False)

    def clue_values(row):
        return {row.get("outcome_raw", ""), row.get("requested_activities_raw", ""),
                *row.get("requested_activities", [])}

    previous, current = grouped(old), grouped(new)
    counts = dict.fromkeys(_BIELLA_EDITORIAL_COUNTERS, 0)
    for key, rows in current.items():
        before = previous.get(key, [])
        old_variants = {variant(row) for row in before}
        novel = [row for row in rows if variant(row) not in old_variants]
        if not novel:
            continue
        counts["december_editorial_changed_groups"] += 1
        status_map = _BIELLA_EDITORIAL_STATUS[key[0]]
        findings = set()
        old_text = set().union(*(clue_values(row) for row in before))
        for row in novel:
            marker = " ".join(row.get("outcome_raw", "").split()).casefold()
            expected = status_map.get(marker)
            if expected is None:
                findings.add("unrecognised_marker")
            elif expected != row.get("source_status"):
                findings.add("mapping_disagreement")
            if row.get("requested_activities_raw") != " · ".join(row.get("requested_activities", [])):
                findings.add("activity_projection_disagreement")
            if any(_contains_cf_shape(value) or _BIELLA_CONTACT_CLUE.search(value)
                   for value in clue_values(row) - old_text):
                findings.add("new_identifier_or_contact_clue")
        for finding in findings:
            counts[f"december_editorial_{finding}_groups"] += 1
    return counts


_BIELLA_PROJECTION_FLAGS = ("email", "labelled_phone", "cf_shape", "identifier_shape_outside_id")
_BIELLA_PROJECTION_EXCEPTION_KEYS = (
    "raw_only_cf_shape", "raw_only_eleven_digit", "raw_only_other_numeric",
    "raw_only_other_text", "missing_population_date", "raw_only_and_missing_population_date",
    "reversed_listing_expiry_dates",
)
_BIELLA_PROJECTION_COUNTERS = frozenset({
    "december_projection_rows_scanned",
    *("december_projection_" + label + "_rows" for label in _BIELLA_PROJECTION_EXCEPTION_KEYS),
    *(f"december_projection_{kind}_{metric}" for kind in _BIELLA_PROJECTION_FLAGS
      for metric in ("rows", "novel_placements", "increased_occurrences")),
})
_BIELLA_PROJECTION_METADATA = {
    "record_locator", "source_row_ordinal", "reference_date", "capture_sha256",
    "source_key", "authority_key", "authority_name", "register_key", "register_name",
    "population_scope", "source_page_url", "resource_url", "parser_name", "parser_version",
}
_BIELLA_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_BIELLA_PHONE = re.compile(r"(?i)(?:\b(?:tel(?:efono)?|cell(?:ulare)?|fax)\.?\s*[:.]?\s*|\+39[ .-]*)((?:\d[ .-]*){7,14})(?!\d)")
_BIELLA_ID11 = re.compile(r"(?<!\d)\d{11}(?!\d)")


def _biella_december_projection_counts(old, new):
    """Scan every candidate record and nested field, not just changed variants.

    A shape is a review flag, not proof of an individual's data or a privacy
    clearance. An exact unchanged marker may still need a disposition.
    """
    def clues(node, path=()):
        if isinstance(node, dict):
            for key, value in node.items():
                if not path and key in _BIELLA_PROJECTION_METADATA:
                    continue
                if path == ("source_fields",) and key in {"physical_locator", "physical_locators"}:
                    continue
                yield from clues(value, (*path, key))
        elif isinstance(node, list):
            for value in node:
                yield from clues(value, (*path, "[]"))
        elif isinstance(node, str):
            for regex, kind in ((_BIELLA_EMAIL, "email"), (_BIELLA_PHONE, "labelled_phone"),
                                (_CF_SHAPE, "cf_shape"), (_BIELLA_ID11, "identifier_shape_outside_id")):
                if kind == "identifier_shape_outside_id" and path[0] in {"identifier_field_raw", "identifiers"}:
                    continue
                for match in regex.finditer(node):
                    value = match[1] if kind == "labelled_phone" else match[0]
                    yield kind, path, value.casefold()

    def census(rows, counts=None):
        observed = {kind: Counter() for kind in _BIELLA_PROJECTION_FLAGS}
        for row in rows:
            scope = row["population_scope"]
            if scope not in {"listed", "applicant"}:
                raise ValueError("Unexpected Biella population in projection audit")
            group_key = scope, row["name"], row["identifier_field_raw"]
            seen = set()
            for kind, path, value in clues(row):
                observed[kind][(group_key, path, value)] += 1
                seen.add(kind)
            if counts is None:
                continue
            counts["december_projection_rows_scanned"] += 1
            date_missing = not row.get("observed_expiry_date" if scope == "listed" else "application_date")
            if date_missing:
                seen.add("missing_population_date")
            raw = row["identifier_field_raw"]
            if raw and not row.get("identifiers"):
                if _CF_SHAPE.fullmatch(raw.strip()):
                    seen.add("raw_only_cf_shape")
                elif _BIELLA_ID11.fullmatch(raw.strip()):
                    seen.add("raw_only_eleven_digit")
                elif raw.strip().isascii() and raw.strip().isdecimal():
                    seen.add("raw_only_other_numeric")
                else:
                    seen.add("raw_only_other_text")
                if date_missing:
                    seen.add("raw_only_and_missing_population_date")
            if scope == "listed":
                start, end = row.get("observed_listing_date"), row.get("observed_expiry_date")
                if start and end and start > end:
                    seen.add("reversed_listing_expiry_dates")
            for label in seen:
                counts["december_projection_" + label + "_rows"] += 1
        return observed

    counts = dict.fromkeys(_BIELLA_PROJECTION_COUNTERS, 0)
    before, after = census(old), census(new, counts)
    for kind in _BIELLA_PROJECTION_FLAGS:
        counts[f"december_projection_{kind}_novel_placements"] = len(after[kind].keys() - before[kind].keys())
        counts[f"december_projection_{kind}_increased_occurrences"] = sum((after[kind] - before[kind]).values())
    return counts


_BIELLA_EXCEPTION_SUMMARY_FIELDS = frozenset({
    "december_exception_raw_only_current_observations",
    "december_exception_raw_only_no_prior_exact_group",
    "december_exception_raw_only_additional_multiplicity",
    "december_exception_raw_only_marker_8_or_fewer",
    "december_exception_raw_only_marker_9",
    "december_exception_raw_only_marker_10",
    "december_exception_raw_only_marker_11_or_more",
    "december_exception_raw_only_marker_not_ascii_numeric",
    "december_exception_blank_date_current_observations",
    "december_exception_blank_date_no_prior_same_context",
    "december_exception_blank_date_additional_multiplicity",
})


def _biella_december_exception_continuity(old, new):
    """Distinguish retained documentary exceptions and new/multiplied cases.

    Keys are exact source text within one population, not resolved entities.
    A prior occurrence is evidence of continuity, not just cause to approve it.
    """
    def collect(rows, result=None):
        raw_only, blank_dates = Counter(), Counter()
        for row in rows:
            scope = row["population_scope"]
            if scope == "listed":
                date_field = "observed_expiry_date"
                # A blank expiry attached to a different listing date is new context.
                context = row.get("observed_listing_date")
            elif scope == "applicant":
                date_field, context = "application_date", None
            else:
                raise ValueError("Unexpected Biella population in exception review")
            value = row["identifier_field_raw"]
            key = scope, row["name"], value
            if value and not row.get("identifiers"):
                raw_only[key] += 1
                if result is not None:
                    if not value.isascii() or not value.isdecimal():
                        length = "not_ascii_numeric"
                    elif len(value) <= 8:
                        length = "8_or_fewer"
                    elif len(value) in (9, 10):
                        length = str(len(value))
                    else:
                        length = "11_or_more"
                    result[f"december_exception_raw_only_marker_{length}"] += 1
            if not row.get(date_field):
                blank_dates[(key, context, row.get("source_status"))] += 1
        return raw_only, blank_dates

    result = dict.fromkeys(_BIELLA_EXCEPTION_SUMMARY_FIELDS, 0)
    old_raw, old_blank = collect(old)
    new_raw, new_blank = collect(new, result)
    result.update({
        "december_exception_raw_only_current_observations": sum(new_raw.values()),
        "december_exception_raw_only_no_prior_exact_group": sum(
            count for key, count in new_raw.items() if key not in old_raw),
        "december_exception_raw_only_additional_multiplicity": sum(
            count for key, count in (new_raw - old_raw).items() if key in old_raw),
        "december_exception_blank_date_current_observations": sum(new_blank.values()),
        "december_exception_blank_date_no_prior_same_context": sum(
            count for key, count in new_blank.items() if key not in old_blank),
        "december_exception_blank_date_additional_multiplicity": sum(
            count for key, count in (new_blank - old_blank).items() if key in old_blank),
    })
    return result


def _biella_pinned_delta(store, job, manifest, new_records, updated):
    from white_list_archive.publishing import biella_review
    from white_list_archive.publishing.public_contract import public_record
    cfg = job["config"]
    identity = (manifest.get("sha256"), manifest.get("byte_size"), updated)
    if (cfg.get("sha256") != biella_review.SOURCE_SHA256
            or cfg.get("reference_date") != biella_review.REFERENCE_DATE
            or identity not in _BIELLA_REVIEW_PAIRS):
        return {"status": "outside_frozen_pair"}
    try:
        raw = store.read_digest_verified(biella_review.SOURCE_SHA256)
        with tempfile.TemporaryDirectory(prefix="biella-delta-review-") as td:
            path = Path(td) / "previous.html"
            path.write_bytes(raw)
            # Existing finite profile independently rechecks the old exact bytes,
            # date, physical census and complete semantic digest before comparison.
            old = biella_review.qualify(path, cfg, checked_at=manifest["captured_at"])
        old_records = [public_record(r) for r in old.records]
        result = biella_observation_delta(old_records, new_records)
        if identity == _BIELLA_DECEMBER_PAIR:
            result.update(_biella_december_disposition_counts(old_records, new_records))
            result.update(_biella_december_editorial_counts(old_records, new_records))
            result.update(_biella_december_projection_counts(old_records, new_records))
            result.update(_biella_december_exception_continuity(old_records, new_records))
        return {"status": "documentary_comparison_ready", **result}
    except Exception:
        return {"status": "comparison_requires_review"}


def inspect_job(job, store, *, prior_request=None):
    """Strict source triage; QA drift from the old edition remains explicit."""
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.public_contract import public_record
    if set(job["captures"]) != {"primary"}:
        raise ValueError("Readiness cohort requires one complete scalar input")
    cfg = transform._parse_config(job)
    manifest, _, raw = transform._verified_capture(store, job["captures"]["primary"])
    updated = explicit_update_date(raw, manifest["captured_at"])
    cfg["reference_date"] = updated
    with tempfile.TemporaryDirectory(prefix="white-list-readiness-") as td:
        path = Path(td) / "source.html"
        path.write_bytes(raw)
        batch = registry._parse_source(path, cfg)
        if not batch.records or batch.diagnostics.get("dropped_date_rows", 0):
            raise ValueError("Empty or incomplete source extraction")
        public_records = [public_record(record) for record in batch.records]
        from white_list_archive.publishing.publication_handoff import records_digest
        physical = None
        field_counts = None
        if cfg["authority_key"] == "biella":
            physical = biella_complete_physical_rows(path, cfg["population_scope"])
            if physical != batch.diagnostics.get("sector_rows"):
                raise ValueError("Physical source denominator mismatch")
        elif cfg["authority_key"] == "como":
            physical = como_complete_physical_rows(path, cfg["population_scope"])
            if physical != batch.diagnostics.get("source_rows") or physical != len(batch.records):
                raise ValueError("Como physical source denominator mismatch")
        elif cfg["authority_key"] == "taranto":
            cells = taranto_evidence_rows(path, cfg["population_scope"])
            physical = len(cells)
            if physical != batch.diagnostics.get("source_rows") or physical != len(batch.records):
                raise ValueError("Taranto physical source denominator mismatch")
            if cfg["source_key"] != job["source_key"]:
                raise ValueError("Taranto source key mismatch")
            field_counts, evidence = taranto_field_review.reconcile(cells, public_records, cfg)
            if prior_request is not None:
                old = taranto_field_review.prior_evidence(
                    store, job["config"], prior_request, manifest["captured_at"])
                field_counts.update(taranto_field_review.compare(evidence, old))
    delta = (_biella_pinned_delta(store, job, manifest, public_records, updated)
             if cfg["authority_key"] == "biella" else None)
    return {
        "biella_documentary_delta": delta,
        **({"taranto_field_counts": field_counts} if field_counts is not None else {}),
        "source_key": job["source_key"], "status": "source_candidate_requires_review",
        "sha256": manifest["sha256"], "bytes": manifest["byte_size"],
        "reference_date": updated, "previous_reference_date": job["config"].get("reference_date"),
        "date_basis": "explicit_official_page_update_not_administrative_event",
        "parser": cfg["parser"], "parser_revision": transform._parser_revision(batch, cfg["parser"]),
        "records": len(batch.records), "physical_rows": physical,
        "semantic_sha256": registry._semantic_digest(batch.records),
        "public_records_sha256": records_digest(public_records),
        "blank_names": sum(not row["name"] for row in public_records),
        "blank_activities": sum(not row["requested_activities"] for row in public_records),
        "diagnostics": batch.diagnostics,
        "previous_edition_qa_differences": transform._quality_flags(job["config"], batch.records, batch.diagnostics),
        "original_and_capture_provenance_verified": True,
        "publication_approved": False,
    }


def triage(jobs, inspect):
    """A bad population or authority cannot stop another authority's review."""
    results = []
    groups = {}
    for job in jobs:
        authority = job["config"]["authority_key"]
        if authority in COHORT: groups.setdefault(authority, []).append(job)
    for authority in COHORT:
        selected = groups.get(authority, [])
        if Counter(j["config"]["population_scope"] for j in selected) != {"listed": 1, "applicant": 1}:
            results.append({"authority_key": authority, "status": "incomplete_population_inputs"})
            continue
        outcomes = []
        for job in sorted(selected, key=lambda j: j["source_key"]):
            try: outcomes.append(inspect(job))
            except Exception as exc:
                outcomes.append({"source_key": job["source_key"], "status": "requires_source_review",
                                 "error_type": type(exc).__name__, "publication_approved": False})
        results.append({"authority_key": authority, "status": "review_metadata_ready" if all(
            row["status"] == "source_candidate_requires_review" for row in outcomes) else "requires_source_review",
            "sources": outcomes})
    return {"kind": "archived-release-readiness", "schema_version": 1,
            "results": results, "publications": 0, "approvals": 0}


def frozen_biella_jobs(state, source_config):
    """Read-only replay of one reviewed candidate against the exact old baseline.

    Use the existing exact-hash selector, then restore the actual approved config
    before verification/interpretation. The temporary selection pin is not an
    approval, and neither the normal latest jobs nor source config are mutated.
    """
    from white_list_archive.publishing import biella_review
    from copy import deepcopy
    configs = [c for c in source_config["sources"] if c["authority_key"] == "biella"]
    if (len(configs) != 2 or
            {c.get("source_key") for c in configs} != {"biella-listed", "biella-applicants"} or
            Counter(c.get("population_scope") for c in configs) != {"listed": 1, "applicant": 1} or
            any(c.get("sha256") != biella_review.SOURCE_SHA256 or
                c.get("reference_date") != biella_review.REFERENCE_DATE or
                c.get("resources") is not None for c in configs)):
        return []
    by_key = {c["source_key"]: c for c in configs}
    pinned = {"sources": [{**c, "sha256": _BIELLA_REPLAY_SHA} for c in configs]}
    jobs, _ = transform.select_reviewed_jobs(state, pinned, approved_only=True)
    if (len(jobs) != 2 or
            any(j["captures"]["primary"]["state"]["byte_size"] != _BIELLA_DELTA_BYTES for j in jobs)):
        return []
    return [{**j, "config": deepcopy(by_key[j["source_key"]])} for j in jobs]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--source-config", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
        config = StoreConfig.from_env()
        store = EvidenceStore(client_for(config), config)
        state = json.loads(args.state.read_text())
        source_config = json.loads(args.source_config.read_text())
        jobs, _ = transform.select_reviewed_jobs(state, source_config, include_unchanged=True)
        from .dec10_candidate_readback import selected_from_environment
        robot_revision = os.environ.get("ROBOT_STATE_REVISION", "")
        compare_taranto = (bool(re.fullmatch(r"[a-f0-9]{40}", robot_revision))
                           and selected_from_environment(marker=taranto_field_review.MARKER))

        # A protected archive replay must perform the same comparison against
        # preceding Taranto originals as a scheduled acquisition.
        archive_push = (os.environ.get("GITHUB_EVENT_NAME") == "push"
                        and os.environ.get("GITHUB_REF") == "refs/heads/main"
                        and os.environ.get("GITHUB_JOB") == "successors")
        routine_delta = ((os.environ.get("GITHUB_EVENT_NAME") == "workflow_run" or archive_push)
                         and bool(re.fullmatch(r"[a-f0-9]{40}", robot_revision))
                         and taranto_field_review.changed_pair(jobs))

        def inspect(job):
            if (routine_delta or compare_taranto) and job["config"]["authority_key"] == "taranto":
                prior = taranto_field_review.prior_request(job)
                return inspect_job(job, store, prior_request=prior)
            return inspect_job(job, store)

        report = triage(jobs, inspect)
        if routine_delta or compare_taranto:
            report["taranto_comparison_revision"] = robot_revision
        frozen = frozen_biella_jobs(state, source_config)
        if frozen:
            latest = [j for j in jobs if j["config"]["authority_key"] == "biella"]
            # Do not repeat the same exact capture when the normal lane selected it.
            if ({(j["source_key"], j["captures"]["primary"]["state"]["capture_id"]) for j in frozen}
                    != {(j["source_key"], j["captures"]["primary"]["state"]["capture_id"]) for j in latest}):
                report["frozen_biella_replay"] = triage(
                    frozen, lambda job: inspect_job(job, store))["results"][0]
        # Reuse the frozen state, protected reader and existing private receipt.
        # No additional reads on scheduled runs or unrelated pushes.
        from . import paired_discovery
        paired = None
        if (re.fullmatch(r"[a-f0-9]{40}", robot_revision)
                and selected_from_environment(marker=paired_discovery.MARKER)):
            proofs, paired = paired_discovery.audit(state, store)
            report["paired_discovery"] = {
                "robot_revision": robot_revision, "proofs": proofs, "summary": paired,
            }
        transform.persist_operational_report(store, report)
    except Exception:
        print(json.dumps({"readiness_operational_status": "failed", "publications": 0, "approvals": 0}))
        return 1
    # Counts/dates/source content identities are safe operational metadata.
    # No names, row locators, raw text, provider coordinates or exception messages.
    print(json.dumps(public_summary(report), sort_keys=True))
    # Keep the optional discovery receipt independent of existing readiness
    # evidence, SQL availability and the outcome of unrelated quarantines.
    from . import rotating_coverage
    rotation = rotating_coverage.run_if_selected(
        state, store, robot_revision, os.environ.get("GITHUB_EVENT_NAME"), selected_from_environment)
    if rotation is not None:
        print(json.dumps(rotation, sort_keys=True))
    from . import avellino_livorno_review
    followup = avellino_livorno_review.run_if_selected(
        state, store, robot_revision, os.environ.get("GITHUB_EVENT_NAME"), selected_from_environment)
    if followup is not None:
        print(json.dumps(followup, sort_keys=True))
    from . import avellino_livorno_grid_census
    grid = avellino_livorno_grid_census.run_if_selected(
        state, store, robot_revision, os.environ.get("GITHUB_EVENT_NAME"), selected_from_environment)
    if grid is not None:
        print(json.dumps(grid, sort_keys=True))
        # A stored diagnostic can still report incomplete original/profile work.
        # Fail the selected follow-up instead of giving completion credit.
        if (grid.get("scope") == avellino_livorno_grid_census.BAND_SCOPE
                and not avellino_livorno_grid_census.band_review_complete(grid)):
            return 1
    from . import trento_vicenza_review
    december = trento_vicenza_review.run_if_selected(
        state, store, robot_revision, os.environ.get("GITHUB_EVENT_NAME"), selected_from_environment)
    if december is not None:
        print(json.dumps(december, sort_keys=True))
        if not trento_vicenza_review.complete(december):
            return 1
    from . import asti_oristano_review
    finite = asti_oristano_review.run_if_selected(
        state, store, source_config, robot_revision,
        os.environ.get("GITHUB_EVENT_NAME"), selected_from_environment)
    if finite is not None:
        print(json.dumps(finite, sort_keys=True))
        if not asti_oristano_review.complete(finite):
            return 1
    if routine_delta or compare_taranto:
        group = next(r for r in report["results"] if r["authority_key"] == "taranto")
        return int(group["status"] != "review_metadata_ready" or len(group["sources"]) != 2
                   or any("prior_rows" not in row.get("taranto_field_counts", {})
                          for row in group["sources"]))
    if paired is not None:
        print(json.dumps(paired, sort_keys=True))
        return int(not all(item["both_links_and_captures_verified"] for item in paired["results"]))
    return 0


def public_summary(report):
    """Closed source-level counters; private diagnostics can never expand logs."""
    numeric = {"sector_rows", "public_records", "identifier_coverage", "raw_identifier_only",
               "missing_application_dates", "missing_expiry_dates", "grouped_sector_repetitions",
               "dropped_date_rows", "unique_source_identities", "source_rows", "declared_count",
               "declared_count_delta", "blank_identifier_rows", "malformed_date_rows"}
    allowed = {"source_key", "status", "sha256", "bytes", "reference_date", "previous_reference_date",
               "date_basis", "parser", "parser_revision", "records", "physical_rows", "semantic_sha256",
               "original_and_capture_provenance_verified", "publication_approved", "error_type"}
    result = {"kind": report["kind"], "schema_version": 1, "publications": 0, "approvals": 0, "results": []}
    for group in report["results"]:
        safe = {"authority_key": group["authority_key"], "status": group["status"], "sources": []}
        for row in group.get("sources", []):
            projected = {k: v for k, v in row.items() if k in allowed}
            digest = row.get("public_records_sha256")
            if isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest):
                projected["public_records_sha256"] = digest
            for name in ("blank_names", "blank_activities"):
                value = row.get(name)
                if type(value) is int and value >= 0:
                    projected[name] = value
            diag = row.get("diagnostics", {})
            projected["quality_counts"] = {k: v for k, v in diag.items() if k in numeric and type(v) is int}
            projected["status_counts"] = {k: v for k, v in diag.get("status_counts", {}).items()
                if k in {"listed", "pending", "renewal_update_in_progress", "other_or_unknown"} and type(v) is int}
            fields = row.get("taranto_field_counts")
            if group["authority_key"] == "taranto" and isinstance(fields, dict):
                projected["taranto_field_counts"] = {
                    k: v for k, v in fields.items()
                    if k in taranto_field_review.COUNTERS and type(v) is int and v >= 0}
            delta = row.get("biella_documentary_delta")
            if isinstance(delta, dict) and delta.get("status") in {
                    "outside_frozen_pair", "comparison_requires_review", "documentary_comparison_ready"}:
                projected["biella_documentary_delta"] = {"status": delta["status"], **{
                    k: v for k, v in delta.items() if k in (_BIELLA_DELTA_COUNTERS | _BIELLA_FIELD_COUNTERS | _BIELLA_DISPOSITION_COUNTERS | _BIELLA_EDITORIAL_COUNTERS | _BIELLA_PROJECTION_COUNTERS | _BIELLA_EXCEPTION_SUMMARY_FIELDS)
                    and type(v) is int and v >= 0}}
            safe["sources"].append(projected)
        result["results"].append(safe)
    frozen = report.get("frozen_biella_replay")
    if isinstance(frozen, dict) and frozen.get("authority_key") == "biella":
        result["frozen_biella_replay"] = public_summary({
            "kind": report["kind"], "results": [frozen]})["results"][0]
    return result


if __name__ == "__main__": raise SystemExit(main())
