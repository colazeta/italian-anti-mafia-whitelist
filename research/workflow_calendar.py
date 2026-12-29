"""UTC observation windows with reviewed calendar changes and explicit evidence limits."""
from bisect import bisect_left
from collections import Counter
from datetime import datetime, timedelta, timezone
import math
import re
from statistics import median
import subprocess
import sys

from workflow_inventory import ROOT, git

sys.path.insert(0, str(ROOT / "scripts"))
import schedule_health


ROBOTS = "prefecture-robots.yml"
TRANSFORM = "transform-reviewed-captures.yml"
# API merged_at, rather than the timestamp of a local checkout or a first observed run.
REVIEWED = {
    ROBOTS: (
        (207, "2026-09-27T20:47:57Z", "e17f28528ccaa960beffc36f0b62aef4da3669d1", ("17 4 * * *",)),
        (740, "2026-12-26T14:32:11Z", "649b43847cae330fb5f4800cfbc6f21ce10e6f63",
         ("17 4 * * 0", "17 4 * * 1-6", "17 16 * * *")),
    ),
    TRANSFORM: (
        (224, "2026-11-07T11:14:04Z", "f2cf7ba170a67df91e8271941973869d720b08fa", ("43 18 * * 0",)),
    ),
}


def instant(value):
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("Missing timezone")
    return moment.astimezone(timezone.utc)


def utc(moment):
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def stats(sample):
    """Median and nearest-rank p95, in seconds, on nonmissing observations."""
    data = list(sample)
    values = sorted(x for x in data if x is not None)
    return dict(n=len(values), excluded=len(data) - len(values),
                median=median(values) if values else None,
                p95=values[math.ceil(0.95 * len(values)) - 1] if values else None)


def _literal_crons(revision, path):
    tree = git("ls-tree", revision, "--", path)
    if not tree:
        return ()
    source = git("cat-file", "blob", tree.split()[2])
    return tuple(re.findall(r"""^    - cron: ['"]([^'"]+)['"]$""", source, re.M))


def _evidence(path, epochs):
    """A shallow checkout may lack older Git objects. Keep that limitation visible."""
    previous = ()
    proof = []
    for pr, at, revision, rules in epochs:
        try:
            if _literal_crons(revision + "^1", path) != previous or _literal_crons(revision, path) != rules:
                raise ValueError("Reviewed schedule change differs from the Git objects")
            state = "parent_and_merge_checked"
        except subprocess.CalledProcessError:
            state = "documented_only"
        proof.append(dict(pull=pr, merged_at=at, revision=revision, cron_utc=list(rules), evidence=state))
        previous = rules
    return proof


def _slots(epochs, cutoff):
    # Generate the first tick beyond the observation end as the exclusive upper bound.
    # No daily tick is backfilled on a date before that rule was introduced.
    slots = {}
    for i, (pr, at, _, expressions) in enumerate(epochs):
        begin = instant(at)
        end = instant(epochs[i + 1][1]) if i + 1 < len(epochs) else cutoff + timedelta(days=8)
        for expression in expressions:
            minute, hour, _, _, days = expression.split()
            weekdays = range(7) if days == "*" else range(int(days[0]), int(days[-1]) + 1)
            tick = begin.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
            while tick < end:
                if begin <= tick and tick.isoweekday() % 7 in weekdays:
                    slots[tick] = pr
                tick += timedelta(days=1)
    return sorted(slots.items())


def _rows(epochs, runs, cutoff, started):
    ticks = _slots(epochs, cutoff)
    times = [instant(row["created_at"]) for row in runs]
    rows = []
    for (tick, pr), (end, _) in zip(ticks, ticks[1:]):
        if tick > cutoff:
            break
        inside = runs[bisect_left(times, tick):bisect_left(times, end)]
        counts = Counter(item["conclusion"] or item["status"] for item in inside)
        rows.append(dict(start=utc(tick), end_exclusive=utc(end), calendar_pr=pr,
                         open=cutoff < end, closed_before_collection=end <= started,
                         observed_s=int((min(cutoff, end) - tick).total_seconds()),
                         events=len(inside), ids=[r["id"] for r in inside], success=counts["success"],
                         failures=counts["failure"] + counts["timed_out"],
                         first_offset_s=int((instant(inside[0]["created_at"]) - tick).total_seconds())
                         if inside else None))
    if sum(r["events"] for r in rows) != len(runs):
        raise ValueError("Scheduled events outside the reviewed calendar")
    return rows


def _measure(rows):
    closed = [row for row in rows if not row["open"]]
    return dict(expected=len(rows), closed=len(closed),
                closed_with_event=sum(bool(r["events"]) for r in closed),
                closed_with_success=sum(bool(r["success"]) for r in closed),
                empty_closed=[r["start"] for r in closed if not r["events"]],
                multiple_starts=[r["start"] for r in rows if r["events"] > 1],
                first_offset_s=stats(r["first_offset_s"] for r in rows))


def calendar(name, source, definition, runs, cutoff, started, api_total):
    """Each run ID represents one creation, even when the latest attempt is a rerun."""
    path = ".github/workflows/" + name
    runs = sorted(runs, key=lambda r: (instant(r["created_at"]), r["id"]))
    if (len({r["id"] for r in runs}) != len(runs)
            or any(r["path"].split("@")[0] != path or r["event"] != "schedule"
                   or instant(r["created_at"]) > cutoff for r in runs)):
        raise ValueError("Invalid scheduled sample")
    if api_total is not None and (type(api_total) is not int or api_total != len(runs)):
        raise ValueError("Schedule pagination incomplete or duplicated")
    epochs = [e for e in REVIEWED.get(name, ()) if instant(e[1]) <= cutoff]
    totals = dict(api_total=api_total, runs=len(runs), successful_runs=sum(r["conclusion"] == "success" for r in runs),
                  by_status=dict(Counter(r["conclusion"] or r["status"] for r in runs)),
                  between_creations_s=stats(int((instant(b["created_at"]) - instant(a["created_at"])).total_seconds())
                                            for a, b in zip(runs, runs[1:])),
                  created_to_updated_s=stats(r["created_to_updated_s"] for r in runs),
                  attempts_after_first=sum(r["run_attempt"] - 1 for r in runs))
    rules = definition["triggers"]["schedule"]["cron_utc"]
    # Unknown calendars must not be retroactively inferred from today's checkout.
    if not epochs or not rules or tuple(rules) != epochs[-1][-1]:
        return dict(**totals, calendar_support="review_required", expected=None,
                    confirmed_empty_api_windows=None, windows=[])
    rows = _rows(epochs, runs, cutoff, started)
    last_three = schedule_health.windows(source, path, runs, cutoff)
    if last_three is None:
        raise ValueError("Calendar unsupported by schedule_health")
    compared = 0
    for row, check in zip(reversed(rows), reversed(last_three)):
        if instant(row["start"]) < instant(epochs[-1][1]):
            break
        if (instant(row["start"]) != instant(check["start"]) or row["ids"] != check["observed_ids"]
                or row["first_offset_s"] != check["first_seconds"]):
            raise ValueError("Calendar disagrees with schedule_health")
        compared += 1
    by_slot = {}
    for row in rows:
        label = f"#{row['calendar_pr']} {row['start'][11:16]} UTC"
        by_slot.setdefault(label, []).append(row)
    # An empty interval is never proof of a missed trigger. Pagination evidence
    # and a window already closed when collection began are both necessary.
    empty = [r["start"] for r in rows if r["closed_before_collection"] and not r["events"]]
    return dict(**totals, **_measure(rows), calendar_support="reviewed_epochs",
                evidence=_evidence(path, epochs), schedule_health_windows_checked=compared,
                confirmed_empty_api_windows=empty if api_total is not None else None,
                by_calendar_slot={label: _measure(items) for label, items in by_slot.items()},
                windows=rows)
