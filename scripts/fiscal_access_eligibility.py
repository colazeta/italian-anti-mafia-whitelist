"""All-or-nothing review of the exact protected subset from access-candidates.

Only references to observations already checked in that pass enter this module.
The optional five-field projection stays in memory. No publication decision is made.
"""
from collections import Counter
import re
from urllib.parse import urlsplit

import company_index
import fiscal_access_candidates as candidates
from white_list_archive.publishing import companies, documentary_depth as depth, structural_rows


# SHA-256 of the entire already suppressed national "Access candidates" object.
ANCHOR = "6339b59096d629a122ae057c8e6fe772550aa23824bf25dbbd62a9759c1b9419"
FIXED = dict(status="compared", checked=43, isolated=1178, rights_review=None,
             publication_approved=False, decision_only_cards=None, recoverable_cards=None, writes=0)

# Veto a possible qualification in the name, without interpreting it as an
# administrative event, stripping the word, or selecting the remaining cases.
_RESTRICTION = re.compile(
    r"\b(?:RITIRAT[AOIE]|RITIRO|REVOC(?:A|AT[AOIE])|CANCELL(?:AZIONE|AT[AOIE])|"
    r"SOSPES[AOIE]|SOSPENSIONE|RETTIFIC(?:A|AT[AOIE])|INTERDITTIV[AOIE]|"
    r"ANNULLAT[AOIE]|ANNULLAMENTO|RIGETTAT[AOIE]|DINIEGO|SCADUT[AOIE]|"
    r"CESSAT[AOIE]|OPPOSIZIONE|OSCURAT[AOIE]|RISERVAT[AOIE])\b"
)


def _require(ok):
    if not ok:
        raise ValueError("Unverified private review scope")


def _scope(targets, minimal):
    """Use only the current documentary cells and the existing, disjoint decisions."""
    expected = candidates.prior.TARGETS
    _require(targets.keys() == expected.keys() and len(expected) == 11 and sum(expected.values()) == 1362)
    retired = company_index.SUPERSEDED | {s[0] for s in depth.VICENZA_PREVIOUS.values()}
    approved = {k for _, group in company_index.PARTIAL_APPROVED.values() for k in group}
    approved.update(depth.PDF_SERIES)
    approved.update(depth.SALERNO_ROWS)
    approved.update(depth.SAVONA_COUNTS)
    approved.update(depth.ORISTANO_COUNTS)
    approved.update(depth.VENEZIA_COUNTS)
    _require(not (retired | approved) & targets.keys())
    editions = set()
    for key, source in targets.items():
        day = source["reference_date"]
        link = urlsplit(source["source_url"])
        area, role = source["authority_key"], source["population_scope"]
        _require(source["source_key"] == key and source in depth.groups(area)
                 and source["coverage"] == "documentary_only" and source["date_basis"] == "observation"
                 and source["authority_name"].strip() and source["presences"] == expected[key]
                 and day and companies._date(day) == day
                 and link.scheme == "https" and link.netloc == "prefettura.interno.gov.it"
                 and link.path.startswith("/") and not link.query and not link.fragment
                 and not structural_rows.correction(source))
        cell = minimal["series"][key]
        _require(cell == dict(date=day, cells=depth.source_cells(source, None))
                 and list(cell["cells"].values()) == [expected[key]])
        editions.add((area, source["register_key"], role, day))
    _require(len(editions) == len(targets))


def _membership(targets, supplement, observations, included, vetoes, private):
    """Reconcile the same material observations, independently of profile ordering."""
    # The earlier national checks cover even the rejected rows. Rejoin to
    # the exact supplemental record before spending its documentary unit.
    pairs = Counter()
    seen = Counter()
    for row in supplement:
        key = row["source_key"]
        if key in targets:
            src = targets[key]
            _require(row.keys() == src.keys() | {"name", "identifier_field_raw"}
                     and src.items() <= row.items())
            pairs[key, row["name"], row["identifier_field_raw"]] += 1
            seen[key] += 1
    _require(seen == candidates.prior.TARGETS and len(observations) == 1178)
    expected = []
    for item in observations:
        name, code = item.trace.pair
        if (private[item.source] and item.checked_manifest and item.fields["joint_with_status"]
                and code not in vetoes and candidates.dossier._privacy(name)):
            expected.append(item)
    # A same-size swap, even within a series, must fail. Object identity is
    # used only inside this one pass and never persisted or returned.
    _require(len(included) == len(expected) == 43 and Counter(map(id, included)) == Counter(map(id, expected)))
    points, codes, stems, debits = set(), set(), set(), Counter()
    clear = True
    for item in included:
        key, trace = item.source, item.trace
        source = targets[key]
        area = source["authority_key"]
        name, code = trace.pair
        _require(pairs[key, name, code] == 1 and item.checked_manifest is True
                 and trace.role == source["population_scope"] and code not in vetoes
                 and all(v is True for v in (trace.same_text, trace.fiscal_heading,
                                             trace.event_date, trace.literal_status))
                 and item.fields == candidates.sources._fields(trace)
                 and all(v is True for v in item.fields.values()))
        candidates._location(area, trace)
        for point in trace.positions:
            _require((area, point) not in points)
            points.add((area, point))
        stem = candidates.dossier._stem(name)
        _require(code not in codes and stem and stem not in stems)
        codes.add(code)
        stems.add(stem)
        if _RESTRICTION.search(companies._fold(name)):
            clear = False
        debits[key] += 1
    return debits, clear


def _balanced(totals, isolated, private, joint, debits, masked):
    """No smaller alternative or individual exception if any split is unsafe."""
    _require(masked <= totals.keys() and all(counter.keys() <= totals.keys()
                                            for counter in (isolated, private, joint, debits)))
    safe = True
    for key, total in totals.items():
        n = debits[key]
        _require(0 <= n <= private[key] <= isolated[key] <= total and n <= joint[key] <= isolated[key])
        if not n:
            continue
        # Apply the threshold again to the exact debit and the residual in
        # the source cell and each larger group from which it is drawn.
        if not all(candidates.prior._safe(n, size) for size in (total, isolated[key], private[key], joint[key])):
            safe = False
    # Splitting the previously hidden series must leave two contributors
    # on either nonempty side, as in the original protected comparison.
    for side in (debits, isolated - debits):
        contributors = {key for key in masked if side[key]}
        if len(contributors) == 1:
            safe = False
    return safe


def assess(report, targets, minimal, supplement, observations, profiles, included, vetoes, masked):
    """Called only after the source anchor and both earlier suppression passes."""
    _require(candidates.complete(report) and candidates._digest(report) == ANCHOR
             and report["coverage"]["also_explicit_status"] == 43)
    _scope(targets, minimal)
    totals = candidates.prior.TARGETS
    isolated, private, joint, declared, before = Counter(), Counter(), Counter(), Counter(), Counter()
    for key, fields, trial in profiles:
        _require(trial["also_explicit_status"] is (trial["private_review"] and fields["joint_with_status"]))
        isolated[key] += 1
        before[key] += int(trial["before_group_check"])
        private[key] += int(trial["private_review"])
        joint[key] += int(fields["joint_with_status"])
        declared[key] += int(trial["also_explicit_status"])
    _require(isolated == Counter(v.source for v in observations)
             and joint == Counter(v.source for v in observations if v.fields["joint_with_status"]))
    for key, n in totals.items():
        _require(private[key] == (before[key] if candidates.prior._safe(before[key], n) else 0))
    debits, clear = _membership(targets, supplement, observations, included, vetoes, private)
    _require(debits == declared and debits.total() == 43 and isolated.total() == 1178)
    safe = _balanced(totals, isolated, private, joint, debits, masked)
    residual = sum(n - debits[key] for key, n in totals.items())
    _require(residual + debits.total() == report["rows"]
             and report["index_rows"] + debits.total() + residual
             + (report["minimal_rows"] - report["rows"]) == report["national_rows"])
    return dict(FIXED, technical_scope="whole" if safe and clear else None)


def complete(report):
    """A completed measurement may have to withhold the entire proposed scope."""
    return (type(report) is dict and report.keys() == FIXED.keys() | {"technical_scope"}
            and all(type(report[k]) is type(v) and report[k] == v for k, v in FIXED.items())
            and (report["technical_scope"] is None or
                 (type(report["technical_scope"]) is str and report["technical_scope"] == "whole")))


def complete_projection(report):
    """Only the whole-product receipt may cross the protected reporting boundary."""
    return (type(report) is dict and report.keys() == {"count", "bytes", "sha256"}
            and type(report["count"]) is int and report["count"] == FIXED["checked"]
            and type(report["bytes"]) is int and report["bytes"] > 0
            and type(report["sha256"]) is str and re.fullmatch("[a-f0-9]{64}", report["sha256"]) is not None)


def _origin(source):
    return dict(authority=source["authority_name"], role=source["population_scope"],
                observed_on=source["reference_date"], source_url=source["source_url"])


def _project(checked, current, targets, included):
    """Consume only the same references that passed assess, including its whole-group veto."""
    _require(complete(checked) and checked["technical_scope"] == "whole"
             and len(included) == checked["checked"] and targets.keys() == candidates.prior.TARGETS.keys())
    # Each public tuple must identify exactly one original selection, even
    # after leaving out internal keys, digests and physical coordinates.
    origins = {k: _origin(source) for k, source in targets.items()}
    national = Counter(companies.encode(_origin(source)) for source in current)
    _require(len(current) == 188 and all(source in current and national[companies.encode(origins[k])] == 1
                                         for k, source in targets.items()))
    rows = [dict(origins[item.source], name=item.trace.pair[0]) for item in included]
    body = companies.encode(dict(schema_version=1, observations=sorted(rows, key=companies.encode)))
    receipt = dict(count=len(rows), bytes=len(body), sha256=companies.digest(body))
    return body, receipt
