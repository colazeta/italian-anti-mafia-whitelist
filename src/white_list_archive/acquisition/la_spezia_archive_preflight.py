"""Read-only, bounded structural QA of archived La Spezia White List HTML.

This source-only diagnostic never approves editions, legal statuses, identities,
dates or public data. Original text and row values never appear in the receipt.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
import re

from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

# Archived official population pages in robot-state@7ec6f97. These are
# HTML response originals, NOT dated or approved SourceEditions.
PINS = (
    ("listed", "4b668d585797c537c1d4f7dc27e7f8733dbe568914668829d88f5ad09e02f7c9", 147017),
    ("applicant", "50cc45c03517013084d626a1415ca5bd003579c1594ebc65273cad37cb690f8d", 83851),
)
ROBOT_REVISION = "7ec6f97"
LATEST_REVIEW_REVISION = "d59c67677586b0b6cb373d69bcdcb1713fc0d1bd"
LATEST_PINS = (
    ("listed", "c99bb76cb85d13bc7dcd4c92819591b96121fb0390a4671f021d16e4e8c797bd", 147048),
    ("applicant", "f8a80612da73298d21812bbc966e5cf5b351d8f8b7d1aca246791f7621b494e0", 83852),
)
MAX_HTML_BYTES = 500_000
MAX_TABLE_ROWS = 20_000
MAX_TABLES = 128
MAX_COLUMNS = 60
MAX_CELL_CHARS = 20_000
_HEADER_CUES = {
    "name": re.compile(r"ragione\s+sociale|denominazione", re.I),
    "identifier": re.compile(r"partita\s+i\.?v\.?a\.?|codice\s+fiscale", re.I),
    "sector": re.compile(r"attivit[aà]|settore|sezione", re.I),
    "date": re.compile(r"data\s+(?:iscrizione|presentazione|scadenza)", re.I),
    "outcome": re.compile(r"\besito\b", re.I),
}
_TITLE_CUE = {
    "listed": re.compile(r"ditte\s+iscritte|imprese\s+iscritte", re.I),
    "applicant": re.compile(r"richiest[oa]\s+iscrizione|hanno\s+richiesto\s+iscrizione", re.I),
}


# Only structural heading hints. A label is never a sector attribution.
_SECTION_CUE = re.compile(r"\bsezione\s*(?:n[.]?\s*)?(?:\d{1,2}|[IVXLCDM]{1,5})(?=\b|[.):])", re.I)


class _Structure(HTMLParser):
    """Retain only row/heading text until it has been reduced to safe counts."""

    def __init__(self, population: str):
        super().__init__(convert_charrefs=True)
        if population not in _TITLE_CUE:
            raise ValueError("Unrecognised population")
        self.population = population
        self.table_depth = 0
        self.row_open = False
        self.cell_tag = None
        self.cell_parts: list[str] = []
        self.row_cells: list[str] = []
        self.heading = None
        self.heading_parts: list[str] = []
        self.h1_population_cue = False
        self.section_heading_cues = 0
        self.section_label_cues = 0
        self.pending_section_labels = 0
        self.emphasis_tag = None
        self.emphasis_parts: list[str] = []
        self.tables = 0
        self.table_profiles: list[dict] = []
        self.active_table: dict | None = None
        self.row_has_th = False
        self.rows = 0
        self.nonblank_rows = 0
        self.multicell_rows = 0
        self.header_rows = 0
        self.possible_data_rows = 0
        self.columns = Counter()
        self.header_cues = Counter()

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.table_depth += 1
            if self.table_depth != 1:
                raise ValueError("Nested HTML tables need separate review")
            if self.tables >= MAX_TABLES:
                raise ValueError("Excessive number of HTML tables")
            self.tables += 1
            pending_labels = self.pending_section_labels
            self.pending_section_labels = 0
            self.active_table = {
                "table_ordinal": self.tables,
                "preceding_section_label_cues": pending_labels,
                "physical_rows": 0, "nonblank_rows": 0,
                "th_tag_rows": 0, "header_shaped_rows": 0,
                "possible_data_shaped_rows_not_records": 0,
                "row_widths": Counter(), "header_cues": Counter(),
            }
        elif tag == "tr" and self.table_depth == 1:
            if self.row_open:
                raise ValueError("Nested HTML rows need separate review")
            self.row_open = True
            self.row_cells = []
            self.row_has_th = False
        elif tag in ("th", "td") and self.row_open:
            if self.cell_tag is not None:
                raise ValueError("Nested HTML cells need separate review")
            self.cell_tag = tag
            if tag == "th":
                self.row_has_th = True
            self.cell_parts = []
        elif tag in ("h1", "h2", "h3", "h4") and self.table_depth == 0:
            if self.heading is None:
                self.heading = tag
                self.heading_parts = []
        elif (tag in ("strong", "b") and self.table_depth == 0
              and self.heading is None and self.emphasis_tag is None):
            self.emphasis_tag = tag
            self.emphasis_parts = []

    def handle_data(self, data):
        if self.cell_tag is not None:
            self.cell_parts.append(data)
            if sum(map(len, self.cell_parts)) > MAX_CELL_CHARS:
                raise ValueError("Oversized HTML table cell")
        elif self.heading is not None:
            self.heading_parts.append(data)
            if sum(map(len, self.heading_parts)) > MAX_CELL_CHARS:
                raise ValueError("Oversized HTML heading")
        elif self.emphasis_tag is not None:
            self.emphasis_parts.append(data)
            if sum(map(len, self.emphasis_parts)) > MAX_CELL_CHARS:
                raise ValueError("Oversized HTML emphasis")

    def handle_endtag(self, tag):
        if self.cell_tag == tag:
            if len(self.row_cells) >= MAX_COLUMNS:
                raise ValueError("Excessive table width")
            self.row_cells.append(" ".join(" ".join(self.cell_parts).split()))
            self.cell_parts = []
            self.cell_tag = None
        elif tag == "tr" and self.row_open:
            if self.cell_tag is not None:
                raise ValueError("Unclosed HTML cell")
            self._finish_row()
            self.row_open = False
            self.row_cells = []
            self.row_has_th = False
        elif tag == "table" and self.table_depth:
            if self.row_open:
                raise ValueError("Unclosed HTML row")
            if self.active_table is None:
                raise ValueError("Missing HTML table profile")
            profile = self.active_table
            self.table_profiles.append({
                **{k: v for k, v in profile.items()
                   if k not in ("row_widths", "header_cues")},
                "row_widths": dict(sorted(profile["row_widths"].items())),
                "header_cues": dict(sorted(profile["header_cues"].items())),
            })
            self.active_table = None
            self.table_depth -= 1
        elif tag == self.heading:
            value = " ".join(" ".join(self.heading_parts).split())
            if tag == "h1" and _TITLE_CUE[self.population].search(value):
                self.h1_population_cue = True
            self._record_section_label(value, from_heading=True)
            self.heading = None
            self.heading_parts = []
        elif tag == self.emphasis_tag:
            value = " ".join(" ".join(self.emphasis_parts).split())
            self._record_section_label(value, from_heading=False)
            self.emphasis_tag = None
            self.emphasis_parts = []

    def _record_section_label(self, value: str, *, from_heading: bool):
        if _SECTION_CUE.search(value):
            self.section_label_cues += 1
            self.pending_section_labels += 1
            if from_heading:
                self.section_heading_cues += 1

    def _finish_row(self):
        if self.active_table is None:
            raise ValueError("Missing HTML table during row audit")
        profile = self.active_table
        profile["physical_rows"] += 1
        self.rows += 1
        if self.rows > MAX_TABLE_ROWS:
            raise ValueError("Excessive HTML table rows")
        width = len(self.row_cells)
        if width > MAX_COLUMNS:
            raise ValueError("Excessive HTML table width")
        self.columns[str(width)] += 1
        profile["row_widths"][str(width)] += 1
        if self.row_has_th:
            profile["th_tag_rows"] += 1
        filled = [value for value in self.row_cells if value]
        if filled:
            self.nonblank_rows += 1
            profile["nonblank_rows"] += 1
        if len(filled) >= 2:
            self.multicell_rows += 1
        # Mark header-shaped rows as such; never turn a row into an approved
        # observation or infer distinct legal entities from repeated sectors.
        joined = " ".join(self.row_cells)
        cues = [key for key, regex in _HEADER_CUES.items()
                if regex.search(joined)]
        if len(cues) >= 2:
            self.header_rows += 1
            self.header_cues.update(cues)
            profile["header_shaped_rows"] += 1
            profile["header_cues"].update(cues)
        elif filled:
            self.possible_data_rows += 1
            profile["possible_data_shaped_rows_not_records"] += 1

    def summary(self) -> dict:
        if self.table_depth or self.row_open or self.cell_tag is not None:
            raise ValueError("Unclosed HTML table structure")
        if len(self.table_profiles) != self.tables or self.active_table is not None:
            raise ValueError("Unreconciled HTML table profiles")
        if sum(p["preceding_section_label_cues"] for p in self.table_profiles) + self.pending_section_labels != self.section_label_cues:
            raise ValueError("Unreconciled structural section label hints")
        if any(sum(p[key] for p in self.table_profiles) != total for key, total in (
            ("physical_rows", self.rows), ("nonblank_rows", self.nonblank_rows),
            ("header_shaped_rows", self.header_rows),
            ("possible_data_shaped_rows_not_records", self.possible_data_rows),
        )):
            raise ValueError("HTML table profile totals disagree")
        return {
            "html_tables": self.tables,
            "table_profiles": self.table_profiles,
            "physical_table_rows": self.rows,
            "nonblank_table_rows": self.nonblank_rows,
            "multicell_table_rows": self.multicell_rows,
            "header_shaped_rows": self.header_rows,
            "possible_data_shaped_rows_not_records": self.possible_data_rows,
            "row_widths": dict(sorted(self.columns.items())),
            "header_cues_in_header_shaped_rows": dict(sorted(self.header_cues.items())),
            "population_h1_cue": self.h1_population_cue,
            "section_heading_cues": self.section_heading_cues,
            "structural_section_label_cues": self.section_label_cues,
            "trailing_section_label_cues": self.pending_section_labels,
            "sector_to_table_mapping_approved": False,
            "logical_record_census": False,
            "date_authenticated": False,
            "status_or_sector_validated": False,
            "privacy_approved": False,
        }


def profile_html(raw: bytes, population: str) -> dict:
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_HTML_BYTES:
        raise ValueError("HTML input exceeds bounded source review")
    if not raw.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        raise ValueError("Archived original does not begin as HTML")
    parser = _Structure(population)
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    result = parser.summary()
    if not result["html_tables"] or not result["physical_table_rows"]:
        raise ValueError("No physical HTML table rows")
    return result


def audit_pair(store, *, pins=PINS, scanner=profile_html) -> dict:
    if len(pins) != 2 or {item[0] for item in pins} != {"listed", "applicant"}:
        raise ValueError("Both population originals required")
    results = []
    for population, digest, size in pins:
        item = {"population": population, "original_sha256": digest,
                "expected_bytes": size, "source_bytes_verified": False}
        try:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError("Original size or digest mismatch")
            item["source_bytes_verified"] = True
            item["physical_html_profile"] = scanner(raw, population)
        except Exception as exc:
            item["review_code"] = (
                "byte_identity_mismatch" if str(exc) == "Original size or digest mismatch"
                else "source_only_review_failed")
            item["error_type"] = type(exc).__name__
        results.append(item)
    return {
        "scope": "la_spezia_official_html_pair_source_only",
        "robot_revision": ROBOT_REVISION,
        "review_only": True,
        "originals_expected": 2,
        "originals_sha_verified": sum(x["source_bytes_verified"] for x in results),
        "physical_profiles_completed": sum("physical_html_profile" in x for x in results),
        "source_edition_approved": False,
        "official_edition_date_approved": False,
        "privacy_approved": False,
        "public_release_eligible": False,
        "postgresql_writes": 0,
        "public_promotions": 0,
        "results": results,
    }


class _TableIdentity(_Structure):
    """Compare ordered normalised physical table cells without exporting them."""

    def __init__(self, population):
        super().__init__(population)
        self.identity = sha256()
        self.physical_rows: list[tuple] = []

    def _finish_row(self):
        super()._finish_row()
        payload = json.dumps(
            [self.tables, self.row_has_th, self.row_cells],
            ensure_ascii=False, separators=(",", ":"),
        ).encode("utf-8")
        self.identity.update(len(payload).to_bytes(8, "big"))
        self.identity.update(payload)
        self.physical_rows.append((self.tables, self.row_has_th, tuple(self.row_cells)))


def _table_identity(raw, population):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_HTML_BYTES:
        raise ValueError("HTML input exceeds bounded source review")
    if not raw.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        raise ValueError("Archived original does not begin as HTML")
    parser = _TableIdentity(population)
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    profile = parser.summary()
    if not profile["html_tables"] or not profile["physical_table_rows"]:
        raise ValueError("No physical HTML table rows")
    return profile, parser.identity.digest(), parser.physical_rows


def _aligned_cell_delta(previous, current):
    """Count positional changes only if every physical row has the same shape.

    Never expose row positions, column values, or per-row identities. Alignment
    is physical, not entity matching; a reordered row can change many cells.
    """
    if len(previous) != len(current) or any(
        old[0] != new[0] or len(old[2]) != len(new[2])
        for old, new in zip(previous, current)
    ):
        return {"comparison": "unaligned_physical_shape", "changed_cells": None,
                "changed_cell_rows": None, "changed_header_tag_rows": None,
                "changed_cells_by_column_ordinal": None}
    columns = Counter()
    changed_rows = tag_rows = 0
    for old, new in zip(previous, current):
        tag_rows += old[1] != new[1]
        changed = [i for i, (a, b) in enumerate(zip(old[2], new[2]), 1) if a != b]
        changed_rows += bool(changed)
        columns.update(str(i) for i in changed)
    return {"comparison": "aligned_physical_positions_only",
            "changed_cells": sum(columns.values()), "changed_cell_rows": changed_rows,
            "changed_header_tag_rows": tag_rows,
            "changed_cells_by_column_ordinal": dict(sorted(columns.items()))}


def compare_archived_versions(store, *, previous=PINS, current=LATEST_PINS):
    """Distinguish byte drift from ordered normalised physical cell drift."""
    for pins in (previous, current):
        if len(pins) != 2 or {x[0] for x in pins} != {"listed", "applicant"}:
            raise ValueError("Both population originals required per revision")
    rows = []
    for population in ("listed", "applicant"):
        item = {"population": population, "versions_verified": 0,
                "ordered_normalised_table_cells_equal": None,
                "physical_structure_equal": None}
        identities = []
        profiles = []
        physical_rows = []
        for pins in (previous, current):
            _, digest, size = next(pin for pin in pins if pin[0] == population)
            try:
                raw = store.read_digest_verified(digest)
                if len(raw) != size or sha256(raw).hexdigest() != digest:
                    raise ValueError("Original size or digest mismatch")
                item["versions_verified"] += 1
                profile, identity, physical = _table_identity(raw, population)
                profiles.append(profile)
                identities.append(identity)
                physical_rows.append(physical)
            except Exception:
                item["review_code"] = "version_comparison_incomplete"
        if len(identities) == 2:
            item["ordered_normalised_table_cells_equal"] = identities[0] == identities[1]
            item["physical_structure_equal"] = profiles[0] == profiles[1]
            item["aligned_cell_delta"] = _aligned_cell_delta(*physical_rows)
            item["review_code"] = "source_cell_comparison_only"
        rows.append(item)
    return {
        "scope": "la_spezia_exact_archived_version_comparison",
        "previous_robot_revision": ROBOT_REVISION,
        "current_robot_revision": LATEST_REVIEW_REVISION,
        "versions_expected": 4,
        "versions_verified": sum(row["versions_verified"] for row in rows),
        "population_comparisons_completed": sum(
            row["ordered_normalised_table_cells_equal"] is not None for row in rows),
        "source_edition_approved": False, "privacy_approved": False,
        "public_release_eligible": False, "postgresql_writes": 0,
        "public_promotions": 0, "results": rows,
    }



# Exact 30 November captures. Do not repin the earlier reproducibility probes.
CONTENT_REVIEW_REVISION = "0cb71f05ec1dacc83441fcc0a680980f2c29751a"
CONTENT_REVIEW_PINS = (
    ("listed", "557890a4a973a217a1c8510d62bdc27b47e111f4a0d8418da77f6a96082364f1", 147333),
    ("applicant", "566cb94d3ec097e45023602030c659c8a466e94735d6ded9cc3c264bfa8ea8e9", 83837),
)
_BLOCK_TAGS = frozenset(("p", "div", "h1", "h2", "h3", "h4", "h5", "h6",
                        "li", "br", "section", "article", "hr"))
_IGNORED_TEXT = frozenset(("script", "style", "noscript"))
_SECTION_START = re.compile(
    r"^sezione\s*(?:n\.?\s*)?(10|[1-9]|VIII|VII|III|IX|VI|IV|II|X|V|I)(?=\b|[.):])",
    re.I,
)
_SECTION_NUMBERS = {str(i): i for i in range(1, 11)}
_SECTION_NUMBERS.update({s: i for i, s in enumerate(
    ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"), 1)})
_HEADER_CONTRACTS = {
    "listed": ("ragione sociale", "sede legale", "partita iva",
               "data iscrizione", "data scadenza iscrizione", "note"),
    "applicant": ("ragione sociale", "sede legale",
                  "sede secondaria con rappresentanza stabile in italia",
                  "codice fiscale / partita iva", "attività per cui è richiesta iscrizione",
                  "data presentazione istanza", "esito"),
}
_CF_SHAPE = re.compile(r"(?<![A-Z0-9])[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z](?![A-Z0-9])", re.I)


def _header_normalise(value):
    # Narrow spelling/spacing normalisation; no fuzzy header matching.
    return " ".join(value.casefold().replace("i.v.a.", "iva").split())


class _ContentReview(_TableIdentity):
    """Recognise explicit standalone section labels, including plain paragraphs.

    A table without a uniquely attributable label remains unresolved. The
    original structural census is unchanged and no content is emitted.
    """

    def __init__(self, population):
        super().__init__(population)
        self.block_parts = []
        self.pending_codes = []
        self.table_codes = []
        self.ignored = []

    def _flush_block(self):
        value = " ".join(" ".join(self.block_parts).split())
        self.block_parts = []
        match = _SECTION_START.match(value)
        if match:
            # Do not silently use the first label in a mixed section block.
            if _SECTION_CUE.search(value[match.end():]):
                self.pending_codes.append(None)
            else:
                self.pending_codes.append(_SECTION_NUMBERS[match.group(1).upper()])

    def handle_starttag(self, tag, attrs):
        if tag in _IGNORED_TEXT:
            self.ignored.append(tag)
        if not self.ignored and not self.table_depth:
            if tag == "table":
                self._flush_block()
                self.table_codes.append(tuple(self.pending_codes))
                self.pending_codes = []
            elif tag in _BLOCK_TAGS:
                self._flush_block()
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if not self.ignored and not self.table_depth and tag in _BLOCK_TAGS:
            self._flush_block()
        super().handle_endtag(tag)
        if self.ignored and tag == self.ignored[-1]:
            self.ignored.pop()

    def handle_data(self, data):
        if not self.table_depth and not self.ignored:
            self.block_parts.append(data)
            if sum(map(len, self.block_parts)) > MAX_CELL_CHARS:
                raise ValueError("Oversized outside-table review block")
        super().handle_data(data)


def _calendar_shape(value):
    from datetime import date
    if not value:
        return "blank"
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", value)
    if not match:
        return "review_required"
    day, month, year = map(int, match.groups())
    try:
        date(year, month, day)
    except ValueError:
        return "review_required"
    return "calendar_value"



def _residual_table_review(parser, summaries, population):
    """Compare unresolved table rows to attributable rows, without assigning scope.

    Exact tuples are document rows, not entity keys. Even exact overlap does
    not establish that an unlabelled table is redundant or can be discarded.
    """
    accepted = []
    residual = []
    for summary in summaries:
        ordinal = summary["table_ordinal"]
        rows = [cells for table, _, cells in parser.physical_rows if table == ordinal]
        header = summary["exact_first_row_header"]
        attributable = header and (population != "listed" or
                                   summary["single_section_label_candidate"] is not None)
        for index, cells in enumerate(rows):
            if (index == 0 and header) or not any(cells):
                continue
            if (attributable and len(cells) == len(_HEADER_CONTRACTS[population]) and
                    cells[0] and tuple(_header_normalise(c) for c in cells) != _HEADER_CONTRACTS[population]):
                accepted.append(cells)
            else:
                residual.append(cells)
    known = set(accepted)
    widths = Counter(str(len(c)) for c in residual)
    counts = Counter()
    id_index = 2 if population == "listed" else 3
    date_index = 3 if population == "listed" else 5
    for cells in residual:
        counts["exact_tuple_overlap_with_attributed_rows"] += cells in known
        counts["no_exact_tuple_overlap"] += cells not in known
        if len(cells) == len(_HEADER_CONTRACTS[population]):
            counts["expected_width_rows"] += 1
            counts["expected_width_name_present"] += bool(cells[0])
            counts["expected_width_identifier_shape"] += bool(
                re.fullmatch(r"\d{11}", cells[id_index]) or _CF_SHAPE.search(cells[id_index]))
            counts["expected_width_calendar_date"] += _calendar_shape(cells[date_index]) == "calendar_value"
    return {"attributed_physical_rows": len(accepted),
            "distinct_exact_attributed_tuples_not_entities": len(known),
            "unresolved_nonblank_rows": len(residual), "unresolved_widths": dict(widths),
            "unresolved_shape_counts": dict(counts), "residual_scope_approved": False,
            "deduplication_approved": False}


def review_source_content(raw, population):
    """Finite content gates on exact headers and explicit labels, not a parser.

    No grouping, row-level output, date authentication, status approval or
    public projection. Unknown and headerless material stays in the census.
    """
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_HTML_BYTES:
        raise ValueError("HTML input exceeds bounded source review")
    if not raw.lstrip().lower().startswith((b"<!doctype html", b"<html")):
        raise ValueError("Archived original does not begin as HTML")
    parser = _ContentReview(population)
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    parser._flush_block()
    profile = parser.summary()
    if len(parser.table_codes) != profile["html_tables"] or not profile["physical_table_rows"]:
        raise ValueError("Unreconciled content review table census")
    summaries = []
    total = Counter()
    for ordinal, codes in enumerate(parser.table_codes, 1):
        rows = [cells for table, _, cells in parser.physical_rows if table == ordinal]
        header = bool(rows and tuple(_header_normalise(c) for c in rows[0]) ==
                      _HEADER_CONTRACTS[population])
        section = codes[0] if population == "listed" and len(codes) == 1 else None
        counts = Counter()
        for index, cells in enumerate(rows):
            if index == 0 and header:
                counts["exact_header_rows"] += 1
            elif not any(cells):
                counts["blank_rows"] += 1
            elif not header or (population == "listed" and section is None) or (
                    len(cells) != len(_HEADER_CONTRACTS[population]) or not cells[0] or
                    tuple(_header_normalise(c) for c in cells) == _HEADER_CONTRACTS[population]):
                counts["unresolved_physical_rows"] += 1
            else:
                counts["data_shaped_rows_under_exact_header"] += 1
                id_index = 2 if population == "listed" else 3
                identifier = cells[id_index]
                counts["identifier_blank" if not identifier else
                       "identifier_eleven_digit_shape" if re.fullmatch(r"\d{11}", identifier) else
                       "identifier_cf_shape" if _CF_SHAPE.fullmatch(identifier) else
                       "identifier_other_shape"] += 1
                counts["cf_shape_outside_identifier_rows"] += any(
                    _CF_SHAPE.search(cell) for i, cell in enumerate(cells) if i != id_index)
                if population == "listed":
                    counts["listing_date_" + _calendar_shape(cells[3])] += 1
                    counts["expiry_date_" + _calendar_shape(cells[4])] += 1
                    note = cells[5].casefold()
                    counts["note_blank" if not note else
                           "note_exact_in_aggiornamento" if note == "in aggiornamento" else
                           "note_other_review_required"] += 1
                else:
                    counts["application_date_" + _calendar_shape(cells[5])] += 1
                    counts["activity_present" if cells[4] else "activity_blank"] += 1
                    counts["outcome_blank" if not cells[6] else "outcome_nonblank_review_required"] += 1
        buckets = ("exact_header_rows", "blank_rows", "unresolved_physical_rows",
                   "data_shaped_rows_under_exact_header")
        if sum(counts[k] for k in buckets) != len(rows):
            raise ValueError("Unreconciled content review rows")
        total.update(counts)
        summaries.append({"table_ordinal": ordinal, "explicit_section_codes": list(codes),
                          "single_section_label_candidate": section,
                          "exact_first_row_header": header, "physical_rows": len(rows),
                          "counts": dict(counts)})
    if sum(t["physical_rows"] for t in summaries) != profile["physical_table_rows"]:
        raise ValueError("Content review totals disagree")
    return {"physical_rows": profile["physical_table_rows"], "tables": summaries,
            "residual_table_review": _residual_table_review(parser, summaries, population),
            "trailing_section_label_count": len(parser.pending_codes),
            "counts": dict(total), "logical_record_census_approved": False,
            "sector_mapping_approved": False, "status_approved": False,
            "edition_date_approved": False, "privacy_approved": False}


def audit_current_content(store, *, pins=CONTENT_REVIEW_PINS):
    if len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"}:
        raise ValueError("Both exact content-review originals required")
    results = []
    for population, digest, size in pins:
        item = {"population": population, "original_sha256": digest,
                "expected_bytes": size, "source_bytes_verified": False}
        try:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError("Original size or digest mismatch")
            item["source_bytes_verified"] = True
            item["content_review"] = review_source_content(raw, population)
        except Exception as exc:
            item["review_code"] = "content_review_incomplete"
            item["error_type"] = type(exc).__name__
        results.append(item)
    return {"scope": "la_spezia_2026_11_30_finite_content_review",
            "robot_revision": CONTENT_REVIEW_REVISION, "review_only": True,
            "originals_expected": 2,
            "originals_sha_verified": sum(x["source_bytes_verified"] for x in results),
            "content_reviews_completed": sum("content_review" in x for x in results),
            "source_edition_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0,
            "public_promotions": 0, "results": results}


def main() -> int:
    try:
        cfg = StoreConfig.from_env()
        store = EvidenceStore(client_for(cfg), cfg)
        result = audit_pair(store)
        result["version_comparison"] = compare_archived_versions(store)
        result["current_content_review"] = audit_current_content(store)
    except Exception:
        result = {
            "scope": "la_spezia_official_html_pair_source_only",
            "review_only": True,
            "originals_expected": 2,
            "originals_sha_verified": 0,
            "physical_profiles_completed": 0,
            "source_edition_approved": False,
            "privacy_approved": False,
            "public_release_eligible": False,
            "postgresql_writes": 0,
            "public_promotions": 0,
            "review_code": "protected_source_read_unavailable",
        }
    print(json.dumps(result, sort_keys=True))
    return 0  # A source diagnostic is not publication acceptance.


if __name__ == "__main__":
    raise SystemExit(main())
