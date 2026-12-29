"""Private replay of page and row evidence omitted by an approved public adapter."""

import hashlib
import importlib
import re
from collections import Counter

from . import edition_positions

MODULES = {
    "roma": "roma_positioned",
    "caserta": "caserta_tables",
    "agrigento": "agrigento_positioned",
    "napoli": "napoli_tables",
    "foggia": "foggia_tables",
    "genova": "genova_tables",
    "frosinone": "frosinone_tables",
    "padova": "padova_tables",
    "trento": "trento_tables",
    "perugia": "perugia_tables_november",
    "torino": "torino_tables",
    "brescia": "brescia_openxml",
    "lecce": "lecce_tables",
}


# These readers emit exactly one record for each accepted anchor in page
# order. In particular, Asti *listed* groups multiple sectors and is excluded.
PAGE_PROFILES = {
    "asti-applicants": ("asti_positioned", "page_rows", 6),
    "avellino-applicants": ("avellino_positioned", "page_rows", 5),
    "avellino-listed": ("avellino_positioned", "page_rows", 9),
    "benevento-applicants": ("benevento_positioned", "page_rows", 16),
    "benevento-listed": ("benevento_positioned", "page_rows", 64),
    "laquila-applicants": ("laquila_tables", "page_counts", 46),
    "laquila-listed": ("laquila_tables", "page_counts", 24),
}


def _page_evidence(cfg, batch):
    """Use the verified reader's own page census. Never estimate a row."""
    _, field, pages = PAGE_PROFILES[cfg["source_key"]]
    counts = batch.diagnostics.get(field)
    if (batch.diagnostics.get("parser") != cfg["parser"]
            or not isinstance(counts, list) or len(counts) != pages
            or any(type(n) is not int or n < 0 for n in counts)
            or sum(counts) != len(batch.records)
            or len(batch.records) != cfg["expected_source_rows"]):
        raise ReplayMismatch("Invalid page census")
    numbers = (page for page, n in enumerate(counts, 1) for _ in range(n))
    return _attach_positions(batch.records, [
        {"index": i, "page": page} for i, page in enumerate(numbers, 1)
    ])


def replay_module(cfg):
    """Only enable approved roles for readers with mixed layouts."""
    if cfg["source_key"] in edition_positions.EDITIONS:
        return "edition_positions" if edition_positions.reviewed(cfg) else None
    if cfg["source_key"] in PAGE_PROFILES:
        area, kind = cfg["source_key"].rsplit("-", 1)
        if (cfg["authority_key"] == area and cfg["register_key"] == area + "-ordinary"
                and cfg["parser"] == area + "_" + kind
                and cfg["population_scope"] == ("listed" if kind == "listed" else "applicant")):
            return PAGE_PROFILES[cfg["source_key"]][0]
        return None
    if cfg["authority_key"] == "gorizia":
        if (cfg["source_key"] == "gorizia-applicants"
                and cfg["population_scope"] == "applicant"
                and cfg["register_key"] == "gorizia-ordinary"
                and cfg["parser"] == "gorizia_applicants"):
            return "gorizia_tables"
        return None
    return MODULES.get(cfg["authority_key"])


class ReplayMismatch(ValueError):
    """Fixed diagnostic codes only, safe to show in aggregate job output."""


def _positive(value):
    if type(value) is not int or value < 1:
        raise ReplayMismatch("Invalid source coordinate")
    return value


def _pointer(fields):
    if "source_locator" in fields:
        s = fields["source_locator"]
        if not re.fullmatch(r"p[1-9]\d*:(?:t[1-9]\d*:)?r[1-9]\d*", s):
            raise ReplayMismatch("Unknown page locator")
        return s
    p = _positive(fields.get("page", fields.get("source_page")))
    t = fields.get("table", fields.get("source_table"))
    r = fields.get(
        "row", fields.get("source_table_row", fields.get("source_row_on_page"))
    )
    return (
        f"p{p}"
        + (f":t{_positive(t)}" if t is not None else "")
        + (f":r{_positive(r)}" if r is not None else "")
    )


def pointers(fields):
    if "source_locators" in fields:
        return [_pointer({"source_locator": s}) for s in fields["source_locators"]]
    result = []
    for item in fields.get("source_memberships", [fields]):
        result.append(_pointer(item))
        for fragment in item.get("continuation_fragments", []):
            result.append(_pointer(fragment))
    return result


def reconcile(parsed, selected):
    """Match literal source observations in the pinned edition. No positional zip."""
    lookup = {r["record_locator"]: r for r in selected}
    if not lookup or len(lookup) != len(selected) or len(parsed) != len(selected):
        raise ReplayMismatch("Observation denominator mismatch")
    result = {}
    torino_positions = set()
    workbook_positions = set()
    lecce_positions = set()
    for raw in parsed:
        key = raw["record_locator"]
        if key not in lookup or key in result:
            raise ReplayMismatch("Ambiguous observation")
        row = lookup[key]
        if any(
            raw[k] != row[k]
            for k in (
                "source_key",
                "authority_key",
                "register_key",
                "reference_date",
                "capture_sha256",
                "population_scope",
                "source_row_ordinal",
                "name",
                "identifier_field_raw",
                "source_status",
                "observed_listing_date",
                "observed_expiry_date",
                "application_date",
            )
        ):
            raise ReplayMismatch("Changed observation")
        fields = raw["source_fields"]
        # The approved Genova applicant reader assembles six paired rows from
        # two tables on page 7. t0 denotes a virtual join, never a physical row.
        if row["source_key"] == "genova-applicants" and re.fullmatch(
            r"p7:t0:r[1-6]", fields.get("source_locator", "")
        ):
            locators = ["p7"]
        elif row["source_key"] == "gorizia-applicants":
            # The approved reader identifies the page of the unique identifier
            # anchor. Observation ordinals do not establish rows on that page.
            page = _positive(fields.get("page"))
            if page > 2:
                raise ReplayMismatch("Invalid Gorizia anchor page")
            locators = [f"p{page}"]
        elif row["source_key"] in {"torino-listed", "torino-applicants"}:
            # The pinned reader validates one table per page and removes the
            # header on page one. Its locator counts data rows, not headers.
            position = fields.get("physical_locator")
            if not isinstance(position, str) or not re.fullmatch(r"p[1-9]\d*:r[1-9]\d*", position):
                raise ReplayMismatch("Invalid Torino data-row coordinate")
            identity = (row["source_key"], position)
            if identity in torino_positions:
                raise ReplayMismatch("Repeated Torino data-row coordinate")
            torino_positions.add(identity)
            locators = [position]
        elif row["source_key"] in {"brescia-listed", "brescia-applicants"}:
            members = fields.get("private_workbook_rows")
            if not isinstance(members, list) or not members:
                raise ReplayMismatch("Missing workbook group membership")
            locators = []
            for n in members:
                position = f"s1:r{_positive(n)}"
                identity = (row["source_key"], position)
                if identity in workbook_positions:
                    raise ReplayMismatch("Repeated workbook source coordinate")
                workbook_positions.add(identity)
                locators.append(position)
        elif row["source_key"] in {"lecce-listed", "lecce-applicants"}:
            members = fields.get("private_source_locations")
            if not isinstance(members, list) or not members:
                raise ReplayMismatch("Missing Lecce source membership")
            if row["source_key"] == "lecce-applicants" and len(members) != 1:
                raise ReplayMismatch("Unexpected Lecce applicant membership")
            locators = []
            for member in members:
                if not isinstance(member, list) or len(member) != 2:
                    raise ReplayMismatch("Invalid Lecce source coordinate")
                page, index = member
                _positive(page)
                if type(index) is not int or index < 0:
                    raise ReplayMismatch("Invalid Lecce table row index")
                # The reviewed parser enumerates the full physical table,
                # including headers, at index zero. One table per page.
                position = f"p{page}:t1:r{index + 1}"
                identity = (row["source_key"], position)
                if identity in lecce_positions:
                    raise ReplayMismatch("Repeated Lecce source coordinate")
                lecce_positions.add(identity)
                locators.append(position)
        else:
            locators = pointers(fields)
        if not locators:
            raise ReplayMismatch("No matching coordinate")
        result[key] = {
            "capture_sha256": row["capture_sha256"],
            "positions": locators,
            "precision": "row" if all(":r" in s for s in locators) else "page",
            "parser": row["parser_name"],
            "version": row["parser_version"],
            "rule": "source-replay-v1",
        }
    return result


def _attach_positions(rows, anchors):
    """Enrich copies only where the parser orders every source record by ordinal."""
    bound = []
    if len(anchors) != len(rows):
        raise ReplayMismatch("Anchor denominator mismatch")
    for n, (row, anchor) in enumerate(zip(rows, anchors, strict=True), 1):
        if row["source_row_ordinal"] != n or anchor["index"] != n:
            raise ReplayMismatch("Anchor ordinal mismatch")
        fields = {"source_page": _positive(anchor["page"])}
        if "row" in anchor:
            fields["source_table"] = _positive(anchor["table"])
            fields["source_table_row"] = _positive(anchor["row"])
        bound.append({**row, "source_fields": fields})
    return bound


def replay(path, cfg, selected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != cfg["sha256"]:
        raise ReplayMismatch("Different capture")
    if cfg["source_key"] in edition_positions.EDITIONS:
        if not edition_positions.reviewed(cfg):
            raise ReplayMismatch("Unexpected edition")
        return edition_positions.positions(path, cfg, selected)
    authority = cfg["authority_key"]
    kind = {"listed": "listed", "applicant": "applicants"}[cfg["population_scope"]]
    if cfg["source_key"] != authority + "-" + kind:
        raise ReplayMismatch("Unexpected source")
    module_name = replay_module(cfg)
    if module_name is None:
        raise ReplayMismatch("Unsupported replay series")
    module = importlib.import_module("white_list_archive.parsers." + module_name)
    if cfg["source_key"] in PAGE_PROFILES:
        batch = module.PARSERS[cfg["parser"]](path, cfg)
        return reconcile(_page_evidence(cfg, batch), selected)
    parser = getattr(module, "parse_" + authority + "_" + kind)
    if authority == "brescia":
        batch = module.replay_september_positions(path, cfg)
    elif authority == "lecce":
        batch = parser(path, cfg, private_positions=True)
    else:
        batch = parser(path, cfg)
    parsed = batch.records
    if authority == "caserta":
        pages, width = (89, 9) if kind == "listed" else (68, 8)
        anchors = module._data_rows(path, pages=pages, width=width, population=kind)
        parsed = _attach_positions(parsed, anchors)
    elif authority == "agrigento":
        counts = batch.diagnostics["page_rows"]
        if (
            len(counts) != (63 if kind == "listed" else 16)
            or counts[0] != 0
            or any(type(n) is not int or n < 0 for n in counts)
        ):
            raise ReplayMismatch("Agrigento page profile mismatch")
        pages = [p for p, count in enumerate(counts, 1) for _ in range(count)]
        parsed = _attach_positions(
            parsed, [{"index": n, "page": p} for n, p in enumerate(pages, 1)]
        )
    return reconcile(parsed, selected)


def coverage(result):
    return dict(Counter(v["precision"] for v in result.values()))


def combined_coverage(baseline, totals):
    """Combine non-overlapping evidence only after every replay has completed."""
    row, page = totals.get("row", 0), totals.get("page", 0)
    if row + page > baseline["unavailable"]:
        raise ReplayMismatch("Replayed more observations than were missing")
    return {
        "observed": baseline["observed"],
        "derived": baseline["derived"],
        "replayed_row": row,
        "replayed_page": page,
        "unavailable": baseline["unavailable"] - row - page,
    }


def series_coverage(baseline, outcome=None):
    """Partition one selected edition without inferring evidence from a missing run.

    Replay results must account for every previously unlocated observation.
    Reasons describe the verification path, not defects in the source itself.
    """
    states = ("observed", "derived", "unavailable")
    if set(baseline) - set(states):
        raise ReplayMismatch("Unknown baseline position state")
    counts = {k: baseline.get(k, 0) for k in states}
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ReplayMismatch("Invalid position denominator")
    denominator = sum(counts.values())
    pending = counts["unavailable"]
    row = page = 0
    reason = "already_covered" if pending == 0 else "not_routed"
    if outcome is not None:
        if set(outcome) == {"failure"}:
            if pending == 0:
                raise ReplayMismatch("Unexpected replay failure")
            reason = "replay_failed"
        elif set(outcome) == {"already_covered"}:
            if pending or type(outcome["already_covered"]) is not int or outcome["already_covered"] != denominator:
                raise ReplayMismatch("Already-covered denominator mismatch")
        elif len(outcome) == 1 and next(iter(outcome)) in {
            "unsupported_resource", "missing_original", "unavailable", "changed_or_unverified",
            "unavailable_access_denied", "unavailable_http_missing",
            "unavailable_rate_limited", "unavailable_timeout",
            "unavailable_service_error", "unavailable_other_http", "unavailable_transport",
        }:
            reason, held = next(iter(outcome.items()))
            if type(held) is not int or held != pending or not pending:
                raise ReplayMismatch("Held position denominator mismatch")
        elif outcome and set(outcome) <= {"row", "page"}:
            row, page = outcome.get("row", 0), outcome.get("page", 0)
            if any(type(n) is not int or n < 0 for n in (row, page)) or row + page != pending or not pending:
                raise ReplayMismatch("Replayed position denominator mismatch")
            reason = "replayed"
        else:
            raise ReplayMismatch("Unclassified replay result")
    return {
        "denominator": denominator,
        "observed": counts["observed"],
        "derived": counts["derived"],
        "replayed_row": row,
        "replayed_page": page,
        "unavailable": pending - row - page,
        "reason": reason,
    }


def scope_position_coverage(sources, ledger):
    """Aggregate a verified series partition by authority, register and population.

    Combined sources retain their population scope, rather than being counted
    in both populations. A verification hold is not a missing source or a
    recovered locator. Only aggregate counts and public scope keys are emitted.
    """
    if set(sources) != set(ledger):
        raise ReplayMismatch("Scope coverage series mismatch")
    fields = ("observed", "derived", "replayed_row", "replayed_page", "unavailable")
    holds = {
        "not_routed", "replay_failed", "unsupported_resource", "missing_original",
        "changed_or_unverified", "unavailable", "unavailable_access_denied",
        "unavailable_http_missing", "unavailable_rate_limited", "unavailable_timeout",
        "unavailable_service_error", "unavailable_other_http", "unavailable_transport",
    }
    groups = {}
    for key, source in sources.items():
        scope = tuple(source.get(k) for k in (
            "authority_key", "register_key", "population_scope"
        ))
        if source.get("source_key") != key or any(
            not isinstance(v, str) or not v for v in scope
        ):
            raise ReplayMismatch("Invalid scope coverage metadata")
        counts = ledger[key]
        values = {k: counts.get(k) for k in ("denominator", *fields)}
        if any(type(n) is not int or n < 0 for n in values.values()) or (
            sum(values[k] for k in fields) != values["denominator"]
        ):
            raise ReplayMismatch("Scope coverage denominator mismatch")
        if counts.get("unavailable"):
            if counts.get("reason") not in holds:
                raise ReplayMismatch("Unknown scope coverage hold")
        elif counts.get("reason") not in {"already_covered", "replayed"}:
            raise ReplayMismatch("Unexpected scope coverage hold")
        group = groups.setdefault(scope, {
            "authority_key": scope[0], "register_key": scope[1],
            "population_scope": scope[2], "series": 0,
            **dict.fromkeys(values, 0), "unavailable_by_reason": Counter(),
        })
        group["series"] += 1
        for field, value in values.items():
            group[field] += value
        if values["unavailable"]:
            group["unavailable_by_reason"][counts["reason"]] += values["unavailable"]
    result = []
    for group in groups.values():
        group["unavailable_by_reason"] = dict(sorted(group["unavailable_by_reason"].items()))
        if sum(group["unavailable_by_reason"].values()) != group["unavailable"]:
            raise ReplayMismatch("Scope coverage hold mismatch")
        result.append(group)
    return sorted(result, key=lambda g: (
        g["unavailable"] == 0, g["unavailable"],
        g["authority_key"], g["register_key"], g["population_scope"]
    ))
