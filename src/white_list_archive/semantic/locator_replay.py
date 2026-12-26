"""Private replay of page and row evidence omitted by an approved public adapter."""

import hashlib
import importlib
import re
from collections import Counter

MODULES = {
    "roma": "roma_positioned",
    "napoli": "napoli_tables",
    "foggia": "foggia_tables",
    "genova": "genova_tables",
    "frosinone": "frosinone_tables",
    "padova": "padova_tables",
    "trento": "trento_tables",
    "perugia": "perugia_tables_november",
}


def _positive(value):
    if type(value) is not int or value < 1:
        raise ValueError("Invalid source coordinate")
    return value


def _pointer(fields):
    if "source_locator" in fields:
        s = fields["source_locator"]
        if not re.fullmatch(r"p[1-9]\d*:(?:t[1-9]\d*:)?r[1-9]\d*", s):
            raise ValueError("Unknown page locator")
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
        raise ValueError("Observation denominator mismatch")
    result = {}
    for raw in parsed:
        key = raw["record_locator"]
        if key not in lookup or key in result:
            raise ValueError("Ambiguous observation")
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
            raise ValueError("Changed observation")
        locators = pointers(raw["source_fields"])
        if not locators:
            raise ValueError("No matching coordinate")
        result[key] = {
            "capture_sha256": row["capture_sha256"],
            "positions": locators,
            "precision": "row" if all(":r" in s for s in locators) else "page",
            "parser": row["parser_name"],
            "version": row["parser_version"],
            "rule": "source-replay-v1",
        }
    return result


def replay(path, cfg, selected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != cfg["sha256"]:
        raise ValueError("Different capture")
    authority = cfg["authority_key"]
    kind = {"listed": "listed", "applicant": "applicants"}[cfg["population_scope"]]
    if cfg["source_key"] != authority + "-" + kind:
        raise ValueError("Unexpected source")
    module = importlib.import_module("white_list_archive.parsers." + MODULES[authority])
    parser = getattr(module, "parse_" + authority + "_" + kind)
    return reconcile(parser(path, cfg).records, selected)


def coverage(result):
    return dict(Counter(v["precision"] for v in result.values()))
