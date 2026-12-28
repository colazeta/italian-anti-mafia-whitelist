"""Private replay of six already selected PDF grids. No SQL or release."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import re
import tempfile

from white_list_archive.publishing.companies import valid_number

import depth_reggio as source
from white_list_archive.publishing import documentary_depth as depth, presences
from white_list_archive.semantic.fiscal_audit import LABEL, NUMBER, PERSONAL, TOKEN, measure, valid_cf
from white_list_archive.semantic.fiscal_pairs import compact, inside
from white_list_archive.storage.private_observations import save_snapshot

# Job 161698447137. Per authority: pages, selected positions, additional
# occurrences, primary headers, complete grid and ordered physical links.
PINS = {
    "livorno": (8, 155, 0, 1,
        "5e30aa99c3cd88d91121fe59abb551f620d3b26113823a97455639234ee8f9b7",
        "1f7faaff1a991cfbe79720c584b56693099c748ed76e0c06eb330f4d03c7f57b"),
    "pavia": (39, 219, 0, 1,
        "52ceb08d21803b58b128c8435e44b32acc4089679dcb835a64e44717feec6a8a",
        "0a87fcc5e1e65e6920f8e0095c7d2e2dd9d7d5b700f70e2e8935e5797eb62f95"),
    "nuoro": (84, 285, 632, 6,
        "ed766bcd283d98cc6f9c446ae3c9accd6d060558e2ba80f3909b900116e568e5",
        "8a4e0a475c16da2ee639905857638cf9435e90ad809410a0eb3f2b6103443452"),
    "massa-carrara": (5, 130, 0, 1,
        "c446263188bc9f3c58ff9c8af318b64304357e6ae8ceb1b8c27ed0c67b6ba5e8",
        "a2ea689e3386bb275123ed7a1b37c754b87644ae704db55d5b701f4d80ccdeef"),
    "rimini": (8, 426, 0, 8,
        "e2a5df82fc5eaa42b965e55a4a85e5e9e596eb46257d125ecc09cb1f13ec388d",
        "b711cffab558bff95cdd6e5b56842dbd29dbfcc502322dd1bc54616ea1753dcd"),
    "treviso": (4, 57, 1, 4,
        "d42f1218f89ae09f929ba37b5d6da4d59dbf71feef5742808e730f77d13b1842",
        "e9bb864515443e0e486c9074d0608b571185b24dd7e0b2eded69a5a6402bd4f3"),
}


def scope(area, series):
    key = area + "-observed-20261221"
    exact = depth.pdf_source(key)
    matches = [r for r in series if r["source_key"] == key]
    if matches != [exact] or exact["presences"] != PINS[area][1]:
        raise ValueError("Selected edition changed")
    return exact


def scheme(text):
    label = re.sub(r"[^A-Z0-9]", "", compact(text))
    cf = r"(?:CF|CODFISC(?:ALE)?|CODICEFISC(?:ALE)?)"
    vat = r"(?:PI|PIVA|PARTITAIVA|PARTIVA)"
    if re.fullmatch(cf, label):
        return "cf"
    if re.fullmatch(vat, label):
        return "vat"
    if re.fullmatch(rf"(?:{cf}(?:E|O)?{vat}|{vat}(?:E|O)?{cf})", label):
        return "mixed"


def columns(meta, pages, expected, *, area=None):
    width, anchor, day, *extra = meta["layout"]
    name = extra[0] if extra else 0
    headers = {}
    for p, page in enumerate(pages):
        for r, row in enumerate(page[0] if page else []):
            if len(row) == width and any(t in compact(row[day]) for t in ("DATA", "SCADENZA", "DECORRENZA")):
                headers[p, r] = tuple((i, scheme(v)) for i, v in enumerate(row) if scheme(v))
    source.require(len(headers) == expected and len(set(headers.values())) == 1)
    layout = next(iter(headers.values()))
    # OBSERVATIONS.layout[1] is the secondary selection field. Only for
    # these two already fingerprinted PDFs does it double as the fiscal column.
    fiscal_anchor = {"livorno": (4, 0, 3, 1, 2), "massa-carrara": (7, 1, 4)}
    indexes = {i for i, _ in layout}
    source.require(not ({name, day, *extra} & indexes))
    if area in fiscal_anchor:
        source.require(tuple(meta["layout"]) == fiscal_anchor[area] and indexes == {anchor})
    else:
        source.require(anchor not in indexes)
    source.require(len(layout) <= 1 or sorted(s for _, s in layout) == ["cf", "vat"])
    return headers, layout


def checked_grid(area, meta, pages, accepted):
    n, count, repeats, expected, grid, ledger = PINS[area]
    context = dict(authority=area, source=meta, pages=pages, reader="pdfplumber-0.11.9", receipt=None)
    source.require(len(pages) == n and source._hash(source.encoded(context)) == grid)
    links = source.partition(meta, pages, accepted)
    source.require(len(links) == count + repeats == len({(p, r) for p, r, _ in links})
                   and len({token for _, _, token in links}) == count
                   and source._hash(source.encoded(dict(source=grid, links=links))) == ledger)
    return links, columns(meta, pages, expected, area=area)


def character_readback(page, box):
    """Second extraction by character centres, bounded to this exact cell."""
    import pymupdf
    rect = pymupdf.Rect(box) * page.derotation_matrix
    glyphs = []
    for block in page.get_text("rawdict", clip=rect + (-2, -2, 2, 2))["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for char in span["chars"]:
                    left, top, right, bottom = char["bbox"]
                    if rect.contains(pymupdf.Point((left+right)/2, (top+bottom)/2)):
                        glyphs.append((top, left, char["c"]))
    return compact("".join(item[2] for item in sorted(glyphs)))


def read(path, meta):
    """Same PDF, same physical cells, two independent text extractions."""
    import pdfplumber
    import pymupdf
    pages, views, glyphs = [], {}, {}
    width = meta["layout"][0]
    with pdfplumber.open(path) as pdf, pymupdf.open(path) as doc:
        source.require(len(doc) == len(pdf.pages))
        for p, page in enumerate(pdf.pages):
            other = doc[p]
            source.require(abs(page.width - other.rect.width) < 1 and abs(page.height - other.rect.height) < 1)
            words = other.get_text("words")
            if other.rotation:
                words = [(*tuple(pymupdf.Rect(w[:4]) * other.rotation_matrix), *w[4:]) for w in words]
            tables = page.find_tables()
            pages.append([t.extract() for t in tables])
            if tables:
                for r, grid in enumerate(tables[0].rows):
                    if len(grid.cells) == width:
                        views[p, r] = [inside(box, words) for box in grid.cells]
                        # Never let a word straddling a boundary move an ID
                        # across cells. Retain the original word result too.
                        for i, box in enumerate(grid.cells):
                            if box and views[p, r][i] != compact(pages[p][0][r][i]):
                                glyphs.setdefault((p, r), {})[str(i)] = character_readback(other, box)
            page.close()
    return pages, views, glyphs


def tokens_of(raw):
    return [v for v in TOKEN.findall((raw or "").upper()) if NUMBER.fullmatch(v) or PERSONAL.fullmatch(v)]


def aligned(item, i, value):
    if item["second"][i] == value:
        return True
    second = item["second"][i] or ""
    if (NUMBER.fullmatch(second) or PERSONAL.fullmatch(second)) and second != value:
        return False
    return item.get("glyphs", {}).get(str(i)) == value


def project(occurrences, layout):
    """Retain malformed/uncertain cells, withhold only the disputed field."""
    projected = dict(identifiers=[], identifier_field_raw="", verified_fiscal_columns=[])
    flags = set()
    parts = []
    for i, kind in layout:
        readings = [item["cells"][i] or "" for item in occurrences]
        values = {compact(v) for v in readings}
        if len(values) != 1:
            flags.add("repeat_disagreement")
            continue
        value, = values
        if not value:
            flags.add("empty_cell")
        if any(not aligned(item, i, value) for item in occurrences):
            flags.add("reader_disagreement")
            continue
        if any(item["second"][i] != value for item in occurrences):
            flags.add("character_agreement")
        if not value:
            continue
        raw = readings[0]
        parts.append(raw)
        if NUMBER.fullmatch(value) or PERSONAL.fullmatch(value):
            projected["identifiers"].append(value)
            if kind != "mixed" and NUMBER.fullmatch(value):
                projected["verified_fiscal_columns"].append([kind, value])
        else:
            tokens = tokens_of(raw)
            label = LABEL.fullmatch(raw.strip().upper())
            if not tokens and label and valid_number(label[2]):
                tokens = [label[2]]
                flags.add("intact_label")
            projected["identifiers"].extend(tokens)
            flags.add("multiple_tokens" if len(tokens) > 1 else "single_with_text" if tokens else "malformed")
            if not tokens and value.isascii() and value.isdigit():
                flags.add("wrong_numeric_length")
    projected["identifier_field_raw"] = " / ".join(parts)
    projected["identifiers"] = list(dict.fromkeys(projected["identifiers"]))
    if not layout:
        flags.add("no_recognised_column")
    if any((tokens_of(v) or NUMBER.fullmatch(compact(v)) or PERSONAL.fullmatch(compact(v)))
           for item in occurrences for i, v in enumerate(item["cells"]) if i not in dict(layout)):
        flags.add("candidate_elsewhere")
    return projected, sorted(flags)


def profile(records, layout):
    """Fixed categories and bounded lengths only. Each row has one outcome."""
    outcomes, lengths, checks = Counter(), Counter(), Counter()
    for row in records:
        occurrences = row["occurrences"]
        flags = set(row["review"])
        for i, _ in layout:
            versions = {compact(item["cells"][i]) for item in occurrences}
            if len(versions) > 1:
                lengths["discordant"] += 1
                continue
            value, = versions
            kind = "digits" if value.isascii() and value.isdigit() else "text"
            size = str(len(value)) if len(value) <= 32 else "over_32"
            lengths[kind + "_" + size if value else "empty"] += 1
        passed = 0
        for token in row["identifiers"]:
            numeric = bool(NUMBER.fullmatch(token))
            good = valid_number(token) if numeric else valid_cf(token)
            checks[("number" if numeric else "alpha") + ("_valid" if good else "_invalid")] += 1
            passed += good
        if "repeat_disagreement" in flags:
            reason = "repeated_cell_conflict"
        elif "reader_disagreement" in flags:
            reason = "reader_conflict"
        elif not row["identifiers"]:
            reason = "missing" if "empty_cell" in flags else "format"
        elif passed < len(row["identifiers"]):
            reason = "partly_valid" if passed else "failed_formal_check"
        elif passed > 1:
            reason = "valid_multiple"
        else:
            reason = "valid_with_text" if "single_with_text" in flags else "valid_single"
        outcomes[reason] += 1
    return dict(outcomes=dict(outcomes), cell_lengths=dict(lengths), tokens=dict(checks))


def compare_partitions(rows, outside):
    """Match only by observed valid tokens and exact normalised names, never by row order."""
    names, codes = defaultdict(set), defaultdict(set)
    outcomes = Counter()
    for r in rows:
        key = " ".join((r.get("name") or "").casefold().split())
        if key:
            names[key].add(r["record_locator"])
        for v in r["identifiers"]:
            if (valid_number(v) if NUMBER.fullmatch(v) else valid_cf(v)):
                codes[v].add(r["record_locator"])
    duplicates = [locs for locs in codes.values() if len(locs) > 1]
    outcomes["selected_repeated_codes"] = len(duplicates)
    outcomes["selected_affected_rows"] = len(set().union(*duplicates))
    outcomes["selected_repeated_codes_same_name"] = sum(
        any(group <= hits for hits in names.values()) for group in duplicates)
    for record in outside:
        label = " ".join((record["name"] or "").casefold().split())
        by_name = names.get(label, set())
        by_code = set().union(*(codes.get(t, set()) for t in record["identifiers"]))
        if by_name and by_name == by_code and len(by_name) == 1 and len(record["identifiers"]) == 1:
            result = "one_agreement"
        elif by_name or by_code:
            result = "review"
        else:
            result = "no_hit"
        record["selected_review"] = dict(by_name=sorted(by_name), by_code=sorted(by_code), outcome=result)
        outcomes["outside_" + result] += 1
    return dict(outcomes)


def extract(area, path, selected):
    meta = source.OBSERVATIONS[area]
    pages, views, glyphs = read(path, meta)
    evidence, ordered = {}, {}
    accepted = list(source.pdf_rows(path, *meta["layout"], coordinates=True,
                                    evidence=evidence, ordered=ordered))
    links, (headers, layout) = checked_grid(area, meta, pages, accepted)
    if area in ("livorno", "massa-carrara"):
        # In addition to the complete, signed-off grid digest and position,
        # require the same header in a second independent reading.
        for p, r in headers:
            for i, kind in layout:
                source.require(kind == scheme(views[p, r][i])
                               or kind == scheme(glyphs.get((p, r), {}).get(str(i))))
    grouped = defaultdict(list)
    for p, r, token in links:
        source.require((p, r) not in headers and evidence[p, r][1])
        grouped[token].append(dict(page=p+1, table=1, row=r+1, cells=pages[p][0][r],
                                   second=views[p, r], glyphs=glyphs.get((p, r), {}),
                                   name_agrees=evidence[p, r][0] or ordered.get((p, r), False)))
    name = meta["layout"][3] if len(meta["layout"]) > 3 else 0
    report, records = Counter(), []
    for ordinal, occurrences in enumerate(grouped.values(), 1):
        row, flags = project(occurrences, layout)
        if not all(item["name_agrees"] for item in occurrences):
            flags.append("name_review")
        report.update(flags)
        row.update({k: selected[k] for k in ("source_key", "population_scope", "register_key",
                                           "authority_key", "reference_date")})
        row.update(record_locator=f"{selected['source_key']}/{selected['reference_date']}/{ordinal}",
                   name=occurrences[0]["cells"][name], occurrences=occurrences,
                   review=flags)
        records.append(row)
    trace = [dict(page=p+1, row=r+1, cells=pages[p][0][r], second=views[p, r],
                  glyphs=glyphs.get((p, r), {})) for p, r in headers]
    summary = dict(physical=len(links), flags=dict(report), headers=len(headers), profile=profile(records, layout),
                   columns=[[i+1, kind] for i, kind in layout])
    residual = []
    if area == "rimini":
        # The 47 marks are outside the selected cohort. Do not mix their
        # fiscal audit with the 426 dated observations or infer an event.
        source.require(layout == ((2, "mixed"),))
        used = {(p, r) for p, r, _ in links}
        for p, page in enumerate(pages):
            for r, cells in enumerate(page[0]):
                if ((p, r) in headers or (p, r) in used or not compact(cells[0])
                        or compact(cells[3]) or compact(cells[4])):
                    continue
                view = views[p, r]
                item = dict(page=p+1, table=1, row=r+1, cells=cells, second=view, glyphs=glyphs.get((p, r), {}))
                audit, flags = project([item], layout)
                audit.update(name=cells[0], occurrences=[item], review=flags,
                             mark_agrees=bool(compact(cells[5])) and compact(cells[5]) == view[5])
                residual.append(audit)
        summary.update(outside_selection=measure(residual), outside_profile=profile(residual, layout),
                       outside_update_marks=sum(r["mark_agrees"] for r in residual))
    summary["overlap"] = compare_partitions(records, residual)
    return records, trace, summary, residual


def replay(store, area, series):
    selected = scope(area, series)
    meta = source.OBSERVATIONS[area]
    raw = store.read_digest_verified(selected["sha256"])
    source.require(len(raw) == meta["byte_size"] and source._hash(raw) == selected["sha256"])
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / meta["file"]
        path.write_bytes(raw)
        records, headers, report, residual = extract(area, path, selected)
    source.require(len(records) == len({r["record_locator"] for r in records}) == selected["presences"])
    digest = save_snapshot(store, dict(schema_version=1, reader="documentary-fiscal-v3",
                                        selected=selected, grid=PINS[area][4], links=PINS[area][5],
                                        records=records, headers=headers, columns=report["columns"],
                                        outside_selection=residual,
                                        publication_approved=False))
    return records, dict(report, combined=measure(records), verified_sha256=digest)
