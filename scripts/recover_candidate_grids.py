"""Private v3 countercheck of two grids. Keep the v2 replay byte-for-byte unchanged."""
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
import gzip
import io
import json
import logging
import os
from pathlib import Path
import re
import traceback
import subprocess

import pdfplumber

import review_candidate_receipts as prior
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies, official_names, source_positions
from white_list_archive.publishing.companies import valid_number
from white_list_archive.semantic.fiscal_audit import valid_cf
from white_list_archive.storage.private_observations import save_snapshot

from recover_candidate_cells import Evidence, FIRST_REVISION, GRIDS, IMAGE_REVIEW, label
from recover_candidate_cells import RETAINED as FIRST


MARKER = "[recover-grids-52385071265]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
# Additional private digests from run 52423436679 / job 162164909847.
SECOND_REVISION = "2f36555eeb6a5a239881a1d5bed852e5b877f544"
SECOND = {
    "sassari-combined": ("9f9a6330ee7318e475fd4723c0110893cda4abed74c8588b40c3448b5a2bd72e", 512, 9),
    "ascoli-piceno-listed": ("6d728c273ddfad549953e845dbc38f6b9ee2dbb91ca9094218020d099a72ca6e", 256, 7),
}
RETAINED = {**FIRST, **SECOND}
RETRY = {"gorizia-applicants", "foggia-listed"}


def retained(store, source, identity, receipt, job):
    digest, pairs, holds = RETAINED[source]
    response = store.client.get_object(
        Bucket=store.config.bucket, Key=f"history/v1/observations/{digest}.json.gz")
    with closing(response["Body"]) as stream:
        with gzip.GzipFile(fileobj=stream) as f:
            raw = f.read(10_000_001)
    if len(raw) > 10_000_000 or sha256(raw).hexdigest() != digest:
        raise ValueError("Invalid private object")
    obj = json.loads(raw)
    version, revision = (2, SECOND_REVISION) if source in SECOND else (1, FIRST_REVISION)
    expected = dict(schema_version=1, method=f"physical_cell_review_52385071265_v{version}",
                    revision=revision, prior_revision=prior.CODE, job=job,
                    hypothesis=source, refusal=receipt["payload_sha256"],
                    capture_manifest_sha256=receipt["capture_manifest_sha256"],
                    capture_id=receipt["capture_id"], document_sha256=identity["document_sha256"])
    if (any(type(obj[k]) is not type(v) or obj[k] != v for k, v in expected.items())
            or any(obj[k] is not False for k in ("publication_approved", "edition_verified", "binding_approved"))
            or type(obj["cells"]) is not list or type(obj["held"]) is not list
            or len(obj["cells"]) != pairs or len(obj["held"]) != holds):
        raise ValueError("Different receipt or snapshot")
    return dict(hypothesis=source, retained_pairs=pairs, held_fields=holds, snapshot=digest, reused=True)


# Only in the two frozen grids. A full fiscal token must be read as such,
# not composed from spaces, separate cells, name matches or previous editions.
_FISCAL_LABEL = r"(?:codicefiscale|codfiscale|codfisc|cf|partitaiva|piva|pi)"
_FISCAL_HEADER = re.compile(_FISCAL_LABEL + r"(?:(?:o|e|eo|oppure|&)?" + _FISCAL_LABEL + r")?")
_NAME_HEADER = re.compile(r"ragionesociale(?:dellimpresa)?|denominazione(?:sociale|impresa|dellimpresa|ditta|aziendale)?|ditta|impresa")
_TOKEN = re.compile(r"[0-9]{11}|" + source_positions.PERSONAL.pattern, re.I | re.ASCII)
_FORMS = re.compile(r"\b(?:" + "|".join((companies.FORMS | official_names.PARTNERS).values()) + r")\b")
_STATUS = re.compile(
    r"\b(?:I?IN *CORSO|ISCRIZIONE|ISCRITT[IAOE]|DOMAND[AE]|ISTANZ[AE]|RINNOV[OA]|RINNOVAT[AO]|"
    r"AGGIORNAMENTO|ISTRUTTORIA|IN ATTESA|IN VERIFICA|SOSPENSIONE|SOSPES[AO]|REVOC[AO]|CANCELLAT[AO]|"
    r"SCADUT[AO]|CESSAT[AO]|LIQUIDAZIONE|FALLIMENTO|CONCORDATO|RICHIEDENTE|SEZIONE|PAGINA|STATO|"
    r"SEDE|NOTE|PREFETTURA|NOMINATIVO|ATTIVITA|DENOMINAZIONE|RAGIONE SOCIALE)\b")


def _name_check(raw, other):
    name = _clean(raw)
    if name != _clean(other):
        return "readers"
    if not name:
        return "absent"
    folded = companies._fold(name)
    if (_STATUS.search(folded) or source_positions.OUTCOME.fullmatch(name)
            or _NAME_HEADER.fullmatch(label(name)) or _FISCAL_HEADER.fullmatch(label(name))):
        return "label_or_status"
    if "/" in name or len(_FORMS.findall(folded)) > 1:
        return "multiple"
    form = source_positions.literal(name, companies)
    if (source_positions.MIXED.search(folded) or official_names.MIXED.search(folded)
            or form is None or (_FORMS.search(folded) and not form)):
        return "mixed_or_unreadable"
    return "literal"


def _fiscal_check(raw, other):
    value = _clean(raw)
    if value != _clean(other):
        return "readers", None
    if not value:
        return "absent", None
    tokens = _TOKEN.findall(value)
    if len(tokens) > 1:
        return "multiple", None
    if not tokens:
        return ("interrupted" if _TOKEN.fullmatch(value.replace(" ", "")) else "shape"), None
    token, = tokens
    prefix = value.removesuffix(token)
    if prefix and (prefix[-1] not in " .:" or not _FISCAL_HEADER.fullmatch(label(prefix))):
        return "mixed", None
    if not (valid_number(token) or valid_cf(token.upper())):
        return "checksum", None
    return ("labelled" if value != token else "literal"), token


def _header(cells, listed):
    if listed:
        return prior.pdf.explicit_header(cells, "listed")
    # Two field labels are enough for a private pair. Never infer the
    # administrative date, or borrow the heading of a different table.
    labels = [re.sub(r"[()]", "", label(c)) for c in cells]
    names = [i for i, t in enumerate(labels) if _NAME_HEADER.fullmatch(t)]
    ids = [i for i, t in enumerate(labels) if _FISCAL_HEADER.fullmatch(t)]
    if (len(names) == len(ids) == 1 and not any(
            "scadenz" in t or re.match(r"data(?:di|d)?(?:prima)?iscriz", t) for t in labels)):
        return len(cells), names[0], ids[0]


def _headers(rows, listed):
    for i, row in enumerate(rows):
        if not any(map(_clean, row)):
            continue
        direct = _header([_clean(c) for c in row], listed)
        if direct:
            yield i, 1, direct
        elif not listed and i < 5 and i + 1 < len(rows):
            joined = [_clean(_clean(a) + " " + _clean(b)) for a, b in zip(row, rows[i+1], strict=True)]
            combined = _header(joined, False)
            if combined and any(_clean(row[j]) and _clean(rows[i+1][j]) for j in combined[1:]):
                yield i, 2, combined


def _same_columns(boxes, header, height, index, slots):
    """Both cells must match the labelled spans and occupy just one physical row."""
    name, code = (boxes[index][j] for j in slots)
    if not name or not code or name[1::2] != code[1::2] or min(name[2], code[2]) > max(name[0], code[0]):
        return False
    if index+1 < len(boxes) and any(b and b[1] < name[3] for b in boxes[index+1]):
        return False
    for j in slots:
        for h in range(header, header+height):
            anchor = boxes[h][j]
            if not anchor or anchor[::2] != boxes[index][j][::2] or anchor[3] > name[1]:
                return False
    return True


def _intersection(boxes, start, i, layout, row, second, reread):
    """Foggia only. A snapped grid can report the same physical field at two indexes.

    Check the entire horizontal partition, both labelled dates and a fresh
    reading strictly inside the common width. Never select by token content.
    """
    top, body = ([(j, box) for j, box in enumerate(boxes[k]) if box] for k in (start, i))
    if not reread or len(top) != len(body) or not top or not all(
            b[1::2] == line[0][1][1::2] and (k == 0 or line[k-1][1][2] == b[0])
            for line in (top, body) for k, (_, b) in enumerate(line)):
        return "geometry", None
    if top[0][1][3] > body[0][1][1] or (
            i+1 < len(boxes) and any(b and b[1] < body[0][1][3] for b in boxes[i+1])):
        return "geometry", None
    mapped, common = {}, {}
    for (j, a), (k, b) in zip(top, body, strict=True):
        left, right = max(a[0], b[0]), min(a[2], b[2])
        if (max(abs(a[0]-b[0]), abs(a[2]-b[2])) > 6
                or right-left < .9 * max(a[2]-a[0], b[2]-b[0])
                or (j != k and (boxes[i][j] or boxes[start][k]))):
            return "geometry", None
        mapped[j], common[j] = k, (left, b[1], right, b[3])
    if not all(j in mapped for j in layout[1:]):
        return "geometry", None
    n, f, begin, end = (mapped[j] for j in layout[1:])
    dates = [prior.pdf._calendar(_clean(row[j]), "foggia") for j in (begin, end)]
    if (not all(dates) or dates[1] < dates[0]
            or any(_clean(row[j]) != _clean(second[j]) for j in (begin, end))):
        return "geometry_dates", None
    bounds = [common[j] for j in layout[1:3]]
    for rect, col in zip(bounds, (n, f), strict=True):
        readings = reread(rect)
        if (len(readings) != 2 or not _clean(row[col])
                or any(_clean(v) != _clean(row[col]) for v in readings)):
            return "geometry_intersection", None
    return None, (n, f, bounds)


def checked_grid(evidence, key, page, table_no, rows, other, boxes, reread=None):
    """Count all rows and independently check each rectangle before retaining text."""
    counts = evidence.counts
    listed = key == "foggia-listed"
    if (not rows or len({len(r) for r in rows}) != 1 or not 1 <= len(rows[0]) <= 24
            or [len(r) for r in rows] != [len(r) for r in other]
            or [len(r) for r in rows] != [len(r) for r in boxes]):
        raise ValueError("Unexpected grid shape")
    candidates = list(_headers(rows, listed))
    if listed and (len(candidates) != 1 or len(rows[0]) != 9):
        raise ValueError("Foggia header")
    start, height, layout = candidates[0] if len(candidates) == 1 else (0, 0, None)
    if listed:
        if getattr(evidence, "foggia_columns", layout) != layout:
            raise ValueError("Foggia header")
        evidence.foggia_columns = layout
        counts["prefix_rows"] += start
    counts["headers"] += height
    blocked = None
    if not layout:
        blocked = "ambiguous_header" if candidates else "missing_header"
    elif (list(_headers(other, listed)) != candidates or any(
            "".join(_clean(rows[h][j]).split()) != "".join(_clean(other[h][j]).split())
            for h in range(start, start + height) for j in layout[1:] if j is not None)):
        blocked = "header_readers"
    else:
        counts["confirmed_headers"] += 1
        counts[f"name_column_{layout[1]+1}"] += 1
        counts[f"fiscal_column_{layout[2]+1}"] += 1
    for i, (row, second) in enumerate(zip(rows, other, strict=True)):
        counts[f"width_{len(row)}"] += 1
        counts["primary_blank"] += int(not any(map(_clean, row)))
        for j, cell in enumerate(row, 1):
            if _NAME_HEADER.fullmatch(label(cell)):
                counts[f"name_label_{j}"] += 1
            if _FISCAL_HEADER.fullmatch(label(cell)):
                counts[f"fiscal_label_{j}"] += 1
            elif re.search("codicefisc|partitaiva|piva|cfpi", label(cell)):
                counts[f"partial_fiscal_label_{j}"] += 1
            if valid_number(_clean(cell)):
                counts[f"valid_number_{j}"] += 1
                counts["valid_number_confirmed"] += int(_clean(cell) == _clean(second[j-1]))
            elif _clean(cell).isascii() and valid_cf(_clean(cell).upper()):
                counts[f"valid_alpha_{j}"] += 1
            elif _TOKEN.search(_clean(cell)):
                counts[f"other_token_{j}"] += 1
        if start <= i < start + height:
            continue
        if not any(map(_clean, row)) and not any(map(_clean, second)):
            counts["blank"] += 1
            continue
        loc = page, table_no, i+1
        if i < start or blocked:
            evidence.add(loc, None, None, "prefix" if i < start else blocked)
            continue
        n, f = layout[1:3]
        geometry = bounds = None
        if not _same_columns(boxes, start, height, i, (n, f)):
            geometry = "geometry"
            if listed:
                geometry, result = _intersection(boxes, start, i, layout, row, second, reread)
                if result:
                    n, f, bounds = result
                    counts["confirmed_intersections"] += 1
        name_state = _name_check(row[n], second[n])
        fiscal_state, token = _fiscal_check(row[f], second[f])
        counts["name_" + name_state] += 1
        counts["fiscal_" + fiscal_state] += 1
        if any(_NAME_HEADER.fullmatch(label(source[j])) or _FISCAL_HEADER.fullmatch(label(source[j]))
               for source in (row, second) for j in (n, f)):
            blocked = "unexpected_heading"
        if blocked:
            reason = blocked
        elif geometry:
            reason = geometry
        elif any(_TOKEN.search(_clean(c)) for source in (row, second) for j, c in enumerate(source) if j != f):
            reason = "additional_identifier"
        elif name_state != "literal":
            reason = "name_" + name_state
        elif token is None:
            reason = "fiscal_" + fiscal_state
        else:
            reason = None
        evidence.add(loc, row[n], token, reason)
        if evidence.rows and evidence.rows[-1]["position"] == loc:
            evidence.rows[-1].update(header=[start+1, height], columns=[n+1, f+1],
                                     rectangles=[boxes[i][n], boxes[i][f]], fiscal_cell_raw=row[f])
            if bounds:
                evidence.rows[-1].update(header_columns=[j+1 for j in layout[1:3]], intersections=bounds)
                counts["retained_intersections"] += 1


def _countercheck(table, text, width, height):
    def bounded(box):
        left, top, right, bottom = box
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError("Rectangle bounds")
        value = text.get_text_bounded(left, height-bottom, right, height-top, errors="strict")
        if len(value) > 10_000:
            raise ValueError("Text bounds")
        return value

    def reread(box):
        return table.page.crop(box).extract_text(), bounded(box)

    boxes = [row.cells for row in table.rows]
    other = [[bounded(b) if b else None for b in row] for row in boxes]
    return other, boxes, reread


def pdf_evidence(key, content, evidence):
    import pypdfium2
    from white_list_archive.acquisition.first_edition import _PDFIUM
    if key not in RETRY or not content.startswith(b"%PDF-") or len(content) > prior.pdf.MAX_BYTES:
        raise ValueError("Unexpected grid input")
    with pdfplumber.open(io.BytesIO(content)) as doc, _PDFIUM, closing(pypdfium2.PdfDocument(content)) as ref:
        pages = len(doc.pages)
        if pages != GRIDS[key][0] or len(ref) != pages:
            raise ValueError("Page count")
        c = evidence.counts
        c["pages"] = pages
        for p, page in enumerate(doc.pages, 1):
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError("Page bounds")
            with closing(ref[p-1]) as rendered, closing(rendered.get_textpage()) as text:
                width, height = rendered.get_size()
                if (page.rotation != 0 or rendered.get_rotation() != 0
                        or tuple(page.bbox) != (0, 0, page.width, page.height)
                        or abs(width-page.width) > .25 or abs(height-page.height) > .25
                        or not 0 <= text.count_chars() <= 250_000):
                    raise ValueError("Independent page bounds")
                tables = page.find_tables()
                if len(tables) != 1 and not (key == "gorizia-applicants" and 1 < len(tables) <= 32):
                    raise ValueError("Table count")
                for number, table in enumerate(tables, 1):
                    rows = table.extract()
                    c["physical"] += len(rows)
                    c["cells"] += sum(map(len, rows))
                    if (c["physical"] > GRIDS[key][1] or c["cells"] > GRIDS[key][2]
                            or any(len(cell or "") > 10_000 for row in rows for cell in row)):
                        raise ValueError("Independent grid bounds")
                    checked_grid(evidence, key, p, number, rows, *_countercheck(table, text, width, height))
            page.close()
        if (pages, c["physical"], c["cells"]) != GRIDS[key]:
            raise ValueError("Frozen grid changed")
        if (len(evidence.rows) + len(evidence.held) + c["headers"] + c["blank"] != c["physical"]
                or (key == "foggia-listed" and (c["prefix_rows"], c["primary_blank"], c["headers"]) != (120, 0, pages))
                or (key == "gorizia-applicants" and
                    (c["width_6"], c["width_7"], c["primary_blank"]) != (26, 46, 17))):
            raise ValueError("Frozen row balance")
        c.update("held_" + reason for _, reason in evidence.held)


def extract(key, content):
    evidence = Evidence()
    if key in IMAGE_REVIEW:
        evidence.counts["image_review_required"] = 1
    else:
        pdf_evidence(key, content, evidence)
    return evidence


def recover(store, case, revision):
    shard, job, identity, stage, error = case
    source = identity["source_series_hypothesis"]
    content, receipt = prior.verified_input(store, *case)
    if (len(content) != identity["document_bytes"]
            or sha256(content).hexdigest() != identity["document_sha256"]):
        raise ValueError("Different capture")
    if source in RETAINED:
        return retained(store, source, identity, receipt, prior.WINDOWS[shard][0])
    if source not in RETRY | IMAGE_REVIEW:
        raise ValueError("Unrecognised document")
    evidence = extract(source, content)
    result = dict(hypothesis=source, counts=dict(evidence.counts),
                  held_fields=len(evidence.held), retained_pairs=0)
    if evidence.rows:
        snapshot = dict(schema_version=1, method="physical_cell_review_52385071265_v3",
                        revision=revision, prior_revision=prior.CODE, job=prior.WINDOWS[shard][0],
                        hypothesis=source, refusal=receipt["payload_sha256"],
                        capture_manifest_sha256=receipt["capture_manifest_sha256"],
                        capture_id=receipt["capture_id"], document_sha256=identity["document_sha256"],
                        counts=dict(evidence.counts), cells=evidence.rows, held=evidence.held,
                        publication_approved=False, edition_verified=False, binding_approved=False)
        if len(json.dumps(snapshot, ensure_ascii=False).encode()) > 10_000_000:
            raise ValueError("Evidence bound")
        result["snapshot"] = save_snapshot(store, snapshot)
        result["retained_pairs"] = len(evidence.rows)
    return result


def main():
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        return _approved_replay()
    finally:
        logging.disable(previous)


def _approved_replay():
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            revision = os.environ["GITHUB_SHA"]
            if (not re.fullmatch("[a-f0-9]{40}", revision) or os.getenv("GITHUB_JOB") != "replay-916"
                    or os.getenv("GITHUB_REF") != "refs/heads/main" or os.getenv("GITHUB_EVENT_NAME") != "push"):
                raise ValueError("Untrusted revision")
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
            head = event["head_commit"]
            message = head["message"]
            if (head["id"] != revision or event["after"] != revision or event["ref"] != "refs/heads/main"
                    or os.getenv("GITHUB_REPOSITORY") != REPOSITORY or event["repository"]["full_name"] != REPOSITORY
                    or message.split().count(MARKER) != 1 or message.count(MARKER) != 1
                    or any(tag in message for tag in ("[recover-52385071265]", "[images-52385071265]",
                                                       "[replay-916]", "[word-52393971951]", "[word-continuations]"))):
                raise ValueError("Not requested")
            revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                                timeout=10, stderr=subprocess.DEVNULL,
                                                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
            if revisions.decode("ascii").splitlines() != [revision, revision]:
                raise ValueError("Unexpected revision")
            cfg = prior.StoreConfig.from_env()
            store = prior.EvidenceStore(prior.client_for(cfg), cfg)
            cases = prior.cohort()
            if (len(cases) != 14 or {c[2]["source_series_hypothesis"] for c in cases}
                    != RETAINED.keys() | RETRY | IMAGE_REVIEW):
                raise ValueError("Unexpected cohort")
    except Exception:
        print("candidate_cells unavailable")
        return 1
    failures = reused = added = 0
    for case in cases:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = recover(store, case, revision)
                if result.get("reused"):
                    reused += result["retained_pairs"]
                else:
                    added += result["retained_pairs"]
        except Exception as exc:
            failures += 1
            frames = traceback.extract_tb(exc.__traceback__)
            result = dict(job=prior.WINDOWS[case[0]][0], blocked=True,
                          hypothesis=case[2]["source_series_hypothesis"],
                          local_lines=[f.lineno for f in frames if f.filename == __file__],
                          location=prior.refusal(exc)["at"])
        print("candidate_cells", json.dumps(result, sort_keys=True), flush=True)
    print("candidate_cells_summary", json.dumps(dict(attempted=len(cases), failures=failures, promotions=0,
                                                     reused_pairs=reused, new_pairs=added)))
    return int(bool(failures) or reused != 4864)


if __name__ == "__main__":
    raise SystemExit(main())
