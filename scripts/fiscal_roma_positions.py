"""Private, read-only recheck of the same two Rome candidates as #1048."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys


def _limits():
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (360, 360))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000, 50_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


if __name__ == "__main__" and sys.flags.isolated:
    _limits()
    scripts = Path(__file__).resolve().parent
    sys.path[:0] = [str(scripts.parent / "src"), str(scripts)]

import fiscal_dated_candidates as prior
import fiscal_dated_positions as old
import fiscal_udine_terms as native
from white_list_archive.parsers.multi_prefecture_tables import _clean


MARKER = "[roma-positions]"
PREVIOUS = "7705b34d51cc4ad9865a9b8dc028c4b0fbcc24159916133860c9525fce327691"
BASE = {
    "listed": dict(checks=["identity", "token_census"], counts=dict(
        positions=2207, incomplete_identity=None, unconfirmed_fiscal_cell=157, repeated_fiscal_cell=0,
        primary_date=222, expiry_date=28, unrecognised_activity=None, unreviewed_note=0)),
    "applicant": dict(checks=["identity"], counts=dict(
        positions=2384, incomplete_identity=None, unconfirmed_fiscal_cell=223, repeated_fiscal_cell=0,
        primary_date=25, expiry_date=0, unrecognised_activity=102, unreviewed_note=None)),
}
DAY = "2026-12-23"
FIXED = dict(scope="roma_positions_162297685826", prior_sha256=PREVIOUS,
             dates_assigned=0, approvals=0, publications=0, archive_writes=0, quarantine_changes=0,
             publication_approved=False)
# Each measure refers to a specific pre-existing denominator. No new marginal
# may reveal a previously withheld field count.
METRICS = {
    "fiscal_literal": "unconfirmed_fiscal_cell",
    "fiscal_native_token": "unconfirmed_fiscal_cell",
    "fiscal_failed_check": "fiscal_literal",
    "identity_disagreement": "positions",
    "identity_primary_supported": "identity_disagreement",
    "token_page_hold": "positions",
    "native_alignment_hold": "positions",
    "row_witness": "positions",
    "primary_blank": "primary_date",
    "primary_uncalendar": "primary_date",
    "expiry_blank": "expiry_date",
    "expiry_uncalendar": "expiry_date",
    "activity_blank": "unrecognised_activity",
    "activity_other": "unrecognised_activity",
}


def _require(ok):
    if not ok:
        raise ValueError("Unverified Rome comparison")


def verify_review(report):
    """Check the complete protected aggregate offline. Never retrieve a job log."""
    _require(prior._digest(report) == PREVIOUS and prior._complete(report))
    _require(report["results"]["roma"] == dict(
        measurement=dict(day=DAY, date_check="concordant", roles=BASE),
        route="review_readers", binding_sha256=prior.BINDINGS["roma"]))
    return True


def _previous():
    # Pin #1048's comparison, its new observation-only hook and the native
    # whole-cell primitives. A different reader requires a fresh review.
    for module, digest in (
        (prior, "fedd261843682b7b56d654d52799fe2117460bd96a5b693dec83f294cd25aa73"),
        (old, "746cf5c1e3e08d6402c9dacdb53afc460204cd6072108ed759e429237b9dc7cf"),
        (native, "91581ab655334350d422dd60913d770cb81efaecc7eecbcb023f9f4f728d1440"),
    ):
        _require(sha256(Path(module.__file__).read_bytes()).hexdigest() == digest)
    original = dict(measurement=dict(day=DAY, date_check="concordant", roles=BASE),
                    route="review_readers", binding_sha256=prior.BINDINGS["roma"])
    _require(prior._digest(original) == "7a72f7c9be36867fac47e2912bcb887d06dba14d353e9083efbabe9b35dbfb64")


def _pairs(left, right):
    """Both old engines must give reciprocal, unique positions on this page."""
    _require(left and len(left) == len(right) <= 100)
    seen = set()
    for a in left:
        b, = (v for v in right if v.location[:2] == a.location[:2] and abs(a.anchor - v.anchor) < 3)
        _require(b.location not in seen and sum(abs(b.anchor - p.anchor) < 3 for p in left) == 1)
        seen.add(b.location)
        yield a, b


def _starts(trace):
    """Independent character baselines common to the left and fiscal columns."""
    lines = [g for group in trace.values() for g in group if 55 < g[2] < 540]
    names = {y for _, x, y in lines if 0 <= x < 168}
    identifiers = {y for _, x, y in lines if 325 <= x < 426}
    anchors = []
    for y in sorted(identifiers):
        if any(abs(y - point) <= 1.6 for point in names) and (not anchors or y - anchors[-1] > 2):
            anchors.append(y)
    return anchors


def _aligned(starts, a, b):
    found = []
    for view in starts:
        for row in (a, b):
            hits = [y for y in view if row.bounds[0] <= y < row.bounds[1]]
            if len(hits) != 1:
                return False
            found.append(hits[0])
    return max(found) - min(found) <= .1


def _overlaps(obj, left, low, right, high):
    return obj["x1"] > left and obj["x0"] < right and obj["top"] < high and obj["bottom"] > low


def _bounded_chars(chars, left, low, right, high):
    found = []
    for c in chars:
        if c["text"].isspace() or not _overlaps(c, left, low, right, high):
            continue
        if not (left <= c["x0"] < c["x1"] <= right and low <= c["top"] < c["bottom"] <= high):
            return None
        found.append(c)
    return found


def _empty(trace, box):
    left, low, right, high = (v/1000 for v in box)
    return not any(left <= x < right and low <= y < high for j in range(round(low)-1, round(high)+2)
                   for _, x, y in trace.get(j, ()))


def _ordered(glyphs):
    """Compare reading order in addition to the one-to-one code and origin checks."""
    lines = []
    for glyph in sorted(glyphs, key=lambda g: g[2]):
        if not lines or glyph[2] - lines[-1][0][2] > .1:
            lines.append([])
        lines[-1].append(glyph)
    return "".join(chr(c) for line in lines for c, _, _ in sorted(line, key=lambda g: g[1]))


def _literal(field, bands, columns, chars, images, traces, layer, textpage, height):
    """A full uncut cell in both partitions, including a positive check for blank areas."""
    from pymupdf import mupdf

    left, right = columns[field]
    low, high = min(y for y, _ in bands), max(y for _, y in bands)
    if any(_overlaps(obj, left, low, right, high) for obj in images):
        return None
    glyphs = _bounded_chars(chars, left, max(y for y, _ in bands), right, min(y for _, y in bands))
    if glyphs is None or glyphs != _bounded_chars(chars, left, low, right, high):
        return None
    source = "".join(c["text"] for c in glyphs)
    expected = native._glyphs([dict(text=source, chars=glyphs)], height)
    if expected is None:
        return None
    texts = set()
    for start, stop in bands:
        box = tuple(round(v * 1000) for v in (left, start, right, stop))
        for trace in traces:
            if not (native._agrees(expected, trace, box) if expected else _empty(trace, box)):
                return None
        # Use MuPDF's native rectangle query on its existing page instead
        # of visiting every glyph in Python again for each of the cells.
        area = mupdf.FzRect(*(v / 1000 for v in box))
        mu = mupdf.fz_copy_rectangle(textpage.this, area, 0)
        _require(type(mu) is str and len(mu) <= 10000)
        texts.update((_clean(mu), native.grid._bounded(layer, height, box)))
    if len(texts) != 1:
        return None
    text, = texts
    if (native.ENCODING.search(text) or native.LIGATURE.search(text)
            or old._literal(text) != _ordered(expected)):
        return None
    return text


def _single(value):
    """Same lexical and checksum test as #1048. No repairs, CF/VAT assignment or inference."""
    token = value.upper()
    return old._tokens(value) == (token,) and (old.valid_number(token) or old.valid_cf(token))


def _unbroken(value, a, b, chars):
    """Require a complete native value in Poppler too, with no printed space or line break."""
    if (not value or not _single(value) or b.values["identifier"] != value
            or a.values["identifier"] == value or old._literal(a.values["identifier"]) != value):
        return False
    low, high = min(a.bounds[0], b.bounds[0]), max(a.bounds[1], b.bounds[1])
    line = sorted((c for c in chars if _overlaps(c, 325, low, 426, high)),
                  key=lambda c: c["x0"])
    return (len(line) == len(value) and all(c["text"] == v for c, v in zip(line, value, strict=True))
            and all(abs(c["top"] - line[0]["top"]) <= .1 for c in line)
            and all(abs(u["x1"] - v["x0"]) <= .1 for u, v in zip(line, line[1:])))


def _profile(a, b, listed, aligned, token_hold, read, chars):
    flags = set()
    old._match([a], [b], flags)
    _require(flags <= {"identity"})
    row = dict.fromkeys(METRICS, False)
    row["identity_disagreement"] = "identity" in flags
    row["token_page_hold"] = token_hold
    row["native_alignment_hold"] = not aligned
    if not aligned or token_hold:
        return row

    def same(k):
        return a.values[k] == b.values[k] == read(k)

    if row["identity_disagreement"]:
        # This is corroboration of one account only. The original conflict stays open.
        row["identity_primary_supported"] = all(read(k) == a.values[k] for k in old.GROUPS["identity"])
    if not a.values["name"] or not same("name"):
        return row
    raw = a.values["identifier"]
    if not raw or not same("identifier"):
        row["fiscal_native_token"] = not _single(raw) and _unbroken(read("identifier"), a, b, chars)
        return row
    row["row_witness"] = True
    if not _single(raw):
        row["fiscal_literal"] = True
        row["fiscal_failed_check"] = bool(re.fullmatch(r"[0-9]{11}|[A-Z0-9]{16}", raw.upper()))
    dates = [("primary", "listing_date" if listed else "application_date")]
    if listed:
        dates.append(("expiry", "expiry"))
    for label, key in dates:
        kind = old.fields._day(a.values[key])
        if kind != "calendar" and same(key):
            row[label + ("_blank" if kind == "empty" else "_uncalendar")] = True
    if not old.rm._sections(a.values["activities"]) and same("activities"):
        row["activity_other" if a.values["activities"] else "activity_blank"] = True
    return row


def _page(page, words, peer, left, right, listed, mu, pdf):
    w, h = pdf.get_size()
    _require(not (page.rotation or pdf.get_rotation() or mu.rotation or mu.first_annot or mu.first_widget)
             and 0 < w <= 5000 and 0 < h <= 5000 and 0 < len(page.chars) <= 250000
             and all(abs(width - w) <= .25 and abs(height - h) <= .25 for width, height in
                     ((page.width, page.height), (peer.width, peer.height), (mu.rect.width, mu.rect.height))))
    columns = {key: (lo, hi) for key, lo, hi in (old.ROMA_LISTED if listed else old.ROMA_APPLICANTS)}
    token_hold = not (old._page_tokens("roma", listed, left, words)
                      and old._page_tokens("roma", listed, right, peer.words))
    textpage = mu.get_textpage()
    with closing(pdf.get_textpage()) as layer:
        traces = native._mu_trace(mu), native._pdfium_trace(layer, h)
        starts = [_starts(trace) for trace in traces]
        for a, b in _pairs(left, right):
            bands = {a.bounds, b.bounds}
            low, high = min(y for y, _ in bands), max(y for _, y in bands)
            chars = [c for c in page.chars if c["top"] < high and c["bottom"] > low]
            cache = {}

            def read(field):
                if field not in cache:
                    cache[field] = _literal(field, bands, columns, chars, page.images, traces, layer, textpage, h)
                return cache[field]

            yield _profile(a, b, listed, _aligned(starts, a, b), token_hold, read, chars)


def _document(role, meta, html, body, pages, baseline):
    import pymupdf as fitz

    pdfium = native.pdfium
    _require(fitz.VersionBind == "1.26.6")
    profiles, seen = [], set()
    with (native.grid._PDFIUM, closing(pdfium.PdfDocument(body)) as document,
          fitz.open(stream=body, filetype="pdf") as source):
        _require(len(document) == len(source) == pages and not source.is_repaired and not source.needs_pass
                 and pdfium.raw.FPDF_DocumentHasValidCrossReferenceTable(document) == 1
                 and pdfium.raw.FPDF_GetSecurityHandlerRevision(document) == -1)

        def inspect(page, words, peer, left, right):
            i = page.page_number - 1
            _require(0 <= i < pages and i not in seen and all(v.location[0] == i+1 for v in (*left, *right)))
            seen.add(i)
            with closing(document[i]) as pdf:
                profiles.extend(_page(page, words, peer, left, right, role == "listed", source[i], pdf))

        day, report = old.compare("roma", role, meta, html, body, pages, baseline, inspect_page=inspect)
        _require(not source.is_repaired and len(seen) == pages)
    return day, report, profiles


def _cuts():
    """Only existing visible totals and complements may enter the public comparison."""
    cuts = {0, *prior.SOURCES["roma"].baseline, *(n for _, n in old.fields.DECEMBER_GEOMETRY.values())}
    for report in BASE.values():
        counts = report["counts"]
        for n in counts.values():
            if n is not None:
                cuts.update((n, counts["positions"] - n))
    return cuts


def _safe(n, total, cuts):
    return (type(n) is int and type(total) is int and 0 <= n <= total
            and (n == 0 or all(not 0 < abs(v - m) < old.MIN_GROUP
                               for v in (n, total - n) for m in cuts)))


def _consistent(row):
    tied = ("fiscal_literal", "primary_blank", "primary_uncalendar", "expiry_blank",
            "expiry_uncalendar", "activity_blank", "activity_other")
    if row["token_page_hold"] or row["native_alignment_hold"]:
        if row["row_witness"] or row["identity_primary_supported"] or row["fiscal_native_token"]:
            return False
    if row["fiscal_native_token"] and row["row_witness"]:
        return False
    if not row["row_witness"] and any(row[k] for k in tied):
        return False
    if any(row[k] and not row[parent] for k, parent in METRICS.items() if parent in row):
        return False
    return all(sum(row[k] for k, v in METRICS.items() if v == parent) <= 1
               for parent in set(METRICS.values()) - {"positions"})


def _protected(profiles):
    """Suppress each split jointly with all previously released new profile bits."""
    _require(set(profiles) == set(prior.ROLES))
    roles, cuts = {}, _cuts()
    for role in prior.ROLES:
        rows, old_counts = profiles[role], BASE[role]["counts"]
        _require(len(rows) == old_counts["positions"] and all(
            row.keys() == METRICS.keys() and all(type(n) is bool for n in row.values())
            and _consistent(row) for row in rows))
        for field, check in (("identity_disagreement", "identity"), ("token_page_hold", "token_census")):
            _require(any(row[field] for row in rows) == (check in BASE[role]["checks"]))
        result = {k: old_counts[k] for k in ("positions", "unconfirmed_fiscal_cell")}
        visible = []
        for field, parent in METRICS.items():
            total = old_counts[parent] if parent in old_counts else result[parent]
            n = sum(row[field] for row in rows)
            _require(total is None or n <= total)
            partition = Counter(tuple(row[k] for k in (*visible, field)) for row in rows)
            if _safe(n, total, cuts) and min(partition.values()) >= old.MIN_GROUP:
                result[field] = n
                visible.append(field)
                cuts.update((n, total - n))
            else:
                result[field] = None
        roles[role] = result
    return dict(FIXED, status="compared", roles=roles)


def complete(report):
    """Closed report contract, checked again before the only logging operation."""
    fixed = dict(FIXED, status="compared")
    if (type(report) is not dict or report.keys() != fixed.keys() | {"roles"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in fixed.items())
            or type(report["roles"]) is not dict or set(report["roles"]) != set(prior.ROLES)):
        return False
    cuts = _cuts()
    for role in prior.ROLES:
        rows, old_counts = report["roles"][role], BASE[role]["counts"]
        initial = {"positions", "unconfirmed_fiscal_cell"}
        if (type(rows) is not dict or rows.keys() != METRICS.keys() | initial
                or any(type(rows[k]) is not int or rows[k] != old_counts[k] for k in initial)):
            return False
        for field, parent in METRICS.items():
            total = old_counts[parent] if parent in old_counts else rows[parent]
            n = rows[field]
            if n is not None:
                if not _safe(n, total, cuts):
                    return False
                cuts.update((n, total - n))
        for parent in set(METRICS.values()) - {"positions"}:
            n = sum(rows[k] or 0 for k, v in METRICS.items() if v == parent)
            total = old_counts[parent] if parent in old_counts else rows[parent]
            if n > (total or 0):
                return False
        for field, check in (("identity_disagreement", "identity"), ("token_page_hold", "token_census")):
            if rows[field] is not None and bool(rows[field]) != (check in BASE[role]["checks"]):
                return False
        if any((rows[k] or 0) + (rows["row_witness"] or 0) > rows["positions"]
               for k in ("native_alignment_hold", "token_page_hold", "fiscal_native_token")):
            return False
    return True


def _measure(meta, chunks):
    prior._check_data("roma", meta, chunks)
    source = prior.SOURCES["roma"]
    profiles = {}
    for role, pages in zip(prior.ROLES, source.pages, strict=True):
        day, report, rows = _document(role, meta[role], *chunks[role], pages, source.baseline)
        _require(day == DAY and prior._digest(report) == prior._digest(BASE[role]))
        profiles[role] = rows
    result = _protected(profiles)
    _require(complete(result))
    return result


def _child():
    header = sys.stdin.buffer.readline(8193)
    _require(len(header) <= 8192 and header.endswith(b"\n"))
    meta = json.loads(header)
    prior._check("roma", meta)
    chunks = {role: tuple(sys.stdin.buffer.read(meta[role][i][1]) for i in (0, 2)) for role in prior.ROLES}
    _require(not sys.stdin.buffer.read(1))
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
        result = _measure(meta, chunks)
    print(json.dumps(result, sort_keys=True))


def _compare(meta, chunks):
    prior._check_data("roma", meta, chunks)
    data = json.dumps(meta).encode() + b"\n"
    _require(len(data) <= 8192)
    done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--read"],
                          input=data + b"".join(v for role in prior.ROLES for v in chunks[role]),
                          env=prior.ENV, timeout=420, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    _require(len(done.stdout) <= 4096)
    result = json.loads(done.stdout)
    _require(complete(result))
    return result


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    stage = "binding"
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            _previous()
            context = prior.frozen_inputs()["roma"]
            _require(prior._digest(prior._packet("roma", context, DAY)) == prior.BINDINGS["roma"])
            entries = context["inputs"]
            _require(set(entries) == set(prior.ROLES) and all(
                [e["url"] for e in entries[r]] == [context["meta"][r][i][0] for i in (0, 2)]
                for r in prior.ROLES))
            stage = "receipts"
            read = prior._prior()._read
            chunks = {r: tuple(read(store, e) for e in entries[r]) for r in prior.ROLES}
            prior._check_data("roma", context["meta"], chunks)
            stage = "reader"
            result = _compare(context["meta"], chunks)
            _require(complete(result))
            return result
    except (Exception, SystemExit):
        return dict(FIXED, status="held_" + stage)
    finally:
        logging.disable(previous)


def _trusted():
    from review_current_holds import _trusted as event_check

    if os.getenv("GITHUB_REPOSITORY") != prior.REPOSITORY or not event_check(MARKER):
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    return (event["repository"]["full_name"] == prior.REPOSITORY and event["ref"] == "refs/heads/main"
            and event["after"] == os.environ["GITHUB_SHA"]
            and message.split().count(MARKER) == message.count(MARKER) == 1
            and prior.MARKER not in message and prior._prior().MARKER not in message
            and subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10,
                                        stderr=subprocess.DEVNULL, env=prior.ENV).decode().strip() == event["after"])


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    label = "roma_positions_review"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if not _trusted():
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            ok = complete(result)
            if not ok:
                _require(result.get("status") in {"held_binding", "held_receipts", "held_reader"})
                result = dict(FIXED, status=result["status"])
            message = json.dumps(result, sort_keys=True, separators=(",", ":"))
            _require(len(message) <= 4096)
        print(label, message)
        return int(not ok)
    except (Exception, SystemExit):
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    if sys.argv[1:] == ["--read"] and sys.flags.isolated:
        try:
            _child()
        except (Exception, SystemExit):
            raise SystemExit(1) from None
    else:
        raise SystemExit(main() if not sys.argv[1:] else 1)
