"""Read-only continuity of both La Spezia populations from four exact captures."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import logging

from compare_selected_routes import grid
from depth_la_spezia import PIN, _grids, diagnostics, review_metrics
import check_la_spezia_observation as baseline
from white_list_archive.acquisition.la_spezia_archive_preflight import review_source_content
from white_list_archive.acquisition.release_readiness import explicit_update_date
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

SOURCE = "la-spezia-robot-discovery"
# Exact role URLs, immutable capture IDs, SHA-256, bytes and capture instants
# from robot-state 7e1e65672697d4ff6f20585d880abe6c689f4689.
PAIRS = {
    "listed": (PIN["url"],
               ("a96b6816-b35b-44ec-9c4a-abe3759e4547", PIN["sha256"], PIN["byte_size"],
                "2026-12-26T00:08:40.071866+00:00"),
               ("964d4c7d-0462-429e-9cba-4bc5ba04a82a",
                "8ef7e5a8d12347f82657f1ce849f8218f4974ea4743fd236244f12a7275c07eb",
                148347, "2026-12-28T13:29:05.236411+00:00")),
    "applicant": (baseline.URL,
                  ("ab7d2385-eb80-423a-8f97-f3201084328a", baseline.DIGEST, baseline.SIZE,
                   baseline.CAPTURED),
                  ("73391a4c-5b09-4be9-b178-bee005f38772",
                   "6cf39c61114b4e120abc037513af7a05b8aeea2f341f1e5d301751ae47233454",
                   81614, "2026-12-28T13:29:09.067785+00:00")),
}


def require(ok):
    if not ok:
        raise ValueError("Unverified La Spezia continuity")


def checked(raw, pin):
    require(type(raw) is bytes and len(raw) == pin[2] and sha256(raw).hexdigest() == pin[1])
    return raw


def load(store, url, pin):
    manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=SOURCE, capture_id=pin[0])
    require(manifest["resource_url"] == manifest["resolved_url"] == url
            and manifest["sha256"] == pin[1] and manifest["byte_size"] == pin[2]
            and manifest["captured_at"] == pin[3] and manifest["http_status"] == 200
            and manifest["content_type"].split(";")[0].lower() == "text/html")
    return checked(store.read_verified(manifest), pin), receipt["catalogue_record_sha256"]


def compare(role, old, new, old_pin, new_pin):
    checked(old, old_pin)
    checked(new, new_pin)
    require(old_pin[1] != new_pin[1] and old_pin[3] < new_pin[3])
    return (explicit_update_date(old, old_pin[3]) == baseline.PAGE_UPDATED
            and explicit_update_date(new, new_pin[3]) == baseline.PAGE_UPDATED
            and grid(old, False) == grid(new, False)
            and _grids(old, role) == _grids(new, role)
            and review_source_content(old, role) == review_source_content(new, role))


def run(loader):
    original = {}
    evidence = {}
    for role, (url, old_pin, new_pin) in PAIRS.items():
        old, old_receipt = loader(url, old_pin)
        new, new_receipt = loader(url, new_pin)
        equal = compare(role, old, new, old_pin, new_pin)
        evidence[role] = dict(tables_equal=equal, old_sha256=old_pin[1],
                              current_sha256=new_pin[1], old_catalogue_sha256=old_receipt,
                              current_catalogue_sha256=new_receipt, observed_at=new_pin[3])
        original[role] = old
    equal = all(v["tables_equal"] for v in evidence.values())
    result = dict(authority="la-spezia", exact_pair_equal=equal, evidence=evidence,
                  screen_observed_on=baseline.OBSERVED, diagnostic_only=True,
                  edition_approved=False, status_approved=False, publications=0)
    if equal:
        # Reproduce the historical screen on its exact inputs. The later capture
        # preserves documentary content; it is not evidence of present-day validity.
        counts = review_metrics(diagnostics(original["listed"], original["applicant"]))
        result["counts"] = counts
    return result


def main():
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            result = run(lambda *args: load(store, *args))
    except Exception:
        print(json.dumps(dict(authority="la-spezia", exact_pair_equal=False,
                              diagnostic_only=True, publications=0, status="blocked")))
        return 1
    print(json.dumps(result, sort_keys=True))
    return int(not result["exact_pair_equal"])


if __name__ == "__main__":
    raise SystemExit(main())
