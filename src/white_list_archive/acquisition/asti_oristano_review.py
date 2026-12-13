"""Finite source-only Asti compatibility and Oristano current-route review.

No dates, parser bindings, source editions or public rows are approved. Oristano
historical ODS captures cannot be presented as current merely because they remain
in the state index. The existing protected worker is the sole reader.
"""
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit
import os
import re

import pdfplumber

from . import auto_transform as transform, rotating_coverage
from .dec03_landing_review import HOST, MAX_HTML, MAX_ATTACHMENT, review_html, _population_label
from .paired_discovery import _verify

MARKER = "Resolve Asti date syntax and review Oristano current document routes"
CENSUS_MARKER = "Qualify Oristano successor acquisition and Asti table census"
CENSUS_SCOPE = "asti_oristano_successor_table_census"
REVISION = "3b90ba0accc7f3b8b7df27ab64bf37c974644d7a"
SCOPE = "asti_oristano_finite_source_review"
ASTI_LANDING = (HOST + "/it/prefetture/asti/white-list-provinciali",
                "5d6b876895cfd739e6e94cc75fd29d83c6f67548bbd867a67dee67c23cf42fb0", 93704)
ASTI = (
    ("listed", HOST + "/sites/default/files/26/2026-11/ditte-iscritte.pdf",
     "9952fa431a26239b1349d1926f849734a077d01fe74ef8e068329e221a99a961", 1569196, "2026-11-11"),
    ("applicant", HOST + "/sites/default/files/26/2026-11/ditte_in_istruttoria.pdf",
     "a507d3b20a5e47d526094dcf9066d90e79880acab03ba6bec31ae0243e1d8407", 367399, "2026-11-11"),
)
ORISTANO_LANDINGS = (
    (HOST + "/it/prefetture/oristano/evidenza/white-list",
     "54608c971b5f012fc3c5c4090bee65d4741f3da8c8b969194c857f8aaf63ad5f", 117877),
    (HOST + "/it/prefetture/oristano/white-list-elenco-imprese-iscritte",
     "2f77e69f152bfcc06d3d38359dcbd0bcb895b7e9f8dc0b2a855c544711cdb90e", 77869),
    (HOST + "/it/prefetture/oristano/white-list-elenco-imprese-richiedenti-iscrizione",
     "82f757abb433f81315161ba9fedcba2399526406b71fa0ce232eae16aa61379d", 78079),
)
OLD_ODS = (
    ("listed", HOST + "/sites/default/files/69/2026-11/iscritti_white_list_al-24.11.2026_0.ods",
     "e6dad5c8f08500a59015cc98f8f9006fd1f940ee420586e16d0b40fcccef8e24", 57762, "2026-11-24"),
    ("applicant", HOST + "/sites/default/files/69/2026-12/richiedenti_iscrizione_alle_white-list_al-30.11.2026.ods",
     "21a91128b29c04e93395358afb58798083bc023133af4f5520583104236b8499", 23330, "2026-11-30"),
)
MAX_PAGES = 100
MAX_ROWS = 10000
MAX_CELLS = 100000


def flags():
    return dict(edition_approved=False, parser_binding_approved=False,
                logical_record_census_approved=False, privacy_approved=False,
                approvals=0, publications=0, database_writes=0)


def read_current(state, store, authority, role, pin):
    report = state["robots"][authority]
    start = transform._capture_timestamp_utc(report.get("checked_at"))
    if (start is None or report.get("authority_key") != authority
            or report.get("status") not in {"baseline", "changed", "unchanged"}
            or report.get("last_successful_check_at") != report.get("checked_at")):
        raise ValueError("Incomplete frozen check")
    url, digest, size = pin
    entry = rotating_coverage._entry(report, url, role, start)
    if not entry or (entry["state"]["sha256"], entry["state"]["byte_size"]) != (digest, size):
        raise ValueError("Exact current pin unavailable")
    return _verify(store, entry)


def physical_pdf(raw):
    """Count bounded table shapes independently of the strict positioned parser."""
    if len(raw) > MAX_ATTACHMENT or not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid bounded PDF")
    counts = Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= MAX_PAGES:
            raise ValueError("PDF page bound")
        counts["pages"] = len(pdf.pages)
        for page in pdf.pages:
            try:
                tables = page.find_tables()
                if len(tables) > 20:
                    raise ValueError("PDF table bound")
                counts["tables"] += len(tables)
                for table in tables:
                    for raw_row in table.extract() or []:
                        cells = [" ".join(str(c or "").split()) for c in raw_row]
                        counts["physical_rows"] += 1
                        counts["physical_cells"] += len(cells)
                        if (counts["physical_rows"] > MAX_ROWS or counts["physical_cells"] > MAX_CELLS
                                or len(cells) > 30 or sum(map(len, cells)) > 250000):
                            raise ValueError("PDF row bound")
                        if any(cells):
                            counts["nonblank_rows"] += 1
                            counts["seven_cell_rows"] += len(cells) == 7
                            counts["first_two_cells_nonblank"] += len(cells) >= 2 and bool(cells[0] and cells[1])
            finally:
                page.close()
    return dict(counts)


def _applicant_header(cells):
    """Seven explicit column roles, not a row-count subtraction."""
    if len(cells) != 7:
        return False
    markers = (r"ragione sociale|denominazione|impresa", r"sede legale",
               r"sede secondaria|rappresentanza", r"codice fiscale|partita iva",
               r"attivit|sezion", r"data.*(?:istanza|domanda|presentazione)", r"esito|stato")
    return all(re.search(marker, cell.casefold()) for marker, cell in zip(markers, cells))


def _listed_row_class(cells, boxes):
    """Use physical cell geometry rather than the parser's word-date anchors."""
    if not any(cells):
        return "empty"
    folded = " ".join(cells).casefold()
    if re.search(r"\bsezione\s+[ivx]+\b", folded) and not re.search(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", folded):
        return "section_label"
    if sum(marker in folded for marker in ("ragione sociale", "sede legale", "codice fiscale",
                                           "data di iscrizione", "data scadenza")) >= 2:
        return "header"
    bands = ((20,145), (145,240), (380,510), (510,610), (685,825))
    values = [[] for _ in bands]
    for cell, box in zip(cells, boxes):
        if not cell or box is None:
            continue
        for i, (low, high) in enumerate(bands):
            # A merged cell spanning several roles must not count as a
            # confirmed field, even when its centre lies inside a band.
            if low <= float(box[0]) and float(box[2]) <= high:
                values[i].append(cell)
                break
    identity = all(values[i] for i in range(3))
    dated = len(values[3]) == 1 and bool(re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", values[3][0]))
    if dated:
        return "dated_complete" if identity else "dated_incomplete"
    if "in istruttoria" in " ".join(values[4]).casefold() and not values[3]:
        return "pending_complete" if identity else "pending_incomplete"
    return "unclassified_nonblank"


def asti_table_census(raw, role):
    """Bounded, independent physical census. Never emit cell values or approve records."""
    if role not in ("listed", "applicant") or len(raw) > MAX_ATTACHMENT or not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid bounded census input")
    counts = Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= MAX_PAGES:
            raise ValueError("PDF page bound")
        counts["pages"] = len(pdf.pages)
        for page in pdf.pages:
            try:
                tables = page.find_tables()
                if len(tables) > 20:
                    raise ValueError("PDF table bound")
                counts["tables"] += len(tables)
                for table in tables:
                    extracted = table.extract() or []
                    if len(extracted) != len(table.rows):
                        raise ValueError("Table row geometry mismatch")
                    for i, (physical, raw_row) in enumerate(zip(table.rows, extracted)):
                        cells = [" ".join(str(c or "").split()) for c in raw_row]
                        if len(cells) != len(physical.cells):
                            raise ValueError("Table cell geometry mismatch")
                        counts["physical_rows"] += 1
                        counts["physical_cells"] += len(cells)
                        if (counts["physical_rows"] > MAX_ROWS or counts["physical_cells"] > MAX_CELLS
                                or len(cells) > 30 or sum(map(len, cells)) > 250000):
                            raise ValueError("PDF row bound")
                        if role == "listed":
                            kind = _listed_row_class(cells, physical.cells)
                        elif not any(cells):
                            kind = "empty"
                        elif i == 0:
                            kind = "header_confirmed" if _applicant_header(cells) else "header_unresolved"
                        elif len(cells) == 7 and cells[0] and cells[1]:
                            kind = "applicant_row_candidate"
                        else:
                            kind = "unclassified_nonblank"
                        counts[kind] += 1
            finally:
                page.close()
    return dict(counts)


def strict_asti(raw, pin, source_config):
    """Existing parser only; errors and row values remain inside the worker."""
    from white_list_archive.parsers import asti_positioned
    role, url, digest, _, candidate_date = pin
    source_key = "asti-listed" if role == "listed" else "asti-applicants"
    parser = "asti_listed" if role == "listed" else "asti_applicants"
    matches = [s for s in source_config["sources"] if s.get("source_key") == source_key
               and s.get("authority_key") == "asti" and s.get("parser") == parser
               and s.get("population_scope") == role]
    if len(matches) != 1:
        raise ValueError("Missing selected parser configuration")
    cfg = {**matches[0], "resource_url": url, "sha256": digest, "reference_date": candidate_date}
    try:
        with TemporaryDirectory(prefix="asti-source-review-") as directory:
            path = Path(directory) / "source.pdf"
            path.write_bytes(raw)
            batch = asti_positioned.PARSERS[parser](path, cfg)
        allowed = ("listed", "pending", "other_or_unknown")
        status = Counter(r["source_status"] for r in batch.records)
        if set(status) - set(allowed):
            return {"strict_parser_passed": False, "result": "unexpected_status"}
        return {"strict_parser_passed": bool(batch.records),
                "records_not_approved": len(batch.records),
                "status_counts": {k: status[k] for k in allowed},
                "sector_rows": batch.diagnostics.get("sector_rows"),
                "dropped_date_rows": batch.diagnostics.get("dropped_date_rows")}
    except Exception:
        return {"strict_parser_passed": False, "result": "existing_parser_refused"}


class _DocumentLinks(HTMLParser):
    """Inspect only official authority-specific ODS links; no arbitrary fetch."""
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.links = []
        self.current = None
        self.parts = []
        self.count = 0

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        if self.current is not None:
            raise ValueError("Nested candidate anchor")
        self.count += 1
        if self.count > 10000:
            raise ValueError("HTML anchor bound")
        href = dict(attrs).get("href")
        if not href:
            return
        url = urljoin(self.base, href)
        p = urlsplit(url)
        if (p.scheme == "https" and p.netloc == "prefettura.interno.gov.it"
                and not p.query and not p.fragment
                and p.path.startswith("/sites/default/files/69/")
                and p.path.lower().endswith(".ods")):
            self.current = url
            self.parts = []

    def handle_data(self, data):
        if self.current is not None:
            self.parts.append(data)
            if sum(map(len, self.parts)) > 2000:
                raise ValueError("Anchor text bound")

    def handle_endtag(self, tag):
        if tag == "a" and self.current is not None:
            label = " ".join(" ".join(self.parts).casefold().split())
            self.links.append((self.current, _population_label(label)))
            self.current = None
            self.parts = []


def oristano_links(raw, base):
    if len(raw) > MAX_HTML:
        raise ValueError("HTML bound")
    p = _DocumentLinks(base)
    p.feed(raw.decode("utf-8", errors="strict"))
    p.close()
    if p.current is not None:
        raise ValueError("Unclosed candidate anchor")
    old = {pin[1] for pin in OLD_ODS}
    grouped = {}
    for url, role in p.links:
        grouped.setdefault(url, set()).add(role)
    # Official URL and closed role only in the private proof; no label text.
    evidence = [{"official_url": url, "roles": sorted(r or "unclassified" for r in roles),
                 "previously_observed": url in old} for url, roles in sorted(grouped.items())]
    summary = {"ods_links": len(evidence), "previous_ods_links": sum(x["previously_observed"] for x in evidence),
               "other_ods_links": sum(not x["previously_observed"] for x in evidence),
               "listed_role_links": sum(x["roles"] == ["listed"] for x in evidence),
               "applicant_role_links": sum(x["roles"] == ["applicant"] for x in evidence),
               "unresolved_role_links": sum(x["roles"] not in (["listed"], ["applicant"]) for x in evidence)}
    return evidence, summary


def audit(state, store, source_config, *, census=False):
    if state.get("schema_version") != 1:
        raise ValueError("Invalid frozen state")
    proofs = {}
    result = {"scope": CENSUS_SCOPE if census else SCOPE, **flags(), "asti": {"landing_verified": False, "results": []},
              "oristano": {"pages_expected": len(ORISTANO_LANDINGS), "pages_verified": 0, "pages": []}}
    asti = result["asti"]
    anchors = {}
    try:
        raw, proof = read_current(state, store, "asti", "landing", ASTI_LANDING)
        proofs["asti_landing"] = proof
        anchors = {r["population"]: r for r in review_html(raw, ASTI_LANDING[0], ASTI)}
        asti["landing_verified"] = True
    except Exception:
        pass
    for pin in ASTI:
        role = pin[0]
        row = {"population": role, "original_verified": False, "profile_completed": False}
        asti["results"].append(row)
        try:
            raw, proof = read_current(state, store, "asti", "candidate", pin[1:4])
            proofs["asti_" + role] = proof
            row["original_verified"] = True
            anchor = anchors.get(role, {})
            for field in ("matched_exact_attachment_anchors", "population_label_matches",
                          "conflicting_population_labels", "explicit_candidate_date_label_matches"):
                row[field] = anchor.get(field, 0)
            row["physical_profile"] = physical_pdf(raw)
            if census:
                row["table_census"] = asti_table_census(raw, role)
            if (row["matched_exact_attachment_anchors"] == row["population_label_matches"]
                    == row["explicit_candidate_date_label_matches"] == 1
                    and row["conflicting_population_labels"] == 0):
                row.update(strict_asti(raw, pin, source_config))
            else:
                row["strict_parser_passed"] = False
                row["result"] = "exact_date_label_unresolved"
            row["profile_completed"] = True
        except Exception:
            continue
    oristano = result["oristano"]
    for i, pin in enumerate(ORISTANO_LANDINGS):
        row = {"page_index": i, "verified": False}
        oristano["pages"].append(row)
        try:
            raw, proof = read_current(state, store, "oristano", "landing", pin)
            evidence, summary = oristano_links(raw, pin[0])
            if census:
                from .prefecture_robots import discover_links
                docs, _, _ = discover_links(raw, pin[0], ["prefettura.interno.gov.it"], "oristano")
                expected = {item["official_url"] for item in evidence
                            if item["roles"] == (["listed"] if i == 1 else ["applicant"])} if i else set()
                summary["successor_routes_matched"] = sum(url in docs for url in expected)
                summary["expected_role_routes"] = len(expected)
            proofs["oristano_page_" + str(i)] = {"capture": proof, "official_links": evidence}
            row.update(summary, verified=True)
            oristano["pages_verified"] += 1
        except Exception:
            continue
    return proofs, result


def complete(report):
    return (report.get("report_verified") is True
            and report["asti"]["landing_verified"]
            and len(report["asti"]["results"]) == 2
            and all(r["original_verified"] and r["profile_completed"] for r in report["asti"]["results"])
            and report["oristano"]["pages_verified"] == len(ORISTANO_LANDINGS))


def run_if_selected(state, store, source_config, revision, event, selected_push):
    if os.environ.get("GITHUB_JOB") != "transform" or event != "push":
        return None
    old_selected = selected_push(marker=MARKER)
    census = not old_selected and selected_push(marker=CENSUS_MARKER)
    if not old_selected and not census:
        return None
    if revision != REVISION:
        return {"scope": SCOPE, "report_verified": False, "status": "frozen_revision_mismatch", **flags()}
    try:
        proofs, result = audit(state, store, source_config, census=census)
        result["robot_revision"] = revision
        transform.persist_operational_report(store, {"summary": result, "proofs": proofs})
        return {**result, "report_verified": True}
    except Exception:
        return {"scope": SCOPE, "report_verified": False, "status": "review_or_readback_failed", **flags()}
