"""Private, read-only review of the 11 documentary series already checked by access-sources."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from hashlib import sha256
import json
import logging
from math import isfinite
import os
from pathlib import Path

import fiscal_access_dossier as dossier
import fiscal_access_sources as sources
from fiscal_access_sources import prior
from white_list_archive.publishing import companies, documentary_depth as depth


# Only the already masked "Access sources" object from 162255577612.
# That job failed independently. Its shape is a regression fixture, never authority.
ANCHOR = "ce1f678345fd66a4fa8e6b75036c7da46395c1e1c226b2d94561c859cbbe4fd3"
# Put the joint private review first in the order of the new releases.
METRICS = (
    "private_review", "name_retained", "name_screen", "national_and_index_clear",
    "before_group_check", "also_explicit_status",
)
FIXED = dict(publication_approved=False, decision_only_cards=None, recoverable_cards=None, writes=0)


def _require(condition):
    if not condition:
        raise ValueError("Unverified private comparison")


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True, repr=False)
class _Observation:
    source: str
    trace: sources._Trace
    fields: dict
    checked_manifest: bool


def _receipts(store, area):
    # Inputs remembers manifest-backed entries by (series, capture ID),
    # and digest-only copies by their exact SHA. Never substitute one proof.
    plan = sources._plans(area)
    keys = [key for key, _ in plan]
    _require(keys and len(set(keys)) == len(keys) and all(k in store._copies for k in keys))
    if area == "latina":
        _require(len(plan) == 2 and all(isinstance(k, str) and k == pin["sha256"] for k, pin in plan))
        return False
    _require(all(type(k) is tuple and len(k) == 2 and all(type(v) is str and v for v in k) for k in keys))
    return True


def _read(store, path, current, supplement):
    """Run the earlier seven readers once and keep their verified locators only until assessment."""
    base = dict(publication_approved=False, recoverable_cards=None)
    stage = "baseline"
    try:
        expected, isolated, masked = sources._baseline(path, current, supplement)
        stage = "sources"
        _require(isinstance(store, sources.Inputs))
        verified, observed, holds = 0, [], set()
        for area, read in sources.READERS.items():
            step = "inputs"
            try:
                items = [s for s in current if s["authority_key"] == area]
                selected = {s["population_scope"]: s for s in items}
                roles = {"listed"} if area == "varese" else {"listed", "applicant"}
                _require(set(selected) == roles and len(selected) == len(items))
                parts = store._documents(area, selected)
                receipt = _receipts(store, area)
                step = "reader"
                traces = list(read(parts, selected))
                step = "positions"
                measured, n = sources._measure(traces, selected, expected, isolated)
                # Rejoin by the exact source and literal pair, including all
                # occurrences of a repeated section. Never by a row ordinal.
                hits = []
                for t in traces:
                    key = selected[t.role]["source_key"]
                    if t.pair in isolated[key]:
                        hits.append(_Observation(key, t, sources._fields(t), receipt))
                _require([(v.source, v.fields) for v in hits] == measured)
                verified += n
                observed.extend(hits)
            except Exception:
                holds.add(step)
        base.update(rows=1362, isolated=1178, verified_series=verified)
        if holds:
            return dict(base, status="held_sources", stages=sorted(holds)), None
        _require(verified == 11 and len(store._copies) == len(store._plan) == 38)
        stage = "fields"
        measured = [(v.source, v.fields) for v in observed]
        coverage = sources._coverage(measured, masked)
        report = dict(base, status="compared", inputs=38, coverage=coverage)
        return report, (observed, masked)
    except (Exception, SystemExit):
        return dict(base, status="held_" + stage), None


def _targets(current, minimal, index):
    """Bind all documentary identities and check that all target units are still minimal."""
    expected = {s["source_key"]: s for owner in sources.READERS for s in depth.groups(owner)}
    actual = [s for s in current if s["authority_key"] in sources.READERS]
    _require({s["source_key"]: s for s in actual} == expected and len(actual) == len(expected))
    targets = {key: expected[key] for key in prior.TARGETS}
    _require(len(targets) == 11 and sum(prior.TARGETS.values()) == 1362)
    _require(all(g["key"] not in expected and g["authority"] not in sources.READERS for g in index["series"]))
    for key, src in targets.items():
        cell = minimal["series"][key]
        label = {"listed": "documented_listing", "applicant": "documented_request"}[src["population_scope"]]
        _require(src["coverage"] == "documentary_only" and src["date_basis"] == "observation"
                 and src["presences"] == prior.TARGETS[key] and src["reference_date"] == cell["date"]
                 and cell["cells"] == {label: src["presences"]} == depth.source_cells(src, None))
    return targets


def _location(area, trace):
    """Match physical locator conventions of the seven existing readers."""
    _require(trace.positions and len(set(trace.positions)) == len(trace.positions))
    for point in trace.positions:
        _require(type(point) is tuple and len(point) in (2, 3)
                 and all((type(v) is int or (area == sources.MONZA and i == 2 and type(v) is float))
                         and isfinite(v) and v >= 0 for i, v in enumerate(point)))
        role = trace.role
        if area == "la-spezia":
            valid = role == "listed" and len(point) == 3 and point[0] == 0 and point[1] >= 1 and point[2] >= 2
        elif area == "latina":
            valid = len(point) == 2 and point[0] == (1 if role == "applicant" else 0)
        elif area == "mantova":
            valid = len(point) == 2 and point[0] == 0 and point[1] >= 17
        elif area == sources.MONZA:
            valid = len(point) == 3 and point[0] == 0
        elif area == "sondrio":
            valid = len(point) == 2 and point[0] == (1 if role == "applicant" else 2) and point[1] >= 2
        elif area == "varese":
            valid = (role == "listed" and len(point) == 3 and 2 <= point[0] <= 11
                     and point[1] >= 1 and point[2] >= 2)
        elif area == "vicenza":
            valid = role == "listed" and len(point) == 3 and point[0] == 0 and point[2] > 0
        else:
            valid = False
        _require(valid)


def _vetoes(targets, observed, groups, index):
    """Retain the national vetoes and check the actual published names, aliases and source codes."""
    _require(len(groups) == 188 and sum(map(len, groups.values())) == 85088)
    wanted = [(v.source, *v.trace.pair, "source_review") for v in observed]
    _require(len(wanted) == len({code for _, _, code, _ in wanted}) == 1178)
    review = dossier._Review(targets, wanted)
    review.compare(groups, index)
    return review.veto


def _screen(targets, observed, vetoes, *, included_items=None):
    """Observe exactly one potential removal per documentary presence, without creating a card."""
    ids, points, eligible, visited = set(), set(), Counter(), Counter()
    checks = []
    for item in observed:
        source, trace, fields = item.source, item.trace, item.fields
        selected = targets[source]
        area = selected["authority_key"]
        _require(selected["population_scope"] == trace.role and fields == sources._fields(trace))
        _location(area, trace)
        visited[source] += 1
        _require(visited[source] <= selected["presences"])
        for point in trace.positions:
            _require((area, point) not in points)
            points.add((area, point))
        name, code = trace.pair
        _require(code not in ids and fields["position_and_role"] and fields["same_pair"])
        ids.add(code)
        # A form can be recognised while the full name is withheld.
        strict = companies.corporate_name(name) if fields["corporate_form"] else None
        retained = bool(strict and strict[1] == name)
        screened = bool(retained and dossier._privacy(name))
        clear = code not in vetoes
        # The Latina Word input has a checked content digest but no manifest
        # read-back on this path. Never promote it to a capture attestation.
        receipt = item.checked_manifest
        _require(type(receipt) is bool and receipt == (area != "latina"))
        ready = screened and clear and receipt
        if ready:
            eligible[source] += 1
        checks.append((item, dict(name_retained=retained, name_screen=screened, national_and_index_clear=clear,
                                  before_group_check=ready)))
    # Only a whole, independently safe series can contribute. A physical
    # repeat in multiple sectors still uses exactly one documentary unit.
    safe = set()
    for key, n in eligible.items():
        total = targets[key]["presences"]
        _require(0 < n <= total)
        if prior._safe(n, total):
            safe.add(key)
    profiles = []
    debits = Counter()
    for item, status in checks:
        included = status["before_group_check"] and item.source in safe
        debits[item.source] += int(included)
        status.update(private_review=included,
                      also_explicit_status=included and item.fields["joint_with_status"])
        if included_items is not None and status["also_explicit_status"]:
            included_items.append(item)
        profiles.append((item.source, item.fields, {k: status[k] for k in METRICS}))
    for key, src in targets.items():
        n = debits[key]
        _require(n == (eligible[key] if key in safe else 0) and prior._safe(n, src["presences"]))
    _require(sum(targets[k]["presences"] - debits[k] for k in targets) + debits.total() == 1362)
    return profiles


def _safe(n, shown):
    return type(n) is int and 0 <= n <= 1178 and all(
        not 0 < abs(v - other) < 10 for v in (n, 1178-n) for other in shown)


def _coverage(profiles, masked, previous):
    """Reuse the previous joint-cell protections. Suppressed fields cannot become anchors."""
    _require(len(profiles) == 1178 and masked <= prior.TARGETS.keys())
    hidden = {k for k, v in previous.items() if v is None}
    rows = []
    for key, fields, trial in profiles:
        _require(key in prior.TARGETS and fields.keys() == previous.keys() and tuple(trial) == METRICS
                 and not fields.keys() & trial.keys() and all(type(v) is bool for v in trial.values()))
        row = {k: v for k, v in fields.items() if k not in hidden}
        rows.append((key, dict(row, **trial)))
    all_fields = sources._coverage(rows, masked)
    visible = {k: v for k, v in previous.items() if k not in hidden}
    _require(visible.items() <= all_fields.items())
    # Also protect small differences from known national margins, including
    # their complements. A suppressed new marginal never re-enters the report.
    cuts = {0, 1178, *visible.values(), *(1178-n for n in visible.values())}
    coverage = {}
    for k in METRICS:
        value = all_fields[k]
        if value is not None and _safe(value, cuts):
            coverage[k] = value
            cuts.update((value, 1178-value))
        else:
            coverage[k] = None
    for key in ("private_review", "name_retained", "name_screen", "before_group_check"):
        _require(coverage[key] is None or coverage[key] <= previous["corporate_form"])
    _require(coverage["also_explicit_status"] is None
             or coverage["also_explicit_status"] <= previous["joint_with_status"])
    return coverage


def _assess(path, current, supplement, observations, masked, previous, *, eligibility=None,
            projection=None, on_projection=None, vicenza_store=None, expand=False):
    stage = "products"
    try:
        index = dossier._products(path, current)
        minimal = dossier.mixed._load(Path(path).with_name("minime.json"))
        targets = _targets(current, minimal, index)
        stage = "national"
        groups = prior._groups(path, current, supplement)
        vetoes = _vetoes(targets, observations, groups, index)
        del groups, index
        stage = "review"
        included = [] if eligibility is not None else None
        profiles = _screen(targets, observations, vetoes, included_items=included)
        stage = "suppression"
        coverage = _coverage(profiles, masked, previous)
        result = dict(FIXED, status="compared", rows=1362, isolated=1178, verified_series=11,
                      inputs=38, national_rows=85088, index_rows=79728, minimal_rows=5360, coverage=coverage)
        if eligibility is not None:
            # Keep both earlier reports independent of this optional, read-only check.
            try:
                import fiscal_access_eligibility as proof
                checked = proof.assess(result, targets, minimal, supplement, observations,
                                       profiles, included, vetoes, masked)
                if proof.complete(checked):
                    eligibility.update(checked)
            except (Exception, SystemExit):
                eligibility["status"] = "held"
            if projection is not None and eligibility.get("technical_scope") == "whole":
                try:
                    body, receipt = proof._project(eligibility, current, targets, included)
                    if proof.complete_projection(receipt):
                        if vicenza_store is not None:
                            import fiscal_vicenza_sheets
                            body, receipt = fiscal_vicenza_sheets.project(
                                vicenza_store, body, current, targets, supplement, observations, profiles, vetoes, masked)
                        if expand:
                            import fiscal_documentary_series
                            body, receipt = fiscal_documentary_series.project(
                                vicenza_store, body, current, targets, observations, profiles, vetoes, masked)
                        if on_projection is not None:
                            on_projection(body, receipt.copy())
                        projection.clear()
                        projection.update(receipt)
                except (Exception, SystemExit):
                    # Preserve all earlier results even on a failed handoff.
                    projection.clear()
                    projection["status"] = "held"
        return result
    except (Exception, SystemExit):
        return dict(FIXED, status="held_" + stage)


def complete(report):
    """Protected job check. All numerical coverage may be suppressed without invalidating the audit."""
    fixed = dict(FIXED, status="compared", rows=1362, isolated=1178, verified_series=11,
                 inputs=38, national_rows=85088, index_rows=79728, minimal_rows=5360)
    if (not isinstance(report, dict) or set(report) != set(fixed) | {"coverage"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in fixed.items())
            or not isinstance(report["coverage"], dict) or set(report["coverage"]) != set(METRICS)):
        return False
    cuts = {0, 1178, 1086, 915, 181, 143}
    cuts |= {1178-n for n in cuts}
    for k in METRICS:
        n = report["coverage"][k]
        if n is not None:
            if not _safe(n, cuts):
                return False
            cuts.update((n, 1178-n))
    chain = [report["coverage"][k] for k in ("also_explicit_status", "private_review", "before_group_check",
                                              "name_screen", "name_retained")]
    shown = [n for n in chain if n is not None]
    clear = report["coverage"]["national_and_index_clear"]
    return shown == sorted(shown) and (clear is None or all(v is None or v <= clear for v in chain[:3]))


def run(source, path, current, supplement, *, eligibility=None, projection=None, on_projection=None, vicenza=False, expand=False):
    """Return two closed reports. Optional outputs require distinct, empty dictionaries.

    Only the entire verified subset can reach on_projection(bytes, receipt).
    A callback must raise on failure. Never infer publication rights from a receipt.
    Always release the 38 observed inputs without another archive read.
    """
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    base = dict(status="held_baseline", publication_approved=False, recoverable_cards=None)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            if projection is not None:
                _require(type(projection) is dict and not projection)
                projection["status"] = "held"
                _require(eligibility is not None and projection is not eligibility)
            _require(on_projection is None or (projection is not None and callable(on_projection)))
            if eligibility is not None:
                _require(type(eligibility) is dict and not eligibility)
                eligibility["status"] = "held"
            base, traces = _read(source, path, current, supplement)
            if traces is None or _digest(base) != ANCHOR:
                return base, dict(FIXED, status="held_sources")
            result = _assess(path, current, supplement, *traces, base["coverage"], eligibility=eligibility,
                             projection=projection, on_projection=on_projection,
                             vicenza_store=source if vicenza or expand else None, expand=expand)
            return base, result
    except (Exception, SystemExit):
        return base, dict(FIXED, status="held_sources")
    finally:
        if isinstance(source, sources.Inputs):
            source.close()
        logging.disable(previous)
