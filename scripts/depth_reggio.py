"""Preserve every PDF table, independently of eligibility for documentary counts."""
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import logging
import os
import subprocess
import sys
import tempfile
import json

import datetime as dt
from collections import Counter
from check_first_observations import clean, pdf_rows
from check_external_tables import _read, _save, _hash, LIMIT
from observation_history import encoded, retain, OBSERVATIONS, REGGIO
from depth_replay import require

PINS = {
    "reggio-calabria": {
        "capture_id": "ea57f9dc-4bfc-49b0-af1e-1e7f6c74fd67",
        "catalogue_sha256": "1da8587f976c3ced0996adf5d04074740c9a91ad5debdbe1bbb361d3c2bfdfb6"
    },
    "reggio-emilia": {
        "capture_id": "76492935-8209-4596-8f43-ded0c1fff25f",
        "catalogue_sha256": "faa1642e4372aa1dda0b94f3b43a20e758cd2a4c9595e99dec1daf4b7d22717f"
    }
}


def original(store, key):
    meta = OBSERVATIONS[key]
    from white_list_archive.storage.capture_catalogue import CaptureCatalogue
    from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
    pin = PINS[key]
    manifest, proof = load_catalogued_capture(CaptureCatalogue(store), source_key=key+"-robot-discovery",
                                              capture_id=pin["capture_id"])
    require(proof["catalogue_record_sha256"] == pin["catalogue_sha256"]
            and manifest["resource_url"] == manifest["resolved_url"] == meta["url"]
            and manifest["captured_at"][:10] == meta["observed_on"]
            and manifest["sha256"] == meta["sha256"] and manifest["byte_size"] == meta["byte_size"])
    raw = store.read_verified(manifest)
    require(len(raw) == meta["byte_size"] and _hash(raw) == meta["sha256"])
    return raw


CATEGORIES = ("distinct", "repeat", "header", "blank", "other_table", "outside_dates",
              "missing_field", "unverified")


def balance(meta, pages, accepted):
    layout = meta["layout"]
    name = layout[3] if len(layout) > 3 else 0
    seat, date = layout[1:3]
    counts = Counter()
    seen = set()
    index = {}
    for p, r, row, stamp in accepted:
        require(pages[p][0][r] == row and (p, r) not in index)
        index[p, r] = stamp.date()
    ledger = []
    for p, page in enumerate(pages):
        for t, table in enumerate(page):
            for r, row in enumerate(table):
                fields = [clean(v) for v in row]
                values = " ".join(fields)
                link = None
                if t:
                    reason = "other_table"
                elif (p, r) in index:
                    day = index[p, r]
                    identity = (fields[name], fields[seat], day)
                    if not dt.date(2012, 1, 1) <= day <= dt.date(2026, 12, 21):
                        reason = "outside_dates"
                    else:
                        reason = "repeat" if identity in seen else "distinct"
                        seen.add(identity)
                        link = _hash(encoded([*identity[:2], day.isoformat()]))
                elif not any(fields):
                    reason = "blank"
                elif any(x in values for x in ("DENOMINAZIONE", "RAGIONESOCIALE", "IMPRESA", "DITTA")) and (
                        "DATA" in values and ("ISCRIZ" in values or "RICHIEST" in values or "DOMANDA" in values)):
                    reason = "header"
                elif len(row) == layout[0] and not all(fields[k] for k in (name, seat, date)):
                    reason = "missing_field"
                else:
                    reason = "unverified"
                counts[reason] += 1
                ledger.append([p, t, r, reason, link])
    require(counts["distinct"] == meta["count"])
    return ledger


def candidate(key, accepted, evidence):
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.source_positions import literal
    meta = OBSERVATIONS[key]
    day = meta["observed_on"]
    source = key+"-observed-"+day.replace("-", "")
    listed = meta["role"] == "listed"
    status = "documented_listing" if listed else "documented_request"
    entries = []
    for ordinal, (p, r, row, stamp) in enumerate(accepted, 1):
        name = " ".join(row[0 if listed else 1].split())
        form = literal(name, companies) if evidence[p, r][0] else None
        date = stamp.date().isoformat()
        require(evidence[p, r][1] and "2012-01-01" <= date <= day)
        item = dict(position=f"{source}/{day}/{ordinal}", name=name if form is not None else "",
                    identifier="", source_codes=[], sections=[], form=form or "",
                    listed=date if listed else "", expiry="", application="" if listed else date,
                    status=status, status_text=status)
        entries.append([source, day, item])
    require(len(entries) == meta["count"])
    return companies.encode(sorted(entries, key=companies.encode))


def exceptions(meta, pages, ledger, agreement):
    width, seat, column, *names = meta["layout"]
    name = names[0] if names else 0
    issues = []
    for p, t, r, reason, _ in ledger:
        if reason in ("distinct", "header"):
            continue
        row = pages[p][t][r]
        if len(row) != width:
            cause = "layout"
        elif not clean(row[name]):
            cause = "no_name"
        elif not clean(row[seat]):
            cause = "no_seat"
        elif not clean(row[column]):
            cause = "no_date"
        elif not agreement[p, r][1]:
            cause = "date_readers"
        elif not agreement[p, r][0]:
            cause = "name_readers"
        else:
            cause = "date_format_or_range"
        issues.append([p+1, r+1, cause])
    return issues


HINTS = ("reader", "digits_or_web", "mixed", "via", "characters", "initial_sign", "other",
         "empty", "letters", "numeric_date", "short_month", "other_format")


def date_shape(value):
    import re
    value = clean(value)
    if not value:
        return "empty"
    if re.fullmatch(r"[0-9]{1,2}[-./][0-9]{1,2}[-./][0-9]{2,4}", value):
        return "numeric_date"
    if re.fullmatch(r"[0-9]{1,2}[-./][A-Z]{3}[-./][0-9]{2,4}", value):
        return "short_month"
    return "letters" if value.isalpha() else "other_format"


def diagnostics(meta, accepted, evidence, pages, issues):
    import re
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.source_positions import literal, BLOCK, MIXED, NAME
    holds = Counter()
    for p, r, row, stamp in accepted:
        name = " ".join(row[0 if meta["role"] == "listed" else 1].split())
        if not evidence[p, r][0]:
            holds["reader"] += 1
        elif literal(name, companies) is None:
            folded = companies._fold(name)
            reason = ("digits_or_web" if BLOCK.search(name) else
                      "initial_sign" if name.startswith(("+","-","=","@")) else
                      "mixed" if MIXED.search(folded) else
                      "via" if re.search(r"\bVIA\b", folded) else
                      "characters" if not NAME.fullmatch(name) else "other")
            holds[reason] += 1
    shapes = [date_shape(pages[p-1][0][r-1][meta["layout"][2]]) for p,r,_ in issues]
    return [holds, shapes]


def extract(key, root):
    import pdfplumber
    meta = OBSERVATIONS[key]
    path = root / meta["file"]
    with pdfplumber.open(path) as doc:
        pages = [page.extract_tables() for page in doc.pages]
    _save(root / "tables.json", encoded(pages))
    evidence = {}
    ordered = {}
    accepted = list(pdf_rows(path, *meta["layout"], coordinates=True, evidence=evidence, ordered=ordered))
    from second_pass import classify
    from withheld_recovery import checked
    recovered = {}
    holds = []
    for i,(p,r,row,stamp) in enumerate(accepted,1):
        if evidence[p,r][0] or ordered.get((p,r)):
            name, _ = checked(row[0 if key=="reggio-emilia" else 1])
            if name:
                recovered[f"{key}-observed-20261221/2026-12-21/{i}"] = name
            else:
                import re
                text = row[0 if key=="reggio-emilia" else 1]
                cause = "web" if re.search(r"www\.|\.(it|com)\b",text,re.I) else "numbers" if re.search(r"\d",text) else "mixed"
                holds.append([p+1,r+1,cause])
        else:
            holds.append([p+1,r+1,"readers"])
    _save(root / "holds.json", encoded(holds))
    _save(root / "names.json", encoded(recovered))
    residual = classify(meta,pages,evidence,[(p,r,None) for p,r,_,_ in accepted])
    _save(root / "residual.json", encoded(residual))
    ledger = balance(meta, pages, accepted)
    _save(root / "candidate.json", candidate(key, accepted, evidence))
    issues = exceptions(meta, pages, ledger, evidence)
    _save(root / "issues.json", encoded(issues))
    _save(root / "diagnostics.json", encoded(diagnostics(meta, accepted, evidence, pages, issues)))
    _save(root / "ledger.json", encoded(ledger))


def save(store, key, pages):
    meta = OBSERVATIONS[key]
    require(isinstance(pages, list) and 0 < len(pages) <= 2000)
    rows = sum(len(table) for page in pages for table in page)
    require(meta["count"] <= rows <= 50000)
    digest = retain(store, "source", encoded(dict(
        authority=key, source=meta, receipt=PINS.get(key), pages=pages,
        reader="pdfplumber-0.11.9", order=["page", "table", "row", "cell"])))
    return dict(authority=key, history_digest=digest, pages=len(pages), table_rows=rows,
                pages_without_tables=sum(not page for page in pages),
                distinct=meta["count"], role=meta["role"], catalogue=key in PINS)


def run(key, stage, names):
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        raw = original(store, key)
        _save(root / OBSERVATIONS[key]["file"], raw)
        stage["step"] = "tables"
        subprocess.run([sys.executable, __file__, key, directory], env={"PYTHONUTF8": "1"},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=360, check=True)
        stage["step"] = "retention"
        report = save(store, key, json.loads(_read(root / "tables.json", LIMIT)))
        ledger = json.loads(_read(root / "ledger.json", LIMIT))
        counts = Counter(item[3] for item in ledger)
        require(len(ledger) == report["table_rows"] and counts["distinct"] == report["distinct"]
                and not (set(counts) - set(CATEGORIES)))
        report["balance"] = {k: counts[k] for k in CATEGORIES}
        report["ledger_digest"] = retain(store, "observations", encoded(dict(
            source=report["history_digest"], coordinates="zero-based", rows=ledger)))
        issues = json.loads(_read(root / "issues.json", 4096))
        require(len(issues) == (1 if key == "reggio-emilia" else 4))
        for page, row, cause in issues:
            require(type(page) is type(row) is int and 1 <= page <= report["pages"] and 1 <= row <= 100
                    and cause in ("layout", "no_name", "no_seat", "no_date", "date_readers",
                                  "name_readers", "date_format_or_range"))
        raw = _read(root / "candidate.json", LIMIT)
        report.update(exceptions=issues, candidate_bytes=len(raw),
                      candidate_digest=retain(store, "observations", raw),
                      names=sum(bool(item["name"]) for _, _, item in json.loads(raw)))
        holds, shapes = json.loads(_read(root / "diagnostics.json", 4096))
        require(all(k in HINTS and type(n) is int and n > 0 for k,n in holds.items())
                and sum(holds.values()) == report["distinct"] - report["names"]
                and len(shapes) == len(issues) and all(k in HINTS for k in shapes))
        names.update(json.loads(_read(root / "names.json", LIMIT)))
        holds = json.loads(_read(root / "holds.json",4096))
        require(all(type(p) is type(r) is int and 0<p<=report["pages"] and 0<r<=100
                    and label in {"web","numbers","mixed","readers"} for p,r,label in holds))
        report["remaining_cells"] = holds
        add_balance(store, root, report, [[p,r,token] for p,t,r,why,token in ledger if token])
        report.update(name_holds=holds, date_shapes=shapes)
        return report


HISTORY = ("livorno", "pavia", "nuoro", "massa-carrara", "rimini", "treviso", "teramo")


def partition(meta, pages, accepted):
    layout = meta["layout"]
    name = layout[3] if len(layout) > 3 else 0
    limit = dt.date(2028 if meta.get("date_field") == "expiry" else 2026, 12, 21)
    groups = set()
    links = []
    for p, r, row, stamp in accepted:
        require(pages[p][0][r] == row)
        if dt.date(2012,1,1) <= stamp.date() <= limit:
            token = _hash(encoded([clean(row[name]), clean(row[layout[1]]), stamp.date().isoformat()]))
            links.append([p, r, token])
            groups.add(token)
    return links


def add_balance(store, root, report, links):
    residual = json.loads(_read(root / "residual.json", LIMIT))
    counts = Counter()
    examples = []
    for p,t,r,reason,stamp in residual:
        require(reason in {"header","other_grid","empty","month","syntax","calendar","century","no_name",
                           "different_status","date_conflict","outside_period","name_conflict","second_pass","optional_seat"})
        counts[reason] += 1
        if reason in ("second_pass","optional_seat") and len(examples)<3:
            require(type(p) is type(r) is int and 0<=p<2000 and 0<=r<5000 and dt.date.fromisoformat(stamp).isoformat()==stamp)
            examples.append([p+1,r+1,reason,stamp])
    source = report.get("tables_digest") or report["history_digest"]
    from edition_history import reconstruct, timelines
    meta = OBSERVATIONS[report["authority"]]
    tables = json.loads(_read(root / "tables.json", LIMIT))
    history, counts = reconstruct(meta, tables, links, residual)
    history["sequences"], report["sequence_counts"] = timelines(meta, tables, history)
    report.update(edition_counts=counts, edition_digest=retain(store, "observations", encoded(dict(
        source=source, coordinates="zero-based", positions="one-based", **history))))
    report.update(residual_counts=dict(counts), date_examples=examples,
                  residual_digest=retain(store,"observations",encoded(dict(source=source,rows=residual))))


def historical(key, names):
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    meta = OBSERVATIONS[key]
    raw = store.read_digest_verified(meta["sha256"])
    require(len(raw) == meta["byte_size"] and _hash(raw) == meta["sha256"])
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        _save(root / meta["file"], raw)
        subprocess.run([sys.executable, __file__, key, directory], env={"PYTHONUTF8": "1"},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=160, check=True)
        tables = json.loads(_read(root / "tables.json", LIMIT))
        require(sum(len(t) for page in tables for t in page) > 0)
        digest = retain(store, "source", encoded(dict(authority=key, source=meta, pages=tables,
                                                       reader="pdfplumber-0.11.9", receipt=None)))
        total = sum(len(t) for page in tables for t in page)
        result = dict(authority=key, tables_digest=digest, pages=len(tables), table_rows=total, catalogue=False)
        layout = meta["layout"]
        labels = Counter()
        secondary = Counter()
        structures = Counter()
        widths = Counter()
        changes = Counter()
        for page in tables:
            for t,table in enumerate(page):
                for row in table:
                    widths[str((t==0,len(row)))] += 1
                    if t:
                        structures[str((len(row),sum(bool(clean(cell)) for cell in row)))] += 1
                        for i,cell in enumerate(row):
                            for token in ("DENOMINAZIONE","RAGIONESOCIALE","DATA","ISTANZA","RICHIESTA","ISCRIZIONE","SCADENZA","AGGIORNAMENTO"):
                                if token in clean(cell):
                                    secondary[str(i+1)+"_"+token] += 1
                    if not t and len(row)==layout[0]:
                        cell = clean(row[layout[2]])
                        if "DATA" in cell or "SCADENZA" in cell:
                            for token in ("SCADENZA","ISCRIZ","RICHIEST","DOMANDA","ISTANZA","PROTOCOL","RINNOV","AGGIORN","PRESENTAZ"):
                                if token in cell:
                                    labels[token]+=1
                        if len(layout)>4:
                            state = clean(row[layout[4]])
                            for token in ("AGGIORN","SCADUT","RINNOV","SOSPES","CANCELL","ISCRITTA"):
                                if token in state:
                                    changes[token]+=1
        result.update(secondary=dict(secondary), structures=dict(structures.most_common(10)), widths=dict(widths), labels=dict(labels), state_tokens=dict(changes))
        if not (root / "links.json").exists():
            return dict(result, replay_unverified=True)
        links = json.loads(_read(root / "links.json", LIMIT))
        distinct = len({v for _,_,v in links})
        require(0 <= distinct <= len(links) <= total)
        index = retain(store, "observations", encoded(dict(source=digest, links=links)))
        add_balance(store, root, result, links)
        proposal = _read(root / "proposal.json", LIMIT)
        require(len(json.loads(proposal)) == distinct == meta["count"])
        if key == "rimini":
            first = {}
            for page,row,token in links:
                first.setdefault(token,(page,row))
            coords = list(first.values())
            positions = []
            import re
            for _,_,item in json.loads(proposal):
                if not item["name"]:
                    page,row = coords[int(item["position"].split("/")[-1])-1]
                    value = tables[page][0][row][0]
                    label = "web" if re.search(r"www\.|\.(it|com)\b",value,re.I) else "numbers" if re.search(r"\d",value) else "other"
                    positions.append([page+1,row+1,label])
            result.update(remaining_cells=positions)
            names.update({r["position"]:r["name"] for _,_,r in json.loads(proposal) if r["name"]})
        result.update(proposal=retain(store,"observations",proposal), size=len(proposal),
                      names=sum(bool(r["name"]) for _,_,r in json.loads(proposal)))
        return dict(result, links_digest=index, matched=distinct == meta["count"], distinct=distinct,
                    repetitions=len(links)-distinct, outside_selection=total-len(links))


def main(args):
    logging.disable(logging.CRITICAL)
    if args:
        require(len(args) == 2 and args[0] in REGGIO + HISTORY)
        if args[0] in HISTORY:
            import pdfplumber
            root = Path(args[1])
            with pdfplumber.open(root / OBSERVATIONS[args[0]]["file"]) as doc:
                pages = [p.extract_tables() for p in doc.pages]
                _save(root / "tables.json", encoded(pages))
            meta = OBSERVATIONS[args[0]]
            try:
                from second_pass import project, classify
                evidence = {}
                ordered = {}
                accepted = list(pdf_rows(root / meta["file"], *meta["layout"], coordinates=True,evidence=evidence,ordered=ordered))
                for pair,agree in ordered.items():
                    if agree:
                        evidence[pair] = True, evidence[pair][1]
                links = partition(meta, pages, accepted)
                _save(root / "proposal.json",project(args[0],meta,accepted,links,evidence))
                _save(root / "residual.json",encoded(classify(meta,pages,evidence,links)))
            except Exception:
                return 0
            _save(root / "links.json", encoded(links))
            return 0
        extract(args[0], Path(args[1]))
        return 0
    failed = False
    names = {}
    for key in REGGIO:
        stage = {"step": "original"}
        try:
            with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
                result = run(key, stage, names)
        except (Exception, SystemExit):
            failed = True
            result = dict(authority=key, status="blocked", **stage)
        print(json.dumps(result, sort_keys=True))
    for key in HISTORY:
        try:
            with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
                result = historical(key, names)
        except (Exception, SystemExit):
            result = dict(authority=key, tables_unverified=True)
        print(json.dumps(result, sort_keys=True))
    stage = {"step":"initial"}
    try:
        with open(os.devnull,"w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            import withheld_recovery
            result = withheld_recovery.run(names, stage)
    except Exception:
        result = dict(unverified=True, **stage)
    print(json.dumps(dict(name_review=result)))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
