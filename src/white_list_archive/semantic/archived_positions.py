"""Private coordinates from ten exact editions, never from a current URL."""
from collections import defaultdict
from hashlib import sha256
import re
from typing import NamedTuple

from white_list_archive.parsers import biella_html, como_html, lodi_sheets, taranto_html
from white_list_archive.parsers import multi_prefecture_tables as pdf
from white_list_archive.publishing import public_national_registry as registry
from .edition_positions import _tables
from .position_contract import Edition


EDITIONS = {
    "aosta-listed": Edition("aosta", "aosta-ordinary", "listed", "aosta_listed", "2026-09-17", 241,
        "9e034f0e681d5352fe2c610982ca6726488e31db796e5e3d875e500edd9b18d9"),
    "aosta-applicants": Edition("aosta", "aosta-ordinary", "applicant", "aosta_applicants", "2026-09-17", 141,
        "34a6277e6b956a82d76279c283f6fb8d4fa75c7395b0897a4eefef88448db32a"),
    "biella-listed": Edition("biella", "biella-ordinary", "listed", "biella_html_listed", "2026-11-12", 132,
        "2f12c48f90ac54c3dc8f7039ede87377b98ed13e1adabfb81d0456f0d889b53a"),
    "biella-applicants": Edition("biella", "biella-ordinary", "applicant", "biella_html_applicants", "2026-11-12", 111,
        "2f12c48f90ac54c3dc8f7039ede87377b98ed13e1adabfb81d0456f0d889b53a"),
    "como-listed": Edition("como", "como-ordinary", "listed", "como_html_listed", "2026-11-10", 400,
        "f8ea7067f3e2218d9e5b9ff1994dc6f30ba8fca3518ee39cde4a5af7b4733900"),
    "como-applicants": Edition("como", "como-ordinary", "applicant", "como_html_applicants", "2026-11-10", 18,
        "afd73b6ee1286a4a4d8ac1cd26f2b44214c5b69150f87409bc612cdbc2241d8a"),
    "taranto-listed": Edition("taranto", "taranto-ordinary", "listed", "taranto_html_listed", "2026-11-06", 383,
        "013cc91b1a62e353e77ab0e773299b6c0ed25c930d9d26d9bd62ec4613ed9396"),
    "taranto-applicants": Edition("taranto", "taranto-ordinary", "applicant", "taranto_html_applicants", "2026-11-06", 226,
        "c873e011a424e278f91a1bf80abec69282fc5ea53d310aa7118e49693c81c970"),
    "lodi-listed": Edition("lodi", "lodi-ordinary", "listed", "lodi_listed", "2026-09-27", 169,
        "0cb78eec4e7c902a9ec9e6fa3b64ef52c276a2de32cd86cba3e59cf68775d945"),
    "lodi-applicants": Edition("lodi", "lodi-ordinary", "applicant", "lodi_applicants", "2026-09-21", 6,
        "c200e90a0410ba23fddee9d3ad0a5ac1532fec8dedfe0ec983eb2e94d0601a16"),
}
VERSIONS = {"aosta": "1", "biella": "2", "como": "2", "taranto": "1", "lodi": "6"}
HTML = {"biella": biella_html, "como": como_html, "taranto": taranto_html}


def check_selection(cfg, selected):
    key = cfg["source_key"]
    pin = EDITIONS[key]
    version = "1" if key == "lodi-applicants" else VERSIONS[pin.authority]
    if not pin.matches(cfg) or len(selected) != pin.count:
        raise ValueError("Unreviewed edition")
    lookup = {row["record_locator"]: row for row in selected}
    for i in range(1, pin.count + 1):
        row = lookup.get(f"{key}:{pin.day}:{i}")
        if (not row or type(row["source_row_ordinal"]) is not int or row["source_row_ordinal"] != i
                or row["capture_sha256"] != pin.sha or row["parser_name"] != pin.parser
                or row["parser_version"] != version
                or any(row[k] != cfg[k] for k in ("source_key", "authority_key", "register_key",
                    "population_scope", "reference_date", "source_page_url", "resource_url"))):
            raise ValueError("Unbound selected observation")
    return lookup


class Anchor(NamedTuple):
    position: str
    cells: tuple
    identifier_column: int  # One-based physical cell, name always in cell 1.


class _HTMLPositions(taranto_html._NestedTableParser):
    """Count opening tags, including empty tables/rows and Taranto layout tables."""
    def __init__(self):
        super().__init__()
        self.coordinates = {}
        self.table_count = 0

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        ctx = self._ctx()
        if tag == "table":
            self.table_count += 1
            ctx.update(table_number=self.table_count, row_number=0)
        elif tag == "tr" and ctx:
            ctx["row_number"] += 1
            self.coordinates[id(ctx["row"])] = f't{ctx["table_number"]}:r{ctx["row_number"]}'


def _html(path, area, applicant, batch):
    parser = _HTMLPositions()
    parser.feed(path.read_bytes().decode("utf-8"))
    parser.close()
    tables = parser.tables
    if parser._stack or tables != HTML[area]._tables(path):
        raise ValueError("HTML grid mismatch")

    def anchor(row):
        return Anchor(parser.coordinates[id(row)], tuple(row), 4 if area == "biella" else 3)

    if area == "biella":
        if not applicant:
            table = biella_html._find_listed_table(tables)
            groups = defaultdict(list)
            for section, activity, cells in biella_html._listed_rows(table):
                k = (*biella_html._source_identity(cells[0], cells[3]),
                     biella_html._listed_date(cells[4]), biella_html._listed_date(cells[5], allow_blank=True),
                     biella_html._listed_status(cells[6]))
                groups[k].append((section, activity, anchor(cells)))
            result = []
            for row in batch.records:
                k = (*biella_html._source_identity(row["name"], row["identifier_field_raw"]),
                     row["observed_listing_date"], row["observed_expiry_date"], row["source_status"])
                members = groups.pop(k, None)
                if (not members or list(dict.fromkeys(m[0] for m in members)) != row["source_fields"]["sections"]
                        or list(dict.fromkeys(m[1] for m in members)) != row["requested_activities"]):
                    raise ValueError("Sector evidence mismatch")
                result.append([m[2] for m in members])
            if groups:
                raise ValueError("Unbound sector")
            return result
        table = biella_html._find_applicant_table(tables)
        rows = [r for r in table if len(r) == 8 and r[0] and r[3]
                and biella_html._row_fold(r)[:7] != biella_html._APPLICANT_HEADER]
    elif area == "como":
        table = como_html._find_table(tables, applicant=applicant)
        rows = como_html._applicant_rows(table) if applicant else como_html._listed_rows(table)
    else:
        rows = taranto_html._find_rows(tables, applicant=applicant)
    return _single(batch, map(anchor, rows))


def _single(batch, anchors):
    """Exact cell evidence within one edition. Repeated keys cannot resolve by order."""
    lookup = {}
    for a in anchors:
        k = a.cells[0], a.cells[1], a.cells[a.identifier_column - 1]
        if k in lookup:
            raise ValueError("Ambiguous physical row")
        lookup[k] = a
    result = []
    for row in batch.records:
        key = row["name"], row["registered_office"], row["identifier_field_raw"]
        anchor = lookup.pop(key, None)
        if anchor is None:
            raise ValueError("Unbound physical row")
        result.append([anchor])
    if lookup:
        raise ValueError("Unassigned physical row")
    return result


def _aosta(path, applicant, batch):
    def anchors():
        for position, cells in _tables(path):
            if applicant:
                if len(cells) == 13 and pdf._DMY_FLEX.fullmatch(cells[9]):
                    yield Anchor(position, cells, 6)
            elif len(cells) == 8 and all(pdf._DMY_FLEX.fullmatch(v) for v in cells[5:7]):
                yield Anchor(position, cells, 4)
    if batch.diagnostics["date_rows"] != len(batch.records):
        raise ValueError("Missing date anchor")
    return _single(batch, anchors())


def _lodi(path, applicant, batch):
    """Verify every declared membership against the seven raw CSV cells."""
    rows = lodi_sheets._read_csv(path, expected_rows=batch.diagnostics["physical_rows"], label="position")
    result = []
    for r in batch.records:
        fields = r["source_fields"]
        if applicant:
            entries = [(fields["source_row"], (r["name"], r["registered_office"], r["secondary_office"],
                        r["identifier_field_raw"], fields["activities_raw"], fields["application_date_raw"],
                        fields["outcome_raw"]))]
        else:
            keys = ("name_raw", "registered_office_raw", "secondary_office_raw", "identifier_raw",
                    "listing_date_raw", "expiry_date_raw", "update_raw")
            entries = [(m["source_row"], tuple(m[k] for k in keys)) for m in fields["source_memberships"]]
        group = []
        for number, cells in entries:
            if type(number) is not int or not 1 <= number <= len(rows) or rows[number-1] != cells:
                raise ValueError("CSV membership mismatch")
            group.append(Anchor(f"r{number}", cells, 4))
        result.append(group)
    return result


def _read(path, cfg):
    area, parser = cfg["authority_key"], cfg["parser"]
    applicant = cfg["population_scope"] == "applicant"
    module = {"aosta": pdf, "lodi": lodi_sheets, **HTML}[area]
    batch = module.PARSERS[parser](path, cfg)
    registry._validate_batch(cfg, batch)
    if area == "lodi":
        groups = _lodi(path, applicant, batch)
        batch = registry._adapt_lodi_public_fields(batch, parser)
    elif area == "aosta":
        groups = _aosta(path, applicant, batch)
    else:
        groups = _html(path, area, applicant, batch)
    if (batch.diagnostics["parser"] != parser
            or sum(map(len, groups)) != batch.diagnostics.get("sector_rows", len(batch.records))):
        raise ValueError("Invalid source row balance")
    if cfg.get("semantic_sha256") and registry._semantic_digest(batch.records) != cfg["semantic_sha256"]:
        raise ValueError("Semantic evidence mismatch")
    return registry._apply_parser_lineage(batch, parser, "1").records, groups


def positions(path, cfg, selected):
    """Join through reviewed edition and full observation, including source-specific fields."""
    lookup = check_selection(cfg, selected)
    if sha256(path.read_bytes()).hexdigest() != cfg["sha256"]:
        raise ValueError("Different capture")
    parsed, groups = _read(path, cfg)
    area = cfg["authority_key"]
    seen = set()
    result = {}
    prefix = {"aosta": r"p[1-9]\d*:t[1-9]\d*:", "lodi": ""}.get(area, r"t[1-9]\d*:")
    for i, (row, group) in enumerate(zip(parsed, groups, strict=True), 1):
        locator = row["record_locator"]
        other = lookup.pop(locator, None)
        if not other:
            raise ValueError("Unexpected observation")
        # Lodi applicants were published with version 1. Preserve that lineage
        # and verify the full projection of the reviewed v6 reader separately.
        fields = {k: v for k, v in other["source_fields"].items()
                  if k not in ("physical_locator", "physical_locators")}
        if (not group or row["source_row_ordinal"] != i or row["parser_version"] != VERSIONS[area]
                or row != dict(other, parser_version=VERSIONS[area], source_fields=fields)):
            raise ValueError("Changed observation")
        for a in group:
            if (not re.fullmatch(prefix + r"r[1-9]\d*", a.position) or a.position in seen
                    or not 1 <= a.identifier_column <= len(a.cells)):
                raise ValueError("Invalid physical coordinate")
            seen.add(a.position)
        first = group[0]
        if (not row["name"] or row["name"] != first.cells[0]
                or row["identifier_field_raw"] != first.cells[first.identifier_column - 1]):
            raise ValueError("Different source cells")
        cells = {"name": first.position + ":c1"}
        if row["identifier_field_raw"]:
            cells["identifier_field_raw"] = first.position + f":c{first.identifier_column}"
        result[locator] = dict(capture_sha256=cfg["sha256"], positions=[a.position for a in group],
            precision="row", cells=cells, parser=cfg["parser"], version=row["parser_version"],
            selected_version=other["parser_version"], rule="archived-table-replay-v1")
    if lookup:
        raise ValueError("Incomplete observation replay")
    return result
