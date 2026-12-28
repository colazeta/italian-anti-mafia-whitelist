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


def extract(key, raw, path):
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
        require(base.review._audit(raw,base.DIGEST,base.SIZE,base.FIRST,selected=out)==base.REVIEWED)
    elif key == "isernia":
        import check_single_pdf_observation as base
        require(base.verify(key,path,count)==count)
        role, _, _, digest, size, first = base.pdf.PINS[key]
        base.pdf.profile_pinned(role,raw,digest,size,first,selected=out)
    elif key == "vercelli":
        import check_vercelli_observation as base
        pages = base._plumber(raw)
        rows = base._table(pages)
        require(rows==base._table(base._mupdf(raw)))
        require(base._count(rows,selected=out)==count)
        literal = [r[0] for i,p in enumerate(pages) for r in p[int(i==0):int(i==0)+base._BODY[i]]]
        names = {row[0]:name for row,name in zip(rows,literal,strict=True)}
        out = [(names[k],stamp) for k,stamp in out]
    elif key == "verbano-cusio-ossola":
        import check_verbano_observation as base
        with fitz.open(stream=raw,filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
            require(base._count(doc,*base._read(doc,other),selected=out)==count)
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
        for (name,keys,ok),(text,day) in zip(rows,cells,strict=True):
            if ok and len(keys)==1 and names[name]==ids[next(iter(keys))]==1:
                out.append((text,datetime.strptime(day,"%d.%m.%Y").date().isoformat()))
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
                pairs = extract(key,raw,path)
            stage = "projection"
            entries = project(key,pairs)
            body = companies.encode(entries)
            if key == "la-spezia" and screening is not None:
                stage = "field_screen"
                screening.update(screen_la_spezia(entries))
            stage = "retention"
            result[key] = dict(digest=retain(store,"observations",body),size=len(body),
                               rows=len(entries),names=sum(bool(e[2]["name"]) for e in entries))
        except Exception:
            result[key] = dict(unverified=stage)
    return result
