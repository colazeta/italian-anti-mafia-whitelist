"""Private triage of eleven documentary editions, with no identity or release decision."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import json
import logging
import os
from pathlib import Path

import reconcile_successors as prior
from depth_latina import _ids
from white_list_archive.publishing import companies, official_names, source_positions
from white_list_archive.semantic.fiscal_audit import key

# Canonical series array in presenze.json (3b8150f8…), also covering the
# national comparison population. The other roles are deliberately not targets.
SELECTION = "ba0337244d8b65d559976baca9eb9d65d50fb27375eab7ad1002220a297c5061"
REGISTRY = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
TARGETS = {
    "la-spezia-listed-observed-20261226": 65,
    "latina-listed-observed-20261226": 41,
    "latina-observed-20261225": 202,
    "mantova-listed-observed-20261226": 222,
    "mantova-observed-20261226": 44,
    "monza-e-della-brianza-listed-observed-20261226": 116,
    "monza-e-della-brianza-observed-20261226": 49,
    "sondrio-listed-observed-20261226": 132,
    "sondrio-observed-20261226": 27,
    "varese-listed-observed-20261226": 199,
    "vicenza-listed-observed-20261228": 265,
}
OUTCOMES = ("single_pair", "field_review", "name_review", "ambiguous", "repeated")


def _groups(path, current, supplement):
    """Reuse the national comparison reader (including structural and Ferrara exclusions)."""
    manifest = json.loads(Path("data/publication/public_snapshot.json").read_bytes())
    if (companies.digest(companies.encode(current)) != SELECTION
            or manifest["files"]["registry.json"]["sha256"] != REGISTRY):
        raise ValueError("Selection changed")
    series, rows = prior.selected(path)
    private = {key(r) for r in supplement}
    if (list(series.values()) != current or not private <= series.keys() or private & rows.keys()
            or not TARGETS.keys() <= {k[2] for k in private}):
        raise ValueError("Overlapping or changed series")
    for row in supplement:
        k = key(row)
        if k[2] in TARGETS:
            item = series[k]
            if (item["coverage"] != "documentary_only" or item["presences"] != TARGETS[k[2]]
                    or set(row) != item.keys() | {"identifier_field_raw", "name"}
                    or any(row[f] != item[f] for f in item)):
                raise ValueError("Target fields changed")
        rows[k].append(row)
    if set(rows) != set(series) or any(len(rows[k]) != s["presences"] for k, s in series.items()):
        raise ValueError("National detail incomplete")
    return rows


def _label(name):
    # Broader than literal equality. A hit can only veto an isolated pair.
    return companies._fold(name).replace(" ", "")


def _classify(groups):
    """Count observations, keeping repeated occurrences and different roles separate."""
    candidates = []
    results = {s: Counter() for s in TARGETS}
    for k, rows in groups.items():
        if k[2] not in TARGETS:
            continue
        for row in rows:
            name, code = row["name"], row["identifier_field_raw"]
            if not companies.valid_number(code):
                results[k[2]]["field_review"] += 1
            elif (source_positions.literal(name, companies) is None
                  or official_names.MIXED.search(companies._fold(name))):
                results[k[2]]["name_review"] += 1
            else:
                candidates.append((k[2], name, code))

    for source, _, _, outcome in _pair_outcomes(groups, candidates):
        results[source][outcome] += 1
    if any(c.total() != TARGETS[s] for s, c in results.items()):
        raise ValueError("Target imbalance")
    return results


def _pair_outcomes(groups, candidates):
    """Compare literal candidates privately. Signals can veto, never supply, a match."""
    # The signal filter used for Latina only blocks possible collisions,
    # including fragments with missing zeroes. It never supplies an identifier.
    labels = {_label(name) for _, name, _ in candidates}
    signals = {code.lstrip("0") for _, _, code in candidates}
    by_label, by_signal, identical = Counter(), Counter(), Counter()
    for rows in groups.values():
        for row in rows:
            name = row.get("name") or ""
            raw = row.get("identifier_field_raw") or ""
            if not isinstance(raw, str):
                raise ValueError("Unexpected fiscal cell type")
            label = _label(name)
            if label in labels:
                by_label[label] += 1
            tokens = prior.tokens(row)
            found = _ids(raw)
            for value in tokens:
                found.update(_ids(value))
            by_signal.update(found & signals)
            if label in labels and companies.valid_number(raw) and tokens == {raw}:
                identical[name, raw] += 1

    for source, name, code in candidates:
        n = identical[name, code]
        if not n:
            raise ValueError("Target missing from comparison")
        if by_label[_label(name)] != n or by_signal[code.lstrip("0")] != n:
            outcome = "ambiguous"
        elif n > 1:
            outcome = "repeated"
        else:
            outcome = "single_pair"
        yield source, name, code, outcome


def _safe(n, total):
    return not (0 < n < 10 or 0 < total - n < 10)


def _summary(results):
    """Hide small cells and complementary counts, including cross-table differences."""
    total = sum(results.values(), Counter())
    hidden = {k for k in OUTCOMES if not _safe(total[k], total.total())}
    if hidden and (len(hidden) == 1 or sum(total[k] for k in hidden) < 10):
        # Never leave a single cell or a small combined group recoverable by subtraction.
        others = [k for k in OUTCOMES if total[k] and k not in hidden]
        hidden.add(min(others, key=total.get))
    outcomes = {k: None if k in hidden else total[k] for k in OUTCOMES}
    pairs = {s: c["single_pair"] for s, c in results.items()}
    masked = {s for s, n in pairs.items() if not _safe(n, TARGETS[s])}
    if masked:
        missing = sum(pairs[s] for s in masked)
        others = sum(TARGETS[s] for s in masked) - missing
        if len(masked) == 1 or min(missing, others) < 10:
            masked = set(TARGETS)
    if "single_pair" in hidden:
        masked = set(TARGETS)
    return dict(rows=total.total(), outcomes=outcomes,
                single_pair_by_series={s: None if s in masked else n for s, n in pairs.items()})


def review(path, current, supplement):
    """Return log-safe aggregates. Never write the inputs, private rows or error messages."""
    result = dict(publication_approved=False, recoverable_cards=None)
    previous = logging.root.manager.disable
    stage = "selection"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            groups = _groups(path, current, supplement)
            stage = "comparison"
            summary = _summary(_classify(groups))
            return dict(result, status="compared", detailed=sum(map(len, groups.values())),
                        series=len(groups), **summary)
    except Exception:
        return dict(result, status="held_" + stage)
    finally:
        logging.disable(previous)
