"""Finite read-only continuation for Novara #491 and Agrigento December.

Uses the existing protected transformer, only on the exact trusted main push
selected by the finite marker. No scheduler, new credentials, network fetch of
official URLs, source approval, database write or publication.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess

from .dec03_landing_review import HOST, MAX_HTML, MAX_ATTACHMENT, _read, review_html
from . import novara_dec08_local_context as novara

MARKER = "Verify Dec10 exact Novara and Agrigento archive candidates"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
ROBOT_REVISION = "24c0389cc34b62fa62cc9a5e56fcbf68696a60fe"
NOVARA_NEW_LANDING = (
    novara.LANDING[0],
    "4f14277738fb6aeb0ea474a592957e7a8d6d597b754ab8a35112d6b6385eb924", 105669,
)
AGRIGENTO_LANDING = (
    HOST + "/it/prefetture/agrigento/evidenza/white-list",
    "2cd1379427733e5a9881e72d4b9564849f45e49935d5a34ef343831334be1a6f", 110650,
)
AGRIGENTO_PINS = (
    ("listed", HOST + "/sites/default/files/100/2026-12/elenco-iscritte-4-dicembre-2026.pdf",
     "d145d4cec01f4841d0375b7365d5d1c15475a74408b704ca0b37fa1cc9567df1", 1315098, "2026-12-04"),
    ("applicant", HOST + "/sites/default/files/100/2026-12/elenco-richiedenti-iscrizione-4-dicembre-2026.pdf",
     "337963436892b531e6526e039fba15dfacfcb9d17351c5ebcddb75fff0470d21", 422405, "2026-12-04"),
)


def selected_push(event, *, github_sha, checkout_sha, marker=MARKER):
    """Only a designated push of the exact checked-out trusted main revision."""
    if not isinstance(event, dict) or not re.fullmatch(r"[a-f0-9]{40}", github_sha or ""):
        return False
    head = event.get("head_commit")
    repo = event.get("repository")
    return bool(isinstance(head, dict) and isinstance(repo, dict)
                and repo.get("full_name") == REPOSITORY
                and event.get("ref") == "refs/heads/main"
                and event.get("after") == head.get("id") == github_sha == checkout_sha
                and isinstance(head.get("message"), str)
                and head["message"].splitlines()[:1] == [marker])


def selected_from_environment(*, marker=MARKER):
    if (os.environ.get("GITHUB_EVENT_NAME") != "push"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_REPOSITORY") != REPOSITORY):
        return False
    try:
        with Path(os.environ["GITHUB_EVENT_PATH"]).open("rb") as stream:
            raw = stream.read(2_000_001)
        if len(raw) > 2_000_000:
            return False
        event = json.loads(raw)
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True,
            check=True, timeout=5,
        ).stdout.strip()
        return selected_push(event, github_sha=os.environ.get("GITHUB_SHA"),
                             checkout_sha=revision, marker=marker)
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        return False


def _flags():
    return {"review_only": True, "population_binding_approved": False,
            "logical_record_census_approved": False, "source_edition_approved": False,
            "official_edition_date_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0, "public_promotions": 0}


def audit_agrigento(store, scanner, *, landing=AGRIGENTO_LANDING, pins=AGRIGENTO_PINS):
    """Read each exact original once; independent landing and physical evidence."""
    if len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"} or len({p[2] for p in pins}) != 2:
        raise ValueError("Exact distinct pair required")
    report = {**_flags(), "scope": "agrigento_dec04_exact_archive_source_only",
              "robot_revision": ROBOT_REVISION, "landing_sha256": landing[1],
              "landing_bytes": landing[2], "landing_readback_verified": False,
              "landing_diagnostic_completed": False}
    try:
        raw = _read(store, landing[1], landing[2], MAX_HTML)
        report["landing_readback_verified"] = True
        rows = review_html(raw, landing[0], pins)
        report["landing_diagnostic_completed"] = True
    except Exception as exc:
        report["landing_error_type"] = type(exc).__name__
        rows = [{"population": pin[0], "attachment_sha256": pin[2],
                 "attachment_bytes": pin[3]} for pin in pins]
    for row, pin in zip(rows, pins, strict=True):
        row["attachment_readback_verified"] = False
        try:
            raw = _read(store, pin[2], pin[3], MAX_ATTACHMENT)
            row["attachment_readback_verified"] = True
            row["physical_pdf_profile"] = scanner(raw, pin[0], authority="agrigento")
        except Exception as exc:
            row["attachment_error_type"] = type(exc).__name__
    report["attachment_readbacks_verified"] = sum(row["attachment_readback_verified"] for row in rows)
    report["physical_profiles_completed"] = sum("physical_pdf_profile" in row for row in rows)
    report["results"] = rows
    return report


def audit_novara_landings(store):
    """Consume #491's historical diagnostic, then independently read replacement
    landing; do not read the same four attachment bytes a second time."""
    previous = novara.audit(store)
    landing = NOVARA_NEW_LANDING
    current = {**_flags(), "scope": "novara_dec09_replacement_landing_source_only",
               "robot_revision": ROBOT_REVISION, "landing_sha256": landing[1],
               "landing_bytes": landing[2], "landing_readback_verified": False,
               "context_diagnostic_completed": False,
               "attachment_readbacks_from_same_batch": previous["attachment_readbacks_verified"]}
    try:
        raw = _read(store, landing[1], landing[2], MAX_HTML)
        current["landing_readback_verified"] = True
        current["results"] = novara.review_context(raw, landing[0], novara.ATTACHMENTS)
        current["context_diagnostic_completed"] = True
    except Exception as exc:
        current["landing_error_type"] = type(exc).__name__
    return previous, current


def run_selected(store, scanner):
    """Independent lanes; no unexpected diagnostic failure skips the other."""
    if not selected_from_environment():
        return [], False
    reports = []
    failed = False
    try:
        previous, current = audit_novara_landings(store)
        reports.extend((previous, current))
        failed |= (not previous["context_diagnostic_completed"]
                   or previous["attachment_readbacks_verified"] != 4
                   or not current["context_diagnostic_completed"])
    except Exception as exc:
        reports.append({**_flags(), "scope": "novara_dec08_dec09_archive_source_only",
                        "diagnostic_error_type": type(exc).__name__})
        failed = True
    try:
        agrigento = audit_agrigento(store, scanner)
        reports.append(agrigento)
        failed |= (not agrigento["landing_diagnostic_completed"]
                   or agrigento["attachment_readbacks_verified"] != 2
                   or agrigento["physical_profiles_completed"] != 2)
    except Exception as exc:
        reports.append({**_flags(), "scope": "agrigento_dec04_exact_archive_source_only",
                        "diagnostic_error_type": type(exc).__name__})
        failed = True
    return reports, bool(failed)
