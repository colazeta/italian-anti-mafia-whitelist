"""Private fiscal reconciliation of pinned national and documentary sources."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re

from white_list_archive.publishing import presences
from white_list_archive.semantic.fiscal_audit import key
from depth_workbooks import require

TRIALS = {"como": "como-2026-12-15", "biella": "biella-2026-12-14",
          "oristano": "oristano-2026-12-09"}
AREAS = (*TRIALS, "verona", "vibo-valentia", "teramo", "latina", "rovigo")


def body(store, digest):
    raw = store.read_digest_verified(digest)
    require(0 < len(raw) <= 8_000_000 and sha256(raw).hexdigest() == digest)
    return raw


def trial_rows(store, area, selected):
    from white_list_archive.parsers import biella_html, como_html, selective
    from white_list_archive.publishing.documentary_depth import ORISTANO_TRIAL
    stem = TRIALS[area]
    trial = json.loads((Path("data/publication/archive_trials") / (stem + ".json")).read_bytes())
    require(presences.fingerprint(trial) == (ORISTANO_TRIAL if area == "oristano" else presences.SELECTION[stem]))
    out = []
    for cfg in trial["config"]["sources"]:
        item = selected[cfg["population_scope"]]
        require(key(cfg) == key(item) and cfg["sha256"] == item["sha256"])
        delta = trial["changes"][cfg["source_key"]]
        if area == "oristano":
            from white_list_archive.parsers import oristano_ods as od
            raw = body(store, item["sha256"])
            selective.read(raw, cfg)
            book = od.intake._read_book(raw, cfg["population_scope"])
            records, report = od._project(book, cfg["population_scope"])
            require(report["trial_structure_verified"])
            rows = [dict(item, name=r.name, identifier_field_raw=r.raw_identifier)
                    for _, r in zip(records, book.records, strict=True) if r.header_bound]
        else:
            from compare_selected_routes import PAIRS, read
            src, route, pin, _ = PAIRS[cfg["source_key"]]
            require(src == cfg["source_key"] and pin[1] == item["sha256"])
            raw, _ = read(store, src, route, pin)
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "pinned.html"
                path.write_bytes(raw)
                parser = (biella_html if area == "biella" else como_html).PARSERS[cfg["parser"]]
                rows = parser(path, cfg).records
            require(all(key(r) == key(item) for r in rows))
            require(Counter(r["source_status"] for r in rows) == delta["statuses"])
        require(len(rows) == item["presences"])
        out.extend(rows)
    require(len(out) == sum(s["presences"] for s in selected.values()))
    return out


def verona(raw):
    import check_verona_observation as v
    import fitz
    import pdfplumber
    from io import BytesIO
    require(len(raw) == v.SIZE and sha256(raw).hexdigest() == v.DIGEST)
    literal = []
    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        require(v._read(doc, other, fiscal=literal) == len(literal) == 214)
    return {"applicant": literal}


def vibo(docs):
    import vibo_successor_review as v
    result = {}
    for role, raw in docs.items():
        _, digest, size = v.PINS[role][1]
        require(len(raw) == size and sha256(raw).hexdigest() == digest)
        result[role] = []
        report = v.document_profile(raw, role, fiscal=result[role])
        review = report["application_review" if role == "applicant" else "listing_review"]
        require(review["candidate_keys"] == len(result[role]))
    return result


def replay(store, area, series):
    items = [s for s in series if s["authority_key"] == area]
    selected = {s["population_scope"]: s for s in items}
    require(items and len(items) == len(selected) and all(s["digest_basis"] == "raw" for s in items))
    if area in TRIALS:
        return trial_rows(store, area, selected)
    docs = {role: body(store, s["sha256"]) for role, s in selected.items()}
    if area == "verona":
        groups = verona(docs["applicant"])
    elif area == "vibo-valentia":
        groups = vibo(docs)
    elif area == "teramo":
        groups = teramo(docs["applicant"])
    else:
        groups = word_pair(area, docs)
    require(set(groups) == set(selected))
    rows = []
    for role, entries in groups.items():
        require(len(entries) == selected[role]["presences"])
        for name, value in entries:
            require(isinstance(name, str) and name.strip() and isinstance(value, str))
            rows.append(dict(selected[role], name=name, identifier_field_raw=value))
    return rows


def teramo(raw):
    from datetime import date
    from io import BytesIO
    import fitz
    import pdfplumber
    import check_first_observations as original
    from white_list_archive.publishing.observations import OBSERVATIONS
    from white_list_archive.acquisition import new_authority_archive_probe as probe
    meta = OBSERVATIONS["teramo"]
    require(len(raw) == meta["byte_size"] and sha256(raw).hexdigest() == meta["sha256"])
    groups = {}
    with TemporaryDirectory() as root:
        path = Path(root) / "applications.pdf"
        path.write_bytes(raw)
        selected = list(original.pdf_rows(path, *meta["layout"], coordinates=True))
        with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
            tables = [page.find_tables()[0] for page in other.pages]
            headers = set()
            for table in tables:
                for line in table.extract()[:3]:
                    if len(line) == 9:
                        cols = probe._header_role_columns([c or "" for c in line])
                        if "identifier" in cols:
                            headers.add(tuple(cols["identifier"]))
            require(len(headers) == 1)
            indices, = headers
            require(indices and not set(indices) & {0, 1, 7})
            for page, ordinal, row, stamp in selected:
                if not date(2012, 1, 1) <= stamp.date() <= date(2026, 12, 21):
                    continue
                identity = original.clean(row[0]), original.clean(row[1]), stamp.date()
                cells = tables[page].rows[ordinal].cells
                values = []
                for i in indices:
                    require(cells[i] is not None)
                    literal = row[i] or ""
                    require(original.clean(literal) == original.clean(doc[page].get_textbox(fitz.Rect(cells[i]))))
                    values.append(literal)
                value = " | ".join(values)
                require(groups.setdefault(identity, value) == value)
    return {"applicant": [(k[0], v) for k, v in groups.items()]}


def word_pair(area, docs):
    import depth_latina as lat
    import depth_rovigo as rov
    w = rov.word
    listed, apps = docs["listed"], docs["applicant"]
    output = {"listed": [], "applicant": []}
    if area == "latina":
        lat.review(listed, apps)
        lat._screen(lat._grids(listed, "listed"), lat._grids(apps, "applicant"), fiscal=output["listed"])
        # The baseline has zero held or repeated keys. Retain the exact shared
        # seven-cell rows only, with the same physical position and bindings.
        def candidates(reader):
            rows, outside = reader(apps)
            _, items, _ = w._reconcile(rows, outside, "applicant")
            result = {}
            for pos, raw, cols in items:
                fields = ("name", "identifier", "application_date")
                if len(raw) != 7 or any(len(cols.get(f, [])) != 1 for f in fields):
                    continue
                indexes = tuple(cols[f][0] for f in fields)
                if len(set(indexes)) != 3:
                    continue
                line = list(map(w._normal, raw))
                name, code, day = (line[i] for i in indexes)
                dates = list(w._dates(day))
                if (name and w._IDS.fullmatch(code) and w._DATE.fullmatch(day) and len(dates) == 1
                        and dates[0][0] and "2012-01-01" <= dates[0][0] <= "2026-12-25"):
                    line[indexes[2]] = dates[0][0]
                    result[pos] = indexes, tuple(line)
            return result
        left, right = candidates(w._native), candidates(w._docbook)
        shared = {(line[idx[0]], line[idx[1]], line[idx[2]]) for pos, (idx, line) in left.items()
                  if right.get(pos) == (idx, line)}
        require(len(shared) == 202)
        output["applicant"] = [(name, code) for name, code, _ in sorted(shared)]
    else:
        rov.review(listed, apps)
        veto = rov._legacy(listed, apps)
        rov._screen(w._native(apps), rov._writer(apps), veto, fiscal=output["applicant"])
        # The ordered single-gap test in _legacy binds the whole docbook side.
        pools = []
        for reader in (w._native, w._docbook):
            rows, outside = reader(listed)
            physical = [tuple(map(w._normal, line)) for line in rows]
            pools.append(Counter(code.upper() for row in physical for value in row
                                 for code in w._IDS.findall(value)))
        _, items, _ = w._reconcile(rows, outside, "listed")
        for pos, raw, cols in items:
            fields = ("name", "identifier", "listing_date")
            if len(raw) != 8 or any(len(cols.get(f, [])) != 1 for f in fields):
                continue
            idx = tuple(cols[f][0] for f in fields)
            name, code, day = (physical[pos][i] for i in idx)
            if (len(set(idx)) == 3 and name and w._IDS.fullmatch(code)
                    and all(pool[code.upper()] == 1 for pool in pools)
                    and re.fullmatch(r"[0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}", day)):
                stamp = next(w._dates(day), (None,))[0]
                if stamp and "2012-01-01" <= stamp <= "2026-12-21":
                    output["listed"].append((name, code))
    return output
