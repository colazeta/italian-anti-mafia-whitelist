"""Private projection of the six smallest reviewed groups, with aggregate output only."""
from collections import Counter
from contextlib import redirect_stdout, redirect_stderr
from datetime import date, datetime
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from white_list_archive.publishing.observations import OBSERVATIONS
from white_list_archive.publishing import companies
from white_list_archive.publishing.source_positions import edition_form


SOURCES = ("la-spezia", "siena", "trieste", "isernia", "verbano-cusio-ossola", "vercelli")


def require(ok):
    if not ok:
        raise ValueError("Unverified cohort")


def extract(key, raw, path, *, siena_rows=None, trieste_rows=None, isernia_rows=None, verbano_rows=None, vercelli_rows=None):
    import fitz
    import pdfplumber
    out = []
    count = OBSERVATIONS[key]["count"]
    if key == "la-spezia":
        import check_la_spezia_observation as base
        from white_list_archive.acquisition.la_spezia_applicant import _table_identity, _date
        require(base.verify(path,count) == count)
        rows = _table_identity(raw,"applicant")[2]
        return [(r[0],_date(r[5]).isoformat()) for _,_,r in list(rows)[1:]]
    if key == "siena":
        import check_siena_observation as base
        require(base.review._audit(raw,base.DIGEST,base.SIZE,base.FIRST,selected=out,research=siena_rows)==base.REVIEWED)
    elif key == "isernia":
        import check_single_pdf_observation as base
        require(base.verify(key,path,count)==count)
        role, _, _, digest, size, first = base.pdf.PINS[key]
        require(role == "listed" and digest == OBSERVATIONS[key]["sha256"])
        base.pdf.profile_pinned(role, raw, digest, size, first, selected=out, research=isernia_rows)
    elif key == "vercelli":
        import check_vercelli_observation as base
        pages = base._plumber(raw)
        rows = base._table(pages)
        require(rows==base._table(base._mupdf(raw)))
        positions = []
        require(base._count(rows, selected=out, positions=positions) == count)
        literal = [r for i,p in enumerate(pages) for r in p[int(i==0):int(i==0)+base._BODY[i]]]
        require(len(literal) == len(rows))
        for j, (index, (name, stamp)) in enumerate(zip(positions, out, strict=True)):
            original = literal[index]
            require(name == rows[index][0] and original[3] == rows[index][3])
            require(base._day(original[6]).isoformat() == stamp)
            out[j] = (original[0], stamp)
            if vercelli_rows is not None:
                vercelli_rows.append((original[0], stamp, original[3]))
    elif key == "verbano-cusio-ossola":
        import check_verbano_observation as base
        with fitz.open(stream=raw,filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
            require(base._count(doc, *base._read(doc, other), selected=out, research=verbano_rows) == count)
    elif key == "trieste":
        import check_trieste_observation as base
        rows, cells = [], []
        with fitz.open(stream=raw,filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
            require(len(doc)==len(other.pages)==len(base._ROWS))
            for i,page in enumerate(other.pages):
                part = list(base._page(page,doc[i],i,cells=cells))
                require(len(part)==base._ROWS[i])
                rows.extend(part)
        require(base._count(rows)==count)
        names = Counter(r[0] for r in rows)
        ids = Counter(k for _,keys,_ in rows for k in keys)
        for (name,keys,ok),(text,day,cell) in zip(rows,cells,strict=True):
            if ok and len(keys)==1 and names[name]==ids[next(iter(keys))]==1:
                require(base._name(text) == name and base._keys(cell) == keys)
                stamp = datetime.strptime(day, "%d.%m.%Y").date().isoformat()
                out.append((text, stamp))
                if trieste_rows is not None:
                    trieste_rows.append((text, stamp, cell))
    return out


def project(key, pairs):
    meta = OBSERVATIONS[key]
    day = meta["observed_on"]
    require(key in SOURCES and day=="2026-12-26" and len(pairs)==meta["count"])
    source = key+"-observed-20261226"
    listed = meta["role"]=="listed"
    status = "documented_listing" if listed else "documented_request"
    entries = []
    for i,(text,stamp) in enumerate(pairs,1):
        require("2012-01-01"<=stamp<=day and date.fromisoformat(stamp).isoformat()==stamp)
        name = " ".join(text.split())
        form = edition_form(name,companies)
        item = dict(position=f"{source}/{day}/{i}",name=name if form is not None else "",
                    identifier="",source_codes=[],sections=[],form=form or "",expiry="",
                    listed=stamp if listed else "",application="" if listed else stamp,
                    status=status,status_text=status)
        entries.append([source,day,item])
    return entries


def screen_la_spezia(entries):
    """Count field candidates only. Never return names, dates or row references."""
    require(len(entries) == 13)
    accepted = 0
    day = "2026-12-26"
    for i, (source, observed, item) in enumerate(entries, 1):
        require(source == "la-spezia-observed-20261226" and observed == day)
        require(item["position"] == f"{source}/{day}/{i}")
        require(item["status"] == item["status_text"] == "documented_request")
        require(not any(item[k] for k in ("identifier", "source_codes", "sections", "expiry", "listed")))
        require("2012-01-01" <= date.fromisoformat(item["application"]).isoformat() <= day)
        name = item["name"]
        match = companies.corporate_name(name) if name else None
        if match and match[1] and match[1] == name and match[0] == item["form"]:
            accepted += 1
    return dict(corporate_candidates=accepted, withheld=13-accepted, approved=False)


def spezia_reason(name, form):
    """Explain the strict filter without inferring an individual's identity."""
    import re
    if not name:
        return "missing_name"
    folded = companies._fold(name)
    suffix = companies._FORM.search(folded)
    if not suffix:
        if re.search(r"\b(?:S *N *C|S *A *S|S *A *P *A)$", folded):
            return "other_legal_suffix"
        return "no_supported_suffix"
    stem = folded[:suffix.start()]
    match = companies.corporate_name(name)
    if not match:
        return "conflicting_marker" if companies._CONFLICT.search(stem) else "syntax_or_structure"
    if not match[1]:
        if companies._LINK.search(stem):
            return "link_marker"
        words = stem.split()
        unknown = [w for w in words if w not in companies._BUSINESS and not w.isdigit() and len(w)>1]
        return "multiple_unclassified_words" if len(unknown)>1 else "initial"
    if match[1] != name or match[0] != form:
        return "form_or_text_mismatch"
    return "candidate"


def spezia_audit(entries, raw, store):
    from html.parser import HTMLParser
    from observation_history import retain

    class Links(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in ("a", "link"):
                links.add((dict(attrs).get("href") or "").rstrip("/"))

    links = set()
    parser = Links()
    parser.feed(raw.decode("utf-8", errors="replace"))
    parser.close()
    digest = companies.digest(companies.encode(entries))
    require(digest == "31a579a5bdf209b4e6cb3790339eae6e5d0c183fb0c0709acf31325fe754ad42")
    cases = [{"position": item["position"], "reason": spezia_reason(item["name"], item["form"])}
             for _, _, item in entries]
    counts = Counter(case["reason"] for case in cases)
    require(len(cases) == 13 and counts["candidate"] == 6)
    ledger = companies.encode(dict(projection=digest, cases=cases, approved=False))
    return dict(reasons=dict(counts), audit_sha256=retain(store, "observations", ledger),
                ministry_notice="https://www.interno.gov.it/it/note-legali" in links,
                other_notice=any("note-legali" in link and link != "https://www.interno.gov.it/it/note-legali"
                                 for link in links),
                cc_by="https://creativecommons.org/licenses/by/4.0" in links)


def research_applications(entries, pairs):
    """One restricted research record per verified request, with no screening labels."""
    require(len(entries) == len(pairs) == 13)
    rows = []
    for i, ((source, day, item), (name, stamp)) in enumerate(zip(entries, pairs, strict=True), 1):
        require(source == "la-spezia-observed-20261226" and day == "2026-12-26")
        require(item["position"] == f"{source}/{day}/{i}" and item["status"] == "documented_request")
        require(name.strip() and " ".join(name.split()) == item["name"] and stamp == item["application"])
        rows.append(dict(denominazione=name, data_domanda=stamp))
    return dict(schema_version=1, prefettura="La Spezia", osservazione=day,
                fonte=OBSERVATIONS["la-spezia"]["url"], domande=rows)


def linkage_fields(cell):
    """Preserve the mixed column. Never infer a missing identifier."""
    import re
    from white_list_archive.publishing.source_positions import PERSONAL
    parts = [part.strip().upper() for part in cell.split("/")]
    numeric = [part for part in parts if re.fullmatch(r"[0-9]{11}", part)]
    personal = [part for part in parts if PERSONAL.fullmatch(part)]
    pair = len(parts) == 2 and len(numeric) == len(personal) == 1
    number = numeric[0] if pair or (len(parts) == 1 and numeric) else None
    return dict(campo_originale=cell,
                cf_alfanumerico=personal[0] if pair or (len(parts) == 1 and personal) else None,
                numero_11=number, controllo_numero=companies.valid_number(number) if number else None)


def research_linkage(research, raw):
    from white_list_archive.acquisition.la_spezia_applicant import _table_identity, _date
    rows = list(_table_identity(raw, "applicant")[2])[1:]
    require(len(rows) == len(research["domande"]) == 13)
    for (_, _, row), request in zip(rows, research["domande"], strict=True):
        require(row[0] == request["denominazione"] and _date(row[5]).isoformat() == request["data_domanda"])
        request.update(linkage_fields(row[3]))
    research["schema_version"] = 2
    records = research["domande"]
    numbers = [r["numero_11"] for r in records if r["numero_11"]]
    return dict(numeric=len(numbers), distinct_numeric=len(set(numbers)),
                alphanumeric=sum(bool(r["cf_alfanumerico"]) for r in records),
                passed=sum(r["controllo_numero"] is True for r in records),
                failed=sum(r["controllo_numero"] is False for r in records))


def siena_research(pairs, rows):
    return listing_research("siena", pairs, rows)


def listing_research(key, pairs, rows):
    """Use only the exact dual-reader subset. A secondary address is never a tax key."""
    require(key in ("siena", "isernia", "vercelli"))
    meta = OBSERVATIONS[key]
    expected = {"siena": 14, "isernia": 42, "vercelli": 85}[key]
    if key == "vercelli":
        import check_vercelli_observation as base
        require(meta["url"] == base.URL and meta["sha256"] == base.DIGEST and meta["byte_size"] == base.SIZE)
        require(len({cell for _, _, cell in rows}) == expected)
        require(all(base._identifier(cell) for _, _, cell in rows))
    require(len(pairs) == len(rows) == meta["count"] == expected)
    records = []
    for pair, (name, stamp, cell) in zip(pairs, rows, strict=True):
        require(pair == (name, stamp) and name.strip())
        fields = linkage_fields("".join(cell.split()) if cell else "")
        fields["campo_originale"] = cell
        records.append(dict(denominazione=name, data_iscrizione=stamp, **fields))
    require(meta["role"] == "listed" and meta["observed_on"] == "2026-12-26")
    return dict(schema_version=2, prefettura=key.title(), osservazione=meta["observed_on"],
                fonte=meta["url"], sha256_fonte=meta["sha256"], iscrizioni=records)


def trieste_research(pairs, rows):
    import check_trieste_observation as base
    meta = OBSERVATIONS["trieste"]
    require(meta["role"] == "listed" and meta["observed_on"] == base.OBSERVED)
    require(meta["sha256"] == base.DIGEST and meta["url"] == base.URL)
    require(len(pairs) == len(rows) == meta["count"] == 39)
    records = []
    for pair, (name, stamp, cell) in zip(pairs, rows, strict=True):
        require(pair == (name, stamp) and name.strip())
        fields = linkage_fields(cell)
        require(fields["numero_11"] == cell and fields["controllo_numero"] is True)
        records.append(dict(denominazione=name, data_iscrizione=stamp, **fields))
    require(len({r["numero_11"] for r in records}) == 39)
    return dict(schema_version=2, prefettura="Trieste", sezione="I", osservazione=base.OBSERVED,
                fonte=base.URL, sha256_fonte=base.DIGEST, iscrizioni=records)


def verbano_research(pairs, rows):
    """Preserve the single mixed identifier column for the exact applicant cohort."""
    import check_verbano_observation as base
    meta = OBSERVATIONS["verbano-cusio-ossola"]
    require(meta["role"] == "applicant" and meta["date_field"] == "application")
    require(meta["observed_on"] == base.OBSERVED and meta["url"] == base.URL)
    require(meta["sha256"] == base.DIGEST and meta["byte_size"] == base.SIZE)
    require(len(pairs) == len(rows) == meta["count"] == 73)
    records = []
    for pair, (name, stamp, cell) in zip(pairs, rows, strict=True):
        require(pair == (name, stamp) and name.strip())
        require("2012-01-01" <= stamp <= "2025-08-12" and date.fromisoformat(stamp).isoformat() == stamp)
        fields = linkage_fields(cell)
        require(fields["numero_11"] == cell and fields["controllo_numero"] is True)
        records.append(dict(denominazione=name, data_domanda=stamp, **fields))
    require(len({r["numero_11"] for r in records}) == 73)
    return dict(schema_version=2, prefettura="Verbano-Cusio-Ossola", osservazione=base.OBSERVED,
                fonte=base.URL, sha256_fonte=base.DIGEST, domande=records)


def replay(store, *, screening=None):
    from observation_history import retain
    result = {}
    for key in SOURCES:
        stage = "archive"
        try:
            meta = OBSERVATIONS[key]
            raw = store.read_digest_verified(meta["sha256"])
            require(len(raw)==meta["byte_size"] and companies.digest(raw)==meta["sha256"])
            stage = "layout"
            with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                path = Path(tmp)/"source"
                path.write_bytes(raw)
                siena_rows = [] if key == "siena" else None
                trieste_rows = [] if key == "trieste" else None
                isernia_rows = [] if key == "isernia" else None
                verbano_rows = [] if key == "verbano-cusio-ossola" else None
                vercelli_rows = [] if key == "vercelli" else None
                pairs = extract(key, raw, path, siena_rows=siena_rows, trieste_rows=trieste_rows,
                                isernia_rows=isernia_rows, verbano_rows=verbano_rows, vercelli_rows=vercelli_rows)
            stage = "projection"
            entries = project(key,pairs)
            body = companies.encode(entries)
            if key == "la-spezia" and screening is not None:
                stage = "field_screen"
                screening.update(screen_la_spezia(entries))
                stage = "reuse_audit"
                screening.update(spezia_audit(entries, raw, store))
                stage = "research_readback"
                research = research_applications(entries, pairs)
                metrics = research_linkage(research, raw)
                payload = companies.encode(research)
                screening["research"] = dict(sha256=retain(store, "observations", payload),
                                             rows=len(research["domande"]), size=len(payload), **metrics)
            if key in ("siena", "trieste", "isernia", "verbano-cusio-ossola", "vercelli") and screening is not None:
                stage = key + "_research_readback"
                if key == "trieste":
                    require(companies.digest(body) == "22abcf5c402b48e8acd75ee23192107b0ce2713617a66c63cc6e8e8d45e653b0")
                    dataset = trieste_research(pairs, trieste_rows)
                elif key == "verbano-cusio-ossola":
                    require(companies.digest(body) == "c82029da501a1a37d4e1758d9b2fcea31fa788fdf2652688d46bedadb9bbe584")
                    dataset = verbano_research(pairs, verbano_rows)
                elif key == "vercelli":
                    require(companies.digest(body) == "9618d7259509a15e427571ed36401b33e4fba8b1c8e849359190d42a46446db6")
                    dataset = listing_research(key, pairs, vercelli_rows)
                elif key == "isernia":
                    require(companies.digest(body) == "c9e1badbd2eba8e1f3340a3288c2aa9cdea195e1a61432edf77ad3f45b2c99d3")
                    dataset = listing_research(key, pairs, isernia_rows)
                else:
                    dataset = siena_research(pairs, siena_rows)
                records = dataset["domande" if key == "verbano-cusio-ossola" else "iscrizioni"]
                payload = companies.encode(dataset)
                numbers = [r["numero_11"] for r in records if r["numero_11"]]
                screening[key + "_research"] = dict(
                    sha256=retain(store, "observations", payload), size=len(payload), rows=len(records),
                    source_cells=sum(bool(r["campo_originale"]) for r in records),
                    numeric=len(numbers), distinct_numeric=len(set(numbers)),
                    passed=sum(r["controllo_numero"] is True for r in records),
                    alphanumeric=sum(bool(r["cf_alfanumerico"]) for r in records))
            stage = "retention"
            result[key] = dict(digest=retain(store,"observations",body),size=len(body),
                               rows=len(entries),names=sum(bool(e[2]["name"]) for e in entries))
        except Exception:
            result[key] = dict(unverified=stage)
    return result
