"""Public robot directory: configuration and selected release metadata, no company rows."""
import argparse
import csv
import hashlib
import json
import re
import time
from datetime import date
from pathlib import Path
from urllib.error import URLError

from white_list_archive.acquisition.prefecture_robots import CATALOG

ROOT = Path(__file__).resolve().parents[3]
MONITORING = ROOT / "data/monitoring/national_coverage.json"
PUBLIC_SNAPSHOT = ROOT / "data/publication/public_snapshot.json"
SOURCE_REGISTRY = ROOT / "data/source_registry"


def _selected_public_sources():
    """Only the exact SHA-pinned selected release may define the publication baseline."""
    ledger = json.loads(MONITORING.read_text())
    manifest = json.loads(PUBLIC_SNAPSHOT.read_text())
    selected = ledger.get("selected_publication", {})
    selected_registry = manifest.get("files", {}).get("registry.json", {})
    if (selected.get("release_tag") != manifest.get("release_tag")
            or selected.get("registry_sha256") != selected_registry.get("sha256")):
        raise ValueError("Robot publication comparison lacks a matching selected release ledger")
    sources_by_authority = {}
    seen_keys = set()
    for row in ledger["prefectures"]:
        authority = row["authority_key"]
        if authority in sources_by_authority:
            raise ValueError("Duplicate authority in selected release ledger")
        sources = row.get("selected_public_sources") or []
        projected = []
        for source in sources:
            fields = ("source_key", "register_key", "population_scope", "reference_date", "sha256")
            item = {key: source[key] for key in fields}
            if item["source_key"] in seen_keys or not re.fullmatch(r"(?:[0-9a-f]{64}|bundle:[0-9a-f]{64})", item["sha256"]):
                raise ValueError("Unusable selected source identity")
            if not re.fullmatch(r"20\d\d-\d\d-\d\d", item["reference_date"]):
                raise ValueError("Unusable selected source date")
            seen_keys.add(item["source_key"])
            projected.append(item)
        if (max((item["reference_date"] for item in projected), default=None)
                != row.get("latest_selected_public_reference_date")):
            raise ValueError("Selected source date and authority summary disagree")
        sources_by_authority[authority] = sorted(projected, key=lambda item: item["source_key"])
    if (len(seen_keys) != selected.get("source_count")
            or sum(bool(rows) for rows in sources_by_authority.values()) != selected.get("authority_count")):
        raise ValueError("Selected source counts do not reconcile")
    return sources_by_authority


def _source_rows(filename):
    with (SOURCE_REGISTRY / filename).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("Invalid source map header")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Malformed source map record")
            yield row


def _checked(day):
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("Invalid source verification date")
    return day


def _source_maps(robots):
    """Project documentary links only. Never assign a publication or capture permission."""
    pages = {robot["authority_key"]: set(robot["landing_pages"]) for robot in robots}
    if len(pages) != len(robots):
        raise ValueError("Duplicate authority in robot directory")

    def page(key, url):
        if (url not in pages.get(key, ()) or ".." in url or not re.fullmatch(
                r"https://(?:prefettura\.interno\.gov\.it|www\.regione\.vda\.it|www\.utgpotenza\.it)/[A-Za-z0-9._/-]+", url)):
            raise ValueError("Source page outside the authority's official landing pages")
        return url

    def scope(code, day):
        if not re.fullmatch(r"WL-REGIME-[A-Z0-9]+(?:-[A-Z0-9]+)*", code):
            raise ValueError("Invalid source regime")
        return dict(regime_code=code, listed=[], applicant=[], combined=False,
                    checked_on=_checked(day), review="", document="", sha256="")

    verified = set()
    for row in _source_rows("verified_primary_pages.csv"):
        key = row["authority_key"]
        if key in verified or row["verification_status"] != "verified":
            raise ValueError("Expected one verified primary page per mapped authority")
        page(key, row["landing_url"])
        _checked(row["verification_date"])
        verified.add(key)

    grouped = {key: {} for key in pages}
    seen = set()
    for row in _source_rows("source_series_inventory.csv"):
        key, series = row["authority_key"], row["source_series_key"]
        role, regime = row["population_scope"], row["regime_code"]
        if (key not in verified or not series or series in seen
                or role not in {"listed", "applicant", "listed_and_applicant"}
                or row["resource_resolution_status"] not in {
                    "landing_page_resolved", "direct_series_page_resolved", "linked_application_resolved"}):
            raise ValueError("Invalid or unresolved source series")
        seen.add(series)
        url = page(key, row["series_url"])
        entry = grouped[key].setdefault(regime, scope(regime, row["verified_date"]))
        # The most recent series check within this regime, never an edition date.
        entry["checked_on"] = max(entry["checked_on"], row["verified_date"])
        combined = role == "listed_and_applicant"
        entry["combined"] |= combined
        for population in ("listed", "applicant"):
            if (role == population or combined) and url not in entry[population]:
                entry[population].append(url)

    for key in verified:
        if not grouped[key] or any(not item["listed"] or not item["applicant"]
                                   for item in grouped[key].values()):
            raise ValueError("Incomplete populations in verified source map")

    for row in _source_rows("pending_source_reviews.csv"):
        key = row["authority_key"]
        # The verified inventory supersedes old notes, including stale links.
        if key in verified:
            continue
        if key not in pages or grouped[key]:
            raise ValueError("Duplicate or unknown pending source review")
        entry = scope(row["regime_code"], row["checked_on"])
        url, digest, review = row["document_url"], row["sha256"], row["review"]
        if (not review.strip() or not review.isprintable() or "<" in review or ">" in review
                or bool(url) != bool(digest) or (url and (
                    ".." in url or not re.fullmatch(
                        r"https://prefettura\.interno\.gov\.it/sites/default/files/[A-Za-z0-9._/-]+", url)
                    or not re.fullmatch("[a-f0-9]{64}", digest)))):
            raise ValueError("Invalid pending source evidence")
        entry.update(listed=[page(key, row["listed_url"])], review=review, document=url, sha256=digest)
        grouped[key][entry["regime_code"]] = entry

    if not all(grouped.values()):
        raise ValueError("Missing source review for an unmapped authority")
    return {key: [items[code] for code in sorted(items)] for key, items in grouped.items()}


def public_directory(catalog):
    selected = _selected_public_sources()
    if {r["authority_key"] for r in catalog["robots"]} != set(selected):
        raise ValueError("Selected release ledger does not match 106 robot authorities")
    mapping = _source_maps(catalog["robots"])
    return {"schema_version": 1, "schedule": "daily", "robots": [
        {"authority_key": r["authority_key"], "name": r["name"], "region": r["region"],
         "landing_pages": r["landing_pages"], "reviewed_resources": len(r["sources"]),
         "population_mapping_reviewed": r["population_mapping_reviewed"],
         "source_map": mapping[r["authority_key"]],
         "selected_public_sources": selected[r["authority_key"]]}
        for r in catalog["robots"]]}


def validate_public_robots(data):
    expected = public_directory(json.loads(CATALOG.read_text()))
    if data != expected:
        raise ValueError("Public robot directory differs from reviewed robot and release configuration")


def render_directory():
    data = public_directory(json.loads(CATALOG.read_text()))
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def verify_live(base_url):
    """Confirm the public directory and its reader, independently of company rows."""
    from . import public_snapshot

    if base_url.rstrip("/") + "/" != public_snapshot.PAGES_URL:
        raise ValueError("Unexpected public portal")
    body = render_directory()
    resources = {"data/robots.json": body, "robots.js": (ROOT / "public-site/robots.js").read_bytes()}
    digests = {name: hashlib.sha256(raw).hexdigest() for name, raw in resources.items()}
    for attempt in range(5):
        try:
            for name, raw in resources.items():
                url = public_snapshot.PAGES_URL + name + f"?map={digests[name]}&attempt={attempt}"
                if public_snapshot.download(url, len(raw)) != raw:
                    raise ValueError("Live source directory mismatch")
            break
        except (URLError, OSError, ValueError):
            if attempt == 4:
                raise
            time.sleep(5 * (attempt + 1))
    profiles = json.loads(body)["robots"]
    scoped = {r["authority_key"]: r["source_map"] for r in profiles}
    pending = sorted(key for key, entries in scoped.items()
                     if any(not entry["applicant"] or not entry["listed"] for entry in entries))
    scopes = [entry for entries in scoped.values() for entry in entries]
    return dict(authorities=len(profiles), mapped=len(profiles)-len(pending), pending=pending,
                scopes=len(scopes), complete_scopes=sum(bool(s["applicant"] and s["listed"]) for s in scopes),
                files=digests)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-live")
    args = parser.parse_args()
    if args.verify_live is not None:
        print(json.dumps({"source_directory_verified": verify_live(args.verify_live)}, sort_keys=True))
    else:
        Path("public-site/data/robots.json").write_bytes(render_directory())
