"""Small, archive-only discovery rotation for authorities outside the selection.

A pair here is a documentary lead from official links. No parser, edition, population
binding, publication, SQL write or live network retrieval is authorised.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import UUID

from . import auto_transform as transform
from . import prefecture_robots as robots
from .dec03_landing_review import MAX_ATTACHMENT, MAX_HTML, _Anchors, _population_label
from .paired_discovery import BUDGET, _verify

MARKER = "Start rotating archive checks for authorities outside the public selection"
BASE = 4
EXTRA = 3

# Finite read-only intake exception for the two-receipt Teramo original.
# Keep the general budget unchanged and authenticate the full capture as usual.
TERAMO_LISTED_URL = "https://prefettura.interno.gov.it/sites/default/files/83/2026-12/elenco-dei-fornitori_0.pdf"
TERAMO_LISTED_SHA256 = "de0cc88bb21704dca4ba0fde3f0012483271377a3c23a02920f683f1cf4799b5"
TERAMO_LISTED_BYTES = 2_607_559


def _window(keys, day, width):
    keys = sorted(keys)
    if not keys:
        return []
    start = day * width % len(keys)
    return (keys[start:] + keys[:start])[:width]


def _scope(ledger, selector, catalog):
    """Use the synchronised monitor only while it matches the selected release."""
    rows = ledger["prefectures"]
    selected = ledger["selected_publication"]
    roster = {r["authority_key"] for r in rows}
    robots.validate_catalog(catalog, roster)
    covered = {r["authority_key"] for r in rows if r["selected_public_sources"]}
    if (len(roster) != len(rows)
            or selected["release_tag"] != selector["release_tag"]
            or selected["registry_sha256"] != selector["files"]["registry.json"]["sha256"]
            or len(covered) != selected["authority_count"]
            or sum(len(r["selected_public_sources"]) for r in rows) != selected["source_count"]
            or sum(r["selected_public_source_presences"] for r in rows) != selected["source_presences"]
            or any(bool(r["selected_public_sources"]) != bool(r["selected_public_source_presences"])
                   for r in rows)):
        raise ValueError("Selected publication and monitoring roster disagree")
    return sorted(roster - covered)


def _entry(report, url, role, start):
    """Bind the current successful check to the precise archived original."""
    resource = report["resources"].get(url)
    if (not resource or resource.get("role") != role
            or resource.get("last_checked_at") != report["checked_at"]
            or resource.get("sha256") != resource.get("archived_sha256")
            or (role == "landing" and resource.get("resolved_url") != url)):
        return None
    # Landing bytes are retained only on change. For an unchanged page,
    # use the original capture ID carried forward by this successful check.
    # A new or changed page, and every attachment, requires a fresh capture.
    retained = role == "landing" and url not in report["captured_urls"]
    matches = []
    for h in resource.get("capture_history", []):
        at = transform._capture_timestamp_utc(h.get("captured_at"))
        if at is None:
            continue
        if retained:
            if at >= start:
                return None
            if resource.get("capture_ids") == [h.get("capture_id")]:
                matches.append(h)
        elif start <= at <= start + BUDGET:
            matches.append(h)
    if len(matches) != 1:
        return None
    item = matches[0]
    limit = MAX_HTML if role == "landing" else MAX_ATTACHMENT
    if (role == "candidate" and report.get("authority_key") == "teramo"
            and url == TERAMO_LISTED_URL and resource.get("resolved_url") == url
            and item.get("sha256") == TERAMO_LISTED_SHA256
            and item.get("byte_size") == TERAMO_LISTED_BYTES
            and str(item.get("content_type", "")).split(";")[0].strip().lower() == "application/pdf"
            and str(resource.get("content_type", "")).split(";")[0].strip().lower() == "application/pdf"):
        limit = TERAMO_LISTED_BYTES
    if (item.get("source_key") != report["authority_key"] + "-robot-discovery"
            or item.get("sha256") != resource.get("sha256")
            or item.get("byte_size") != resource.get("byte_size")
            or resource.get("capture_ids") != [item.get("capture_id")]
            or item.get("http_status") != 200
            or type(item.get("byte_size")) is not int or not 0 < item["byte_size"] <= limit
            or not transform._HEX64.fullmatch(item.get("sha256") or "")
            or not isinstance(item.get("capture_id"), str)):
        return None
    try:
        if str(UUID(item["capture_id"])) != item["capture_id"]:
            return None
    except ValueError:
        return None
    mime = str(item.get("content_type", "")).split(";")[0].strip().lower()
    if not mime or (mime in {"text/html", "application/xhtml+xml"}) != (role == "landing"):
        return None
    return {"url": url, "state": item}


def _links(raw, page, hosts):
    """Read human-readable link labels. Never decide the population by filename."""
    documents, _, _ = robots.discover_links(raw, page, hosts)
    anchors = _Anchors(page, documents)
    anchors.feed(raw.decode("utf-8", errors="strict"))
    anchors.close()
    if anchors.current is not None:
        raise ValueError("Unclosed target link")
    roles = {"listed": [], "applicant": []}
    ambiguous = False
    for url, labels in anchors.labels.items():
        hints = [_population_label(label) for label in labels]
        if not any(hints):
            continue
        if len(hints) != 1 or hints[0] not in roles:
            ambiguous = True
        else:
            roles[hints[0]].append(url)
    return roles, ambiguous


def _review(store, robot, report, turn, summary, proofs, selected_hashes):
    key = robot["authority_key"]
    if (report.get("authority_key") != key or report.get("status") not in {"baseline", "changed", "unchanged"}
            or report.get("checked_at") != report.get("last_successful_check_at")):
        return "incomplete_check"
    start = transform._capture_timestamp_utc(report.get("checked_at"))
    if start is None:
        return "incomplete_check"
    hosts = robot["allowed_hosts"]
    urls = _window(robot["landing_pages"], turn, 3)
    roles = {"listed": set(), "applicant": set()}
    ambiguous = False
    for index, url in enumerate(urls):
        page = _entry(report, url, "landing", start)
        if not page:
            continue
        raw, proofs[f"page_{index}"] = _verify(store, page)
        summary["pages_verified"] += 1
        proofs[f"page_{index}"].update(captured_at=page["state"]["captured_at"],
                                      checked_at=report["checked_at"])
        summary["retained_pages"] += int(url not in report["captured_urls"])
        found, conflict = _links(raw, url, hosts)
        ambiguous |= conflict
        for role, links in found.items():
            roles[role].update(links)
    if not summary["pages_verified"]:
        return "page_capture_required"
    summary["listed_links"] = len(roles["listed"])
    summary["applicant_links"] = len(roles["applicant"])
    if ambiguous or any(len(links) > 1 for links in roles.values()):
        return "multiple_or_combined_links"
    if not any(roles.values()):
        return "layout_or_population_review"
    pair = {role: _entry(report, next(iter(links)), "candidate", start)
            for role, links in roles.items() if links}
    if not all(pair.values()):
        return "attachment_capture_required"
    # Provisional labels are never a licence to reuse an already selected
    # derivative or a shared document as two distinct original inputs.
    if any(entry["state"]["sha256"] in selected_hashes for entry in pair.values()):
        return "previously_selected_input"
    inputs = [*proofs.values(), *(entry["state"] for entry in pair.values())]
    for field in ("capture_id", "sha256"):
        if len({item[field] for item in inputs}) != len(inputs):
            return "shared_or_conflicting_input"
    for role, entry in pair.items():
        _, proofs[role] = _verify(store, entry)
        summary["attachments_verified"] += 1
    if len(pair) < 2:
        return "single_population_link"
    if summary["pages_verified"] < len(robot["landing_pages"]):
        return "further_pages_required"
    return "pair_for_review"


def review(state, store, ledger, selector, catalog, revision, *, commissioning=False):
    if state.get("schema_version") != 1 or not transform._HEX40.fullmatch(revision):
        raise ValueError("Frozen robot revision required")
    gaps = _scope(ledger, selector, catalog)
    registry = {r["authority_key"]: r for r in catalog["robots"]}
    reports = state["robots"]
    if set(reports) != set(registry):
        raise ValueError("Robot index does not match the reviewed roster")
    # Use a frozen check date so that a retry of the same state is deterministic.
    checks = {k: transform._capture_timestamp_utc(r.get("checked_at")) for k, r in reports.items()}
    dates = sorted(t for t in checks.values() if t is not None)
    if len(dates) * 2 <= len(registry):
        raise ValueError("No reliable territorial check day")
    instant = dates[len(dates) // 2]
    day = instant.date().toordinal()
    selected = {row["authority_key"]: {s["sha256"] for s in row["selected_public_sources"]}
                for row in ledger["prefectures"]}
    short, updates = [], []
    for k in registry:
        if checks[k] is None:
            continue
        try:
            candidates = {
                entry["state"]["sha256"] for url, res in reports[k]["resources"].items()
                if res.get("role") == "candidate" and robots.allowed(url, registry[k]["allowed_hosts"])
                and (entry := _entry(reports[k], url, "candidate", checks[k]))
            } - selected[k]
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if len(candidates) == 2 and k in gaps:
            short.append(k)
        if candidates and k not in gaps:
            updates.append(k)
    # The base rotation includes every gap regardless of layout or missing files.
    # The secondary rotation is a scheduling hint only.
    # The first run also follows the two outstanding documentary handoffs.
    update = ["avellino"] if commissioning and "avellino" in updates else _window(updates, day, 1)
    pilot = ["livorno"] if commissioning and "livorno" in gaps else []
    chosen = dict.fromkeys(_window(gaps, day, BASE) + _window(short, day, EXTRA) + pilot + update)
    turn = day // max(1, (len(gaps) + BASE - 1) // BASE)
    details, results = {}, []
    for k in chosen:
        item = {"authority": k, "track": "expansion" if k in gaps else "update",
                "pages_verified": 0, "retained_pages": 0, "attachments_verified": 0,
                "listed_links": None, "applicant_links": None}
        details[k] = {}
        try:
            if checks[k] is None or abs((checks[k] - instant).total_seconds()) > 86400:
                item["status"] = "stale_or_missing_check"
            else:
                item["status"] = _review(store, registry[k], reports[k], turn, item, details[k], selected[k])
        except Exception:
            # One bad object, catalogue or page cannot hide unrelated results.
            item["status"] = "archive_or_page_unverified"
        results.append(item)
    return details, {
        "scope": "rotating_coverage_review", "robot_revision": revision,
        "as_of_utc": instant.date().isoformat(), "missing_authorities": len(gaps),
        "two_capture_hints": len(short), "update_hints": len(updates),
        "reviewed_authorities": len(results),
        "pairs_for_review": sum(row["status"] == "pair_for_review" for row in results),
        "results": results, "approvals": 0, "publications": 0, "database_writes": 0,
    }


def run_if_selected(state, store, revision, event, selected_push):
    """Run on a completed territorial sweep or the explicit commissioning push."""
    # The commissioning push also reaches ordinary CI. Only the protected
    # transform job supplies the frozen index and uses the extra summary.
    if (os.environ.get("GITHUB_JOB") != "transform"
            or not isinstance(revision, str) or not transform._HEX40.fullmatch(revision)):
        return None
    commissioning = event == "push" and selected_push(marker=MARKER)
    if event != "workflow_run" and not commissioning:
        return None
    try:
        def read(path):
            return json.loads(Path(path).read_text(encoding="utf-8"))
        proofs, result = review(state, store, read("data/monitoring/national_coverage.json"),
                                read("data/publication/public_snapshot.json"),
                                read("data/source_registry/prefecture_robots.json"), revision,
                                commissioning=commissioning)
        transform.persist_operational_report(store, {"summary": result, "proofs": proofs})
        return {**result, "report_verified": True}
    except Exception:
        # Keep this optional review independent from the SQL and publication gates.
        return {"scope": "rotating_coverage_review", "report_verified": False,
                "status": "review_failed", "approvals": 0, "publications": 0, "database_writes": 0}
