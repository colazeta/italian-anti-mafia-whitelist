"""Read-only comparison of four frozen edition-date holds from 52421045221-1.

The eight role comparisons use the same census, two complete PDF editions
per role and the exact archived link. Only counters and fixed codes may leave
the reader. No reference date, binding, approval or quarantine is changed.
"""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import NamedTuple

CODE = "04fa147cfc248882edd99177442c2d353bc51614"
STATE = "506e681e4b7ac85ac57ede4c2845612c982216d1"
CHECK_DAY = "2026-12-29"
MARKER = "[pdf-dates]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
ROLES = {"listed", "applicant"}
# Cohort file and complete two-role edition identity.
PAIRS = {
    "laquila": ("2026-12-21", "081bd52ea9b2c54d3d9ba1d5b8f2f3915b73edb43f1a24baf580b1ea34413038"),
    "asti": ("2026-12-21", "f6cb11719e0ff0ce223d24b884398b00ccd3cdb0c2e40e42417ffa52494a2ff5"),
    "benevento": ("2026-12-21", "a07e77182b4c1930c31748127c72df716513890a6ffb447982ab7be431818936"),
    "roma": ("2026-12-25", "c244b861b7ed17119a5a6bc33f4388eecd0af2a5382eae212f420f65e8c7a559"),
}
# Selected source reference, selected page count, then the digest of the
# ordered [URL, byte count, SHA-256] triples for page, selected and candidate.
PINS = {
    "laquila-listed": ("2026-09-11", 24, "d437650a34dbd0066f432626cc621041a1f148f3c332da2a1b7c54fba3f92bf4"),
    "laquila-applicants": ("2026-09-11", 46, "e9f887dd0eec6bb9e28bb12d95ecefefab4be6f156c281fcad4ad9213982d7c2"),
    "asti-listed": ("2026-08-03", 39, "b3af112719fdc95aadd3938ae1b612493789d41f785fc4a11962ab10fc9534ac"),
    "asti-applicants": ("2026-08-03", 6, "2d2d67c065545eda7b9db7ea6a82edb0a815ddab2ca178ee2b8bd11f2adb088f"),
    "benevento-listed": ("2026-08-31", 64, "d69df0601b93a89dc6c675b4748c8f9ed27fc5466f0e0ac93adf551a22756afd"),
    "benevento-applicants": ("2026-08-31", 16, "da29c035f42410fc6107ef465ac40aa92a9a457189ab7f1bcb8b0a869c8eaa19"),
    "roma-listed": ("2026-09-14", 168, "1ba0fda8b3d54a40add0dd9597686c2a9b4b0b7113cec280aa246758884e4fc1"),
    "roma-applicants": ("2026-09-14", 142, "ab32958d9d8606a5595cd5efda32346da63def202a287233f6a1bd05d0406923"),
}
MAX_PAGES = 180
LIMITS = (250_000, 2_500_000, 2_500_000)
SAFE_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}


def _pin(triples):
    return sha256(json.dumps(triples, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _inputs(owner, pair, snapshot, batch):
    """Keep both roles bound even when only one triggered review_dates."""
    from edition_pipeline import edition_key
    from white_list_archive.acquisition import archive_selection, population_scope, rotating_coverage as rotation
    from white_list_archive.acquisition.capture_bindings import _official

    _, version = PAIRS[owner]
    row, = [v for v in batch["editions"] if v["authority"] == owner
            and edition_key(owner, v["register"], v["originals"]) == version]
    when = rotation.transform._capture_timestamp_utc(snapshot["checked_at"])
    if (row["register"] != owner + "-ordinary" or population_scope.needs_review(row["originals"])
            or len(pair) != 2 or {s["population_scope"] for s in pair} != ROLES
            or snapshot["authority_key"] != owner or snapshot["population_mapping_reviewed"] is not True
            or not when or when.date().isoformat() != CHECK_DAY or snapshot["status"] != "changed"
            or snapshot["last_successful_check_at"] != snapshot["checked_at"] or snapshot["mode"] != "capture"
            or snapshot["errors"] or snapshot["pending_urls"] or snapshot["pending_queue"]):
        raise ValueError("Incomplete frozen check")
    inputs, unique = {}, {}
    for source in pair:
        role, key = source["population_scope"], source["source_key"]
        old, page = source["resource_url"], source["source_page_url"]
        new, = [url for url in snapshot["discovered_documents"] if url in snapshot["captured_urls"]
                and snapshot["resources"][url]["sha256"] == row["originals"][role]]
        seen = snapshot["document_observations"][new]
        if (key != owner + ("-listed" if role == "listed" else "-applicants")
                or source["reference_date"] != PINS[key][0] or source["authority_key"] != owner
                or source["register_key"] != row["register"] or source.get("resources")
                or seen["landing_page"] != page or seen["last_seen_at"] != snapshot["checked_at"]):
            raise ValueError("Different role or page")
        previous = archive_selection._indexed_capture(snapshot, key, source, source["reference_date"])
        entries = (rotation._entry(snapshot, page, "landing", when), dict(url=old, state=previous),
                   rotation._entry(snapshot, new, "candidate", when))
        triples = []
        for entry, kind, bound in zip(entries, ("landing", "source", "candidate"), LIMITS, strict=True):
            if not entry:
                raise ValueError("Missing receipt")
            url, item = entry["url"], entry["state"]
            resource = snapshot["resources"][url]
            if (not _official(url) or url not in snapshot["captured_urls"] or resource["resolved_url"] != url
                    or resource["role"] != kind or resource["source_keys"] != ([key] if kind == "source" else [])
                    or resource["last_checked_at"] != snapshot["checked_at"]
                    or resource["capture_ids"] != [item["capture_id"]] or item["reference_date"] is not None
                    or resource["sha256"] != resource["archived_sha256"] or resource["sha256"] != item["sha256"]
                    or resource["byte_size"] != item["byte_size"] or not 0 < item["byte_size"] <= bound
                    or not when <= rotation.transform._capture_timestamp_utc(item["captured_at"]) <= when + rotation.BUDGET
                    or item["content_type"].split(";")[0] != ("text/html" if kind == "landing" else "application/pdf")):
                raise ValueError("Unbound receipt")
            unique[url] = item
            triples.append([url, item["byte_size"], item["sha256"]])
        if _pin(triples) != PINS[key][2]:
            raise ValueError("Unreviewed comparison")
        inputs[key] = entries
    count = 4 + len({s["source_page_url"] for s in pair})
    if any(len({s[k] for s in unique.values()}) != count for k in ("capture_id", "sha256")):
        raise ValueError("Ambiguous capture")
    return inputs


def frozen_inputs():
    from review_quarantines_914 import read

    config = read(CODE, "data/publication/multi_prefecture_pilot.json")
    state = read(STATE, "state.json")
    if type(state["schema_version"]) is not int or state["schema_version"] != 1:
        raise ValueError("Unexpected index")
    inputs = {}
    for owner, (day, _) in PAIRS.items():
        try:
            batch = read(CODE, f"docs/operations/edition-cohorts/{day}.json")
            pair = [src for src in config["sources"] if src["authority_key"] == owner]
            inputs.update(_inputs(owner, pair, state["robots"][owner], batch))
        except (ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            continue  # Both roles remain visibly unverified.
    return inputs


def _check(key, urls, blobs):
    if (len(urls) != 3 or len(blobs) != 3 or any(not 0 < len(b) <= n for b, n in zip(blobs, LIMITS))
            or any(not b.startswith(b"%PDF-") for b in blobs[1:])
            or _pin([[url, len(b), sha256(b).hexdigest()] for url, b in zip(urls, blobs)]) != PINS[key][2]):
        raise ValueError("Unreviewed original")


def _link(raw, urls, owner, role):
    """Check exact visible anchor, its role, and uniqueness on the frozen page."""
    from fiscal_notice_links import _Target
    from white_list_archive.acquisition import prefecture_robots
    from white_list_archive.acquisition.capture_bindings import _role
    from white_list_archive.acquisition.dec03_landing_review import _Anchors

    page, selected, target = urls
    attachments, _, _ = prefecture_robots.discover_links(raw, page, ["prefettura.interno.gov.it"], owner)
    original, visible = _Anchors(page, attachments), _Target(page, target)
    for parser in (original, visible):
        parser.feed(raw.decode("utf-8", errors="strict"))
        parser.close()
    matches = [(url, text) for url, labels in original.labels.items() for text in labels if _role(text, owner) == role]
    if (original.current or visible.current or visible.blocked or len(matches) != 1
            or matches[0][0] != target or selected in original.labels or original.labels[target] != [matches[0][1]]
            or visible.labels[target] != [matches[0][1]]
            or any(_role(text, owner) not in ROLES | {None} for labels in original.labels.values() for text in labels)):
        raise ValueError("Ambiguous attachment label")
    return matches[0][1]


def _label_day(text, owner, role):
    """Recognise only the documented Benevento wording in addition to the census clue."""
    from white_list_archive.acquisition import replacement_evidence as reader

    original = reader.labelled(text)
    if owner == "benevento":
        subject = "iscritte" if role == "listed" else "richiedenti iscrizione"
        title = re.fullmatch(r"elenco (?:delle )?imprese " + subject + r" al giorno (.+)", text)
        if title and (match := reader.DAY.fullmatch(title[1])):
            try:
                return "al_giorno", reader._day(match)
            except ValueError:
                return "ambiguous", None
    if original == "ambiguous":
        return "ambiguous", None
    return ("explicit", original) if original else ("none", None)


# Evidence of a row or status, including forms documented for the selected
# series. Absence of these markers is never sufficient to identify a title.
_STATUS = re.compile(r"\b(?:in (?:fase di )?aggiornamento|aggiornamento in (?:corso|coro)|in istruttoria)\b")
_ROW = re.compile(r"\d{5}|\||\b(?:scadenza|rinnovo|protocollo|data (?:di )?iscrizione|srl|spa|societ[aà])\b")


def _legacy_notes(lines, owner, role):
    """Replay the same slots without isolated status cues. Preserve all other dates."""
    from white_list_archive.acquisition import replacement_evidence as reader

    stripped = [line.strip() for line in lines if line.strip()]
    indices = set(range(min(6, len(stripped)))) | set(range(max(0, len(stripped) - 4), len(stripped)))
    ambiguous = notes = 0
    remaining = set()
    for i in indices:
        text = " ".join(stripped[i].casefold().split())
        if (not reader.TOKEN.search(text) and "|" not in text and re.search("[0-9]", text)
                and reader.labelled(text) == "ambiguous"):
            ambiguous += 1
            kind, day = _label_day(text, owner, role)
            if kind == "al_giorno":
                remaining.add(day)
                stripped[i] = "|"  # preserve this slot on the original page
                continue
            cues = list(reader.UPDATE.finditer(text))
            if (len(cues) == 1 and cues[0].group().strip(" :-") == "aggiornamento"
                    and any(m.start() <= cues[0].start() < m.end() for m in _STATUS.finditer(text))
                    and len(reader.DAY.findall(text)) <= 1):
                notes += 1
                stripped[i] = "|"
    _, day, _ = reader._scan([stripped])
    if day:
        remaining.add(day)
    return ambiguous, notes, remaining


def _lines(words):
    """Group by vertical position inside one margin. Do not join across pages."""
    rows = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if not rows or word["top"] - rows[-1][0]["top"] > 2:
            rows.append([])
        rows[-1].append(word)
    return [" ".join(" ".join(w["text"] for w in sorted(row, key=lambda w: w["x0"])).casefold().split())
            for row in rows]


class Margin(NamedTuple):
    headings: frozenset
    days: frozenset
    footer: str | None
    point: tuple | None


def _clock_date(words, box):
    """A date must share the reviewed footer region with exactly one nearby clock."""
    from white_list_archive.acquisition import replacement_evidence as reader, roma_december_archive_qa as rome

    width, height = box[2], box[3]
    bottom = [w for w in words if w["top"] >= height * .88]
    clocks = [w for w in bottom if rome.CLOCK_TOKEN.fullmatch(w["text"])]
    if len(clocks) != 1:
        return None, None
    dates = [w for w in bottom if reader.DAY.fullmatch(w["text"])
             and abs(w["top"] - clocks[0]["top"]) <= .025 * height
             and abs(w["x0"] - clocks[0]["x0"]) <= .15 * width]
    if len(dates) != 1 or sum(w["text"] == dates[0]["text"] for w in bottom) != 1:
        return None, None
    point, nearby = rome._footer_point(dates + clocks, box, reader.DAY)
    if not point or not nearby:
        return None, None
    try:
        return reader._day(reader.DAY.fullmatch(dates[0]["text"])), point
    except ValueError:
        return None, None


def _margin(owner, role, words, width, height):
    from white_list_archive.acquisition import replacement_evidence as reader, roma_december_archive_qa as rome

    headings, days = set(), set()
    bands = ([w for w in words if w["bottom"] <= .16 * height],
             [w for w in words if w["top"] >= .88 * height])
    for idx, band in enumerate(bands):
        lines = _lines(band)
        for i, line in enumerate(lines):
            if not line or len(line) > 400 or _ROW.search(line) or _STATUS.search(line):
                continue
            title = rome._role(line)
            if idx == 0 and title:
                headings.add(title)
            # Demand a standalone update heading or a full matching role title.
            cue = reader.UPDATE.match(line)
            if not cue and not (title == role and re.match(r"^(?:elenco|lista)\b", line)):
                continue
            if (reader.UPDATE.fullmatch(line) and line.rstrip(" :-") != "aggiornamento"
                    and i + 1 < len(lines) and reader.DAY.fullmatch(lines[i+1])):
                line += " " + lines[i+1]
                cue = reader.UPDATE.match(line)
            if not re.search("[0-9]", line):
                continue
            kind, day = _label_day(line, owner, role)
            token = reader.DAY.search(line)
            if (kind == "ambiguous" or (day and (not token or token.end() != len(line)))
                    or (cue and day and token.start() != cue.end())):
                days.add("ambiguous")
            elif day:
                days.add(day)
    footer, point = _clock_date(words, (0, 0, width, height)) if owner == "roma" else (None, None)
    return Margin(frozenset(headings), frozenset(days), footer, point)


def _document(raw, owner, role):
    """Replay the census, then check physical margins independently on every page."""
    import pdfplumber
    from recover_current_holds import _poppler
    from white_list_archive.acquisition import replacement_evidence as reader

    pages = list(reader._pages(raw, "pdf", max_pages=MAX_PAGES))
    legacy = reader._scan(pages)
    n = len(pages)
    counts = dict(pages=n, empty=0, ambiguous_lines=0, status_lines=0, role_titles=0,
                  other_titles=0, dated_margins=0, reader_holds=0, clock_dates=0)
    days, footers, points, remaining = set(), set(), [], set()
    with pdfplumber.open(BytesIO(raw)) as document:
        if len(document.pages) != n or not 1 <= n <= MAX_PAGES:
            raise ValueError("Page count mismatch")
        for text, page, independent in zip(pages, document.pages, _poppler(raw, n), strict=True):
            try:
                ambiguous, notes, rest = _legacy_notes(text, owner, role)
                remaining.update(rest)
                counts["ambiguous_lines"] += ambiguous
                counts["status_lines"] += notes
                width, height = float(page.width), float(page.height)
                if (page.bbox[:2] != (0, 0) or abs(width - independent.width) > .5
                        or abs(height - independent.height) > .5):
                    raise ValueError("Page geometry")
                words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
                if len(words) > 20_000:
                    raise ValueError("Word limit")
                if not words or not independent.words or not any(line.strip() for line in text):
                    counts["empty"] += 1
                    continue
                a = _margin(owner, role, words, width, height)
                b = _margin(owner, role, independent.words, independent.width, independent.height)
                counts["other_titles"] += bool((a.headings | b.headings) - {role})
                counts["role_titles"] += role in a.headings & b.headings
                if a[:3] != b[:3]:
                    counts["reader_holds"] += 1
                if a.days and a.days == b.days:
                    counts["dated_margins"] += 1
                    days.update(a.days)
                if a.footer and a.footer == b.footer:
                    counts["clock_dates"] += 1
                    points.extend((a.point, b.point))
                    footers.add(a.footer)
            finally:
                page.close()
    return counts, legacy, days, footers, points, remaining


def _origin(label, margin):
    """Distinguish two ambiguous readings from an actual conflict of two calendar dates."""
    if label == margin == "ambiguous":
        return "both_ambiguous"
    if label == "ambiguous":
        return "label_ambiguous"
    if margin == "ambiguous":
        return "margin_ambiguous"
    if label and margin and label != margin:
        return "conflicting_dates"
    return "concordant" if label and margin else "label_only" if label else "margin_only" if margin else "none"


def _measure(key, urls, blobs, captured_at):
    from white_list_archive.acquisition import replacement_evidence as reader, roma_december_archive_qa as rome
    from white_list_archive.acquisition.release_readiness import explicit_update_date

    _check(key, urls, blobs)
    page, old, new = blobs
    owner, suffix = key.rsplit("-", 1)
    role = "listed" if suffix == "listed" else "applicant"
    reference, expected_pages, _ = PINS[key]
    label = _link(page, urls, owner, role)
    syntax, anchor = _label_day(label, owner, role)
    before, initial, prior_days, prior_footer, left, _ = _document(old, owner, role)
    if before["pages"] != expected_pages:
        raise ValueError("Selected page count")
    after, current, days, footer, right, remaining = _document(new, owner, role)
    origin = _origin(reader.labelled(label), current[1])
    # This is the only explicit clue in the frozen census for the eight
    # series. A different day with the same route is not a reproduction.
    if key == "asti-applicants" and origin == "label_only" and anchor != "2026-12-15":
        origin = "label_changed"
    footer_state = "not_applicable"
    if owner == "roma":
        stable = rome._same_footer_slot(left, right, 2 * before["pages"], 2 * after["pages"])
        if len(left) == 2 * before["pages"]:
            prior_days.update(prior_footer)
        if prior_footer == {reference} and stable and len(footer) == 1:
            footer_state = "same_position"
            days.update(footer)
        elif len(prior_footer) > 1 or len(footer) > 1:
            footer_state = "conflicting"
        else:
            footer_state = "unconfirmed"
    baseline = ("none" if not prior_days else "agrees" if prior_days == {reference}
                else "ambiguous" if len(prior_days) > 1 or "ambiguous" in prior_days else "different")
    evidence = ("both" if anchor and days else "label" if anchor else "pdf" if days else "none")
    combined = days | ({anchor} if anchor else set())
    if any(v["reader_holds"] or v["empty"] for v in (before, after)):
        relation = "reader_hold"
    elif before["other_titles"] or after["other_titles"]:
        relation = "role_hold"
    elif baseline in {"ambiguous", "different"}:
        relation = "baseline_hold"
    elif (syntax == "ambiguous" or "ambiguous" in combined or len(combined) > 1
          or origin == "conflicting_dates" or footer_state == "conflicting"):
        relation = "conflict"
    elif remaining - days:
        relation = "unresolved_margin"
    elif not combined:
        relation = "no_document_day"
    else:
        day, = combined
        relation = "later" if reference < day <= CHECK_DAY else "not_later" if day <= reference else "future"
    # The website may carry an independent update date. It never populates combined.
    try:
        updated = explicit_update_date(page, captured_at)
        page_signal = "same" if combined == {updated} else "separate"
    except ValueError:
        page_signal = "unconfirmed"
    outcome = dict(selected=before, candidate=after, comparison=reader._compare(initial, current)["comparison"],
                   original_signal=origin, label_reading=syntax, selected_reference=baseline,
                   footer=footer_state, evidence=evidence, relation=relation, page_update=page_signal)
    return outcome, next(iter(combined)) if relation in _SINGLE_DAY else None


_SINGLE_DAY = {"later", "not_later", "future"}
_CODES = {
    "comparison": {"different_tokens", "same_tokens", "different_frequency", "insufficient_tokens",
                   "text_unavailable", "unverified"},
    "original_signal": {"both_ambiguous", "label_ambiguous", "margin_ambiguous", "conflicting_dates", "label_changed",
                        "concordant", "label_only", "margin_only", "none"},
    "label_reading": {"explicit", "al_giorno", "none", "ambiguous"},
    "selected_reference": {"none", "agrees", "ambiguous", "different"},
    "footer": {"not_applicable", "same_position", "conflicting", "unconfirmed"},
    "evidence": {"label", "pdf", "both", "none"},
    "relation": {"reader_hold", "role_hold", "baseline_hold", "conflict", "unresolved_margin", "no_document_day",
                 "later", "not_later", "future"},
    "page_update": {"same", "separate", "unconfirmed"},
}
_PAGES = {"empty", "role_titles", "other_titles", "dated_margins", "reader_holds", "clock_dates"}


def _validate(key, outcome):
    if (not isinstance(outcome, dict) or set(outcome) != _CODES.keys() | {"selected", "candidate"}
            or any(not isinstance(outcome[k], str) or outcome[k] not in choices for k, choices in _CODES.items())):
        raise ValueError("Unexpected reader result")
    for slot in ("selected", "candidate"):
        numbers = outcome[slot]
        if (not isinstance(numbers, dict) or set(numbers) != _PAGES | {"pages", "ambiguous_lines", "status_lines"}
                or any(type(n) is not int for n in numbers.values()) or not 1 <= numbers["pages"] <= MAX_PAGES
                or any(not 0 <= numbers[field] <= numbers["pages"] for field in _PAGES)
                or not 0 <= numbers["status_lines"] <= numbers["ambiguous_lines"] <= 10 * numbers["pages"]
                or (slot == "selected" and numbers["pages"] != PINS[key][1])
                or (outcome["footer"] == "same_position" and numbers["clock_dates"] != numbers["pages"])):
            raise ValueError("Unexpected reader counters")
    docs = (outcome["selected"], outcome["candidate"])
    reader_hold = any(d["reader_holds"] or d["empty"] for d in docs)
    role_hold = any(d["other_titles"] for d in docs)
    if ((outcome["relation"] == "reader_hold") != reader_hold
            or (outcome["relation"] == "role_hold") != (role_hold and not reader_hold)
            or (outcome["footer"] == "not_applicable") == key.startswith("roma-")
            or (not key.startswith("roma-") and any(d["clock_dates"] for d in docs))
            or (outcome["label_reading"] == "al_giorno" and not key.startswith("benevento-"))
            or (outcome["relation"] in _SINGLE_DAY and outcome["evidence"] == "none")):
        raise ValueError("Inconsistent report")
    return outcome


def _peer(outcomes, days):
    """Compare explicit days in the same child. Neither role can supply the other."""
    if len(outcomes) < 2 or any("blocked" in value for value in outcomes.values()):
        return "partial"
    if not days:
        return "neither"
    if len(days) == 1:
        return next(iter(days)).split("-")[1] + "_only"
    return "same" if len(set(days.values())) == 1 else "different"


def _keys(owner):
    if owner not in PAIRS:
        raise ValueError("Unknown group")
    return (owner + "-listed", owner + "-applicants")


def _group(owner, cases):
    outcomes, days = {}, {}
    for key in _keys(owner):
        if key in cases:
            try:
                outcome, day = _measure(key, *cases[key])
                outcomes[key] = _validate(key, outcome)
                if day:
                    days[key] = day
            except (Exception, SystemExit):
                outcomes[key] = {"blocked": "comparison"}
    return dict(results=outcomes, role_dates=_peer(outcomes, days))


def _validate_group(owner, keys, result):
    if (not keys or not set(keys) <= set(_keys(owner)) or not isinstance(result, dict)
            or set(result) != {"results", "role_dates"} or not isinstance(result["results"], dict)
            or result["results"].keys() != set(keys)):
        raise ValueError("Unknown role results")
    outcomes = result["results"]
    singles = {}
    for key, outcome in outcomes.items():
        if outcome != {"blocked": "comparison"} and _validate(key, outcome)["relation"] in _SINGLE_DAY:
            singles[key] = outcome["relation"]
    expected = {_peer(outcomes, singles)}
    if "same" in expected:
        # The same range permits distinct days, different ranges always disagree.
        expected.add("different")
    if result["role_dates"] not in expected:
        raise ValueError("Unexpected peer comparison")
    return result


def compare(owner, cases):
    """Send no URL, label, date or provider environment through command arguments."""
    header, chunks = [], []
    if not cases or not cases.keys() <= set(_keys(owner)):
        raise ValueError("Unrecognised cohort")
    for key, (urls, blobs, captured_at) in cases.items():
        _check(key, urls, blobs)
        header.append([key, urls, list(map(len, blobs)), captured_at])
        chunks.extend(blobs)
    data = json.dumps(header).encode() + b"\n"
    if len(data) > 8192:
        raise ValueError("Unexpected input header")
    done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--read", owner],
                          input=data + b"".join(chunks), env=SAFE_ENV, timeout=200, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if len(done.stdout) > 4096:
        raise ValueError("Reader output limit")
    return _validate_group(owner, cases.keys(), json.loads(done.stdout))


def _child(owner):
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (170, 170))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000, 50_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    scripts = Path(__file__).resolve().parent
    sys.path[:0] = [str(scripts.parent / "src"), str(scripts)]
    header = sys.stdin.buffer.readline(8193)
    if len(header) > 8192 or not header.endswith(b"\n"):
        raise ValueError("Reader header limit")
    cases = {}
    for key, urls, sizes, captured_at in json.loads(header):
        if (key in cases or key not in _keys(owner) or len(sizes) != 3
                or any(type(n) is not int or not 0 < n <= cap for n, cap in zip(sizes, LIMITS))):
            raise ValueError("Reader input limit")
        blobs = [sys.stdin.buffer.read(n) for n in sizes]
        _check(key, urls, blobs)
        if list(map(len, blobs)) != sizes:
            raise ValueError("Input lengths")
        cases[key] = (urls, blobs, captured_at)
    if sys.stdin.buffer.read(1) or not cases:
        raise ValueError("Input lengths")
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
        out = _validate_group(owner, cases.keys(), _group(owner, cases))
    print(json.dumps(out, sort_keys=True))


def _read(store, entry):
    from white_list_archive.acquisition.auto_transform import _verified_capture

    manifest, receipt, raw = _verified_capture(store, entry)
    item = entry["state"]
    if (manifest["resolved_url"] != entry["url"] or manifest["resource_url"] != entry["url"]
            or any(manifest[k] != item[k] for k in ("source_key", "captured_at", "reference_date", "http_status",
                                                   "capture_id", "content_type", "byte_size", "sha256"))
            or any(receipt[k] != item[k] for k in ("source_key", "capture_id", "sha256", "byte_size"))
            or len(raw) != item["byte_size"] or sha256(raw).hexdigest() != item["sha256"]):
        raise ValueError("Receipt readback")
    return raw


def run(store):
    """Read each unique page once. Keep both series on hold if the pair index fails."""
    result = dict(scope="pdf_dates_52421045221_1", state_revision=STATE, measured=0, verified=0, results={}, role_dates={},
                  dates_assigned=0, approvals=0, publications=0, archive_writes=0, quarantine_changes=0)
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            try:
                inputs = frozen_inputs()
            except (Exception, SystemExit):
                inputs = {}
            for owner in PAIRS:
                cases = {}
                result["role_dates"][owner] = "partial"
                pages = {}
                for key in _keys(owner):
                    stage = "index"
                    try:
                        page, old, new = inputs[key]
                        stage = "page"
                        uid = page["state"]["capture_id"]
                        if uid not in pages:
                            pages[uid] = None  # Do not retry a failed shared read.
                            pages[uid] = _read(store, page)
                            result["verified"] += 1
                        if pages[uid] is None:
                            raise ValueError("Missing shared page")
                        stage = "selected"
                        left = _read(store, old)
                        result["verified"] += 1
                        stage = "candidate"
                        right = _read(store, new)
                        result["verified"] += 1
                        stage = "comparison"
                        urls = [e["url"] for e in (page, old, new)]
                        cases[key] = (urls, [pages[uid], left, right], page["state"]["captured_at"])
                    except (Exception, SystemExit):
                        result["results"][key] = dict(blocked=stage)
                if cases:
                    try:
                        group = _validate_group(owner, cases.keys(), compare(owner, cases))
                        result["role_dates"][owner] = group["role_dates"]
                        result["results"].update(group["results"])
                        result["measured"] += sum("blocked" not in o for o in group["results"].values())
                    except (Exception, SystemExit):
                        result["results"].update({key: dict(blocked="comparison") for key in cases})
    finally:
        logging.disable(previous)
    return result


def _complete(report):
    """A complete diagnostic reproduces the original holds. It cannot resolve them."""
    if (report.get("scope") != "pdf_dates_52421045221_1" or report.get("state_revision") != STATE
            or report["measured"] != 8 or report["verified"] != 22 or report["results"].keys() != PINS.keys()
            or report["role_dates"].keys() != PAIRS.keys() or "partial" in report["role_dates"].values()
            or any(report[k] != 0 for k in ("dates_assigned", "approvals", "publications", "archive_writes",
                                            "quarantine_changes"))):
        return False
    for key, outcome in report["results"].items():
        expected = ({"both_ambiguous", "margin_ambiguous", "label_ambiguous", "conflicting_dates"}
                    if key.endswith("-listed") else {"label_only"} if key == "asti-applicants" else {"none"})
        if (outcome.get("original_signal") not in expected or outcome.get("comparison") != "different_tokens"
                or outcome["selected"]["empty"] or outcome["candidate"]["empty"]):
            return False
    return True


def main():
    """Only an explicit main push in the protected job may open the store."""
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    from review_current_holds import _trusted

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if os.getenv("GITHUB_REPOSITORY") != REPOSITORY or not _trusted(MARKER):
            return 1
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        if (event["repository"]["full_name"] != REPOSITORY or event["ref"] != "refs/heads/main"
                or event["after"] != os.environ["GITHUB_SHA"]
                or event["head_commit"]["message"].split().count(MARKER) != 1):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            message = json.dumps(result, sort_keys=True, separators=(",", ":"))
            if len(message) > 12000:
                raise ValueError("Report bound")
        print("pdf_dates_review", message)
        return int(not _complete(result))
    except (Exception, SystemExit):
        print("pdf_dates_review unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--read":
        try:
            _child(sys.argv[2])
        except (Exception, SystemExit):
            raise SystemExit(1) from None
    else:
        raise SystemExit(main() if not sys.argv[1:] else 1)
