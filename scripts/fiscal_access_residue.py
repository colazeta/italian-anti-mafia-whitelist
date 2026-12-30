"""Private triage of the remaining 18 documentary editions. No individual output."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import logging
import os
from pathlib import Path
import re
import traceback

import fiscal_minimal_review as national
import fiscal_mixed_access as mixed
import fiscal_receipt_details as receipts
from white_list_archive.publishing import companies, official_names, source_positions
from white_list_archive.semantic import fiscal_audit as fiscal


# Job 162171544877, 19 authorities without cards, less the eleven series
# reviewed separately (1,362 rows). The six receipt replays are checked apart.
BASE = dict(rows=2135, raw_only=1985, structured=0, no_field=129, unresolved=221,
            with_token=1764, valid_rows=1753, multiple=89, failed_rows=14)
HOLDS = {("terni", "listed", "formula"), ("terni", "listed", "conflict"),
         ("rovigo", "applicant", "documentary")}
STATUS_OR_HEADER = re.compile(
    rf"\b(?:{source_positions.OUTCOME.pattern}|DENOMINAZIONE|RAGIONE SOCIALE|OMISSIS)\b", re.I
)
OUTCOMES = ("reader_hold", "no_fiscal_column", "missing_literal", "multiple", "context_review",
            "other_literal", "failed_number", "name_review", "ambiguous", "repeated",
            "form_review", "name_hold", "source_review", "dossier_review")


def _require(ok):
    if not ok:
        raise ValueError("Access evidence mismatch")


def _scope(path, current, groups):
    """Derive, never sample, the complement on the pinned national selection."""
    minimal = mixed._load(Path(path).with_name("minime.json"))
    balance = fiscal.access_balance(current, minimal, dict.fromkeys(groups, "detail"))
    _require(len(groups) == 188 and sum(map(len, groups.values())) == 85088
             and balance["total"] == {"detail": 5360, "cards_detail": 79728}
             and len(balance["areas"]) == 22)
    admitted = Counter()
    cohorts = {}
    for item in current:
        source, area = item["source_key"], item["authority_key"]
        cells = minimal["series"][source]["cells"]
        n = sum(cells.values())
        admitted[area] += item["presences"] - n
        if n:
            cohorts[source] = item
    first = national.TARGETS
    partial = mixed.CARDS
    _require(len(cohorts) == 35 and not first.keys() & partial.keys()
             and first.keys() | partial.keys() <= cohorts.keys()
             and len(admitted) == 106 and sum(n > 0 for n in admitted.values()) == 87)
    targets = {}
    for source, item in cohorts.items():
        area = item["authority_key"]
        cells = minimal["series"][source]["cells"]
        _require(item["coverage"] == "documentary_only")
        if source in partial:
            # One of the six series has no cards on its own. Its authority does.
            _require(admitted[area] and item["presences"] - sum(cells.values()) == partial[source])
            continue
        role = {"listed": "documented_listing", "applicant": "documented_request"}[item["population_scope"]]
        _require(not admitted[area] and item["date_basis"] == "observation"
                 and cells == {role: item["presences"]})
        if source in first:
            _require(item["presences"] == first[source])
            continue
        basis = "bundle" if source == "ragusa-listed-observed-20261226" else "raw"
        _require(item["digest_basis"] == basis)
        targets[source] = item
    areas = {s["authority_key"] for s in targets.values()}
    _require(len(first) == 11 and sum(first.values()) == 1362
             and len(partial) == 6 and sum(partial.values()) == 921
             and sum(cohorts[k]["presences"] for k in partial) == 2518
             and len(targets) == 18 and len(areas) == 14
             and Counter(s["population_scope"] for s in targets.values()) == {"listed": 9, "applicant": 9}
             and areas & {cohorts[k]["authority_key"] for k in first} == {"la-spezia", "vicenza"})
    return targets


def _receipt_tokens(area, raw):
    text = "".join(raw.split()) if area in ("siena", "isernia", "vercelli") else raw
    fields = receipts.six.linkage_fields(text)
    tokens = [fields[k] for k in ("numero_11", "cf_alfanumerico") if fields[k]]
    return tokens, fields["controllo_numero"] is True


def _check_fields(targets, groups):
    """Require the exact projections supplied by the existing protected readers."""
    baseline, modes, checked = [], set(), set()
    for item in targets.values():
        area = item["authority_key"]
        rows = groups[fiscal.key(item)]
        count, expected = fiscal.receipt(item)
        passed = 0
        for row in rows:
            _require(all(row[k] == item[k] for k in item))
            fields = row.keys() - item.keys()
            hold = row.get("fiscal_hold")
            if hold != "formula":
                _require(isinstance(row["name"], str) and row["name"].strip())
            if hold is not None:
                _require((area, item["population_scope"], hold) in HOLDS
                         and fields == ({"fiscal_hold"} if hold == "formula" else {"name", "fiscal_hold"}))
                baseline.append(row)
                continue
            raw = row["identifier_field_raw"]
            _require(isinstance(raw, str))
            allowed = {"name", "identifier_field_raw"}
            if count:
                tokens, valid = _receipt_tokens(area, raw)
                _require(row["identifiers"] == tokens)
                allowed.add("identifiers")
                passed += valid
            elif area == "verona":
                _require(re.fullmatch(r"(?:IT)?[0-9]{11}", raw))
                if raw.startswith("IT") and companies.valid_number(raw[2:]):
                    modes.add("identifiers" in row)
                    if "identifiers" in row:
                        _require(row["identifiers"] == [raw[2:]])
                        allowed.add("identifiers")
            elif area == "vicenza":
                _require(raw == "")
            _require(fields == allowed)
            if not count:
                # Replay the pre-#1007 fiscal *aggregate* on a temporary view.
                # Preserve the actual tokens and the literal IT prefix in groups.
                baseline.append({k: row[k] for k in ("name", "identifier_field_raw")})
        if count:
            _require(count == len(rows) and expected == passed and area not in checked)
            checked.add(area)
    totals = fiscal.measure(baseline)
    _require(checked == receipts.PINS.keys() and len(modes) <= 1
             and all(totals[k] == n for k, n in BASE.items()) and sum(totals[k] for k in fiscal.HOLDS) == 21)


def _screen(row):
    """One primary reason per observation. Do not repair or qualify any fiscal field."""
    if "fiscal_hold" in row:
        return "reader_hold"
    raw, area = row["identifier_field_raw"], row["authority_key"]
    if area == "vicenza":
        return "no_fiscal_column"
    if not raw.strip():
        return "missing_literal"
    values = fiscal.TOKEN.findall(raw.upper())
    if sum(bool(fiscal.NUMBER.fullmatch(v) or fiscal.PERSONAL.fullmatch(v)) for v in values) > 1:
        return "multiple"
    # Rieti flattens two columns, dropping non-text values. Even one clean
    # surviving number cannot identify the original column. Verona retains IT.
    if area == "rieti" or (area == "verona" and raw.startswith("IT")):
        return "context_review"
    return _literal_screen(row["name"], raw)


def _literal_screen(name, raw):
    if not fiscal.NUMBER.fullmatch(raw):
        return "other_literal"
    if not companies.valid_number(raw):
        return "failed_number"
    folded = companies._fold(name)
    if (source_positions.literal(name, companies) is None or official_names.MIXED.search(folded)
            or source_positions.MIXED.search(folded) or STATUS_OR_HEADER.search(folded)):
        return "name_review"
    return None


def _classify(targets, groups, *, reviews=None):
    results = {k: Counter() for k in targets}
    candidates = []
    for source, item in targets.items():
        for row in groups[fiscal.key(item)]:
            reason = _screen(row)
            if reason:
                results[source][reason] += 1
            else:
                candidates.append((source, row["name"], row["identifier_field_raw"]))

    _pairs(targets, groups, candidates, reviews, results)
    _require(all(c.total() == targets[k]["presences"] and c.keys() <= set(OUTCOMES) for k, c in results.items()))
    return sum(results.values(), Counter())


def _pairs(targets, groups, candidates, reviews, results):
    isolated = set()
    for source, name, code, outcome in national._pair_outcomes(groups, candidates):
        if outcome == "single_pair":
            _require(code not in isolated)
            isolated.add(code)
            match = companies.corporate_name(name)
            if not match:
                outcome = "form_review"
            elif (name != " ".join(name.split()) or match[1] != name
                  or receipts.six.spezia_reason(name, source_positions.literal(name, companies)) != "candidate"):
                outcome = "name_hold"
            elif fiscal.receipt(targets[source])[0]:
                outcome = "dossier_review"
            else:
                outcome = "source_review"
        if reviews is not None and outcome in ("source_review", "dossier_review"):
            reviews.append((source, name, code, outcome))
        results[source][outcome] += 1


def _summary(counts):
    """A single national table. Hide small counts, complements and residual differences."""
    total = counts.total()
    # Compare against disclosed subtotals as well. A small difference from
    # a previous measurement may identify a new cell even when both are large.
    anchors = {"dossier_review": [266, sum(v[2] for v in fiscal.RECEIPTS.values())],
               "source_review": [BASE["valid_rows"]], "context_review": [277, 214, 277+214],
               "missing_literal": [BASE["no_field"]-95], "multiple": [BASE["multiple"]],
               "failed_number": [BASE["failed_rows"]]}
    hidden = {k for k in OUTCOMES if not national._safe(counts[k], total)
              or any(0 < abs(counts[k]-n) < 10 for n in anchors.get(k, ()))}
    if hidden:
        # Never choose a published fiscal subtotal (reader holds, missing column)
        # as the second mask. It could already be known by subtraction.
        others = [k for k in OUTCOMES if counts[k] and k not in hidden
                  and k not in {"reader_hold", "no_fiscal_column"} and counts[k] not in anchors.get(k, ())]
        if others:
            hidden.add(min(others, key=lambda k: (k.endswith("_review"), counts[k])))
        else:
            hidden = set(OUTCOMES)
    return {k: None if k in hidden else counts[k] for k in OUTCOMES}


def review(path, current, supplement):
    """Reuse the protected fiscal pass. Never disclose a row, reason by area or exception."""
    fixed = dict(publication_approved=False, decision_only_cards=None, recoverable_cards=None, writes=0)
    previous = logging.root.manager.disable
    stage = "selection"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            groups = national._groups(path, current, supplement)
            targets = _scope(path, current, groups)
            stage = "fields"
            _check_fields(targets, groups)
            stage = "comparison"
            counts = _classify(targets, groups)
            roles = Counter()
            for item in targets.values():
                roles[item["population_scope"]] += item["presences"]
            _require(roles == {"listed": 1183, "applicant": 1218} and counts.total() == roles.total())
            return dict(fixed, status="compared", rows=counts.total(), series=len(targets),
                        authorities=len({s["authority_key"] for s in targets.values()}),
                        listed=roles["listed"], applicant=roles["applicant"],
                        receipt_rows=sum(fiscal.receipt(s)[0] for s in targets.values()),
                        national_series=len(groups), detailed=sum(map(len, groups.values())), outcomes=_summary(counts))
    except (Exception, SystemExit) as exc:
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == __file__]
        return dict(fixed, status="held_"+stage, local_lines=lines[-3:])
    finally:
        logging.disable(previous)
