"""Finite archive-only follow-up to the 11 December coverage review.

The three pins are discovery identities, not approved editions. A heading or
legacy date anchor is a clue, not a population census or an administrative date.
Only closed aggregate diagnostics and private capture proofs are retained.
"""
from __future__ import annotations

from io import BytesIO
import json
import os
from pathlib import Path
import re

import pdfplumber

from . import rotating_coverage as rotation
from . import prefecture_robots as robots
from .dec03_landing_review import MAX_ATTACHMENT, _Anchors, _date_label, _population_label
from . import auto_transform as transform
from white_list_archive.parsers import avellino_positioned as positioned

MARKER = "Review pinned Avellino and Livorno originals"
REVISION = "6cb8612c0bf754769e817a0e49f5b5cb0cf358ff"
# Prior read-only documentary follow-up. Verify the current frozen index and
# immutable capture before reading any original. Never substitute newer bytes.
PINS = {
    "avellino": (
        ("listed", "f76b5b8c43922486e3589df57d82e26e0aa9aabd3fd6cba6e0666e59f10fcc40",
         1040877, "2026-11-30"),
        ("applicant", "840423ec52e00b05a995cb433140cc1e3d0502ac14a43e42d781881f6ea074c0",
         405622, "2026-11-30"),
    ),
    "livorno": (
        ("listed", "45ed963dbbee7216b8e01d44febbab8b533ade17b503d8978ba7caffade063d6",
         103326, "2026-07-28"),
    ),
}
MAX_PAGES = 300
MAX_TEXT = 500_000
MAX_WORDS = 150_000


def profile_pdf(raw, authority, role):
    """Report source-shape clues without retaining any words, dates or rows."""
    if len(raw) > MAX_ATTACHMENT or not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid bounded PDF")
    layout = None
    if authority == "avellino":
        layout = positioned._LISTED if role == "listed" else positioned._APPLICANTS
    counts = dict(pages=0, pages_with_text=0, listed_heading_pages=0,
                  applicant_heading_pages=0, combined_heading_pages=0)
    if layout:
        counts.update(legacy_date_anchors=0, legacy_pages_without_anchors=0,
                      legacy_ambiguous_adjacent_anchors=0)
    text_size = word_count = 0
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= MAX_PAGES:
            raise ValueError("PDF page bound")
        counts["pages"] = len(pdf.pages)
        if layout:
            counts["legacy_page_count_matches"] = len(pdf.pages) == layout.page_count
        for page in pdf.pages:
            try:
                content = page.extract_text() or ""
                text_size += len(content)
                if text_size > MAX_TEXT:
                    raise ValueError("PDF text bound")
                counts["pages_with_text"] += int(bool(content.strip()))
                # These are literal line-level clues, not title placement or
                # evidence of the presence/absence of a complete population.
                hints = {_population_label(line) for line in
                         (" ".join(line.casefold().split()) for line in content.splitlines())
                         if len(line) <= 160 and re.match(r"^(?:elenco|lista|sezione)\b", line)}
                counts["listed_heading_pages"] += int("listed" in hints)
                counts["applicant_heading_pages"] += int("applicant" in hints)
                counts["combined_heading_pages"] += int("ambiguous_combined" in hints)
                if layout:
                    words = page.extract_words(use_text_flow=False, keep_blank_chars=False,
                                               x_tolerance=2, y_tolerance=3)
                    word_count += len(words)
                    if word_count > MAX_WORDS:
                        raise ValueError("PDF word bound")
                    anchors = sorted((span for span in positioned._date_spans(words)
                                      if layout.anchor_x_min <= float(span["x0"]) < layout.anchor_x_max),
                                     key=lambda span: float(span["top"]))
                    counts["legacy_date_anchors"] += len(anchors)
                    counts["legacy_pages_without_anchors"] += int(not anchors)
                    counts["legacy_ambiguous_adjacent_anchors"] += sum(
                        float(b["top"]) - float(a["top"]) < 4.0
                        for a, b in zip(anchors, anchors[1:]))
            finally:
                page.close()
    return counts


def audit(state, store, catalog, *, pins=PINS, scanner=profile_pdf):
    """Each authority and original has its own outcome; never infer absence."""
    if state.get("schema_version") != 1:
        raise ValueError("Invalid frozen index")
    results, private = [], {}
    for authority, entries in pins.items():
        proofs = private[authority] = {}
        rows = [dict(candidate_population=role, sha256=digest, bytes=size,
                     original_verified=False, profile_completed=False,
                     landing_exact_anchors=None, population_label_matches=None,
                     conflicting_population_labels=None, candidate_date_label_matches=None)
                for role, digest, size, _ in entries]
        group = dict(authority=authority, pages_verified=0, results=rows)
        results.append(group)
        try:
            candidates = [r for r in catalog["robots"] if r["authority_key"] == authority]
            if len(candidates) != 1:
                continue
            robot = candidates[0]
            report = state["robots"][authority]
            if (report.get("authority_key") != authority
                    or report.get("status") not in {"baseline", "changed", "unchanged"}
                    or report.get("checked_at") != report.get("last_successful_check_at")):
                continue
            start = transform._capture_timestamp_utc(report.get("checked_at"))
            if start is None:
                continue
            targets = {}
            for row, (role, digest, size, _) in zip(rows, entries, strict=True):
                urls = [url for url, res in report["resources"].items()
                        if res.get("role") == "candidate" and res.get("sha256") == digest
                        and res.get("byte_size") == size
                        and robots.allowed(url, robot["allowed_hosts"])]
                if len(urls) != 1:
                    continue
                entry = rotation._entry(report, urls[0], "candidate", start)
                if not entry:
                    continue
                targets[role] = entry
                try:
                    raw, proof = rotation._verify(store, entry)
                    proofs[role] = proof
                    row["original_verified"] = True
                    row["physical_clues"] = scanner(raw, authority, role)
                    row["profile_completed"] = True
                except Exception:
                    # Do not expose parser errors, row text or provider details.
                    continue
            if len(robot["landing_pages"]) > 3 or not targets:
                continue
            labels = {role: [] for role in targets}
            pages_ok = True
            for index, url in enumerate(robot["landing_pages"]):
                try:
                    if not robots.allowed(url, robot["allowed_hosts"]):
                        raise ValueError("Unexpected landing host")
                    page = rotation._entry(report, url, "landing", start)
                    if not page:
                        raise ValueError("Unverified landing")
                    raw, proof = rotation._verify(store, page)
                    parser = _Anchors(url, [v["url"] for v in targets.values()])
                    parser.feed(raw.decode("utf-8", errors="strict"))
                    parser.close()
                    if parser.current is not None:
                        raise ValueError("Unclosed target anchor")
                    proofs[f"page_{index}"] = proof
                    group["pages_verified"] += 1
                    for role, entry in targets.items():
                        labels[role].extend(parser.labels[entry["url"]])
                except Exception:
                    pages_ok = False
            if pages_ok and group["pages_verified"] == len(robot["landing_pages"]) > 0:
                for row, (role, _, _, date_clue) in zip(rows, entries, strict=True):
                    if role not in labels:
                        continue
                    values = labels[role]
                    matching = [label for label in values if _population_label(label) == role]
                    row.update(landing_exact_anchors=len(values), population_label_matches=len(matching),
                               conflicting_population_labels=sum(_population_label(label) not in {None, role}
                                                                 for label in values),
                               candidate_date_label_matches=sum(_date_label(label, date_clue)
                                                                for label in matching))
        except Exception:
            # One invalid authority cannot suppress the other.
            continue
    return private, {"scope": "avellino_livorno_exact_archive_followup", "results": results,
                     "originals_expected": sum(len(v) for v in pins.values()),
                     "originals_verified": sum(r["original_verified"] for g in results for r in g["results"]),
                     "profiles_completed": sum(r["profile_completed"] for g in results for r in g["results"]),
                     "edition_approved": False, "population_census_approved": False,
                     "privacy_approved": False, "approvals": 0, "publications": 0, "database_writes": 0}


def run_if_selected(state, store, revision, event, selected_push):
    # A one-shot continuation in the existing protected readiness job only.
    if (os.environ.get("GITHUB_JOB") != "transform" or event != "push"
            or not selected_push(marker=MARKER)):
        return None
    if revision != REVISION:
        return {"scope": "avellino_livorno_exact_archive_followup",
                "report_verified": False, "status": "frozen_revision_mismatch",
                "approvals": 0, "publications": 0, "database_writes": 0}
    try:
        catalog = json.loads(Path("data/source_registry/prefecture_robots.json").read_text(encoding="utf-8"))
        proofs, result = audit(state, store, catalog)
        result["robot_revision"] = revision
        transform.persist_operational_report(store, {"summary": result, "proofs": proofs})
        return {**result, "report_verified": True}
    except Exception:
        return {"scope": "avellino_livorno_exact_archive_followup",
                "report_verified": False, "status": "review_or_readback_failed",
                "approvals": 0, "publications": 0, "database_writes": 0}
