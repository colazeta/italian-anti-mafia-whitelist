"""Private comparison of six series. Emit a bounded diagnostic, never row content."""
from collections import Counter
from types import SimpleNamespace
from contextlib import redirect_stderr, redirect_stdout
import csv
from datetime import datetime
from hashlib import sha256
from io import StringIO
import json
import logging
from urllib.parse import urlsplit

from compare_route_pins import PAIRS
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for


def require(ok):
    if not ok:
        raise ValueError("Unverified input")


def checked(data, pin):
    require(type(data) is bytes and 0 < len(data) == pin[2] <= 1_000_000
            and sha256(data).hexdigest() == pin[1])
    return data


def read(store, source, route, pin):
    # A legacy record can lack a recoverable catalogue receipt. The body
    # comparison is still useful but does not restore that receipt.
    try:
        manifest, _ = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=pin[0])
    except ValueError as exc:
        if not str(exc).startswith("Legacy capture provenance lacks"):
            raise
        return checked(store.read_digest_verified(pin[1]), pin), False
    uri = manifest["resource_url"]
    is_csv = source == "lodi-applicants"
    resolved = urlsplit(manifest["resolved_url"])
    require(sha256(uri.encode()).hexdigest() == route and manifest["http_status"] == 200
            and manifest["content_type"].split(";")[0].lower() == ("text/csv" if is_csv else "text/html")
            and manifest["sha256"] == pin[1] and manifest["byte_size"] == pin[2]
            and manifest["captured_at"] == pin[3])
    if is_csv:
        require(urlsplit(uri).hostname == "docs.google.com" and resolved.scheme == "https"
                and (manifest["resolved_url"] == uri or (resolved.hostname or "").endswith(".googleusercontent.com")))
    else:
        require(uri == manifest["resolved_url"] and uri.startswith("https://prefettura.interno.gov.it/"))
    return checked(store.read_verified(manifest), pin), True


def grid(raw, is_csv):
    # Diagnostic equality only. Cell order, whitespace, cell spans and inline
    # markup all matter. Never interpret differences as changes of legal status.
    if is_csv:
        rows = list(csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True))
        require(len(rows) > 1 and len(rows[0]) > 1 and any(any(r) for r in rows[1:]))
        return rows
    from lxml import html
    root = html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8", no_network=True, recover=False))
    tables = root.xpath("//table")
    require(tables and all(t.xpath(".//tr/td") for t in tables))
    return [html.tostring(t, encoding="utf-8", with_tail=False) for t in tables]


def role_table(series, raw):
    """Match the unique role title and headers through the approved readers."""
    from white_list_archive.parsers import biella_html, como_html
    source = SimpleNamespace(read_bytes=lambda:raw)
    if series in ("biella-listed", "biella-applicants"):
        tables = biella_html._tables(source)
        listed = biella_html._find_listed_table(tables)
        requests = biella_html._find_applicant_table(tables)
        require(listed is not requests)
        return listed if series == "biella-listed" else requests
    if series in ("como-listed", "como-applicants"):
        return como_html._find_table(como_html._tables(source), applicant=series == "como-applicants")
    if series == "lodi-applicants":
        return grid(raw, True)
    raise ValueError("No role reader")


def difference(a, b):
    require(bool(a) and bool(b))
    if a == b:
        return "equal"
    if Counter(map(tuple, a)) == Counter(map(tuple, b)):
        return "reordered"
    if len(a) == len(b):
        return "different_same_length"
    return "more_rows" if len(b) > len(a) else "fewer_rows"


def compare(series, pair, loader, progress=None):
    if progress is None:
        progress = {}
    progress["stage"] = "pair"
    key, url, old, new = pair
    require(key == ("la-spezia-robot-discovery" if series == "la-spezia-observed-20261226" else series))
    require(old[1] != new[1] and datetime.fromisoformat(old[3]) < datetime.fromisoformat(new[3]))
    progress["stage"] = "selected_capture"
    a, left = loader(key, url, old)
    checked(a, old)
    progress["stage"] = "subsequent_capture"
    b, right = loader(key, url, new)
    checked(b, new)
    progress["catalogue_pair_verified"] = left and right
    progress["stage"] = "document_tables"
    is_csv = series == "lodi-applicants"
    # A rejected role or replay must not erase the completed document check.
    out = progress
    if series in PAIRS and series.startswith("biella-"):
        # A page-wide comparison cannot attribute a change to either role.
        # Keep this signal separate, including parser refusals.
        try:
            out["whole_page_tables"] = "equal" if grid(a, False) == grid(b, False) else "different"
        except Exception:
            out["whole_page_tables"] = "unverified"
        out["tables"] = out["whole_page_tables"]
        progress["stage"] = "biella_roles"
        out["role_cells"] = difference(role_table(series, a), role_table(series, b))
    else:
        out["tables"] = "equal" if grid(a, is_csv) == grid(b, is_csv) else "different"
        if series in ("como-listed", "como-applicants", "lodi-applicants"):
            progress["stage"] = "role_cells"
            out["role_cells"] = difference(role_table(series, a), role_table(series, b))
    progress["stage"] = "double_read"
    if series == "la-spezia-observed-20261226":
        from white_list_archive.acquisition.la_spezia_applicant import inspect_applicant
        def replay(raw, pin):
            result = inspect_applicant(raw, digest=pin[1], size=pin[2], observed=pin[3][:10])
            return (result["physical_rows"] == 14 and result["header_rows"] == 1
                    and result["unique_dated_documentary_candidates"] == 13
                    and not result["held_invalid"] and not result["held_duplicate"])
        out["both_reproduce_reviewed_grid"] = replay(a, old) and replay(b, new)
    del out["stage"]
    return out


def run(loader):
    result = {}
    for series, pair in PAIRS.items():
        progress = {"catalogue_pair_verified": False}
        try:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                result[series] = compare(series, pair, loader, progress)
        except Exception:
            result[series] = {"tables": "unverified", **progress}
    return result


def main():
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            results = run(lambda *args: read(store, *args))
    except Exception:
        print("Comparison unavailable")
        return 1
    print(json.dumps(dict(diagnostic_only=True, series=results, public_promotions=0), sort_keys=True))
    return int(len(results) != 6 or not all(
        v["catalogue_pair_verified"] and "stage" not in v and v["tables"] in ("equal", "different")
        and v.get("both_reproduce_reviewed_grid", True)
        for v in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
