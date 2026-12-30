"""Private, reproducible candidate links between reviewed national observations.

The audit entry point returns only country-level counts. No canonical writes,
implicit scheme assignment, raw-field repair or inference from a missing row.
"""

import hmac
import json
import re
import secrets
from collections import Counter, defaultdict

from white_list_archive.publishing import companies, public_snapshot
from white_list_archive.publishing.publication_handoff import _groups, records_digest
from white_list_archive.resolution.company_panel import _token
from white_list_archive.semantic.ferrara_sections import section_link

RULE = "national-corporate-candidate-v1"


def _raw_shape(raw):
    """Diagnose a single source field. Never use this result as a graph edge."""
    if re.fullmatch(r"[0-9]{11}", raw):
        return "valid_numeric" if companies.valid_number(raw) else "invalid_numeric"
    if re.fullmatch(r"[0-9A-Za-z]{16}", raw):
        return "sixteen_character"
    if not any(c.isalnum() for c in raw):
        return "punctuation"
    last = re.search(r"([0-9]{11})$", raw)
    if last and companies._identifier(
        {"identifier_field_raw": raw, "identifiers": [last[1]]}
    ):
        return "valid_labelled_numeric"
    if re.fullmatch(r"[0-9]+", raw):
        return "short_numeric" if len(raw) < 11 else "long_numeric"
    if re.fullmatch(r"[0-9 .-]+", raw) and len(re.sub(r"[^0-9]", "", raw)) == 11:
        return "separated_digits"
    if len(re.findall(r"[0-9]{11}", raw)) > 1:
        return "multiple_numbers"
    if re.search(r"[0-9]{11}", raw):
        return "embedded_numeric"
    if re.search(r"[0-9]", raw):
        return "mixed_text"
    return "unresolved_text"


def _candidate(row):
    raw = row.get("identifier_field_raw", "").strip()
    # Do not let text from a detached section title enter identity evidence.
    edge = section_link(row)
    if edge and edge["detached_heading"]:
        return None, "pending_source_amendment"
    values = row.get("identifiers", [])
    tokens = [v.get("raw_value") if isinstance(v, dict) else v for v in values]
    if not any(v and v.strip() for v in tokens):
        return None, "raw_only" if raw else "missing"
    if len(tokens) != 1:
        return None, "multiple_identifiers"
    if not companies.valid_number(tokens[0]):
        return None, "invalid_or_out_of_scope"
    number = companies._identifier(row)
    if not number:
        return None, "unconfirmed_raw"
    if isinstance(values[0], dict):
        schemes = values[0].get("candidate_schemes", [])
        if (
            set(schemes) - {"IT_CF", "IT_VAT"}
            or values[0].get("scheme_assertion") == "UNKNOWN"
        ):
            return None, "unverified_scheme"
    return number, None


def _reference(secret, kind, value):
    message = companies.encode([RULE, kind, value])
    return hmac.digest(secret, message, "sha256").hex()


def _review_key(row, number, shape, secret):
    """Match only the significant digits already present on both sources.

    Review hints are scoped separately from study IDs. No padding, code
    validation of a guessed value, or recovery of an absent identifier.
    """
    if not number and shape != "short_numeric":
        return None
    digits = number.lstrip("0") if number else row["identifier_field_raw"].strip()
    if not re.fullmatch(r"[1-9][0-9]{8,9}", digits):
        return None
    form = companies.corporate_name(row["name"])
    if not form or not form[1]:
        return None
    return _reference(
        secret,
        "review-hint",
        [row["authority_key"], row["register_key"], digits, form[2]],
    )


def _collect(inputs, secret):
    versions = defaultdict(dict)
    signatures = defaultdict(set)
    scopes, origins = {}, defaultdict(set)
    tags = {}
    seen = set()
    for manifest, raw in inputs:
        public_snapshot.validate_manifest(manifest)
        spec = manifest["files"]["registry.json"]
        public_snapshot.verify(raw, spec, "registry.json")
        sha = spec["sha256"]
        tag = manifest["release_tag"]
        if tags.setdefault(tag, sha) != sha:
            raise ValueError("Inconsistent release tag")
        origins[sha].add(tag)
        if sha in seen:
            continue
        seen.add(sha)
        registry = json.loads(raw)
        # Reuse the reviewed projection including content checks. When any
        # occurrence of one code in a series is withheld, withhold the group:
        # the projection has no per-row locator to disambiguate duplicates.
        projection = companies.project(registry)
        groups, sources = _groups(registry)
        for series in projection["series"]:
            key, day = series["key"], series["date"]
            scope = (series["authority"], series["register"], series["population"])
            if scopes.setdefault(key, scope) != scope:
                raise ValueError("Series changed identity scope")
            rows = groups[key]
            capture = sources[key]["sha256"]
            # A multi-document edition carries the complete bundle fingerprint.
            if not re.fullmatch(r"(?:bundle:)?[a-f0-9]{64}", capture):
                raise ValueError("Invalid source fingerprint")
            version = records_digest(rows)
            choices = versions[key, day]
            accepted = Counter(r["identifier"] for r in series["rows"])
            if version in choices:
                # The projection can change with conflicts in other series.
                choices[version]["allowed"] &= accepted
                choices[version]["sources"].add(sha)
                continue
            candidates = []
            possible = Counter()
            for row in rows:
                if (
                    not row["record_locator"].strip()
                    or row["capture_sha256"] != capture
                ):
                    raise ValueError("Missing or inconsistent source locator")
                locator = _reference(
                    secret, "row", [key, day, capture, row["record_locator"]]
                )
                number, reason = _candidate(row)
                raw_shape = (
                    _raw_shape(row["identifier_field_raw"].strip())
                    if reason == "raw_only"
                    else None
                )
                eligible = companies._identifier(row)
                alias = None
                if eligible:
                    possible[eligible] += 1
                    form = companies.corporate_name(row["name"])
                    signatures[eligible].add(form[2] if form else None)
                    if form and form[1] and number:
                        # Only names admitted by the same corporate field filter.
                        # Bind to this code so identical names cannot form links.
                        alias = _reference(secret, "alias", [number, form[1]])
                hint = _review_key(row, number, raw_shape, secret)
                candidates.append((locator, number, reason, raw_shape, alias, hint))
            choices[version] = {
                "capture": capture,
                "rows": sorted(candidates),
                "sources": {sha},
                "allowed": accepted,
                "possible": possible,
            }
        del groups, registry, projection
    if not versions:
        raise ValueError("No reviewed editions")
    return (
        versions,
        signatures,
        scopes,
        {k: sorted(v) for k, v in sorted(origins.items())},
    )


def _link_coverage(series_dates, scopes):
    """Count admitted keys and rows, keeping the two overlapping questions separate."""
    authorities = defaultdict(Counter)
    repeated = set()
    repeated_rows = 0
    for (token, series), dates in series_dates.items():
        rows = dates.total()
        authorities[token][scopes[series][0]] += rows
        if len(dates) > 1:
            repeated.add(token)
            # A row from a different, single-date series is not longitudinal evidence.
            repeated_rows += rows
    cross = [counts.total() for counts in authorities.values() if len(counts) > 1]
    return {
        "repeated_same_series": len(repeated),
        "repeated_same_series_rows": repeated_rows,
        "multi_authority_keys": len(cross),
        "multi_authority_rows": sum(cross),
    }


def build_panel(inputs, secret):
    """Private only. Supply trusted (selector, registry bytes) pairs and a local study key."""
    if type(secret) is not bytes or len(secret) != 32:
        raise ValueError("A 32-byte study key is required")
    versions, signatures, scopes, origins = _collect(inputs, secret)
    edges, editions, identity = [], [], {}
    series_dates = defaultdict(Counter)
    aliases = defaultdict(set)
    decisions, raw_only = Counter(), Counter()
    witnesses = defaultdict(list)
    pending = []
    for (key, day), choices in sorted(versions.items()):
        authority, register, population = scopes[key]
        for version, batch in sorted(choices.items()):
            editions.append(
                {
                    "series": key,
                    "date": day,
                    "version": version,
                    "capture_sha256": batch["capture"],
                    "authority": authority,
                    "register": register,
                    "population": population,
                    "registries": sorted(batch["sources"]),
                    "rows": len(batch["rows"]),
                }
            )
            for locator, number, reason, shape, alias, hint in batch["rows"]:
                token = None
                if shape:
                    raw_only[shape] += 1
                if number is not None:
                    if len(signatures[number]) > 1:
                        reason = "name_or_form_conflict"
                    elif len(choices) > 1:
                        reason = "competing_editions"
                    elif batch["possible"][number] != batch["allowed"][number]:
                        reason = "corporate_filter_hold"
                    else:
                        reason = "candidate_link"
                        token = _token(secret, number)
                        if identity.setdefault(token, number) != number:
                            raise ValueError("Study key collision")
                        series_dates[token, key][day] += 1
                        if alias:
                            aliases[token].add(alias)
                if hint and token:
                    witnesses[hint].append((day, batch["capture"], version, locator))
                elif hint and reason == "raw_only" and len(choices) == 1:
                    pending.append((len(edges), day, batch["capture"], hint))
                decisions[reason] += 1
                edges.append(
                    {
                        "version": version,
                        "row_ref": locator,
                        "study_id": token,
                        "alias_ref": alias if token else None,
                        "decision": reason,
                        "raw_shape": shape,
                        "review_group": (
                            _reference(secret, "hold", number)
                            if number and not token
                            else None
                        ),
                    }
                )
    if len({(e["version"], e["row_ref"]) for e in edges}) != len(edges):
        raise ValueError("Duplicate observation reference")
    # Another date and another source fingerprint are both necessary.
    # Record only references to evidence, never give the held row an ID.
    supported = 0
    for index, day, capture, hint in pending:
        evidence = [
            {"version": version, "row_ref": ref}
            for when, digest, version, ref in witnesses[hint]
            if when != day and digest != capture
        ]
        if evidence:
            edges[index]["review_evidence"] = evidence
            supported += 1
    linked = decisions["candidate_link"]
    summary = {
        "rule": RULE,
        "registries": len(origins),
        "edition_versions": len(editions),
        "ambiguous_series_days": sum(len(v) > 1 for v in versions.values()),
        "observations": len(edges),
        "linked_rows": linked,
        "held_rows": len(edges) - linked,
        "distinct_keys": len(identity),
        "keys_with_name_variants": sum(len(a) > 1 for a in aliases.values()),
        **_link_coverage(series_dates, scopes),
        "raw_only_rows": sum(raw_only.values()),
        "short_numeric_with_evidence": supported,
        "raw_only": dict(raw_only),
        "decisions": dict(decisions),
    }
    return {
        "rule": RULE,
        "study": _reference(secret, "study", ""),
        "summary": summary,
        "registries": origins,
        "editions": editions,
        "edges": edges,
    }


def changes(previous, current):
    """Private delta with both endpoints for replay or reversal of each decision."""
    if previous["study"] != current["study"] or previous["rule"] != current["rule"]:
        raise ValueError("Different study or rule")

    def index(panel):
        return {(e["version"], e["row_ref"]): e for e in panel["edges"]}

    before, after = index(previous), index(current)
    return [
        {"before": before.get(k), "after": after.get(k)}
        for k in sorted(before.keys() | after.keys())
        if before.get(k) != after.get(k)
    ]


_LINK_PAIRS = (
    ("repeated_same_series", "repeated_same_series_rows"),
    ("multi_authority_keys", "multi_authority_rows"),
)


def _small(n):
    return 0 < n < 10


def _link_cells(summary, key_field, row_field):
    """Include complements and multiplicities inferable from a released pair."""
    keys, rows = summary["distinct_keys"], summary["linked_rows"]
    k, r = summary[key_field], summary[row_field]
    if None in (keys, rows, k, r):
        return None
    # Each included key requires two rows, every other key at least one.
    return k, r, keys - k, rows - r, r - 2 * k, (rows - r) - (keys - k)


def _extra_rows(summary):
    # A second date in a series and another authority require two different
    # extra rows, even when both belong to the same candidate.
    return (
        summary["linked_rows"]
        - summary["distinct_keys"]
        - summary["repeated_same_series"]
        - summary["multi_authority_keys"]
    )


def _protect_links(summary, selected):
    keys, rows = summary["distinct_keys"], summary["linked_rows"]
    variants = summary["keys_with_name_variants"]
    if _small(keys) or _small(rows - keys):
        summary["distinct_keys"] = None
    if summary["distinct_keys"] is None or any(
        _small(n) for n in (variants, keys - variants, rows - keys - variants)
    ):
        summary["keys_with_name_variants"] = None
    for pair in _LINK_PAIRS:
        cells = _link_cells(summary, *pair)
        hide = cells is None or any(map(_small, cells))
        if not hide and summary["registries"] > 1:
            # The workflow has already emitted the selected counts. Adding older
            # evidence may also revoke links, so check both directions. Without
            # a safe comparator withhold the pair, even for direct audit calls.
            before = _link_cells(selected, *pair) if selected else None
            hide = before is None or any(
                _small(abs(a - b)) for a, b in zip(cells, before, strict=True)
            )
        if hide:
            summary[pair[0]] = summary[pair[1]] = None
    if all(summary[key] is not None for key, _ in _LINK_PAIRS):
        extra = _extra_rows(summary)
        if _small(extra) or (
            summary["registries"] > 1 and _small(abs(extra - _extra_rows(selected)))
        ):
            summary["multi_authority_keys"] = summary["multi_authority_rows"] = None


def audit(inputs, *, selected=None):
    """Ephemeral study. Emit only national counts, with primary and complementary holds."""
    if selected is not None and (
        selected.get("rule") != RULE or selected.get("registries") != 1
    ):
        raise ValueError("Expected the selected national audit")
    summary = build_panel(inputs, secrets.token_bytes(32))["summary"]
    # With no large independent complement, suppress the linked family of
    # subtotals too. Otherwise held_rows - raw_only_rows may expose a small
    # residual even when every sensitive decision category is hidden.
    linked, held, raw = (
        summary[k] for k in ("linked_rows", "held_rows", "raw_only_rows")
    )
    if any(_small(size) for size in (linked, held, raw, held - raw)):
        for key in (
            "linked_rows",
            "held_rows",
            "raw_only_rows",
            "distinct_keys",
            "repeated_same_series",
            "repeated_same_series_rows",
            "multi_authority_keys",
            "multi_authority_rows",
            "keys_with_name_variants",
            "short_numeric_with_evidence",
        ):
            summary[key] = None
        summary["raw_only"] = {}
        summary["decisions"] = {}
        if summary["observations"] < 10:
            summary["observations"] = None
        return summary
    _protect_links(summary, selected)
    for field in ("raw_only", "decisions"):
        cells = summary[field]
        hidden = {k for k, n in cells.items() if n < 10}
        if hidden:
            # Two counts are also disclosed as independent totals and cannot
            # provide complementary suppression for other decisions.
            visible = set(cells) - hidden
            if field == "decisions":
                visible -= {"candidate_link", "raw_only"}
            if visible:
                hidden.add(min(visible, key=lambda k: (cells[k], k)))
        summary[field] = {k: n for k, n in cells.items() if k not in hidden}
    for key in (
        "observations",
        "linked_rows",
        "held_rows",
        "raw_only_rows",
        "short_numeric_with_evidence",
    ):
        if 0 < summary[key] < 10:
            summary[key] = None
    short = summary["raw_only"].get("short_numeric", 0)
    if not short or 0 < short - (summary["short_numeric_with_evidence"] or 0) < 10:
        summary["short_numeric_with_evidence"] = None
    return summary
