"""Reconcile Taranto HTML cells with the closed observation contract.

Only aggregate counts leave the protected reader. Matching source text across
pages measures repeated evidence, never business identity or legal events.
"""
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import tempfile

from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest

MARKER = "Reconcile Taranto archived fields and exception continuity"
COUNTERS = frozenset({
    "checked_rows", "blank_office_rows", "blank_identifier_rows", "blank_date_cells",
    "raw_only_rows", "raw_only_short_numeric_rows", "structured_16_rows",
    "identifier_shape_rows", "other_field_shape_rows", "email_shape_rows",
    "malformed_listing_cells", "malformed_expiry_cells", "malformed_application_cells",
    "malformed_rows", "section_count", "section_residual_rows", "blank_section_rows",
    "duplicate_section_rows", "prior_rows", "same_substantive_rows",
    "current_unmatched_rows", "prior_unmatched_rows", "new_raw_only_contexts",
    "new_malformed_contexts", "new_identifier_shape_contexts", "new_other_shape_contexts",
    "new_identifier_shapes", "new_other_field_shapes",
})
_SECTIONS = frozenset("I II III IV V VI VII VIII IX X".split())
_NOTES = {"": "listed", "in fase di aggiornamento": "renewal_update_in_progress",
          "in fase di rinnovo": "renewal_update_in_progress"}
_TOKEN = re.compile(r"(?<![A-Z0-9])[A-Z0-9]{16}(?![A-Z0-9])", re.I | re.ASCII)
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_EXCLUDED = {"record_locator", "source_row_ordinal", "reference_date", "capture_sha256"}


def _date(raw):
    if re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", raw):
        day, month, year = map(int, raw.split("/"))
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            pass
    return ""


def _occurrences():
    return {key: Counter() for key in ("substantive", "raw_only_contexts",
            "malformed_contexts", "identifier_shape_contexts", "other_shape_contexts",
            "identifier_shapes", "other_field_shapes")}


def reconcile(cells, records, cfg):
    """Independently check every value and retain comparison keys in memory only."""
    listed = cfg["population_scope"] == "listed"
    kind = "listed" if listed else "applicants"
    if (cfg["population_scope"] not in {"listed", "applicant"}
            or cfg["source_key"] != "taranto-" + kind or cfg["parser"] != "taranto_html_" + kind
            or cfg["authority_key"] != "taranto" or cfg["register_key"] != "taranto-ordinary"
            or not cells or len(cells) != len(records)):
        raise ValueError("Inconsistent Taranto population or physical denominator")
    counts = Counter(malformed_listing_cells=0, malformed_expiry_cells=0, malformed_application_cells=0)
    seen = _occurrences()
    sectors = set()
    for ordinal, (values, record) in enumerate(zip(cells, records, strict=True), 1):
        name, office, raw = values[:3]
        note = values[6] if listed else ""
        section = values[5 if listed else 3]
        tokens = [s.upper() for s in re.findall(r"\b[IVX]+\b", section, re.I)]
        if not set(tokens) <= _SECTIONS:
            raise ValueError("Unrecognised section number")
        residual = re.sub(r"\b[IVX]+\b", "", section, flags=re.I)
        counts["section_residual_rows"] += bool(re.search(r"[\w@]", residual))
        counts["duplicate_section_rows"] += len(set(tokens)) != len(tokens)
        counts["blank_section_rows"] += not tokens
        sectors.update(tokens)
        activities = ["Sezione " + token for token in tokens]
        fields = {"sections": activities}
        if listed:
            fields["notes"] = [note] if note else []
        dates = {"listing": "", "expiry": "", "application": ""}
        malformed = []
        dates_raw = {"listing": values[3], "expiry": values[4]} if listed else {"application": values[4]}
        for key, text in dates_raw.items():
            fields[key + "_date_raw_variants"] = [text] if text else []
            dates[key] = _date(text)
            counts["blank_date_cells"] += not text
            if text and not dates[key]:
                counts["malformed_" + key + "_cells"] += 1
                malformed.append((key, text))
        if listed:
            fields["malformed_date_pairs"] = [k + "=" + t for k, t in malformed]
        # Check the documented lexical extraction. No padding, checksum repair
        # or assertion about the person or organisation behind the token.
        identifiers = []
        for piece in re.split(r"[\s·;,]+", raw):
            value = re.sub(r"[^A-Za-z0-9]", "", piece).upper()
            if re.fullmatch(r"[0-9]{11}|[A-Z0-9]{16}", value) and value not in identifiers:
                identifiers.append(value)
        expected = {key: cfg[key] for key in ("source_key", "authority_key", "authority_name",
                    "register_key", "register_name", "population_scope", "reference_date",
                    "source_page_url", "resource_url")}
        expected.update(
            source_row_ordinal=ordinal,
            record_locator=f"{cfg['source_key']}:{cfg['reference_date']}:{ordinal}",
            capture_sha256=cfg["sha256"], parser_name=cfg["parser"], parser_version="1",
            name=name, registered_office=office, secondary_office="", identifier_field_raw=raw,
            identifiers=identifiers, requested_activities=activities,
            requested_activities_raw=" · ".join(activities), outcome_raw=note,
            source_status=_NOTES[note.casefold()] if listed else "pending",
            application_date=dates["application"], observed_listing_date=dates["listing"],
            observed_expiry_date=dates["expiry"], registration_date="", decision_date="",
            primary_date=dates["listing" if listed else "application"],
            primary_date_label="Data iscrizione" if listed else "Data presentazione istanza",
            source_fields=fields,
        )
        if record != expected or public_record(record) != expected:
            raise ValueError("Taranto field or lineage mismatch")
        context = (cfg["population_scope"], name, raw)
        key = json.dumps({k: v for k, v in record.items() if k not in _EXCLUDED}, sort_keys=True)
        seen["substantive"][key] += 1
        counts["checked_rows"] += 1
        counts["blank_office_rows"] += not office
        counts["blank_identifier_rows"] += not raw
        counts["malformed_rows"] += bool(malformed)
        # One context per cell. Correcting an expiry must not manufacture a
        # new finding for an unchanged listing date on the same row.
        seen["malformed_contexts"].update((context, field, text) for field, text in malformed)
        if raw and not identifiers:
            seen["raw_only_contexts"][context] += 1
            counts["raw_only_rows"] += 1
            counts["raw_only_short_numeric_rows"] += bool(re.fullmatch(r"[0-9]{1,10}", raw))
        # Search raw cells as well as tokens the parser constructed. Never
        # count the same spelling twice just because it has two projections.
        structured = {v for v in identifiers if len(v) == 16}
        shapes = structured | set(_TOKEN.findall(raw.upper()))
        others = {(i, token) for i, text in enumerate(values) if i != 2
                  for token in _TOKEN.findall(text.upper())}
        counts["structured_16_rows"] += bool(structured)
        counts["identifier_shape_rows"] += bool(shapes)
        counts["other_field_shape_rows"] += bool(others)
        counts["email_shape_rows"] += any(_EMAIL.search(text) for text in values)
        seen["identifier_shapes"].update(shapes)
        seen["other_field_shapes"].update(others)
        seen["identifier_shape_contexts"].update((context, v) for v in shapes)
        seen["other_shape_contexts"].update((context, v) for v in others)
    counts["section_count"] = len(sectors)
    return dict(counts), seen


def compare(current, previous):
    """Use multiset subtraction, retaining duplicate observations and field positions."""
    new, old = current["substantive"], previous["substantive"]
    return {
        "prior_rows": old.total(), "same_substantive_rows": (new & old).total(),
        "current_unmatched_rows": (new - old).total(), "prior_unmatched_rows": (old - new).total(),
        **{"new_" + key: (current[key] - previous[key]).total()
           for key in current if key != "substantive"},
    }


def prior_request(job, root=Path('data')):
    """Use a fulfilled request only while this exact source is selected."""
    from .replay_queue import pending
    cfg = job['config']
    publication = root/'publication'
    selector = json.loads((publication/'public_snapshot.json').read_bytes())
    ledger = json.loads((root/'monitoring/national_coverage.json').read_bytes())
    selected = ledger['selected_publication']
    sources = [s for row in ledger['prefectures'] if row['authority_key'] == 'taranto'
               for s in row['selected_public_sources'] if s['source_key'] == job['source_key']]
    if (selected['release_tag'] != selector['release_tag']
            or selected['registry_sha256'] != selector['files']['registry.json']['sha256']
            or len(sources) != 1
            or any(sources[0][field] != cfg[field] for field in
                   ('source_key', 'register_key', 'population_scope', 'parser', 'sha256', 'reference_date'))):
        raise ValueError('Taranto comparison requires the selected source')
    active = set(pending(publication))
    prior = []
    for path in (publication/'archive_replay_requests').glob('*.json'):
        if path not in active:
            request = json.loads(path.read_bytes())
            if cfg in request['config']['sources']:
                prior.append(request)
    if len(prior) != 1:
        raise ValueError('Missing or ambiguous completed source review')
    return prior[0]


def changed_pair(jobs):
    """The ordinary robot successor already has the two latest archived inputs."""
    pair = [j for j in jobs if j['config']['authority_key'] == 'taranto']
    return (len(pair) == 2 and {j['source_key'] for j in pair} == {'taranto-listed', 'taranto-applicants'}
            and all(set(j['captures']) == {'primary'} for j in pair)
            and any(j['captures']['primary']['state']['sha256'] != j['config']['sha256'] for j in pair))


def prior_evidence(store, cfg, request, captured_at):
    """Rebuild the previous approved source only for a designated comparison."""
    from .release_readiness import explicit_update_date, taranto_evidence_rows
    from white_list_archive.publishing import public_national_registry as registry

    key = cfg["source_key"]
    if [s for s in request["config"]["sources"] if s["source_key"] == key] != [cfg]:
        raise ValueError("Review does not describe the baseline")
    pin = request["changes"][key]
    raw = store.read_digest_verified(cfg["sha256"])
    if (hashlib.sha256(raw).hexdigest() != cfg["sha256"] or cfg["sha256"] != pin["sha256"]
            or explicit_update_date(raw, captured_at) != cfg["reference_date"]
            or cfg["reference_date"] != pin["reference_date"]):
        raise ValueError("Previous original or reference date mismatch")
    with tempfile.TemporaryDirectory(prefix="taranto-prior-") as directory:
        path = Path(directory) / "prior.html"
        path.write_bytes(raw)
        cells = taranto_evidence_rows(path, cfg["population_scope"])
        batch = registry._parse_source(path, cfg)
        _, seen = reconcile(cells, batch.records, cfg)
    if (len(cells) != pin["count"] or len(cells) != cfg["expected_source_rows"]
            or registry._semantic_digest(batch.records) != cfg["semantic_sha256"]
            or records_digest(batch.records) != pin["records_sha256"]):
        raise ValueError("Previous interpretation mismatch")
    return seen
