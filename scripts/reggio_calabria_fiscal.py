"""Private fiscal evidence for the 669 documentary applications."""
from pathlib import Path
import json
import tempfile

import depth_reggio as source
from reggio_emilia_fiscal import fields
from white_list_archive.publishing import documentary_depth as depth, presences
from white_list_archive.semantic.fiscal_audit import measure
from white_list_archive.storage.private_observations import save_snapshot

AREA = "reggio-calabria"
KEY = AREA + "-observed-20261221"


def verify_header(pages):
    found = set()
    for page in pages:
        for table in page[:1]:
            for row in table:
                if len(row) == 8 and any(x in source.clean(row[1]) for x in
                                         ("RAGIONESOCIALE", "DENOMINAZIONE", "DITTA", "IMPRESA")):
                    for i, cell in enumerate(row):
                        label = source.clean(cell).replace(".", "")
                        if any(x in label for x in ("CODICEFISC", "CODFISC", "PARTITAIVA", "PIVA")) or label in ("CF", "CF/PI"):
                            found.add(i)
    source.require(found == {4})


def extract(path, meta):
    import pdfplumber
    source.require(meta["layout"] == [8, 2, 6, 1] and meta["role"] == "applicant")
    with pdfplumber.open(path) as doc:
        pages = [page.extract_tables() for page in doc.pages]
    verify_header(pages)
    evidence = {}
    accepted = list(source.pdf_rows(path, *meta["layout"], coordinates=True,
                                    evidence=evidence, ordered={}))
    ledger = source.balance(meta, pages, accepted)
    proposal = source.candidate(AREA, accepted, evidence)
    digest, size = depth.PDF_SERIES[KEY][-2:]
    source.require(len(proposal) == size and source._hash(proposal) == digest)
    records = []
    for p, r, row, stamp in accepted:
        records.append(dict(authority_key=AREA, register_key=AREA+"-white-list",
                            source_key=KEY, reference_date=meta["observed_on"],
                            population_scope="applicant",
                            record_locator=f"{KEY}/p{p+1}/r{r+1}", name=row[1],
                            observed_application_date=stamp.date().isoformat(),
                            **fields(row, [4])))
    source.require(len(records) == len({r["record_locator"] for r in records}) == 669)
    return records, source._hash(source.encoded(pages)), source._hash(source.encoded(ledger))


def replay(store):
    selected = json.loads(presences.exports(Path("data/publication"))["presenze.json"])
    current, = [s for s in selected["series"] if s["authority_key"] == AREA]
    source.require(current == depth.pdf_source(KEY))
    meta = source.OBSERVATIONS[AREA]
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / meta["file"]
        path.write_bytes(source.original(store, AREA))
        records, grid, ledger = extract(path, meta)
    digest = save_snapshot(store, dict(schema_version=1, source=meta["sha256"],
                                        history=grid, ledger=ledger, records=records,
                                        publication_approved=False))
    return records, dict(combined=measure(records), verified_sha256=digest)
