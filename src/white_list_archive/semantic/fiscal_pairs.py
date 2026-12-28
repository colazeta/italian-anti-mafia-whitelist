"""Private, row-bound fiscal evidence for candidate comparisons, never entity merges."""
from collections import Counter
import io
import re
import unicodedata

from white_list_archive.parsers.successor_candidates import valid_number
from white_list_archive.semantic.fiscal_audit import valid_cf, TOKEN


def compact(text):
    return "".join(unicodedata.normalize("NFC", text or "").upper().split())


def check(value, scheme):
    """No padding, repairs, or reassignment of an invalid field to the other scheme."""
    if not value:
        return "missing"
    if not value.isascii():
        return "format"
    if re.fullmatch("[0-9]{11}", value):
        return "pass" if valid_number(value) else "check"
    if scheme == "cf" and re.fullmatch("[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]", value):
        return "pass" if valid_cf(value) else "check"
    return "format"


def read_fields(cells, typed):
    """Keep labelled values separate even when equal. Mixed cells remain untyped."""
    if typed:
        cf, vat = (compact(v) for v in cells)
        fields = {"cf": cf, "vat": vat}
    else:
        raw, = cells
        # A combined label does not determine the scheme of a numeric value.
        # Only compare an intact, explicit 16+11 token set as a set.
        values = TOKEN.findall(raw.upper())
        remainder = TOKEN.sub(" ", raw.upper())
        remainder = re.sub(r"(?<!\w)(?:C\.?\s*F|P\.?\s*I(?:VA)?|PARTITA\s+IVA|CODICE\s+FISCALE)\.?(?!\w)", " ", remainder)
        if len(values) != 2 or sorted(map(len, values)) != [11, 16] or re.search(r"\w", remainder):
            return {}, {}, "untyped"
        fields = {"mixed_" + str(len(v)): v for v in values}
    checks = {k: check(v, "cf" if k in ("cf", "mixed_16") else "vat")
              for k, v in fields.items()}
    codes = {v for v in fields.values() if v}
    if not codes:
        state = "empty"
    elif set(checks.values()) - {"pass", "missing"}:
        state = "partial" if "pass" in checks.values() else "invalid"
    elif not typed:
        state = "mixed_pair"
    elif len(codes) == 2:
        state = "dual"
    else:
        state = "equal" if all(fields.values()) else "single"
    return fields, checks, state


def headings(cells):
    labels = [re.sub("[^A-Z]", "", compact(v)) for v in cells]
    cf = [i for i, v in enumerate(labels) if v in {"CF", "CODFISCALE", "CODICEFISCALE"}]
    vat = [i for i, v in enumerate(labels) if v in {"PI", "PIVA", "PARTITAIVA", "PARTIVA"}]
    return (cf, vat)


def inside(box, words):
    if not box:
        return None
    x0, y0, x1, y1 = box
    return compact("".join(w[4] for w in words
                           if x0 <= (w[0]+w[2])/2 < x1 and y0 <= (w[1]+w[3])/2 < y1))


def recheck(data, source, rows, suspended):
    """Verify every physical locator with pdfplumber tables and independent MuPDF words."""
    import fitz
    import pdfplumber

    width, indices = {"palermo-applicants": (18, (1, 5, 6)),
                      "lucca-listed": (6, (0, 2)), "lucca-applicants": (5, (0, 2))}[source]
    typed = width == 18
    expected = {tuple(r["source_fields"]["physical_position"]): r for r in rows}
    pending = {tuple(loc) for loc, _ in suspended}
    if len(expected) != len(rows) or len(pending) != len(suspended) or pending & expected.keys():
        raise ValueError("Nonunique physical references")
    results, refused, totals = {}, {}, Counter()
    printed, in_grid = Counter(), Counter()
    header_edges = []
    with pdfplumber.open(io.BytesIO(data)) as pdf, fitz.open(stream=data, filetype="pdf") as doc:
        if not 0 < len(pdf.pages) == len(doc) <= 200:
            raise ValueError("Inconsistent PDF")
        totals["pages"] = len(doc)
        for p, page in enumerate(pdf.pages, 1):
            second = doc[p-1]
            if second.rotation or abs(second.rect.width-page.width) > 1 or abs(second.rect.height-page.height) > 1:
                raise ValueError("Unverified geometry")
            words = second.get_text("words", sort=True)
            ordinals = []
            for t, table in enumerate(page.find_tables(), 1):
                for i, (row, boxes) in enumerate(zip(table.extract(), table.rows, strict=True), 1):
                    if len(row) != width:
                        totals["other_width"] += 1
                        continue
                    loc = (p, t, i)
                    totals["grid_rows"] += 1
                    cells = [" ".join((c or "").split()) for c in row]
                    if typed and boxes.cells[0]:
                        ordinals.append(boxes.cells[0])
                        if cells[0].isdigit():
                            in_grid[int(cells[0])] += 1
                    edges = [x for j in indices for x in (boxes.cells[j] or ())[::2]]
                    checked = [inside(boxes.cells[j], words) == compact(cells[j]) for j in indices]
                    if typed:
                        cf, vat = headings(cells)
                        totals["cf_headings"] += int(cf == [5])
                        totals["vat_headings"] += int(vat == [6])
                        if cf == [5] and vat == [6] and all(checked[1:]):
                            header_edges.append(edges)
                    if loc not in expected and loc not in pending:
                        totals["outside_receipt"] += 1
                        continue
                    name, *values = [cells[j] for j in indices]
                    note = dict(position=list(loc), name_ok=checked[0], fields_ok=all(checked[1:]),
                                edges=edges, cells=values)
                    if loc in pending:
                        note.update(name=name, ordinal=bool(cells[0].isdigit()),
                                    header=typed and headings(cells) == ([5], [6]))
                        refused[loc] = note
                    else:
                        receipt = expected[loc]
                        if (name != receipt["name"] or values != receipt["source_fields"]["fiscal_cells"]):
                            raise ValueError("Receipt and original grid disagree")
                        results[receipt["record_locator"]] = note
            if ordinals:
                # A cross-check only. Never infer events or restore skipped rows from numbering.
                left, _, right, _ = min(ordinals, key=lambda box: box[2]-box[0])
                printed.update(int(w[4]) for w in words if left <= (w[0]+w[2])/2 < right
                               and re.fullmatch("[0-9]{1,4}", w[4]))
            page.close()
    if len(results) != len(rows) or set(refused) != pending:
        raise ValueError("Incomplete physical verification")
    totals.update(headers=len(header_edges), ordinal_words=printed.total(),
                  grid_ordinals=in_grid.total(), outside_grid=(printed-in_grid).total(),
                  missing_in_second=(in_grid-printed).total(), repeated_ordinals=printed.total()-len(printed))
    for note in [*results.values(), *refused.values()]:
        edges = note.pop("edges")
        bound = typed and len(edges) == 6 and len(header_edges) == 1 and len(header_edges[0]) == 6 and all(
            abs(a-b) <= 2 for a, b in zip(edges, header_edges[0], strict=True))
        note["bound"] = bound
        note["confirmed"] = note["name_ok"] and note["fields_ok"] and (bound or not typed)
        totals.update(name_ok=note["name_ok"], fields_ok=note["fields_ok"], bound=bound)
        if typed and not bound:
            note.update(values={}, checks={}, shape="unbound")
        else:
            values, checks, shape = read_fields(note["cells"], typed)
            note.update(values=values, checks=checks, shape=shape)
    for note in refused.values():
        category = "header" if note["header"] else note["shape"]
        totals["suspended_" + category] += 1
        totals["suspended_numbered"] += int(note["ordinal"])
    return results, list(refused.values()), totals
