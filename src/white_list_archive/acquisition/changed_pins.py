"""Reproduce a private acquisition proposal for a previously enrolled, unselected PDF pair."""

from __future__ import annotations

import re
from itertools import permutations

from . import capture_bindings as bindings

ROLES = ("listed", "applicant")


def _pairs(robot, snapshot):
    """Use only the two current discovery receipts. Never infer roles from file names."""
    owner = robot["authority_key"]
    if (
        robot["sources"]
        or robot["population_mapping_reviewed"] is not False
        or snapshot["authority_key"] != owner
        or snapshot["population_mapping_reviewed"] is not False
        or snapshot["status"] not in {"baseline", "changed", "unchanged"}
        or not snapshot["checked_at"]
        or snapshot["checked_at"] != snapshot["last_successful_check_at"]
    ):
        return
    (page,) = robot["landing_pages"]
    pins = robot["capture_bindings"]  # already verified by enrol()
    prior = {p["population_scope"]: p for p in pins}
    if (
        len(pins) != 2
        or set(prior) != set(ROLES)
        or any(
            p["landing_url"] != page
            or p["authority_key"] != owner
            or "replaces_sha256" in p
            or not p["url"].lower().endswith(".pdf")
            for p in pins
        )
    ):
        return
    urls = snapshot["discovered_documents"]
    if (
        len(urls) != 2
        or len(set(urls)) != 2
        or not set(urls) <= set(snapshot["captured_urls"])
    ):
        return
    files = {}
    for url in urls:
        doc = snapshot["resources"][url]
        sha, size = doc["sha256"], doc["byte_size"]
        if (
            not url.lower().endswith(".pdf")
            or doc["resolved_url"] != url
            or doc["role"] != "candidate"
            or doc["source_keys"]
            or doc["archived_sha256"] != sha
            or doc["last_checked_at"] != snapshot["checked_at"]
            or not re.fullmatch("[a-f0-9]{64}", sha)
            or type(size) is not int
            or size <= 0
            or doc["content_type"].split(";")[0].strip().lower() != "application/pdf"
        ):
            return
        (receipt,) = [
            c for c in doc["capture_history"] if doc["capture_ids"] == [c["capture_id"]]
        ]
        if (
            receipt["source_key"] != owner + "-robot-discovery"
            or receipt["http_status"] != 200
            or receipt["sha256"] != sha
            or receipt["byte_size"] != size
            or receipt["content_type"].split(";")[0].strip().lower()
            != "application/pdf"
        ):
            return
        files[url] = dict(url=url, sha256=sha, byte_size=size)
    if len({f["sha256"] for f in files.values()}) != 2:
        return
    for order in permutations(urls):
        rows = [dict(prior[role], **files[url]) for role, url in zip(ROLES, order)]
        if (
            all(r["sha256"] == prior[r["population_scope"]]["sha256"] for r in rows)
            or any(
                r["url"] == p["url"] or r["sha256"] == p["sha256"]
                for r in rows
                for p in pins
                if r["population_scope"] != p["population_scope"]
            )
            or not all(bindings._within_bound(r) for r in rows)
        ):
            continue
        bindings._validate_pair(robot, rows)
        yield rows


def review(item, robot, snapshot, links, revision, digest):
    """Return one fingerprint only after the protected census read both labelled originals."""
    if (
        not re.fullmatch("[0-9a-f]{40}", revision)
        or item.get("status") != "distinct_labelled_pair"
        or item["intake"]["status"] != "review_pins"
        or item["authority"] != robot["authority_key"]
        or item["pages"] != 1
        or item["expected"] != 1
        or item["links"] != {"listed": 1, "applicant": 1}
        or len(links) != 2
    ):
        return None
    try:
        (rows,) = [
            pair
            for pair in _pairs(robot, snapshot)
            if all(
                links.get(r["url"]) == r["population_scope"]
                and item["verified"][r["population_scope"]] == [r["sha256"]]
                for r in pair
            )
        ]
    except (KeyError, ValueError, TypeError):
        return None
    return digest(
        dict(revision=revision, prior=robot["capture_bindings"], proposed=rows)
    )


def reproduce(robot, snapshot, revision, fingerprint, review_url, digest):
    """Rebuild the exact proposed pair, replacing the old review reference only on the draft."""
    if not re.fullmatch("[0-9a-f]{40}", revision) or not bindings._REVIEW.fullmatch(
        review_url
    ):
        raise ValueError("Missing protected verification job")
    (rows,) = [
        pair
        for pair in _pairs(robot, snapshot)
        if digest(
            dict(revision=revision, prior=robot["capture_bindings"], proposed=pair)
        )
        == fingerprint
    ]
    return [dict(row, review_url=review_url) for row in rows]
