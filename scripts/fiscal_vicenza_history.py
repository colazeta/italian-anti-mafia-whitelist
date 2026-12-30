"""Reconcile four earlier pairs. Only safe totals, never names, codes or events."""
from datetime import date

import depth_vicenza as reader
import depth_workbooks as books
import fiscal_vicenza_sheets as sheets

_require = books.require


def _pair(store, day, stage):
    tables = {}
    cutoff = date.fromisoformat(day)
    for role in ("listed", "applicant"):
        stage[0] = role + "_capture"
        url, cid, digest, size = reader.intake.HISTORY[day, role]
        manifest, _ = books.load_catalogued_capture(books.CaptureCatalogue(store),
            source_key="vicenza-robot-discovery", capture_id=cid)
        _require(manifest["resource_url"] == manifest["resolved_url"] == url
                 and manifest["captured_at"][:10] == day and manifest["sha256"] == digest
                 and manifest["byte_size"] == size)
        raw = books.checked(store.read_verified(manifest), dict(sha256=digest, byte_size=size))
        stage[0] = role + "_table"
        tables[role] = reader._table(raw, role, [0], current=True, history=day)
        if role == "applicant":
            stage[0] = "applications"
            apps = tables[role]
            _require(not any(held for _, held, _ in apps))
            total = reader._prior(raw, apps, cutoff=cutoff, expected=len(apps))
    stage[0] = "listings"
    veto = {reader._name(row["name"]) for _, _, row in apps}
    accepted = []
    summary = reader._analyse(tables["listed"], "listed", veto, cutoff=cutoff, accepted=accepted)
    n = len(accepted)
    _require(n == summary["listed"] and n >= 10 and summary["listed_rows"] - n >= 10 and total >= 10)
    matches = {(r["name"], r["identifier"], reader._day(r["listing_date"]), reader._day(r["expiry_date"]))
               for r in accepted if reader.intake._shape(r["status"]) == "blank"}
    return dict(listed=n, applicant=total), matches


def replay(store, current_parts):
    earlier = [store.read_digest_verified(reader.PINS[r][0]) for r in ("listed", "applicant")]
    # Only observations missing corroboration in the existing comparison
    # can gain it here. A third copy of a known match cannot add a card.
    missing = sheets._accepted(current_parts, True) - sheets._accepted(earlier, False)
    totals, found = {}, set()
    for day in sorted({d for d, _ in reader.intake.HISTORY}):
        stage = ["capture"]
        try:
            totals[day], matches = _pair(store, day, stage)
            found.update(missing & matches)
        except Exception:
            totals[day] = dict(held=stage[0])
    # No small differences, subsets or individual match counts.
    return dict(history=totals, potential_group=len(found) >= 10, publications=0)
