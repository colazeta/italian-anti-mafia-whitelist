"""Separate document transcription, calendar interpretation and edition selection."""
from collections import Counter, defaultdict
from datetime import date
import re
from white_list_archive.publishing import companies
from white_list_archive.publishing.source_positions import literal
from check_first_observations import clean

MONTHS = "GENNAIO FEBBRAIO MARZO APRILE MAGGIO GIUGNO LUGLIO AGOSTO SETTEMBRE OTTOBRE NOVEMBRE DICEMBRE".split()
MONTH = {k: i for i, word in enumerate(MONTHS, 1) for k in (word, word[:3])}


def interpret(value):
    text = " ".join(str(value or "").upper().split())
    if not text:
        return None, "empty"
    m = re.fullmatch(r"(\d{1,2})[\s./-]+(\d{1,2}|[A-Z]+)[\s./-]+(\d{4}|\d{2})", text)
    if m:
        d, month, year = m.groups()
        month = int(month) if month.isdigit() else MONTH.get(month)
        if not month:
            return None, "month"
        year = int(year) + (2000 if len(year) == 2 else 0)
    elif re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        year, month, d = text.split("-")
    else:
        return None, "syntax"
    try:
        day = date(int(year), int(month), int(d))
    except ValueError:
        return None, "calendar"
    if not 2012 <= day.year <= 2028 and m and len(m[3]) == 2:
        return None, "century"
    return day.isoformat(), "parsed"


def classify(meta, pages, evidence, links):
    layout = meta["layout"]
    width, seat, column = layout[:3]
    name = layout[3] if len(layout)>3 else 0
    status = layout[4] if len(layout)>4 else None
    limit = "2028-12-21" if meta.get("date_field") == "expiry" else meta["observed_on"]
    selected = {(p,r) for p,r,_ in links}
    results = []
    for p, page in enumerate(pages):
        for t, table in enumerate(page):
            for r, row in enumerate(table):
                if not t and (p,r) in selected:
                    continue
                stamp = None
                if t or len(row) != width:
                    reason = "other_grid"
                else:
                    stamp, reason = interpret(row[column])
                    fields = [clean(v) for v in row]
                    agrees = evidence.get((p,r), (False,False))
                    if any(x in fields[column] for x in ("DATA","SCADENZA","DECORRENZA")):
                        reason = "header"
                    elif not fields[name]:
                        reason = "no_name"
                    elif status is not None and fields[status] != "ISCRITTA":
                        reason = "different_status"
                    elif not agrees[1]:
                        reason = "date_conflict"
                    elif stamp and not "2012-01-01" <= stamp <= limit:
                        reason = "outside_period"
                    elif not agrees[0]:
                        reason = "name_conflict"
                    elif stamp:
                        reason = "second_pass" if fields[seat] else "optional_seat"
                results.append([p,t,r,reason,stamp])
    return results


def project(key, meta, accepted, links, evidence):
    day = meta["observed_on"]
    source = key+"-observed-"+day.replace("-","")
    layout = meta["layout"]
    field = layout[3] if len(layout)>3 else 0
    by_row = {(p,r):(row,stamp.date().isoformat()) for p,r,row,stamp in accepted}
    groups = defaultdict(list)
    for p,r,token in links:
        groups[token].append((p,r))
    if len(groups) != meta["count"]:
        raise ValueError("Documentary count drift")
    entries = []
    listed = meta["role"] == "listed"
    status = "documented_listing" if listed else "documented_request"
    for ordinal, coordinates in enumerate(groups.values(), 1):
        readings = set()
        dates = set()
        for pair in coordinates:
            row, stamp = by_row[pair]
            if not evidence[pair][1]:
                raise ValueError("Date conflict")
            dates.add(stamp)
            if evidence[pair][0]:
                readings.add(" ".join(row[field].split()))
        stamp, = dates
        name = next(iter(readings)) if len(readings) == 1 else ""
        form = literal(name, companies)
        expiry = meta.get("date_field") == "expiry"
        item = dict(position=f"{source}/{day}/{ordinal}", name=name if form is not None else "",
                    identifier="", source_codes=[], sections=[], form=form or "",
                    listed=stamp if listed and not expiry else "", expiry=stamp if expiry else "",
                    application="" if listed else stamp, status=status, status_text=status)
        entries.append([source, day, item])
    return companies.encode(sorted(entries,key=companies.encode))
