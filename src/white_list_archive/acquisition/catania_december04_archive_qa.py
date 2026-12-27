"""Read-only source preflight for two archived Catania XLSX candidates labelled 4 December.

The filename date is a discovery hint, not an approved edition/reference date.
Reuse the reviewed provisional physical parser and its fail-closed, aggregate-only
diagnostic, but never modify the 13 November pins the 20 November pins, or approved 6 November release.
No new writer, network acquisition, SourceEdition or public promotion.
"""
from __future__ import annotations

import json
from collections import Counter
from enum import Enum
from io import BytesIO
from html.parser import HTMLParser
from pathlib import Path
import re
import tempfile

import openpyxl
from openpyxl.worksheet.cell_range import CellRange
from openpyxl.worksheet.print_settings import PrintArea

from white_list_archive.parsers.catania_candidate import MAX_COLS, MAX_ROWS, _header_row
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.acquisition.dec03_landing_review import MAX_HTML, _read, review_html

from white_list_archive.acquisition.catania_november13_archive_qa import (
    _unknown,
    audit_primary_archive,
    _compare_ambiguous_to_prior_listed,
    _compare_ambiguous_to_current_applicants,
    PRIOR_LISTED_SHA256,
)

# Both bytes were captured in the existing robot pipeline and have matching
# sha256 / archived_sha256 in robot-state@f060de76b79d97c80f936dc14d4270c891e162b9.
# The protected reader must independently retrieve and SHA-verify both originals.
PINS = (
    ("catania-listed", "listed",
     "11c4da4c4358fd1574e8e637d258b7317fa1d1c7736ec1eabc62c01763b3faa5"),
    ("catania-applicants", "applicant",
     "c99f6a94d9e13f2f7ee4e1b9f3d7394921e21d0880cfa3386af118676dd52f81"),
)
ROBOT_STATE_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
SCOPE = "catania_2026_12_04_filename_candidate_source_only"


# The official notice explicitly describes the White List as updated on 4
# December. Verify that statement in the exact archived landing, not its
# generic page-update metadata or the attachment filename.
LANDING = (
    "https://prefettura.interno.gov.it/it/prefetture/catania/comunicazioni/white-list-provinciale",
    "625e56e49d29d88adb41dbd884f43bec81bc10f9143f0016a9b0024b0eb7b431",
    86485,
)
ATTACHMENTS = tuple(
    (population,
     "https://prefettura.interno.gov.it/sites/default/files/18/2026-12/"
     + filename, digest, size, "2026-12-04")
    for (_, population, digest), filename, size in zip(
        PINS,
        ("white-list-iscritti-aggiornato-4-dicembre-2026.xlsx",
         "white-list-richiedenti-aggiornato-4-dicembre-2026.xlsx"),
        (206599, 48407), strict=True,
    )
)


class _NoticeParagraphs(HTMLParser):
    """Count only explicit visible paragraph statements; never emit text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.in_paragraph = False
        self.parts = []
        self.matches = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "noscript"}:
            self.hidden += 1
        if tag == "p" and not self.hidden:
            self.in_paragraph = True
            self.parts = []

    def handle_data(self, data):
        if self.in_paragraph and not self.hidden:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"script", "style", "template", "noscript"}:
            self.hidden = max(0, self.hidden - 1)
        if tag == "p" and self.in_paragraph and not self.hidden:
            statement = " ".join("".join(self.parts).casefold().split()).rstrip(".")
            self.matches += statement == "white list aggiornata al 4 dicembre 2026"
            self.parts = []
            self.in_paragraph = False



_EXPLICIT_NOTICE_AS_OF = re.compile(
    r"\bwhite[ -]list(?: provinciale)? aggiornata (?:al|alla data del) "
    r"(\d{1,2})\s+"
    r"(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)"
    r"\s+(\d{4})\b"
)
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_NOTICE_REGION = {"main", "article"}
_EXCLUDED = {"a", "aside", "footer", "nav", "script", "style", "template", "noscript"}
_BLOCKS = {"div", "p", "section", "li", "ul", "ol", "table", "tr", "td", "th", "blockquote",
           "main", "article", "h1", "h2", "h3", "h4", "h5", "h6"}


class _MainNoticeText(HTMLParser):
    """Report source text cues across semantic blocks, never HTML or source strings."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.parts = []
        self.expected = 0
        self.other = 0

    def _active(self):
        return bool(self.stack and self.stack[-1][1] and not self.stack[-1][2])

    def _flush(self):
        statement = " ".join("".join(self.parts).casefold().split())
        for day, month, year in _EXPLICIT_NOTICE_AS_OF.findall(statement):
            expected = (int(day), month, year) == (4, "dicembre", "2026")
            self.expected += expected
            self.other += not expected
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCKS or tag in _EXCLUDED or tag in {"br", "hr"}:
            self._flush()
        if tag in _VOID:
            return
        attrs = dict(attrs)
        prior = self.stack[-1] if self.stack else (None, False, False)
        blocked = (prior[2] or tag in _EXCLUDED or "hidden" in attrs
                   or (attrs.get("aria-hidden") or "").casefold() == "true")
        region = prior[1] or tag in _NOTICE_REGION or (attrs.get("role") or "").casefold() == "main"
        if len(self.stack) >= 128:
            raise ValueError("Notice markup nesting bound")
        self.stack.append((tag, region, blocked))

    def handle_endtag(self, tag):
        if tag in _BLOCKS or tag in _EXCLUDED:
            self._flush()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self._active():
            self.parts.append(data)

    def close(self):
        super().close()
        self._flush()


def profile_main_notice_text(html):
    parser = _MainNoticeText()
    parser.feed(html)
    parser.close()
    return {"explicit_candidate_date_cues": parser.expected,
            "other_explicit_update_date_cues": parser.other}

def audit_notice(store, primary_report, *, landing=LANDING, attachments=ATTACHMENTS):
    """A date-evidence receipt, never approval or a publication intent."""
    report = {
        "landing_readback_verified": False,
        "explicit_notice_paragraph_matches": 0,
        "exact_nonconflicting_pair": False,
        "date_evidence_bound_to_verified_pair": False,
        "official_edition_date_approved": False,
        "semantic_notice_date_probe": None,
    }
    try:
        base, digest, size = landing
        raw = _read(store, digest, size, MAX_HTML)
        report["landing_readback_verified"] = True
        parser = _NoticeParagraphs()
        html = raw.decode("utf-8", errors="strict")
        parser.feed(html)
        parser.close()
        rows = review_html(raw, base, attachments)
        report["explicit_notice_paragraph_matches"] = parser.matches
        report["exact_nonconflicting_pair"] = (
            len(rows) == 2
            and {row["population"] for row in rows} == {"listed", "applicant"}
            and all(row["matched_exact_attachment_anchors"] == 1
                    and row["conflicting_population_labels"] == 0 for row in rows)
        )
        report["date_evidence_bound_to_verified_pair"] = (
            parser.matches == 1
            and report["exact_nonconflicting_pair"]
            and primary_report.get("primary_originals_verified") == 2
        )
        report["semantic_notice_date_probe"] = profile_main_notice_text(html)
    except Exception:
        # Never disclose raw HTML, provider paths or exception contents.
        pass
    return report


def audit_tail_overlap(store, primary_report):
    """Reuse the bounded comparisons on the exact December pair.

    Name/office equality is only a review clue, not identity or population
    assignment. Preserve all unresolved rows and expose aggregate counts only.
    """
    report = {"prior_selected_overlap": {"state": "unknown"},
              "same_candidate_applicant_overlap": {"state": "unknown"}}
    listed = next((row for row in primary_report.get("results", [])
                   if row.get("source_key") == "catania-listed"
                   and row.get("population") == "listed"), {})
    triage = listed.get("candidate_layout_triage") or {}
    expected = triage.get("unclassified_with_name_and_office")
    if (listed.get("primary_bytes") != "sha256_verified"
            or listed.get("candidate_blocker_class") != "unclassified_data_like_row"
            or type(expected) is not int or expected <= 0):
        return report
    try:
        raw = _read(store, PINS[0][2], ATTACHMENTS[0][3], 10_000_000)
        with tempfile.TemporaryDirectory(prefix="catania-dec04-tail-") as directory:
            path = Path(directory) / "candidate.xlsx"
            path.write_bytes(raw)
            for label, digest, compare, count_key in (
                ("prior_selected_overlap", PRIOR_LISTED_SHA256,
                 _compare_ambiguous_to_prior_listed, "ambiguous_name_office_rows_compared"),
                ("same_candidate_applicant_overlap", PINS[1][2],
                 _compare_ambiguous_to_current_applicants, "ambiguous_listed_rows_compared"),
            ):
                try:
                    comparison = compare(store, path, digest)
                    if comparison.get(count_key) != expected:
                        raise ValueError("Tail denominator mismatch")
                    report[label] = comparison
                except Exception:
                    # Each independent comparison may remain unknown.
                    pass
    except Exception:
        # Never disclose provider errors, text or locators.
        pass
    return report



def _column_region_overlap(ranges, anchored, tail):
    # A range that excludes any of the name/office/sector/ID columns is not
    # a boundary test for this record layout.
    usable = [region for region in ranges if region.min_col == 1 and region.max_col >= 5]
    def contains(row):
        return any(region.min_row <= row <= region.max_row for region in usable)
    return {
        "configured_ranges": len(ranges),
        "ranges_spanning_required_columns": len(usable),
        "anchored_rows_inside": sum(contains(row) for row in anchored),
        "tail_rows_inside": sum(contains(row) for row in tail),
    }


class _TailRegionStage(Enum):
    SHEET_PRECHECK = "sheet_precheck"
    ANCHOR_CENSUS = "anchor_census"
    REGION_METADATA = "region_metadata"


class _TailRegionUnavailable(ValueError):
    def __init__(self, stage):
        super().__init__(stage.value)
        self.stage = stage


def profile_tail_regions(sheet, *, expected_anchored, expected_tail):
    if (sheet.title != "Foglio1" or not 1 <= sheet.max_row <= MAX_ROWS
            or not 1 <= sheet.max_column <= MAX_COLS):
        raise _TailRegionUnavailable(_TailRegionStage.SHEET_PRECHECK)
    try:
        start = _header_row(sheet, "listed") + 1
    except Exception:
        raise _TailRegionUnavailable(_TailRegionStage.SHEET_PRECHECK) from None
    anchored, tail = [], []
    anchor_style = Counter()
    other_nonempty_shapes = 0
    for row in range(start, sheet.max_row + 1):
        cells = [sheet.cell(row, col) for col in range(1, 9)]
        values = [_clean(cell.value) for cell in cells]
        if values[3] and values[4]:
            anchored.append(row)
            anchor_style[tuple(cell.style_id for cell in cells)] += 1
        elif not any(values[2:]) and values[0] and values[1]:
            tail.append(row)
        elif values[3] or values[4] or (values[0] and values[1]) or any(values[5:]):
            # New incomplete anchors or a different data-like row shape
            # invalidate the narrow comparison, even if a denominator matches.
            raise _TailRegionUnavailable(_TailRegionStage.ANCHOR_CENSUS)
        elif any(values):
            # Align with the existing evidence census: single/sparse leading
            # cells alone are not part of the picked tail. Count, do not classify.
            other_nonempty_shapes += 1
    if (len(anchored) != expected_anchored or len(tail) != expected_tail
            or not anchored or not tail or min(tail) <= max(anchored)):
        raise _TailRegionUnavailable(_TailRegionStage.ANCHOR_CENSUS)
    try:
        filter_ranges = [CellRange(sheet.auto_filter.ref)] if sheet.auto_filter.ref else []
        table_ranges = [CellRange(table.ref) for table in sheet.tables.values()]
        print_ranges = list(PrintArea.from_string(sheet.print_area).ranges) if sheet.print_area else []
        merged = sheet.merged_cells.ranges
        if sum(map(len, (filter_ranges, table_ranges, print_ranges, merged))) > 500:
            raise ValueError("Range bound")
    except Exception:
        raise _TailRegionUnavailable(_TailRegionStage.REGION_METADATA) from None
    return {
        "full_signature_rows": len(anchored), "name_office_tail_rows": len(tail),
        "other_nonempty_physical_shapes": other_nonempty_shapes,
        "auto_filter": _column_region_overlap(filter_ranges, anchored, tail),
        "structured_table": _column_region_overlap(table_ranges, anchored, tail),
        "print_area": _column_region_overlap(print_ranges, anchored, tail),
        "explicit_hidden_tail_rows": sum(bool(getattr(sheet.row_dimensions.get(row), "hidden", False)) for row in tail),
        "tail_rows_with_merged_cell_across_sector_or_identifier": sum(
            any(m.min_row <= row <= m.max_row and max(m.min_col, 4) <= min(m.max_col, 5) for m in merged)
            for row in tail
        ),
        "tail_style_equals_an_anchored_row_style": sum(
            tuple(sheet.cell(row, col).style_id for col in range(1, 9)) in anchor_style for row in tail
        ),
        "no_row_dispositions": True,
    }


def audit_tail_regions(store, primary_report):
    listed = next((r for r in primary_report.get("results", [])
                   if r.get("source_key") == "catania-listed" and r.get("population") == "listed"), {})
    if listed.get("primary_bytes") != "sha256_verified":
        return {"state": "unknown", "stage": "primary_precondition"}
    try:
        raw = _read(store, PINS[0][2], ATTACHMENTS[0][3], 10_000_000)
    except Exception:
        return {"state": "unknown", "stage": "pinned_readback"}
    try:
        wb = openpyxl.load_workbook(BytesIO(raw), read_only=False, data_only=False)
    except Exception:
        return {"state": "unknown", "stage": "workbook_open"}
    try:
        if wb.sheetnames != ["Foglio1"]:
            raise _TailRegionUnavailable(_TailRegionStage.SHEET_PRECHECK)
        return profile_tail_regions(wb.active, expected_anchored=1934, expected_tail=10)
    except _TailRegionUnavailable as exc:
        return {"state": "unknown", "stage": exc.stage.value}
    except Exception:
        return {"state": "unknown", "stage": "workbook_profile"}
    finally:
        wb.close()


def audit_archived_pair(store, *, parser=None):
    """Retain the original contract, replacing only the two candidate byte pins."""
    kwargs = {"pins": PINS}
    if parser is not None:
        kwargs["parser"] = parser
    result = audit_primary_archive(store, **kwargs)
    if (
        result.get("checked_pins") != 2
        or result.get("review_only") is not True
        or result.get("capture_catalogue_verified_by_this_probe") is not False
        or result.get("date_attribution_or_edition_approved") is not False
        or result.get("postgresql_writes") != 0
        or result.get("public_promotions") != 0
        or {(item.get("source_key"), item.get("population")) for item
            in result.get("results", [])}
        != {(key, pop) for key, pop, _ in PINS}
    ):
        raise ValueError("Catania archived-pair review boundary mismatch")
    result["scope"] = SCOPE
    result["robot_discovery_revision"] = ROBOT_STATE_REVISION
    result["notice_date_evidence"] = audit_notice(store, result)
    result["tail_overlap_review"] = audit_tail_overlap(store, result)
    result["tail_region_review"] = audit_tail_regions(store, result)
    return result


def _unavailable():
    return {
        "schema_version": 1,
        "scope": SCOPE,
        "robot_discovery_revision": ROBOT_STATE_REVISION,
        "review_only": True,
        "checked_pins": 2,
        "primary_originals_verified": 0,
        "provisional_extractions": 0,
        "results": [_unknown(key, population) for key, population, _ in PINS],
        "capture_catalogue_verified_by_this_probe": False,
        "date_attribution_or_edition_approved": False,
        "postgresql_writes": 0,
        "public_promotions": 0,
    }


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    try:
        config = StoreConfig.from_env()
        report = audit_archived_pair(EvidenceStore(client_for(config), config))
    except Exception:
        # Never emit original values, provider paths or source exception strings.
        report = _unavailable()
    print(json.dumps(report, sort_keys=True))
    # Source-only diagnostic; other transform shards report failures separately.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
