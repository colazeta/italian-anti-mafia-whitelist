"""Optional whole-set geometry after #1042. No individual row attribution."""

from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from io import BytesIO
import re

import pdfplumber
import pypdfium2 as pdfium

import fiscal_row_residue as old
from white_list_archive.parsers.multi_prefecture_tables import _clean, _iso_date


# Run 52464946956, attempt 1. Commit to the entire old result twice,
# first inside the offline worker and then including the verified receipts.
JOB = 162302560187
REVISION = "76521373995d90c7dee3ef12688ff96aefb998c5"
CORE = "368377f321c5686d8193cdb6d3bce34d15b994695599659b8151308828b1719c"
PROFILE = "18d603589d46bf998010e7dbbadbbc9aa4cecda318bd163ef8bcaae7ccb165ba"
REGISTRY = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
RULE = "section-complete-set-v4"
# Each of these maps was unchanged between #1038 and #1042.
SCOPE = {old.BAT: (27, 1013, 999), old.ASTI: (14, 521, 515), old.BRINDISI: (2, 830, 830)}
ELIGIBLE = ("repeated_section", "ambiguous_key", "incomplete_key")
grid = old.grid
_digest, _require = old._digest, old._require


def _token(raw):
    matches = list(grid.bat._STRICT_IDENTIFIER.finditer(raw))
    return matches[0][0] if len(matches) == 1 else None


def _day(key, record, field, raw):
    """Prove the literal including any approved non-calendar expiry. Never fill a blank."""
    if not raw:
        return False
    observed = record["observed_"+field+"_date"]
    variants = record["source_fields"].get(field+"_date_raw_variants", [])
    if observed:
        try:
            parsed = date.fromisoformat(observed)
            if parsed.isoformat() != observed:
                return False
        except ValueError:
            return False
    if key == old.ASTI:
        if observed:
            return not variants and _iso_date(raw) == observed
        return field == "expiry" and variants == [raw] and not _iso_date(raw)
    reader = grid.bat if key == old.BAT else grid.brindisi
    if variants != [raw]:
        return False
    if not observed:
        return raw in reader._REVIEWED_BAD_DATES
    match = reader._VALID_DATE.fullmatch(raw)
    return bool(match and tuple(map(int, match.groups())) == (parsed.day, parsed.month, parsed.year))


def _member(key, item):
    """The documentary values of one member come solely from its own physical row."""
    if key == old.ASTI:
        if item["source_status"] != "listed":
            return None
        row = tuple(item[name] for name, _, _ in grid.asti._LISTED_COLUMNS)
        return row, item["source_status"], row
    if not item["position"] or item["continuations"]:
        return None
    cells = tuple(item["base"])
    if key == old.BAT:
        if (grid.bat._is_admin(cells) or grid.bat._is_repeated_artifact(cells)
                or grid.bat._identifier_raw([cells]) != item["raw"]
                or grid.bat._date_fields(cells) != [item["first"], item["last"]]):
            return None
        note = cells[-1] if len(cells) >= 8 else ""
        text = " ".join(cells).casefold()
        renewal = "aggiornamento" in text or "aggiornament o" in text
        row = (*cells[:2], "", item["raw"], item["first"], item["last"], note)
    else:
        if len(cells) < 7 or cells[3:6] != (item["raw"], item["first"], item["last"]):
            return None
        row = cells[:7]
        renewal = any(word in row[6].casefold() for word in ("rinnovo", "aggiornamento"))
    return row, "renewal_update_in_progress" if renewal else "listed", cells


def _match(key, record, row, status):
    name, office, secondary, raw, start, end, note = row
    if not (name and office and _token(raw) and record["source_key"] == key
            and (name, office, secondary, raw, status, note) ==
            tuple(record[k] for k in ("name", "registered_office", "secondary_office",
                                      "identifier_field_raw", "source_status", "outcome_raw"))):
        return False
    a, b = record["observed_listing_date"], record["observed_expiry_date"]
    return bool((a or b) and (not a or not b or a <= b)
                and _day(key, record, "listing", start) and _day(key, record, "expiry", end))


def _plan(key, records, mapping, proposals, members):
    """Partition only complete, unambiguous families. Section, page and ordinal never decide ownership."""
    owners, evidence = defaultdict(list), defaultdict(list)
    for record in records:
        for code in grid.bat._strict_identifiers(record["identifier_field_raw"]):
            owners[code].append(record)
    for item in members:
        raw = item["identifier"] if key == old.ASTI else item["raw"]
        for code in grid.bat._strict_identifiers(raw):
            evidence[code].append(item)
    plans = {}
    for code, family in owners.items():
        by_id = {r["record_locator"]: r for r in family}
        _require(len(by_id) == len(family))
        if not all(mapping[loc]["precision"] == "page" and isinstance(proposals.get(loc), str)
                   and proposals[loc] in ELIGIBLE for loc in by_id):
            continue
        expected, physical = defaultdict(Counter), defaultdict(set)
        for item in evidence[code]:
            parts = _member(key, item)
            if not parts:
                break
            row, status, cells = parts
            matches = [loc for loc, record in by_id.items() if _match(key, record, row, status)]
            if len(matches) != 1:
                break
            loc, = matches
            entry = (item["page"], item["section"], item.get("activity", item["section"]), cells, row)
            expected[loc][entry] += 1
            if key != old.ASTI:
                physical[loc].add(item["position"])
        else:
            if expected.keys() != by_id.keys():
                continue
            for loc, record in by_id.items():
                sections = record["source_fields"]["sections"]
                activities = record["requested_activities"]
                pages = {f"p{e[0]}" for e in expected[loc]}
                count = expected[loc].total()
                if (len(set(sections)) != len(sections) or set(sections) != {e[1] for e in expected[loc]}
                        or len(set(activities)) != len(activities) or set(activities) != {e[2] for e in expected[loc]}
                        or pages != set(mapping[loc]["positions"]) or len(pages) != len(mapping[loc]["positions"])
                        or (key != old.ASTI and len(physical[loc]) != count)
                        or (proposals[loc] == "repeated_section" and count <= len(sections))):
                    break
            else:
                plans[code] = (dict(expected), dict(physical))
    return plans


def _columns(key, entry):
    cells, row = entry[-2:]
    if key != old.BAT:
        return [3, 4, 5]
    if any(cells.count(text) != 1 for text in row[3:6]):
        return None
    indexes = [cells.index(text) for text in row[3:6]]
    ids = [i for i, value in enumerate(cells) if grid.bat._strict_identifiers(value)]
    if not (ids == indexes[:1] and 2 <= indexes[0] < indexes[1] < indexes[2]):
        return None
    return indexes


def _field(key, entry, page, words, layer, boxes, address, *, distinguish):
    """Read back complete fixed cells. Nothing inferred from the representative of a group."""
    p, _, _, cells, row = entry
    indexes = _columns(key, entry)
    if indexes is None or len(boxes) != len(cells):
        return None
    check = list(range(len(cells))) if distinguish else indexes
    bounds = [boxes[i] for i in check]
    if (not all(bounds) or len({(b[1], b[3]) for b in bounds}) != 1
            or any(a[2] > b[0] for a, b in zip(bounds, bounds[1:]))):
        return None
    raw, start, end = row[3:6]
    code = _token(raw)
    regions = [boxes[i] for i in indexes]
    if key == old.ASTI:
        regions = [(max(a, box[0]), box[1], min(b, box[2]), box[3])
                   for (_, a, b), box in zip(grid.asti._LISTED_COLUMNS[3:6], regions, strict=True)]
    proof = old._aligned(page, p, words, [code, start, end], regions, physical=address)
    if not proof:
        return None
    glyphs = []
    for i in check:
        x0, y0, x1, y1 = boxes[i]
        if not (0 <= x0 < x1 <= page.width and 0 <= y0 < y1 <= page.height):
            return None
        chars = [c for c in page.chars if not c["text"].isspace() and c["x0"] < x1 and c["x1"] > x0
                 and c["top"] < y1 and c["bottom"] > y0]
        if any(c["x0"] < x0 or c["x1"] > x1 or c["top"] < y0 or c["bottom"] > y1 for c in chars):
            return None
        literal = layer.get_text_bounded(x0, page.height-y1, x1, page.height-y0, errors="strict")
        if _clean(literal) != cells[i] or bool(chars) != bool(cells[i]):
            return None
        if chars:
            trace = grid._literal(page, chars, cells[i], [])
            if not trace:
                return None
            glyphs.extend(trace)
    # Pin only the contiguous printed identifier. The dates and, when needed,
    # other cells are corroboration and never become a row or date assignment.
    match = old._token(page, words, code, regions[0], fiscal=True)
    if match:
        position = grid._box(page, f"p{p}", match[0])
        if position and glyphs:
            return proof._replace(position=position, glyphs=tuple(glyphs))


def _entries(key, page, layer):
    """Enumerate actual table rows without using a selected record ordinal."""
    p = page.page_number
    if key != old.ASTI:
        reader = grid.bat if key == old.BAT else grid.brindisi
        roman = [label for first, label in reader._EXPECTED_SECTION_MARKERS if first <= p][-1]
        section = activity = f"Sezione {reader._ROMAN_TO_NUMBER[roman]}"
    for t, table in enumerate(page.find_tables(), 1):
        if key == old.ASTI:
            info = grid.asti._section_info(table)
            if not info:
                continue
            section, activity = info
            header = grid.asti._header_bottom(table)
            left, top, right, _ = table.bbox
            title = _clean(layer.get_text_bounded(left, page.height-header, right, page.height-top, errors="strict"))
            if title.casefold().count(section.casefold()+" ") != 1 or activity not in title:
                continue
        for i, (actual, text) in enumerate(zip(table.rows, table.extract(), strict=True), 1):
            cells, boxes = tuple(map(_clean, text)), tuple(actual.cells)
            if key == old.ASTI:
                if (len(cells) != 7 or len(boxes) != 7 or not all(boxes[3:6])
                        or any(box[1] < header or not a <= (box[0]+box[2])/2 < b
                               for box, (_, a, b) in zip(boxes[3:6], grid.asti._LISTED_COLUMNS[3:6], strict=True))):
                    continue
            yield (p, section, activity, cells), boxes, f"p{p}:t{t}:r{i}"


def _collect(body, key, plans, pages):
    """Independently count printed occurrences, then read cells on the candidate pages only."""
    entries, counts = defaultdict(dict), Counter()
    seen, proof = defaultdict(Counter), defaultdict(list)
    for code, (family, _) in plans.items():
        for loc, expected in family.items():
            for entry, n in expected.items():
                p, section, activity, cells, row = entry
                match = (p, section, activity, cells)
                _require(match not in entries[p])
                entries[p][match] = (code, loc, entry)
                counts[p, code] += n
    veto = set()
    with (closing(pdfium.PdfDocument(body)) as document,
          pdfplumber.open(BytesIO(body), pages=sorted(entries)) as pdf):
        _require(len(document) == pages and [p.page_number for p in pdf.pages] == sorted(entries))
        selected = {p.page_number: p for p in pdf.pages}
        for p in range(1, pages+1):
            with closing(document[p-1]) as native, closing(native.get_textpage()) as layer:
                _require(0 <= layer.count_chars() <= 250000)
                text = layer.get_text_bounded(errors="strict").upper()
                _require(len(text) <= 500000)
                # A further occurrence anywhere, even outside the known tables, blocks the family.
                veto.update(code for code in plans if text.count(code) != counts[p, code])
                if key != old.ASTI:
                    reader = grid.bat if key == old.BAT else grid.brindisi
                    roman = dict(reader._EXPECTED_SECTION_MARKERS).get(p)
                    seen_markers = reader._SECTION_RE.findall(_clean(text))
                    if seen_markers != ([roman] if roman else []):
                        return {}
                if p not in selected:
                    continue
                page = selected[p]
                width, height = native.get_size()
                _require(not native.get_rotation() and not page.rotation and len(page.chars) <= 250000
                         and abs(page.width-width) <= .1 and abs(page.height-height) <= .1)
                words = old._words(page)
                for match, boxes, address in _entries(key, page, layer):
                    if match not in entries[p]:
                        continue
                    code, loc, entry = entries[p][match]
                    seen[loc][entry] += 1
                    if code in veto:
                        continue
                    field = _field(key, entry, page, words, layer, boxes, address,
                                   distinguish=len(plans[code][0]) > 1)
                    if field is None:
                        veto.add(code)
                    else:
                        proof[loc].append(field)
                page.close()
    candidates = {}
    for code, (family, addresses) in plans.items():
        if code in veto:
            continue
        if not all(seen[loc] == expected and len(proof[loc]) == expected.total()
                   and (key == old.ASTI or addresses[loc] == {a.physical_row for a in proof[loc]})
                   for loc, expected in family.items()):
            continue
        for loc in family:
            # Sort only after equality of the complete multisets. No pairing by order.
            candidates[loc] = sorted(proof[loc], key=lambda a: old._rectangle(a.position))
    return candidates


def _check(body, key, plans, mapping):
    if not plans:
        return {}
    pages = grid.SOURCES[key].pages
    structure = grid.inspect_structure(body, pages)
    _require(structure["pdfium_xref_valid"] and not structure["poppler_warnings"]
             and structure["pages_confirmed"] == pages)
    candidates = _collect(body, key, plans, pages)
    old._check_positions(mapping, candidates)
    # A previous geometry can identify a date on the same row without
    # crossing the new identifier rectangle. Also check the corroborating text.
    occupied = defaultdict(list)
    for item in mapping.values():
        for position in item["positions"]:
            if ":x" in position:
                p, *rect = old._rectangle(position)
                occupied[p].append(rect)
    for fields in candidates.values():
        for field in fields:
            for left, right, top, bottom in occupied[field.page]:
                _require(not any(x*1000 < right and (x+w)*1000 > left and top <= y*1000 <= bottom
                                 for _, x, y, w in field.glyphs))
    if not candidates:
        return {}
    accepted = grid.confirm_pdf(body, pages, candidates)
    _require(accepted <= candidates.keys())
    # A missing occurrence, even in another group sharing the identifier,
    # excludes every group in that family. No credit for a partial set.
    return {loc: candidates[loc] for family, _ in plans.values() if family.keys() <= accepted for loc in family}


def measure(body, key, records, mapping, proposals, members):
    """Return one opaque commitment and a count to the offline controller, never positions."""
    n, physical, unique = SCOPE[key]
    previous = old.RESIDUE[key][1]
    pending = {loc for loc, item in mapping.items() if item["precision"] == "page"}
    _require(_digest(mapping) == previous and len(pending) == n and pending == proposals.keys()
             and {r["record_locator"] for r in records} == mapping.keys() and len(records) == len(mapping)
             and len(members) == physical and sum(len(r["source_fields"]["sections"]) for r in records) == unique)
    plans = _plan(key, records, mapping, proposals, members)
    fields = _check(body, key, plans, mapping)
    updated = dict(mapping)
    for loc, anchors in fields.items():
        _require(loc in pending and proposals[loc] in ELIGIBLE)
        updated[loc] = dict(mapping[loc], rule=RULE, precision="geometry", positions=[a.position for a in anchors])
    _require(_digest(mapping) == previous and {loc for loc in mapping if updated[loc] != mapping[loc]} == fields.keys())
    # Two bits per reason convey only set membership to the offline controller.
    # They never appear in the report. 1 = at least one confirmed, 2 = at least one held.
    membership = []
    for reason in ELIGIBLE:
        group = {loc for loc, cause in proposals.items() if cause == reason}
        membership.append(int(bool(group & fields.keys())) + 2*int(bool(group - fields.keys())))
    return dict(added=len(fields), mapping_sha256=_digest(updated), membership=membership)


def _small_difference(count, partition):
    """Compare only proven supersets and subsets, never unrelated numerical totals."""
    # Form the smallest union containing our set and the largest union
    # contained in it. Numerical proximity alone is not proof of inclusion.
    above = sum(size for size, present, _ in partition if present)
    below = sum(size for size, _, complete in partition if complete)
    _require(0 <= below <= count <= above)
    return 0 < above-count < 10 or 0 < count-below < 10


def finish(reports, validate, *, originals=None):
    """Bind the unmodified #1042 output before releasing even one additional count."""
    core, checks = {}, {}
    for key, report in reports.items():
        extension = report.get("extension", {})
        if "sections" not in extension:
            core[key] = report
            continue
        checks[key] = extension["sections"]
        core[key] = dict(report, extension={k: v for k, v in extension.items() if k != "sections"})
    baseline = old.finish(core, validate)
    _require(_digest(baseline) == CORE and checks.keys() == SCOPE.keys())
    if originals is not None:
        _require(_digest(dict(baseline, originals=originals, registry=REGISTRY)) == PROFILE)
    changes, maps, eligible = 0, {}, Counter()
    membership, series = Counter(), []
    for key, (n, _, _) in SCOPE.items():
        result = checks[key]
        _require(result.keys() == {"added", "mapping_sha256", "membership"})
        count, digest, bits = result["added"], result["mapping_sha256"], result["membership"]
        prior = baseline["series"][key]
        held = core[key]["extension"]["held"]
        allowed = sum(held.get(reason, 0) for reason in ELIGIBLE)
        _require(isinstance(bits, list) and len(bits) == len(ELIGIBLE))
        minimum = maximum = 0
        for reason, flag in zip(ELIGIBLE, bits, strict=True):
            amount = held.get(reason, 0)
            _require(type(flag) is int and 0 <= flag <= 3 and bool(amount) == bool(flag)
                     and (flag != 3 or amount >= 2))
            eligible[reason] += amount
            membership[reason] |= flag
            minimum += amount if flag == 1 else int(flag == 3)
            maximum += amount if flag == 1 else amount-1 if flag == 3 else 0
        _require(type(count) is int and minimum <= count <= maximum)
        series.append((n, count > 0, count == n))
        _require(0 <= count <= allowed <= n and n == prior["remaining_pages"]
                 and isinstance(digest, str) and re.fullmatch("[a-f0-9]{64}", digest)
                 and (count == 0) == (prior["mapping_sha256"] == digest))
        changes += count
        maps[key] = digest
    _require(len(set(maps.values())) == len(maps))
    summary = baseline["summary"]
    geo, remaining = summary["geometry"]+changes, summary["remaining_pages"]-changes
    _require(geo + remaining + summary["rows"] == 13274)
    published = baseline["residue"]["held"]
    causes = [(published[k], bool(membership[k] & 1), membership[k] == 1 and eligible[k] == published[k])
              for k in ELIGIBLE]
    advanced = bool(changes)
    if advanced and (changes < 10 or 0 < eligible.total()-changes < 10
                     or _small_difference(changes, causes) or _small_difference(changes, series)):
        changes = geo = remaining = None
    return dict(baseline, sections=dict(
        previous_job=JOB, previous_revision=REVISION, previous_result_sha256=PROFILE, rule=RULE,
        reviewed=43, carried=4, unchanged_veto=80, advanced=advanced, added=changes,
        geometry=geo, remaining_pages=remaining,
        measurement_sha256=_digest([PROFILE, RULE, maps]),
    ))
