"""One private partition of selected unresolved fields. No individual outputs."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from itertools import chain
import json
import logging
import os
from pathlib import Path
import re

import fiscal_display as display
import fiscal_residual as residual
import fiscal_spacing as spacing
import reconcile_successors as prior
from white_list_archive.publishing import companies
from white_list_archive.semantic import fiscal_audit as fiscal


MARKER = "[residue-map]"
# Job 162264947051, run 52453476519, attempt 1. Only public metadata and
# already recorded aggregate tables are pinned, never private field hashes.
SELECTION = "ba0337244d8b65d559976baca9eb9d65d50fb27375eab7ad1002220a297c5061"
REGISTRY = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
NATIONAL = "6e92130c0fa23c9debd4a45baf384d7797dbcbc314281c4d243cf1ca24614d28"
DIAGNOSTICS = "91de5b18a79003315d96d52cc2a6a5b8245583064102e7e46918b25011a02912"
FAMILIES = "1b15fd31bfa25918ee92e1d9907ede0eff873ca18ccf95c09aae8b64b30dcd9a"
# Group whole authorities. Splitting mixed roles by file would reveal
# unpublished role counts by subtraction from the national area table.
OTHER = {
    "workbooks": "brescia catania fermo grosseto mantova matera novara oristano piacenza rieti sassari terni vicenza",
    "word": "bolzano-bozen chieti latina pescara rovigo",
    "tables": "biella como la-spezia lodi milano potenza salerno sondrio taranto",
    "mixed": "arezzo campobasso firenze gorizia imperia prato",
}
PREVIOUS = dict(pdf_literals=821, xlsx_short=137, pdf_short_alpha=48, pdf_cell_review=13)
REMAINING = dict(pdf=538, workbooks=123, word=98, tables=55, mixed=19)
# Separate supplements where existing fiscal readers already compare
# the source projection, including inconclusive comparisons. Their raw
# strings must never generate a request for the identical probe again.
READBACK = frozenset({
    "brindisi-applicants", "brindisi-listed", "savona-applicants", "savona-listed",
    "taranto-applicants", "taranto-listed", "potenza-combined", "teramo-observed-20261221",
    "nuoro-observed-20261221", "pavia-observed-20261221", "treviso-observed-20261221",
    "massa-carrara-observed-20261221", "rimini-observed-20261221",
})
CAUSES = ("literal_probe", "short_digits", "long_digits", "short_alpha", "mixed_cells",
          "split_review", "no_digits", "other_format", "recheck_projection")
FIXED = dict(prior_job=162264947051, corrections=0, writes=0, publication_approved=False)
SCOPE = dict(status="mapped", series=188, authorities=106, affected_authorities=76, rows=85088,
             unresolved=1852, previous=PREVIOUS, outside_prior_tests=833, failed_rows=464, no_field=209,
             verified_inputs=dict(it_prefix=212, spacing=93, residual=19))


def _require(ok):
    if not ok:
        raise ValueError("Unverified fiscal partition")


def _digest(obj):
    return companies.digest(companies.encode(obj))


def _families(current):
    mapping = {area: family for family, members in OTHER.items() for area in members.split()}
    result = {s["source_key"]: mapping.get(s["authority_key"], "pdf") for s in current}
    _require(_digest(current) == SELECTION and len(result) == len(current) == 188 and READBACK <= result.keys()
             and _digest(result) == FAMILIES)
    return result


def _groups(path, current, supplement, checks):
    """Same structural exclusions, Ferrara rule and active groups as the national audit."""
    manifest = json.loads(Path("data/publication/public_snapshot.json").read_bytes())
    _require(manifest["files"]["registry.json"]["sha256"] == REGISTRY)
    series, groups = prior.selected(path)  # presences.exports verifies actual registry bytes.
    private = {fiscal.key(row) for row in supplement}
    _require(list(series.values()) == current and private <= series.keys() and not private & groups.keys())
    for row in supplement:
        groups[fiscal.key(row)].append(row)
    _require(groups.keys() == series.keys() and all(len(groups[k]) == s["presences"] for k, s in series.items()))
    # Livorno is the only prior literal cohort outside the pinned registry.
    # Recheck the same physical cell links and shapes from the live supplement.
    for key in private:
        if key[2] == residual.LIVORNO:
            import fiscal_pdf_literals
            fiscal_pdf_literals._population(series[key], {}, groups[key])
    _require([(sources, n) for sources, _, n in checks] == [({spacing.SOURCE}, 93), (set(residual.PINS), 19)])
    # The two callbacks receive deep copies. Main subsequently applies the
    # same evidence to its own groups, never to these reviewed rows.
    after = fiscal._selected_evidence(groups, current, checks)
    changes = Counter()
    for key in groups:
        changes[key[2]] = sum(before != updated for before, updated in zip(groups[key], after[key], strict=True))
    _require(changes[spacing.SOURCE] == 93 and sum(changes.values()) == 112)
    return after, changes


def _national(current, groups):
    authorities = {s["authority_key"] for s in current}
    # All rows are already selected. Counting them in the detail argument
    # avoids a second application of structural exclusions or overlays.
    result = fiscal.reconcile(authorities, current, (), chain.from_iterable(groups.values()))
    _require(_digest({k: result[k] for k in ("authorities", "selected")}) == NATIONAL)
    return result["selected"]


def _previous(row):
    """Reproduce membership, never assign an aggregate reader outcome to one row."""
    source = row["source_key"]
    if source in residual.FOCUS:
        return "pdf_literals"
    if source in display.PINS and re.fullmatch(r"[0-9]{1,10}", row["identifier_field_raw"]):
        return "xlsx_short"
    if source == residual.BERGAMO and residual.SHORT.fullmatch(fiscal.clean(row["identifier_field_raw"])):
        return "pdf_short_alpha"
    if source in residual.PINS and residual._candidate(source, row):
        return "pdf_cell_review"
    return None


def _cause(row):
    """A probe is a question for the readers. Never return or attach the tested string."""
    if row["source_key"] in READBACK:
        return "recheck_projection"
    raw = row.get("identifier_field_raw")
    if (row.get("identifiers") or row.get("verified_fiscal_columns") or row.get("fiscal_hold")
            or row.get("reader_review") or not isinstance(raw, str) or not raw.strip()
            or set(row.get("review") or ()) & {"repeat_disagreement", "reader_disagreement", "candidate_elsewhere",
                                              "name_review", "no_recognised_column"}):
        return "mixed_cells"
    for fields in (row, row.get("source_fields") or {}):
        if "fiscal_cells" in fields and fields["fiscal_cells"] != [raw]:
            return "mixed_cells"
    if any(c in raw for c in "/|;&,+"):
        return "mixed_cells"
    if not raw.isascii():
        return "other_format"
    value = raw.strip(" \r\n").upper()
    # A single complete, explicit prefix or one internal break. No scanning
    # of substrings, concatenation of columns, guessed zeros or check letters.
    match = re.fullmatch(r"(?:(C\.F\.|P\.? *IVA|(?:IT|CF)(?= *[0-9])) *)?"
                         r"([A-Z0-9]+)(?:(?: +|\r?\n)([A-Z0-9]+))?", value)
    if not match:
        return "other_format" if re.search("[0-9]", value) else "no_digits"
    prefix, first, second = match.groups()
    text = first + (second or "")
    if second or prefix:
        if ((companies.valid_number(text) or (prefix in (None, "C.F.") and fiscal.valid_cf(text)))
                and fiscal.measure([row])["unresolved"]):
            return "literal_probe"
        if second:
            return "split_review"
    if text.isdecimal() and len(text) != 11:
        return "short_digits" if len(text) < 11 else "long_digits"
    if residual.SHORT.fullmatch(text):
        return "short_alpha"
    return "other_format" if re.search("[0-9]", value) else "no_digits"


def _classify(groups, changes, families, total):
    focus, sheets, targets = {}, {}, {}
    previous, separate = Counter(), Counter()
    pending = {k: Counter() for k in REMAINING}
    # The other observations in previously profiled series remain in scope,
    # but must not expose a small extra count relative to an existing profile.
    outside = {k: Counter() for k in REMAINING}
    affected = set()
    verona = 0
    for key, rows in groups.items():
        area, _, source, role, _ = key
        family = families[source]
        tested, shapes = Counter(), Counter()
        n = 0
        for row in rows:
            _require(fiscal.key(row) == key)
            if source == "verona-observed-20261226" and row.get("identifiers"):
                raw = row["identifier_field_raw"]
                _require(re.fullmatch(r"IT[0-9]{11}", raw) and companies.valid_number(raw[2:])
                         and row["identifiers"] == [raw[2:]] and not row.get("verified_fiscal_columns"))
                verona += 1
            counts = fiscal.measure([row])
            if counts["failed_rows"]:
                separate["failed_with_valid" if counts["valid_rows"] else "failed_only"] += 1
            if counts["no_field"]:
                absent = source == "vicenza-observed-20261228" and role == "applicant"
                separate["no_column" if absent else "no_field_review"] += 1
            if any(counts[k] for k in fiscal.HOLDS):
                separate["held"] += 1
            if not counts["unresolved"]:
                continue
            affected.add(area)
            n += 1
            if source in residual.FOCUS:
                shapes[residual._shape(row["identifier_field_raw"])] += 1
            prior_test = _previous(row)
            if prior_test:
                previous[prior_test] += 1
                tested[prior_test] += 1
            else:
                cause = _cause(row)
                pending[family][cause] += 1
                if source not in display.PINS and source not in residual.PINS and source != spacing.SOURCE:
                    outside[family][cause] += 1
        if source in residual.FOCUS:
            focus[source] = [len(rows), n, dict(shapes)]
        if source in display.PINS:
            sheets[source] = [len(rows), n, tested["xlsx_short"]]
        if source in residual.PINS:
            confirmed = changes[source]
            targets[source] = [len(rows), n, confirmed, confirmed + tested["pdf_cell_review"], tested["pdf_short_alpha"]]
    _require(_digest([focus, sheets, targets]) == DIAGNOSTICS and verona == 212)
    _require(previous == PREVIOUS and len(affected) == 76
             and {k: v.total() for k, v in pending.items()} == REMAINING
             and previous.total() + sum(REMAINING.values()) == total["unresolved"] == 1852)
    _require(separate["failed_with_valid"] + separate["failed_only"] == total["failed_rows"] == 464
             and separate["failed_only"] + total["valid_rows"] == total["with_token"]
             and separate["no_column"] == 95
             and separate["no_column"] + separate["no_field_review"] == total["no_field"] == 209
             and separate["held"] == sum(total[k] for k in fiscal.HOLDS) == 21)
    return separate, pending, outside


def _suppress(counts, outside):
    """Release one partition only. Protect positive differences and complements too."""
    _require(counts.keys() <= set(CAUSES) and outside <= counts and
             all(type(n) is int and n >= 0 for c in (counts, outside) for n in c.values()))
    visible = [k for k in CAUSES if counts[k] and all(
        c[k] >= 10 and not 0 < c.total()-c[k] < 10 for c in (counts, outside))]
    # If only one positive cell remains or the rest outside known profiles
    # is small, fold in another positive cell. Preserve the probe if possible.
    while visible:
        hidden = [k for k in CAUSES if counts[k] and k not in visible]
        if len(hidden) != 1 and sum(outside[k] for k in hidden) not in range(1, 10):
            break
        visible.remove(min(visible, key=lambda k: (k == "literal_probe", counts[k])))
    pooled = counts.total() - sum(counts[k] for k in visible)
    if 0 < pooled < 10:
        return {"pooled": counts.total()}
    return {**{k: counts[k] for k in visible}, "pooled": pooled}


def _priority(queues):
    # No ranking on private counts. Within each probe class start small.
    return [[family, cause] for cause in CAUSES
            for family in sorted(queues, key=lambda k: (queues[k].get(cause, 0), k))
            if cause in queues[family]]


def _report(separate, pending, outside):
    queues = {k: _suppress(pending[k], outside[k]) for k in REMAINING}
    return dict(FIXED, **deepcopy(SCOPE), separate=dict(separate), remaining=queues,
                literal_probes=_probes(queues), priority=_priority(queues))


def _probes(queues):
    # Decide availability from released data alone. A hidden class may have
    # zero probes. Never reveal whether a small positive difference exists.
    if any(v["pooled"] and "literal_probe" not in v for v in queues.values()):
        return None
    return sum(v.get("literal_probe", 0) for v in queues.values())


def complete(report):
    """An incomplete or unrecognised report cannot pass the protected gate."""
    if type(report) is not dict:
        return False
    fixed = dict(FIXED, **SCOPE)
    if (report.keys() != fixed.keys() | {"separate", "remaining", "priority", "literal_probes"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in fixed.items())
            or any(type(n) is not int for k in ("previous", "verified_inputs") for n in report[k].values())):
        return False
    separate, queues = report["separate"], report["remaining"]
    if (type(separate) is not dict or set(separate) !=
            {"failed_with_valid", "failed_only", "no_column", "no_field_review", "held"}
            or not all(type(n) is int and n >= 10 for n in separate.values())
            or separate["failed_only"] + separate["failed_with_valid"] != 464
            or separate["failed_only"] + 82620 != 83006
            or separate["no_column"] != 95 or separate["no_field_review"] != 114
            or separate["held"] != 21 or type(queues) is not dict or queues.keys() != REMAINING.keys()):
        return False
    for family, expected in REMAINING.items():
        counts = queues[family]
        if (type(counts) is not dict or "pooled" not in counts or not counts.keys() <= {*CAUSES, "pooled"}
                or any(type(n) is not int or (n < 10 and (k != "pooled" or n != 0)) for k, n in counts.items())
                or sum(counts.values()) != expected):
            return False
    probes = _probes(queues)
    return (report["priority"] == _priority(queues) and type(report["literal_probes"]) is type(probes)
            and report["literal_probes"] == probes)


def review(path, current, supplement, checks, *, inspect_groups=None):
    """Protected replay only. No store argument, untrusted messages or partial counts."""
    previous = logging.root.manager.disable
    stage = "selection"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            families = _families(current)
            stage = "evidence"
            groups, changes = _groups(path, current, supplement, checks)
            stage = "national"
            total = _national(current, groups)
            stage = "partition"
            separate, pending, outside = _classify(groups, changes, families, total)
            stage = "privacy"
            report = _report(separate, pending, outside)
            _require(complete(report))
            if inspect_groups is not None:
                # Trusted observers borrow the verified inputs read-only. Their
                # proof and gate stay separate from the historical partition.
                try:
                    inspect_groups(current, groups, deepcopy(report))
                except (Exception, SystemExit):
                    return report
            return report
    except (Exception, SystemExit):
        return dict(FIXED, status="held_" + stage)
    finally:
        logging.disable(previous)
