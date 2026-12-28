"""Reproduce the reviewed mixed-regime Reggio Emilia observation privately."""
from pathlib import Path
import json
import re
import tempfile

import depth_reggio as source
from white_list_archive.publishing import documentary_depth as depth, presences
from white_list_archive.semantic.fiscal_audit import measure, NUMBER, PERSONAL, TOKEN
from white_list_archive.storage.private_observations import save_snapshot

AREA = "reggio-emilia"
KEY = AREA + "-observed-20261221"
# Run 52286277532 / job 161698447137. The original, grid and selection
# must all match before using the fiscal cells, including malformed ones.
GRID = "4a8822c20a159efab1992c0d47869a5f7d1ddfecad723be350ee729448d909e0"
LEDGER = "9babdab5e92613d838a2e87c6d1c0406cb73c0d4c1a44487fb86753d1f65f83c"


def fiscal_columns(header):
    labels = [re.sub("[^A-Z]", "", source.clean(v)) for v in header]
    columns = [i for i, label in enumerate(labels)
               if re.search("CODICEFISC|CODFISC|PARTITAIVA|PIVA", label)
               or label in {"CF", "PI", "CFPI", "PICF", "CFIVA"}]
    if len(labels) != 9 or not columns or set(columns) & {0, 1, 4}:
        raise ValueError("Unrecognised fiscal header")
    return columns


def fields(row, columns):
    cells = [row[i] or "" for i in columns]
    tokens = []
    for value in cells:
        compact = source.clean(value)
        if NUMBER.fullmatch(compact) or PERSONAL.fullmatch(compact):
            tokens.append(compact)
        else:
            tokens.extend(t for t in TOKEN.findall(value.upper())
                          if NUMBER.fullmatch(t) or PERSONAL.fullmatch(t))
    return dict(fiscal_cells=cells, identifier_field_raw=" / ".join(cells),
                identifiers=list(dict.fromkeys(tokens)))


def extract(path, meta):
    import pdfplumber
    with pdfplumber.open(path) as doc:
        pages = [page.extract_tables() for page in doc.pages]
    history = dict(authority=AREA, source=meta, receipt=source.PINS[AREA], pages=pages,
                   reader="pdfplumber-0.11.9", order=["page", "table", "row", "cell"])
    source.require(len(pages) == 47 and source._hash(source.encoded(history)) == GRID)
    evidence = {}
    accepted = list(source.pdf_rows(path, *meta["layout"], coordinates=True,
                                    evidence=evidence, ordered={}))
    ledger = source.balance(meta, pages, accepted)
    source.require(source._hash(source.encoded(dict(source=GRID, coordinates="zero-based",
                                                   rows=ledger))) == LEDGER)
    proposal = source.candidate(AREA, accepted, evidence)
    digest, size = depth.PDF_SERIES[KEY][-2:]
    source.require(len(proposal) == size and source._hash(proposal) == digest)
    headers = {p: pages[p][t][r] for p, t, r, reason, _ in ledger if reason == "header"}
    source.require(len(headers) == 47)
    records = []
    for p, r, row, stamp in accepted:
        columns = fiscal_columns(headers[p])
        records.append(dict(authority_key=AREA, register_key=AREA+"-white-list",
                            source_key=KEY, reference_date=meta["observed_on"],
                            population_scope="listed", regime=None,
                            record_locator=f"{KEY}/p{p+1}/r{r+1}", name=row[0],
                            observed_listing_date=stamp.date().isoformat(),
                            fiscal_headers=[headers[p][i] for i in columns],
                            **fields(row, columns)))
    source.require(len(records) == len({r["record_locator"] for r in records}) == 1000)
    return records


def replay(store):
    selected = json.loads(presences.exports(Path("data/publication"))["presenze.json"])
    current, = [s for s in selected["series"] if s["authority_key"] == AREA]
    source.require(current == depth.pdf_source(KEY))
    meta = source.OBSERVATIONS[AREA]
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / meta["file"]
        path.write_bytes(source.original(store, AREA))
        records = extract(path, meta)
    digest = save_snapshot(store, dict(schema_version=1, source=meta["sha256"],
                                        history=GRID, ledger=LEDGER, records=records,
                                        publication_approved=False))
    return records, dict(combined=measure(records), verified_sha256=digest)
