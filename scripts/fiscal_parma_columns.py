"""Private readback of explicit Parma sector headings on four frozen PDFs."""
from collections import Counter, defaultdict
from contextlib import redirect_stdout, redirect_stderr
from dataclasses import dataclass, field
import json
import logging
from math import isfinite
import os
from pathlib import Path
import re
import subprocess
import sys

import fiscal_parma_population as original

BASELINE = "ace5a294da31a51a7c1e5976c98d925de1f554c9df569ed27529b6771660758e"
MARKER = "[parma-columns]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
PINS = {("selected", "listed"): (29, 30, 1936, 1893),
        ("selected", "applicant"): (29, 30, 1936, 1893),
        ("candidate", "listed"): (21, 21, 1229, 1201),
        ("candidate", "applicant"): (28, 29, 1801, 1766)}
FIXED = dict(previous_job=162227469908, verified_objects=6, archive_writes=0, publications=0,
             bindings=0, official_date=None, source_edition_approved=False, population_complete=False)
# Never derive a column from row values or the name of the linked PDF.
HEADINGS = (
    r"sezion[ei](?:diattivita|dellattivita)?|settore(?:diattivita)?|attivita",
    r"denominazione(?:sociale|dellimpresa|impresa)?|ragionesociale|impresa|ditta|"
    r"denominazioneragionesociale|ragionesocialedenominazione",
    r"(?:indirizzo)?sede(?:legale|dellimpresa)?|indirizzo|comunesedelegale",
    r"(?:(?:cod(?:ice)?fisc(?:ale)?|cf)(?:(?:e|o|eo)?(?:partitaiva|piva|pi))?|"
    r"(?:partitaiva|piva|pi)(?:(?:e|o|eo)?(?:codicefiscale|cf))?)",
)
APPLICATION = (r"(?:data)?(?:di)?(?:presentazione|ricezione|inoltro|invio)?(?:della|dell|del|di)?"
               r"(?:domanda|istanza|richiesta)(?:diiscrizione|iscrizione)?|datapresentazione",
               r"(?:esito|stato)(?:della|dell|del)?(?:domanda|istanza|richiesta|procedimento|istruttoria)?"
               r"(?:diiscrizione|iscrizione)?")
REGISTRATION = (r"(?:data)?(?:di)?(?:prima)?iscrizione(?:inwhitelist|nellelenco)?",
                r"(?:data)?(?:di)?(?:scadenza|finescadenza|finevalidita|validita)(?:della|dell|del|di)?"
                r"(?:iscrizione|validita)?")
SECT = re.compile(r"sezione\s+(?:i{1,3}|iv|vi{0,3}|ix|x|[1-9]|10)\b", re.I)


def require(ok):
    if not ok:
        raise ValueError("Unverified Parma grid")


def label(value):
    # Only a wholly alphabetic label can receive a new interpretation.
    value = value.casefold()
    if not re.fullmatch(r"[a-zàèéìòù /.'‘’()&,:;-]+", value):
        return ""
    return re.sub("[^a-z]", "", value.translate(str.maketrans("àèéìòù", "aeeiou")))


def profile(cells):
    parts = tuple(map(label, cells[:6]))
    if len(parts) != 6:
        return None, (False,)*6
    ok = [bool(re.fullmatch(pattern, value)) for pattern, value in zip(HEADINGS, parts[:4], strict=True)]
    profiles = []
    tail = [False, False]
    for name, pair in [("registration", REGISTRATION), ("application", APPLICATION)]:
        tests = [bool(re.fullmatch(pattern, value)) for pattern, value in zip(pair, parts[4:], strict=True)]
        tail = [x or y for x, y in zip(tail, tests, strict=True)]
        if all(ok + tests):
            profiles.append(name)
    return (profiles[0] if len(profiles) == 1 else None), tuple(ok+tail)


def witness(cells, boxes, second):
    """Check all six fixed fields. Structural gaps outside them remain explicit."""
    if len(boxes) != len(cells) or len(cells) < 6:
        return "short"
    previous = None
    for i, (box, value) in enumerate(zip(boxes, cells, strict=True)):
        if not box and i >= 6 and not value:
            continue
        if not box or len(box) != 4 or any(not isfinite(v) for v in box):
            return "geometry"
        x, y, right, bottom = box
        if (x >= right or y >= bottom or (previous and (
                abs(previous[2]-x) > .5 or abs(previous[1]-y) > .5 or abs(previous[3]-bottom) > .5))):
            return "geometry"
        if original._clean(second(box)) != value:
            return "different_text"
        previous = box
    return "agreed"


def aligned(head, boxes):
    return (len(boxes) >= 6 and all(abs(a[k] - b[k]) <= .5
            for a, b in zip(head[:6], boxes[:6], strict=True) for k in (0, 2)))


@dataclass(repr=False)
class Comparison:
    # Private in-memory multisets are cleared with each invocation.
    counts: Counter = field(default_factory=Counter)
    keys: dict = field(default_factory=lambda: defaultdict(Counter))
    sections: dict = field(default_factory=lambda: defaultdict(Counter))
    header: tuple | None = None

    def observe(self, cells, boxes, second):
        self.counts["all"] += 1
        if not any(cells):
            return
        result = witness(cells, boxes, second)
        kind, columns = profile(cells)
        if kind or (sum(columns) >= 2 and not any(original._DMY_SLASH.fullmatch(v) for v in cells)):
            self.header = None
            self.counts["header_like"] += 1
            if result != "agreed":
                self.counts["header_"+result] += 1
                return
            for i, seen in enumerate(columns, 1):
                self.counts[f"label_{i}"] += int(seen)
            if kind:
                self.header = kind, boxes
                self.counts[kind+"_headers"] += 1
                self.counts["header_extension"] += len(cells) > 6
            return
        if len(cells) < 6 or not cells[0].casefold().startswith("sezione ") or not original._DMY_SLASH.fullmatch(cells[4]):
            self.header = None
            self.counts["outside"] += 1
            return
        self.counts["examined"] += 1
        if result != "agreed":
            self.counts["row_"+result] += 1
        elif not self.header:
            self.counts["without_header"] += 1
        elif not aligned(self.header[1], boxes):
            self.counts["column_shift"] += 1
        else:
            kind = self.header[0]
            self.counts[kind+"_aligned"] += 1
            if not SECT.match(cells[0]) or not all(cells[:6]) or not original._valid_date(cells[4]):
                self.counts["field_hold"] += 1
                return
            if ((kind == "registration" and not original._valid_date(cells[5]))
                    or (kind == "application" and original._DMY_SLASH.fullmatch(cells[5]))):
                self.counts["calendar_hold"] += 1
                return
            self.counts[kind+"_literal"] += 1
            self.counts["with_extension"] += any(cells[6:])
            self.keys[kind][tuple(cells[:4])] += 1
            # Preserve even trailing attributes. Do not equate identical names or
            # infer a unique business when a typed tuple repeats across sections.
            self.sections[kind][tuple(cells)] += 1

    def summary(self, pages, tables, grid, examined):
        c = self.counts
        require(c["all"] == grid and c["examined"] == examined)
        require(examined == sum(c[k] for k in ("registration_aligned", "application_aligned",
                                               "column_shift", "row_geometry", "row_different_text",
                                               "without_header")))
        require(c["registration_aligned"]+c["application_aligned"] ==
                c["calendar_hold"]+c["field_hold"]+c["application_literal"]+c["registration_literal"])
        for kind in ("registration", "application"):
            require(self.keys[kind].total() == self.sections[kind].total() == c[kind+"_literal"])
        structural = {k: c[k] for k in ("header_like", "registration_headers", "application_headers",
                      "header_geometry", "header_different_text", "header_extension",
                      "registration_aligned", "application_aligned", "without_header", "column_shift",
                      "row_geometry", "row_different_text", "outside", *(f"label_{i}" for i in range(1,7)))}
        # Only disclose those complete literal totals that leave no small residual.
        for kind in ("registration", "application"):
            n, denominator = c[kind+"_literal"], c[kind+"_aligned"]
            structural[kind+"_literal"] = n if (n == 0 or n >= 10 and (n == denominator or denominator-n >= 10)) else None
        return dict(pages=pages, tables=tables, grid=grid, examined=examined, **structural)


def analyse(raw, grid, pins):
    """Reuse the original row boxes and extract a fresh witness for each page."""
    import pymupdf

    pages, tables, grid_rows, _ = pins
    require(len(grid.text) == pages and grid.counts["tables"] == tables and len(grid.physical) == grid_rows)
    comparison = Comparison()
    visited = set()
    sheet, table, second = None, None, None
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        require(len(doc) == pages)
        for i, j, boxes, cells in grid.physical:
            if (i, j) != (sheet, table):
                require((i, j) not in visited)
                visited.add((i, j))
                comparison.header = None
                if i != sheet:
                    second = original._reader(doc[i])
                sheet, table = i, j
            comparison.observe(cells, boxes, second)
    require(len(visited) == tables and {p for p, _ in visited} == set(range(pages)))
    return comparison.summary(*pins), comparison


def _overlap(one, two):
    """Only across the two observed schemas, with no transfer across years or roles."""
    x, y = one.keys["registration"], two.keys["application"]
    if one.keys["application"] or two.keys["registration"] or not x or not y:
        return None
    shared = (x & y).total()
    # Do not publish a joint marginal from which a small cell could be recovered.
    if min(x.total(), y.total()) < 10 or any(0 < n < 10 for n in (shared, x.total()-shared, y.total()-shared)):
        return None
    return shared


def run(store, *, observer=None):
    reports, views, failed = {}, {}, set()

    def compare(label, role, raw, grid):
        key = label, role
        try:
            require(key not in reports)
            reports[key], views[key] = analyse(raw, grid, PINS[key])
            if observer is not None:
                observer(label, role, raw, grid)
        except (Exception, SystemExit):
            failed.add(key)

    # The original comparison must still reproduce the entire protected summary.
    result = original.run(store, observer=compare)
    require(original._digest(result) == BASELINE)
    visible = {label+"_"+role: reports.get((label, role)) for label, role in PINS}
    overlap = None
    if not failed and reports.keys() == PINS.keys():
        l, r = reports["candidate", "listed"], reports["candidate", "applicant"]
        if (l["registration_literal"] is not None and r["application_literal"] is not None
                and l["application_aligned"] == r["registration_aligned"] == 0):
            overlap = _overlap(views["candidate", "listed"], views["candidate", "applicant"])
    return dict(FIXED, inspected=len(reports), failed=len(failed), documents=visible,
                candidate_common_literals=overlap)


def _trusted():
    from review_current_holds import _trusted as trust
    if os.getenv("GITHUB_REPOSITORY") != REPOSITORY or not trust(MARKER):
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    return (event["repository"]["full_name"] == REPOSITORY and event["ref"] == "refs/heads/main"
            and event["after"] == os.environ["GITHUB_SHA"] and message.count(MARKER) == 1
            and message.split().count(MARKER) == 1 and "[population-links]" not in message
            and subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).decode().strip() == event["after"])


def main(args):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if args or not _trusted():
            return 1
        from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            config = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(config), config))
            text = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
            require(len(text) <= 6000)
        print("parma_columns", text)
        return int(result["inspected"] != 4 or result["failed"] != 0)
    except (Exception, SystemExit):
        print("parma_columns unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
