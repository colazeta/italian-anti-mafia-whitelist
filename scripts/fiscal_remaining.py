"""Additional bounded replays for the protected national fiscal audit."""
from collections import Counter, defaultdict
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from depth_workbooks import require, checked, PAIRS, pins, CaptureCatalogue, load_catalogued_capture


def rieti(raw, *, trace=None):
    import depth_rieti as r
    grid = r._grid(raw, "applicant")
    keys, _, _ = r._applications(grid)
    rows, shapes, hidden, formulas, errors, clean = grid
    header, columns = r._header(rows, shapes, "applicant")
    cf, vat = columns["tax_code"], columns["vat_number"]
    groups = defaultdict(list)
    for i, row in enumerate(rows[15:], 15):
        if type(row[7]) is not datetime:
            continue
        key = (r.prior.clean(row[0]), r.prior.clean(row[1]), row[7].date())
        if key in keys:
            require(i not in errors and all((i, j) not in hidden and (i, j) not in formulas for j in (cf, vat)))
            groups[key].append((i, (row[0], row[cf], row[vat])))
    require(set(groups) == keys and len(keys) == r._APPROVED)
    result = []
    for group in groups.values():
        require(len({fields for _, fields in group}) == 1)
        name, first, second = group[0][1]
        result.append((name, (first, second)))
    if trace is not None:
        require(trace == {})
        trace.update(groups=list(groups.values()), columns=columns, header=header,
                     labels=rows[header], hidden=hidden, clean=clean)
    return {"applicant": result}


def novara(listed, applicants):
    import depth_novara as n
    n.review(listed, applicants)
    rows, masked, formulas, _ = n._grid(listed, "listed")
    requests, hidden, cached, clean = n._grid(applicants, "applicant")
    accepted = []
    n._screen(rows, masked, formulas, requests, n._prior(requests, clean), fiscal=accepted)
    index = n._header(requests[0], n._APPLICATION)[2]
    groups = defaultdict(list)
    for i, row in enumerate(requests[1:], 2):
        if (n.previous.clean(row[0]) and n.previous.clean(row[1]) and isinstance(row[5], datetime)
                and n._START <= row[5].date() <= date(2026, 12, 21)):
            require(i not in hidden | cached)
            key = n.previous.clean(row[0]), n.previous.clean(row[1]), row[5].date()
            groups[key].append((row[0], row[index]))
    require(len(groups) == n._APPROVED and all(len(set(g)) == 1 for g in groups.values()))
    return {"listed": accepted, "applicant": [g[0] for g in groups.values()]}


def paired(area, store):
    import depth_replay as d
    with TemporaryDirectory() as root:
        path = Path(root)
        urls = [d.restore(store, path, item) for item in enumerate(d.receipts(area))]
        parts = [d.tables._read(path / f"{i:03d}.bin", d.tables.LIMIT) for i in range(len(urls))]
        d.verify_order(area, parts, urls)
    if area == "sondrio":
        import depth_sondrio as s
        s.review(parts[1:3], parts[4:6])
        out = {"listed": [], "applicant": []}
        s._review(s.applications._read(parts[1])[1:], s._listed(parts[2])[1:], fiscal=out)
        return out, {"listed": d.tables._hash(parts[2]), "applicant": d.tables._hash(parts[1])}
    import review_varese
    import depth_varese as v
    for i in (1, 13):
        review_varese.check_index(parts[i])
    review = v.review(parts[2:12], parts[14:24])
    rows = v._reconcile([v._read(raw, i)[1] for i, raw in enumerate(parts[2:12])])
    return {"listed": [(row[1], row[4]) for row in rows]}, {"listed": review["sha256"]}


def cells(value):
    values = value if isinstance(value, tuple) else (value,)
    require(all(v is None or type(v) in (str, int, float) for v in values))
    return " | ".join(v for v in values if isinstance(v, str))


AREAS = ("ragusa", "rieti", "novara", "la-spezia", "monza-e-della-brianza", "sondrio", "varese")
STRUCTURED_LITERAL_AREAS = frozenset(("sondrio", "varese"))


def literal_structuring_requested(message):
    count = message.split().count("[structured-literals]")
    require(count <= 1)
    return count == 1


def _structured_literal(area, value, raw, enabled):
    if not enabled or area not in STRUCTURED_LITERAL_AREAS:
        return None
    require(type(value) is str and raw == value and re.fullmatch(r"[0-9]{11}", value))
    from white_list_archive.publishing import companies
    require(companies.valid_number(value))
    return value


def capture_date_matches(item, manifest, receipt):
    # Job 160652169695 independently reproduced the older 244 applications.
    # This is a byte-identical recapture, not an edition-date change.
    if item["reference_date"] == manifest["captured_at"][:10]:
        return True
    return (item["source_key"] == "novara-observed-20261221"
            and item["authority_key"] == "novara" and item["population_scope"] == "applicant"
            and item["reference_date"] == "2026-12-21" and item["presences"] == 244
            and item["sha256"] == manifest["sha256"] == "7374d30bc6d5b7391bc19782b1c0890cfd9cd5a26176bda4739b335b04709edc"
            and manifest["captured_at"] == "2026-12-26T00:33:48.340938+00:00"
            and receipt["catalogue_record_sha256"] == "3ec33248ec2f986351daf8beffde737c4b8bf6b228b365c8323333aa21066115")


def replay(store, area, series, *, trace=None, structured_literals=False):
    require(type(structured_literals) is bool)
    require(trace is None or area == "rieti" and trace == {})
    selected = {s["population_scope"]: s for s in series if s["authority_key"] == area}
    if area in ("sondrio", "varese"):
        groups, digests = paired(area, store)
        require(set(groups) == set(selected))
        for role, item in selected.items():
            require(item["reference_date"] == "2026-12-26" and item["sha256"] == digests[role]
                    and item["digest_basis"] == ("semantic" if area == "varese" else "raw"))
    else:
        docs, evidence, receipts = [], [], []
        for (src, cid), pin in zip(PAIRS[area], pins(area), strict=True):
            manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=src, capture_id=cid)
            require(manifest["resource_url"] == manifest["resolved_url"] == pin["url"]
                    and manifest["sha256"] == pin["sha256"] and manifest["byte_size"] == pin["byte_size"])
            docs.append(checked(store.read_verified(manifest), pin))
            evidence.append(manifest)
            receipts.append(receipt)
        if area == "ragusa":
            import depth_ragusa as rg
            from depth_replay import bundle
            listed, applicant = selected["listed"], selected["applicant"]
            require(listed["digest_basis"] == "bundle" and listed["sha256"] == bundle(docs[:-1])
                    and all(m["captured_at"][:10] == listed["reference_date"] for m in evidence)
                    and applicant["digest_basis"] == "raw" and applicant["sha256"] == evidence[-1]["sha256"]
                    and applicant["source_url"] == evidence[-1]["resource_url"]
                    and applicant["reference_date"] == "2026-12-21")
            rg.review(*docs)
            grids = [rg._document(k, raw) for k, raw in zip(rg.census.COUNTS, docs, strict=True)]
            applications = grids[-1][0]
            accepted = set()
            rg._counts([(rows, legacy or all(signals)) for rows, legacy, signals in grids[:-1]],
                       applications, accepted)
            require(all(geometry and rg._text(left[-4]) == rg._text(right[-4])
                        for left, right, geometry, _, _ in applications))
            groups = {"listed": [(r[0], r[2]) for r in sorted(accepted)],
                      "applicant": [(row[0], row[-4]) for row, *_ in applications]}
        for role, item in selected.items():
            if area == "ragusa":
                continue
            proof = evidence[0 if role == "listed" else -1]
            require(item["digest_basis"] == "raw" and item["sha256"] == proof["sha256"]
                    and item["source_url"] == proof["resource_url"]
                    and capture_date_matches(item, proof, receipts[0 if role == "listed" else -1]))
        if area == "rieti":
            groups = rieti(docs[-1], trace=trace)
        elif area == "novara":
            groups = novara(*docs)
        elif area == "la-spezia":
            import depth_la_spezia as sp
            groups = {"listed": []}
            sp.review_metrics(sp.diagnostics(*docs, fiscal=groups["listed"]))
            # The separate 13 applications remain on their existing receipt.
            require(set(selected) == {"listed", "applicant"})
            del selected["applicant"]
        elif area == "monza-e-della-brianza":
            import depth_monza as mb
            groups = {"listed": [], "applicant": []}
            mb.review_metrics(mb.diagnostics(*docs, fiscal=groups))
    require(set(groups) == set(selected))
    output = []
    for role, entries in groups.items():
        item = selected[role]
        require(item["coverage"] == "documentary_only" and len(entries) == item["presences"])
        for name, value in entries:
            require(isinstance(name, str) and name.strip())
            raw = cells(value)
            row = dict(item, name=name, identifier_field_raw=raw)
            literal = _structured_literal(area, value, raw, structured_literals)
            if literal is not None:
                row["identifiers"] = [literal]
            output.append(row)
    if trace is not None:
        require(sum(1 for s in series if s["authority_key"] == area) == 1)
        trace.update(item=selected["applicant"], manifest=evidence[-1], receipt=receipts[-1])
    return output


# Rieti application series from the public 21 December selection. The old
# national projection deliberately retains only strings and has no column roles.
RIETI_SELECTION = "3d72c2694c7721f92fd10ee3d7459d22e1b10fee9c6d639ad53721a0e0dd1290"


def _integer_literals(clean):
    """Only direct integers in the already checked sheet, without any formatting repair."""
    with ZipFile(BytesIO(clean)) as archive:
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        styles = ET.fromstring(archive.read("xl/styles.xml"))
    numbers = {x.get("numFmtId"): x.get("formatCode") for x in styles.findall("{*}numFmts/{*}numFmt")}
    allowed = set()
    for i, style in enumerate(styles.find("{*}cellXfs")):
        fmt = style.get("numFmtId", "0")
        if ((fmt not in numbers and fmt in {"0", "1", "49"})
                or numbers.get(fmt) in {"0", "General", "@", "00000000000"}):
            allowed.add(str(i))
    return {c.get("r"): c.findtext("{*}v") for c in sheet.iterfind(".//{*}c")
            if c.get("t", "n") == "n" and c.get("s", "0") in allowed
            and c.find("{*}f") is None and len(c.findall("{*}v")) == 1
            and re.fullmatch("[0-9]{11}", c.findtext("{*}v") or "")}


def _literal(role, value, addresses, integers):
    from white_list_archive.publishing import companies
    from white_list_archive.semantic.fiscal_audit import valid_cf

    if type(value) is int:
        token = str(value)
        if any(integers.get(cell) != token for cell in addresses):
            return None
    elif type(value) is str:
        token = value.strip(" \t\r\n\u00a0")
        if not token.isascii():
            return None
    else:
        return None
    if companies.valid_number(token) or role == "cf" and valid_cf(token.upper()):
        return dict(role=role, cells=addresses, raw=value, literal=token)
    return None


def _rieti_fields(trace, rows):
    """Keep the original row groups and all one-based locators, without secondary fields."""
    from white_list_archive.semantic import fiscal_audit as fiscal

    columns, header = trace["columns"], trace["header"]
    require(columns["name"] == 0 and columns["registered_office"] == 1)
    roles = {"cf": columns["tax_code"], "vat": columns["vat_number"]}
    require(not any((header, j) in trace["hidden"] for j in (0, 1, *roles.values())))
    integers = _integer_literals(trace["clean"])
    labels = {role: dict(cell=f"{chr(65+j)}{header+1}", text=trace["labels"][j])
              for role, j in roles.items()}
    fields, counts = [], Counter()
    for group, row in zip(trace["groups"], rows, strict=True):
        name, first, second = group[0][1]
        require(row == dict(trace["item"], name=name, identifier_field_raw=cells((first, second))))
        before = fiscal.measure([row])
        retained = []
        for n, (role, column) in enumerate(roles.items(), 1):
            addresses = [f"{chr(65+column)}{i+1}" for i, _ in group]
            values = [physical[n] for _, physical in group]
            if any(type(value) is not type(values[0]) for value in values):
                continue
            field = _literal(role, values[0], addresses, integers)
            if field:
                retained.append(field)
                counts[role] += not before[role + "_valid"]
        if retained:
            fields.append(dict(rows=[i+1 for i, _ in group], fields=retained))
            counts["newly_valid"] += not before["valid_rows"]
    return labels, fields, counts


def retain_rieti(store, trace, supplement):
    """Retain a disjoint, literal column projection. Never replace the frozen fiscal series."""
    from recover_five_cells import _retain
    from white_list_archive.publishing import companies
    from white_list_archive.semantic import fiscal_audit as fiscal

    item, receipt, manifest = trace["item"], trace["receipt"], trace["manifest"]
    require(companies.digest(companies.encode(item)) == RIETI_SELECTION
            and (receipt["source_key"], receipt["capture_id"]) == PAIRS["rieti"][-1]
            and receipt["sha256"] == item["sha256"] == manifest["sha256"]
            and receipt["byte_size"] == manifest["byte_size"]
            and re.fullmatch("[0-9a-f]{64}", receipt["catalogue_record_sha256"]))
    rows = [r for r in supplement if r["authority_key"] == "rieti"]
    require(len(rows) == item["presences"])
    labels, fields, counts = _rieti_fields(trace, rows)
    require(fields)
    payload = dict(schema_version=1, method="rieti_applicant_columns_v1",
                   selection=item, original_bytes=manifest["byte_size"], captured_at=manifest["captured_at"],
                   capture_source_key=receipt["source_key"], capture_id=receipt["capture_id"],
                   catalogue_record_sha256=receipt["catalogue_record_sha256"],
                   sheet="xl/worksheets/sheet1.xml", headers=labels, positions=fields,
                   binding_approved=False, publication_approved=False)
    # Do not expose a small increase or make a small remainder recoverable.
    old = fiscal.measure(rows)

    def gain(key, total):
        delta = counts[key]
        require(0 <= delta <= total)
        return None if 0 < delta < 10 or 0 < total-delta < 10 else delta

    report = dict(presences=len(rows), publications=0,
                  added_cf=gain("cf", len(rows) - old["cf_valid"]),
                  added_vat=gain("vat", len(rows) - old["vat_valid"]),
                  newly_valid=gain("newly_valid", len(rows) - old["valid_rows"]))
    snapshot, reused = _retain(store, payload)
    return dict(report, snapshot=snapshot, reused=reused)
