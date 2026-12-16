"""Private, source-pinned partition. Only the reviewed company projection can leave staging."""
from collections import Counter, defaultdict
from hashlib import sha256

from .multi_prefecture_tables import ParsedBatch, _record
from ..publishing.public_contract import public_record

VERSION = "1"
ROLES = ("listed", "applicant")
TOTALS = {"oristano": (353, 19), "savona": (438, 27)}
PARSERS = {f"selective_{key}_{role}" for key in TOTALS for role in ROLES}


def config(key, role):
    n = TOTALS[key][ROLES.index(role)]
    if key == "oristano":
        from .oristano_ods import config as original
        cfg = original(role)
    else:
        from ..acquisition import savona_intake as sv
        _, filename, digest, _ = next(x for x in sv.qa.SAVONA_DECEMBER_SOURCES if x[0] == role)
        cfg = dict(source_key="savona-" + ("listed" if role == "listed" else "applicants"),
                   authority_key=key, authority_name="Prefettura di Savona",
                   register_key="savona-ordinary", register_name="White List ordinaria",
                   population_scope=role, reference_date="2026-12-03", last_source_update="2026-12-03",
                   last_source_update_basis="Dated footer on every page of the linked PDF.",
                   source_page_url="https://prefettura.interno.gov.it/it/prefetture/savona/evidenza/white-list",
                   resource_url="https://prefettura.interno.gov.it/sites/default/files/0/2026-12/"+filename,
                   sha256=digest, approval_mode="raw_sha256")
    return dict(cfg, parser=f"selective_{key}_{role}", expected_source_rows=n)


def partition(cfg, items):
    """Retain one private locator per observation. Block every side of an identity conflict."""
    from .oristano_ods import _valid_number as valid_number
    identities = defaultdict(set)
    for locator, name, number, status, reason, section in items:
        if number:
            identities[number].add(name.casefold())
    if (len(items) != cfg["expected_source_rows"] or not items
            or len({i[0] for i in items}) != len(items) or any(not i[0] for i in items)):
        raise ValueError("Incomplete physical partition")
    records, counts = [], Counter()
    for i, (locator, name, number, status, reason, section) in enumerate(items, 1):
        if not reason:
            if not valid_number(number) or len(identities[number]) != 1:
                reason = "identity"
            elif status not in {"listed", "pending", "renewal_update_in_progress"}:
                reason = "status"
        counts[reason or "candidate"] += 1
        row = _record(cfg, i, name="" if reason else name, identifier_raw="" if reason else number,
                      status="other_or_unknown" if reason else status,
                      activities=["Sezione "+section] if not reason and section else [],
                      source_fields={"physical_locator": locator})
        row.update(parser_name=cfg["parser"], parser_version=VERSION)
        records.append(public_record(row))
    return records, dict(counts)


def oristano(body, role):
    from . import oristano_ods as od
    book = od.intake._read_book(body, role)
    rows, report = od._project(book, role)
    # Quarantine the entire unheaded worksheet including both leading cells.
    # No interpretation of the unknown caption or inheritance from another sheet.
    if role == "listed":
        if (len(book.held) != 2 or not all(p.sheet == 2 and od.intake._heading(p)
                and next(iter(p.cells.values())).merged and p.row < min(
                    r.slot.row for r in book.records if r.slot.sheet == 2) for p in book.held)
                or sum(not r.header_bound for r in book.records) != 70
                or any((r.slot.sheet == 2) == r.header_bound for r in book.records)):
            raise ValueError("Unexpected exception worksheet")
    if (not report["trial_structure_verified"] or book.counts["nonempty"] !=
            (390 if role == "listed" else 79)):
        raise ValueError("Unexpected ODS layout")
    items = [(row["source_fields"]["physical_locator"], r.name, r.raw_identifier,
              row["source_status"], "worksheet" if not r.header_bound else
              "identity" if not row["identifier_field_raw"] else "", r.section)
             for row, r in zip(rows, book.records, strict=True)]
    return partition(config("oristano", role), items)


def savona(body, role):
    from ..acquisition import savona_intake as sv
    records, signals = sv._read(body, role)
    sv._summarise(records, role)
    held = set()
    comparison = sv._cross_check(body, records, held)
    n = len(records)
    if (signals.get("footer_update_date") != "2026-12-03"
            or signals["counts"]["role_in_title_rows"] != sv._PROFILE[role][0]
            or comparison["rows"] != n or comparison["ordinal_matches"] != n
            or comparison["all_cells_match"] + len(held) != n
            or (role == "listed" and not sv._confirmed_wording(records, comparison))):
        raise ValueError("Incomplete independent readings")
    items = []
    for r in records:
        reason = "reader" if (r.page, r.row) in held else ""
        if not reason and role == "applicant":
            reason = "status"
        items.append((f"page-{r.page}!{r.row}", sv._text(r.cells[1]), sv._text(r.cells[4]),
                      r.status_candidate, reason, ""))
    return partition(config("savona", role), items)


def read(body, cfg):
    key, role = cfg["authority_key"], cfg["population_scope"]
    if cfg != config(key, role) or sha256(body).hexdigest() != cfg["sha256"]:
        raise ValueError("Unexpected selective input")
    return (oristano if key == "oristano" else savona)(body, role)


def parse(path, cfg):
    rows, counts = read(path.read_bytes(), cfg)
    return ParsedBatch(rows, dict(parser=cfg["parser"], parser_version=VERSION,
                                  public_records=len(rows), source_rows=len(rows), partition=counts))
