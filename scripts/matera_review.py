"""Private replay of two Matera workbooks against the July selection. No event inference."""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urljoin
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
import palermo_national as national
import reconcile_successors as prior
from white_list_archive.semantic.fiscal_pairs import check, compact

# Immutable capture IDs, sizes and digests from 7e1e6567, with separate October and
# December clocks. Read the underlying catalogue and originals again at execution.
PAGE = "https://prefettura.interno.gov.it/it/prefetture/matera/evidenza/white-list"
FILES = "https://prefettura.interno.gov.it/sites/default/files/54/2026-10/"
PINS = {
    "page": (PAGE, "d93222f0-7b16-4a1e-9308-922025ddad7a", 117356,
             "78c94ff2f685cb3fce7092c61bec41039cbc9843cc905d7c141dc6d2f61bd05b"),
    "listed": (FILES+"elenchi-imprese-iscritte-settembre-2026-1.xlsx",
               "6253b778-2fe8-40b6-b233-b30833e8a9bb", 36857,
               "466a6c87f281dd8f98935dcd563c7085ac14793bc62ac5b037590f7f782fec70"),
    "applicant": (FILES+"elenco-imprese-in-aggiornamento-wl.xlsx",
                  "46f19350-547f-4fae-ac54-5823cd70396e", 17844,
                  "d9eaa4e4a46d479bad8a04346a092a89b0208b12773e58095226cfc0d54649fb"),
}
BASE = {"listed": "4a2a3fad0711f9d3c159d78c93210983b9f1699c2810d8154b60d8fc5d958d3f",
        "applicant": "e4dae926800d1c513e1274b8ae45267337987eaa5b62b1581cbbcc56f6da898c"}
STATUSES = {"iscritta": "listed", "inaggiornamento": "update", "richiedenteiscrizione": "request"}
PRIOR = {"listed": "listed", "pending": "request", "renewal_update_in_progress": "update"}


def original(store, pin):
    url, uid, size, digest = pin
    state = dict(source_key="matera-robot-discovery", capture_id=uid, sha256=digest, byte_size=size)
    manifest, _, raw = prior.queue._verified_capture(store, dict(url=url, state=state))
    if len(raw) != size or sha256(raw).hexdigest() != digest:
        raise ValueError("Archived source drift")
    return raw, dict(state, url=url, captured_at=manifest["captured_at"])


class Labels(HTMLParser):
    def __init__(self):
        super().__init__()
        self.role = None
        self.links = defaultdict(list)

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            href = urljoin(PAGE, dict(attrs).get("href") or "")
            self.role = next((k for k in BASE if PINS[k][0] == href), None)
            if self.role:
                self.links[self.role].append(dict(attrs).get("title") or "")

    def handle_endtag(self, tag):
        if tag == "a":
            self.role = None

    def handle_data(self, text):
        if self.role:
            self.links[self.role].append(text)


def signals(labels):
    words = " ".join(labels).casefold()
    months = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
    dates = set()
    for d, m, y in re.findall(r"\b(\d{1,2})[ ./-]+(\d{1,2}|[a-z]+)[ ./-]+(20\d\d)\b", words):
        if m not in months and not m.isdigit():
            continue
        try:
            dates.add(datetime(int(y), months.index(m)+1 if m in months else int(m), int(d)).date().isoformat())
        except ValueError:
            pass
    return dict(linked=bool(labels), label_dates=sorted(dates),
                terms=[s for s in ("iscritt", "richiedent", "istanze", "aggiornamento", "rinnovo") if s in words])


def normal(text):
    return re.sub("[^a-z]", "", text.casefold())


def xml_sheets(raw):
    """Read by actual cell references. Do not shift values over blank cells or evaluate formulas."""
    with ZipFile(io.BytesIO(raw)) as z:
        if len(z.infolist()) > 500 or sum(f.file_size for f in z.infolist()) > 40_000_000:
            raise ValueError("Workbook bound")
        rel = {r.attrib["Id"]: r.attrib["Target"] for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = ["".join(el.text or "" for el in item.iterfind(".//{*}t"))
                      for item in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        for num, sheet in enumerate(ET.fromstring(z.read("xl/workbook.xml")).find("{*}sheets"), 1):
            rid, = [v for k, v in sheet.attrib.items() if k.endswith("}id")]
            target = rel[rid]
            path = target[1:] if target.startswith("/") else "xl/" + target
            grid = {}
            for cell in ET.fromstring(z.read(path)).iterfind(".//{*}sheetData/{*}row/{*}c"):
                addr = cell.attrib["r"]
                if addr in grid:
                    raise ValueError("Duplicate physical cell")
                kind = cell.get("t")
                value = cell.findtext("{*}v") or ""
                formula = cell.findtext("{*}f")
                if formula is not None:
                    literal = re.fullmatch(r'"([^"]*)"', formula)
                    value = literal[1] if literal else ""
                elif kind == "s":
                    value = shared[int(value)]
                elif kind == "inlineStr":
                    value = "".join(el.text or "" for el in cell.iterfind(".//{*}t"))
                grid[addr] = prior.reader._clean(value)
            yield num, grid


def inspect(raw, role, cfg, *, held=None):
    """Join physical cells to the existing parser's exact sheet and row, including status."""
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "original.xlsx"
        path.write_bytes(raw)
        parsed = prior.reader.parse(path, dict(cfg, reference_date="", sha256=sha256(raw).hexdigest()))
    grids = dict(xml_sheets(raw))
    book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, keep_links=False, data_only=False)
    found, measured, sheets = {}, Counter(), []
    try:
        for idx, sheet in enumerate(book.worksheets, 1):
            layout = None
            sheets.append(dict(sheet=idx, rows=sheet.max_row, columns=sheet.max_column,
                               visible=sheet.sheet_state == 'visible',
                               date_hints=re.findall(r"20\d{6}", sheet.title)))
            if sheet.sheet_state != 'visible':
                continue
            for n, line in enumerate(sheet.iter_rows(max_col=16), 1):
                values = [prior.reader.literal(c) for c in line]
                tags = [normal(v) for v in values]
                if set(tags) & {"codicefiscale", "ragionesociale", "prefetturacompetente"}:
                    layout = prior.reader.matera_layout(tags)
                    status = [j for j, v in enumerate(tags) if v in {"statoiscrizione","stato","statoistanza"}]
                    if layout:
                        scheme = "cf" if tags[layout[1]] in {"codicefiscale","cf"} else "mixed"
                        columns = list(layout) + status
                        head = [openpyxl.utils.get_column_letter(i+1) for i in columns]
                        if any(grids[idx][c+str(n)] != values[j] for j,c in zip(columns,head)):
                            raise ValueError("Header drift")
                    continue
                if not layout or tags[layout[0]] not in {"mt","matera","prefetturadimatera"}:
                    if any(values):
                        measured["other_nonempty_rows"] += 1
                    continue
                if any(grids[idx].get(c+str(n),"") != values[j] for j,c in zip(columns,head)):
                    raise ValueError("Row or column drift")
                state = STATUSES.get(tags[status[0]], "unknown") if len(status)==1 else "unknown"
                found[idx,n] = dict(status=state, scheme=scheme, columns=head, name=values[layout[2]],
                                    fiscal=values[layout[1]], row=n, sheet=idx)
                if held is not None:
                    # Only literal text and whole numbers verified at the same
                    # address by both readers. Never evaluate spreadsheet code.
                    literal_cells = {}
                    for j, cell in enumerate(line):
                        column = openpyxl.utils.get_column_letter(j+1)
                        text = str(cell.value) if cell.data_type == "n" and type(cell.value) is int else values[j]
                        if text and grids[idx].get(column+str(n)) == text:
                            literal_cells[column] = text
                    found[idx,n]["literal_cells"] = literal_cells
                measured["source_" + state] += 1
    finally:
        book.close()
    for r in parsed.records:
        fields = r["source_fields"]
        facts = found.pop(tuple(fields["physical_position"]))
        if (facts["name"] != r["name"] or [facts["fiscal"]] != fields["fiscal_cells"]
                or check(compact(facts["fiscal"]),"cf") != "pass"):
            raise ValueError("Row evidence mismatch")
        facts.pop("literal_cells", None)
        fields["confirmed"] = facts
        measured[facts["scheme"] + "_valid"] += 1
    positions = [tuple(loc) for loc, reason in parsed.diagnostics["held_positions"]]
    if set(found) != set(positions) or len(found) != len(positions):
        raise ValueError("Incomplete population")
    if held is not None:
        held.extend(found[pos] for pos in positions)
    return parsed.records, dict(measured, sheets=sheets, held=len(found))


def compare(groups, selected):
    """Treat simultaneous listed and renewal presences as two observations, not two subjects."""
    labels, codes, seen = defaultdict(set), defaultdict(set), Counter()
    for role, group in groups.items():
        for r in group:
            code = compact(r["source_fields"]["confirmed"]["fiscal"])
            labels[code].add(prior.name(r))
            codes[prior.name(r)].add(code)
            seen[role, code] += 1
    counts, hypotheses, journal = {}, [], []
    for role, rows in groups.items():
        opposite = "listed" if role == "applicant" else "applicant"
        before, decisions, held = prior.compare(rows, selected[role])
        first = {loc:d["category"] for d in decisions for loc in d["locators"]}
        first.update({loc:"unresolved" for loc in held})
        if len(first) != len(rows):
            raise ValueError("Unbalanced first comparison")
        stats = Counter()
        for r in rows:
            facts = r["source_fields"]["confirmed"]
            code, name = compact(facts["fiscal"]), prior.name(r)
            prior_rows = [(p,x) for p in (role, opposite) for x in selected[p]
                          if code in prior.tokens(x) or name == prior.name(x)]
            prior_roles = {p for p, _ in prior_rows}
            if (not name or len(codes[name]) != 1 or len(labels[code]) != 1
                    or seen[role,code] != 1 or seen[opposite,code] > 1
                    or any(name != prior.name(x) or national.identifiers(x) != ({code},True)
                           for p,x in prior_rows) or len(prior_rows)>len(prior_roles)):
                state = "review"
            elif prior_rows:
                old_states = sorted(PRIOR[x["source_status"]] for p,x in prior_rows)
                state = "both" if len(prior_roles) == 2 else "same" if role in prior_roles else "other"
                stats["prior_" + "_and_".join(old_states) + "_now_" + facts["status"]] += 1
            else:
                state = "absent"
                hypotheses.append(dict(group=role, label=name, codes=[code], position=r["record_locator"]))
            if seen[opposite,code]:
                stats["cross_role_review" if state=="review" else "cross_role_consistent"] += 1
            if first[r["record_locator"]] == "unseen":
                stats["first_unseen_" + state] += 1
            stats[state] += 1
            journal.append(dict(role=role, row=r, result=state, prior=[x["record_locator"] for _,x in prior_rows]))
        counts[role] = dict(first=before, reviewed=dict(stats))
    old = {role:{v for r in rows for v in prior.tokens(r)} for role, rows in selected.items()}
    new = {role:{v for k,v in seen if k == role} for role in groups}
    old_ids, new_ids = set.union(*old.values()), set.union(*new.values())
    counts["codes"] = dict(previous=len(old_ids), current=len(new_ids),
        previous_both=len(set.intersection(*old.values())), current_both=len(set.intersection(*new.values())),
        shared=len(old_ids & new_ids), only_selected=len(old_ids-new_ids), only_observed=len(new_ids-old_ids))
    return counts, hypotheses, journal


def run(store, path, supplement):
    series, rows = prior.selected(path)
    scoped = {prior.key(r) for r in supplement}
    if not scoped <= series.keys() or scoped & rows.keys():
        raise ValueError("Supplement overlap")
    for r in supplement:
        rows[prior.key(r)].append(r)
    cfg = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    local = {k[3]: k for k in series if k[0] == "matera"}
    if set(local) != set(BASE) or len([k for k in series if k[0]=="matera"]) != 2:
        raise ValueError("Local scope changed")
    page, receipt = original(store, PINS["page"])
    links = Labels()
    links.feed(page.decode("utf-8"))
    receipts, groups, measurements, selected = {"page":receipt}, {}, {}, {}
    for role, digest in BASE.items():
        key = local[role]
        config, = [s for s in cfg if s["sha256"] == digest]
        if (series[key]["sha256"] != digest or prior.key(config) != key
                or len(rows[key]) != series[key]["presences"]):
            raise ValueError("Selected edition drift")
        selected[role] = rows[key]
        raw, receipts[role] = original(store, PINS[role])
        groups[role], measured = inspect(raw, role, config)
        measurements[role] = dict(measured, **signals(links.links[role]))
    local_stats, items, journal = compare(groups, selected)
    totals = national.compare(items, rows, series, area="matera")
    if len(journal) != sum(map(len,groups.values())) or sum(map(len,rows.values())) != totals["outside_details"]+338:
        raise ValueError("Denominator drift")
    report = dict(physical=measurements, local=local_stats, external=dict(totals))
    digest = prior.save_snapshot(store, dict(schema_version=1, method="matera_paired_review_v1",
        revision=os.environ["GITHUB_SHA"], originals=receipts, selected=list(series.values()),
        detailed=[list(k) for k,v in rows.items() if v], counts=report, hypotheses=items, journal=journal,
        labels=dict(links.links), publication_approved=False, edition_verified=False))
    return dict(report, verified_sha256=digest)
