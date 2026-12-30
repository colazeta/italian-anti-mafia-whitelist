"""Independent, private HTML table replay for selected Biella and Como editions."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import NamedTuple

if __name__ == "__main__":
    ROOT = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from compare_route_pins import PAIRS
import fiscal_final
import fiscal_residue_map as mapping
from white_list_archive.publishing import presences, public_national_registry as registry
from white_list_archive.semantic import archived_positions, fiscal_audit as fiscal


MARKER = "[html-cells]"
MAP_SHA = "3859a3fd19b37ce2f6aece64b4f751fd7e1bddb7c837365f5ac1ff6550a996c4"
# Count observations, then physical occurrences (Biella lists sectors separately).
PINS = {"biella-listed": (133, 239), "biella-applicants": (115, 115),
        "como-listed": (396, 396), "como-applicants": (17, 17)}
FIXED = dict(prior_job=162322410518, series=4, bodies=3, rows=661, members=767,
             corrections=0, writes=0, publications=0, publication_approved=False)
# Compare with the previously disclosed class across ALL table sources.
# Never report the small remainder, its size or any per-authority split.
PRIOR_SHORT = 42
CHECKS = ("short_digits", "other_fields", "empty_fields", "failed_checks", "other")
MAX_BYTES = 225_000


def _require(ok):
    if not ok:
        raise ValueError("Unverified HTML evidence")


def _sources():
    sources = {}
    for area in ("biella", "como"):
        stem = fiscal_final.TRIALS[area]
        trial = json.loads((Path("data/publication/archive_trials") / (stem + ".json")).read_bytes())
        _require(presences.fingerprint(trial) == presences.SELECTION[stem])
        for cfg in trial["config"]["sources"]:
            src = cfg["source_key"]
            _require(src in PINS and src not in sources and cfg["authority_key"] == area
                     and cfg["expected_source_rows"] == PINS[src][0]
                     and cfg.get("expected_sector_rows", cfg["expected_source_rows"]) == PINS[src][1]
                     and cfg["approval_mode"] == "raw_sha256"
                     and PAIRS[src][0] == src and cfg["sha256"] == PAIRS[src][2][1])
            sources[src] = cfg
    _require(sources.keys() == PINS.keys() and len({c["sha256"] for c in sources.values()}) == 3)
    return sources


def _body(cfg, raw):
    pin = PAIRS[cfg["source_key"]][2]
    _require(type(raw) is bytes and 0 < len(raw) == pin[2] <= MAX_BYTES
             and sha256(raw).hexdigest() == cfg["sha256"] == pin[1])


class _Input(NamedTuple):
    raw: bytes

    def read_bytes(self):
        return self.raw


def _cohort(cfg, rows):
    _require(len(rows) == cfg["expected_source_rows"]
             and registry._semantic_digest(rows) == cfg["semantic_sha256"])
    kinds = []
    for row in rows:
        _require(fiscal.key(row) == fiscal.key(cfg) and mapping._previous(row) is None)
        counts = fiscal.measure([row])
        if counts["unresolved"]:
            kinds.append("short_digits" if mapping._cause(row) == "short_digits" else "other_fields")
        elif counts["no_field"]:
            kinds.append("empty_fields")
        elif counts["failed_rows"]:
            kinds.append("failed_checks")
        else:
            _require(counts["valid_rows"] == 1)
            kinds.append("other")
    return kinds


def _population(inputs, current, groups, report):
    _require(mapping.complete(report) and mapping._digest(report) == MAP_SHA)
    families = mapping._families(current)
    selected = {fiscal.key(s): s for s in current}
    sources = _sources()
    _require(groups.keys() == selected.keys() and inputs.keys() == sources.keys())
    cohorts = {}
    for source, cfg in sources.items():
        key = fiscal.key(cfg)
        _require(families[source] == "tables" and selected[key]["sha256"] == cfg["sha256"]
                 and selected[key]["presences"] == cfg["expected_source_rows"])
        _body(cfg, inputs[source])
        cohorts[source] = Counter(_cohort(cfg, groups[key]))
    _require(inputs["biella-listed"] == inputs["biella-applicants"])
    combined = sum(cohorts.values(), Counter())
    _require(combined.total() == 661 and combined["short_digits"] + combined["other_fields"] == 46
             and combined["empty_fields"] == combined["failed_checks"] == 1
             and 0 <= combined["short_digits"] <= PRIOR_SHORT)
    return cohorts


def _text(cell):
    """Preserve adjacent fragments, treating explicit line breaks as whitespace."""
    chunks = []

    def walk(el):
        if el.text:
            chunks.append(el.text)
        for child in el:
            if isinstance(child.tag, str):
                if child.tag == "br":
                    chunks.append(" ")
                else:
                    walk(child)
            if child.tail:
                chunks.append(child.tail)

    walk(cell)
    return " ".join("".join(chunks).split())


def _plain(node):
    # This is a source comparison, not a reconstruction of browser rendering.
    css = re.sub(r"\s+", "", node.get("style", "")).casefold()
    return (node.get("hidden") is None and node.get("aria-hidden", "").strip().casefold() != "true"
            and all(k not in css for k in ("display:none", "visibility:hidden", "visibility:collapse",
                                           "font-size:0;", "opacity:0;"))
            and node.tag not in {"script", "template", "style", "noscript", "input", "select", "textarea",
                                 "iframe", "object", "svg", "img", "canvas"})


def _span(node, name):
    raw = node.get(name, "1").strip()
    _require(re.fullmatch(r"[1-9][0-9]{0,3}", raw))
    return int(raw)


def _grid(raw, column):
    """Number ALL opening tables and rows. No network, script or CSS evaluation."""
    from lxml import etree

    parser = etree.HTMLParser(encoding="UTF-8", no_network=True, huge_tree=False)
    raw.decode("utf-8", errors="strict")
    _require(b"\0" not in raw)
    doc = etree.fromstring(raw, parser=parser)
    _require(doc is not None and not doc.xpath("//table//table"))
    heading = {4: "codice fiscale/partita iva", 3: "c.f./p.i."}[column]
    result = {}
    for number, table in enumerate(doc.xpath("//table"), 1):
        header = False
        end_span = 0
        for line, tr in enumerate(table.xpath(".//tr"), 1):
            cells = tr.xpath("./td|./th")
            logical = tuple(_text(c) for c in cells)
            plain = (end_span < line and all(_plain(n) for n in tr.iterancestors())
                     and all(_plain(n) for n in tr.iter() if isinstance(n.tag, str)))
            for cell in cells:
                rowspan = _span(cell, "rowspan")
                end_span = max(end_span, line + rowspan - 1)
                plain &= rowspan == _span(cell, "colspan") == 1
            if len(cells) >= column and logical[0].casefold() == "ragione sociale":
                header = (plain and logical[1].casefold() == "sede legale"
                          and logical[column - 1].casefold() == heading)
            result[f"t{number}:r{line}"] = (logical, bool(plain and header))
    _require(result)
    return result


def _inspect(source, raw):
    cfg = _sources()[source]
    _body(cfg, raw)
    area = cfg["authority_key"]
    path = _Input(raw)
    parser = archived_positions.HTML[area].PARSERS[cfg["parser"]]
    batch = parser(path, cfg)
    kinds = _cohort(cfg, batch.records)
    anchors = archived_positions._html(path, area, cfg["population_scope"] == "applicant", batch)
    column = 4 if area == "biella" else 3
    return _compare(column, _grid(raw, column), batch.records, kinds, anchors, PINS[source][1])


def _compare(column, grid, records, kinds, anchors, members):
    seen = set()
    counts = Counter()
    for row, kind, locations in zip(records, kinds, anchors, strict=True):
        _require(locations and kind in CHECKS)
        literal = True
        for anchor in locations:
            _require(anchor.identifier_column == column and anchor.position not in seen)
            seen.add(anchor.position)
            cells, bound = grid[anchor.position]
            _require(anchor.cells == cells and len(cells) >= column)
            value = cells[column-1]
            literal &= bound and value == row["identifier_field_raw"]
            if kind == "short_digits":
                literal &= re.fullmatch(r"[0-9]{1,10}", value) is not None
            if kind == "empty_fields":
                literal &= value == ""
        counts[kind, bool(literal)] += 1
    _require(len(seen) == members)
    return counts


WIRE = tuple((k, flag) for k in CHECKS for flag in (False, True))


def _worker():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (35, 35))
    if len(sys.argv) != 2 or sys.argv[1] not in PINS:
        return 2
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
        values = _inspect(sys.argv[1], sys.stdin.buffer.read(MAX_BYTES + 1))
        _require(values.keys() <= set(WIRE))
        out = b"".join(values[k].to_bytes(2, "big") for k in WIRE)
    sys.stdout.buffer.write(out)
    return 0


def _isolated(source, raw, expected):
    run = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), source],
                         input=raw, env={}, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         timeout=55, close_fds=True, check=False)
    _require(run.returncode == 0 and len(run.stdout) == 2 * len(WIRE))
    counts = Counter({k: int.from_bytes(run.stdout[i*2:i*2+2], "big") for i, k in enumerate(WIRE)})
    _require(all(counts[k, True] + counts[k, False] == expected[k] for k, _ in WIRE)
             and counts.total() == PINS[source][0])
    return counts


def _summary(counts):
    _require(counts.keys() <= set(WIRE) and all(type(n) is int and n >= 0 for n in counts.values())
             and counts.total() == FIXED["rows"] and
             counts["short_digits", True] + counts["short_digits", False] <= PRIOR_SHORT)
    agreed = all(not counts[k, False] for k, _ in WIRE)
    # A positive conclusion applies only to the whole previously published
    # class. Never expose a smaller population, complements or cohort overlaps.
    short = counts["short_digits", True] == PRIOR_SHORT and not counts["short_digits", False]
    return dict(FIXED, status="compared", all_rows="literal" if agreed else "review",
                prior_short_class="literal_underlength" if short else "review")


def complete(report):
    return (type(report) is dict and report.keys() == FIXED.keys() | {"status", "all_rows", "prior_short_class"}
            and all(type(report[k]) is type(v) and report[k] == v for k, v in FIXED.items())
            and report["status"] == "compared" and report["all_rows"] in ("literal", "review")
            and report["prior_short_class"] in ("literal_underlength", "review"))


def run(inputs, current, groups, report):
    """Reuse the original four paths. Never consult another edition if a check fails."""
    stage = "population"
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            cohorts = _population(inputs, current, groups, report)
            stage = "evidence"
            counts = Counter()
            for source, expected in cohorts.items():
                counts.update(_isolated(source, inputs[source], expected))
            stage = "summary"
            result = _summary(counts)
            _require(complete(result))
            return result
    except (Exception, SystemExit):
        return {"status": "held_" + stage}
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    try:
        code = _worker()
    except (Exception, SystemExit):
        code = 2
    raise SystemExit(code)
