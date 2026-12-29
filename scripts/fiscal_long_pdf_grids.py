"""Reconcile only the two disputed BAT pages in the frozen #1017 comparison."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree as ET

# The isolated child receives neither PYTHONPATH nor archive credentials.
if sys.flags.isolated and __name__ == "__main__":
    scripts = Path(__file__).resolve().parent
    sys.path[:0] = [str(scripts), str(scripts.parent / "src")]

import paired_edition_alignment as prior
from white_list_archive.acquisition import replacement_evidence as reader


MARKER = "[long-pdf-grids]"
KEY = "barletta-andria-trani-listed"
REPO = "colazeta/italian-anti-mafia-whitelist"
REVISION = "55369265981b874faf080d2dd2cc0f81174daf95"
INDEX = "f3dbef7e90cfd5a71b03e410fa349f352667204af542da80eac5b3408457a9cd"
REPORT = "330dec0f90361ce3e70c76acfbfc47fda03a5e74e77033d6a27d3b208fb63aaa"
# Run 52429719113, job 162185863926. Keep the three completed documentary
# comparisons. Never represent a carried result as a new archive read.
CANDIDATES = {"viterbo-listed": 257, "perugia-listed": 218, "perugia-applicants": 183, KEY: 220}
SIDES = ("prior", "candidate")


def _require(ok):
    if not ok:
        raise ValueError("Inconsistent frozen evidence")


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def _baseline():
    results = {}
    for key, pages in CANDIDATES.items():
        held = int(key == KEY)
        results[key] = dict(prior_pages=prior.PINS[key][0], candidate_pages=pages,
                            prior_held_pages=held, candidate_held_pages=held,
                            comparison="unverified" if held else "different_tokens",
                            margin_review=key in {KEY, "viterbo-listed"},
                            state="reader_disagreement" if held else "review_required")
    report = dict(scope="paired_edition_alignment", state_revision=prior.STATE,
                  completed_reads=4, approvals=0, publications=0, results=results)
    _require(_digest(report) == REPORT)
    return results


def _inputs():
    entries = prior.frozen_inputs()
    _require(entries.keys() == prior.PINS.keys() == CANDIDATES.keys() and _digest(entries) == INDEX)
    return entries[KEY]


def _tokens(lines):
    return Counter(t for line in lines for t in reader.TOKEN.findall(line))


def _failure(a, b):
    left, right = any(s.strip() for s in a), any(s.strip() for s in b)
    if not left or not right:
        return "both_empty" if not (left or right) else ("pdfium_empty" if not left else "poppler_empty")
    first, second = _tokens(a), _tokens(b)
    if first.keys() != second.keys():
        return "different_tokens"
    if first != second:
        return "different_frequency"
    return None


def _poppler(command, raw):
    result = subprocess.run(command, input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=prior.SAFE_ENV, timeout=12, check=True)
    _require(0 < len(result.stdout) <= 20_000_000)
    return result.stdout


def _words(raw, number, width, height):
    n = str(number)
    data = _poppler(["pdftotext", "-f", n, "-l", n, "-bbox", "-enc", "UTF-8", "-", "-"], raw)
    _require(b"<!ENTITY" not in data)
    page, = ET.fromstring(data).findall(".//{*}page")
    _require(abs(float(page.get("width"))-width) <= .25 and abs(float(page.get("height"))-height) <= .25)
    words = []
    for word in page.findall(".//{*}word"):
        box = tuple(float(word.get(k)) for k in ("xMin", "yMin", "xMax", "yMax"))
        _require(len(words) < 20000 and all(math.isfinite(v) for v in box))
        words.append((word.text or "", box))
    _require(sum(len(w) for w, _ in words) <= 150000)
    return words


def _images(raw, number, page):
    """Two independent full-page renderings at 144 dpi, in memory only."""
    from PIL import Image
    w, h = page.get_size()
    width, height = math.ceil(w * 2), math.ceil(h * 2)
    _require(0 < width * height < 19_900_000)
    with closing(page.render(scale=2, grayscale=True)) as bitmap:
        left = bitmap.to_pil().copy()
    n = str(number)
    pgm = _poppler(["pdftoppm", "-f", n, "-l", n, "-r", "144", "-gray", "-singlefile", "-"], raw)
    header = re.match(rb"P5\n([0-9]{1,5}) ([0-9]{1,5})\n255\n", pgm)
    _require(header and left.size == (width, height) and left.mode == "L")
    x, y = map(int, header.groups())
    _require(abs(x-width) <= 1 and abs(y-height) <= 1 and len(pgm)-header.end() == x*y)
    return left, Image.frombytes("L", (x, y), pgm[header.end():])


def _ink(image, box, width, height):
    x, y, z, t = box
    sx, sy = image.width / width, image.height / height
    bounds = (math.ceil((x+1)*sx), math.ceil((y+1)*sy),
              math.floor((z-1)*sx), math.floor((t-1)*sy))
    if bounds[2]-bounds[0] < 2 or bounds[3]-bounds[1] < 2:
        return False
    with image.crop(bounds) as interior:
        lo, hi = interior.getextrema()
    return hi - lo >= 30


def _inside(box, bounds):
    x, y, z, t = box
    a, b, c, d = bounds
    return a <= x < z <= c and b <= y < t <= d


def _intersects(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def _grid(tables, words, layer, images, width, height, expected):
    """Require full-page multiplicity and membership in a unique, visible grid cell."""
    cells = []
    for table in tables:
        for row, values in zip(table.rows, table.extract(), strict=True):
            for box, value in zip(row.cells, values, strict=True):
                if box is None and not value:
                    continue
                _require(box and _inside(box, (0, 0, width, height)) and len(cells) < 12000)
                cells.append((box, _tokens([value or ""])))
    if not cells or len({box for box, _ in cells}) != len(cells):
        return "irregular_grid"
    # All Poppler occurrences, including repeated tokens, must fit in one
    # cell each. A centre-only assignment could hide a column collision.
    occupied = [Counter() for _ in cells]
    for word, rect in words:
        tokens = _tokens([word])
        if not tokens:
            continue
        hits = [i for i, (box, _) in enumerate(cells) if _intersects(rect, box)]
        if len(hits) != 1 or not _inside(rect, cells[hits[0]][0]):
            return "unplaced_token"
        occupied[hits[0]].update(tokens)
    counts = Counter()
    for (box, tokens), other in zip(cells, occupied, strict=True):
        x, y, z, t = box
        text = layer.get_text_bounded(x, height-t, z, height-y, errors="strict")
        _require(len(text) <= 150000)
        if _tokens([text]) != tokens:
            return "pdfium_cell_conflict"
        if other != tokens:
            return "poppler_cell_conflict"
        if tokens and not all(_ink(im, box, width, height) for im in images):
            return "cell_ink_conflict"
        counts.update(tokens)
    # Do not silently drop an occurrence from either whole-page reading or
    # introduce a new one by joining fragments across lines or columns.
    return "grid_agreement" if counts == expected and counts else "page_total_conflict"


def _inspect(raw, number, pages, cause, expected):
    import pdfplumber
    import pypdfium2

    with pdfplumber.open(BytesIO(raw), pages=[number]) as doc, closing(pypdfium2.PdfDocument(raw)) as other:
        page, = doc.pages
        _require(page.page_number == number and len(other) == pages <= prior.MAX_PAGES)
        with closing(other[number-1]) as rendered, closing(rendered.get_textpage()) as layer:
            w, h = rendered.get_size()
            _require(0 < w <= 5000 and 0 < h <= 5000 and layer.count_chars() <= 150000
                     and len(page.chars) <= 150000)
            summary = dict(cause=cause, text=bool(page.chars), images=bool(page.images),
                           annotations=bool(page.annots), vectors=bool(page.lines or page.rects or page.curves),
                           grid="unchecked", render="unchecked", outcome="geometry")
            if (page.rotation or rendered.get_rotation() or tuple(page.bbox) != (0, 0, page.width, page.height)
                    or abs(page.width-w) > .25 or abs(page.height-h) > .25
                    or any(abs(a-b) > .25 for a, b in zip(rendered.get_bbox(), (0, 0, w, h), strict=True))):
                return summary
            tables = page.find_tables()
            summary["grid"] = "none" if not tables else ("single" if len(tables) == 1 else "multiple")
            words = _words(raw, number, w, h)
            a, b = _images(raw, number, rendered)
            with a, b:
                white = sum(im.getextrema() == (255, 255) for im in (a, b))
                summary["render"] = ("ink", "conflict", "white")[white]
                if (cause == "both_empty" and white == 2 and not expected and not words and not tables
                        and not page.annots and not any(page.objects.values())
                        and layer.count_chars() == 0 and not any(rendered.get_objects())):
                    outcome = "empty_confirmed"
                elif cause.endswith("_empty"):
                    outcome = "text_unavailable"
                elif white or page.annots or page.images:
                    outcome = "visual_conflict"
                elif not tables:
                    outcome = "no_grid"
                else:
                    outcome = _grid(tables, words, layer, (a, b), w, h, expected)
                return dict(summary, outcome=outcome)


RESOLVED = {"empty_confirmed", "grid_agreement"}


def _replay(raw, pages):
    """The same full-page reads and tests as #1017, keeping one page for inspection."""
    first = list(reader._pages(raw, "pdf", max_pages=prior.MAX_PAGES))
    second = prior._poppler(raw)
    _require(len(first) == len(second) == pages <= prior.MAX_PAGES)
    left, right = reader._scan(first), reader._scan(second)
    disputed = [(i, cause) for i, (a, b) in enumerate(zip(first, second, strict=True))
                if (cause := _failure(a, b))]
    _require(len(disputed) == 1)
    i, cause = disputed[0]
    a, b = _tokens(first[i]), _tokens(second[i])
    rest = left[0] - a
    _require(rest == right[0] - b)
    expected = a | b
    observed = _inspect(raw, i+1, pages, cause, expected)
    # No reclassification of the 429 concordant pages. Only add the fully
    # corroborated page multiset to both readings. Otherwise leave both intact.
    if observed["outcome"] in RESOLVED:
        left = (rest + expected, *left[1:])
        right = (rest + expected, *right[1:])
    return observed, left, right


def _measure(old, new):
    prior._check_bytes(KEY, old, new)
    profile = _baseline()[KEY]
    before, a, b = _replay(old, profile["prior_pages"])
    after, x, y = _replay(new, profile["candidate_pages"])
    left, right = reader._compare(a, x), reader._compare(b, y)
    _require((left["margin"] is not None or right["margin"] is not None) == profile["margin_review"])
    comparison = "unverified"
    if all(row["outcome"] in RESOLVED for row in (before, after)):
        _require(left["comparison"] == right["comparison"])
        comparison = left["comparison"]
    return dict(prior=before, candidate=after, comparison=comparison)


def _child():
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (24, 24))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    _, a, b, _, _ = prior.PINS[KEY]
    data = sys.stdin.buffer.read(a+b+1)
    print(json.dumps(_measure(data[:a], data[a:])))


def _validate(out):
    """Only fixed labels and booleans may leave the isolated worker."""
    _require(type(out) is dict and out.keys() == {"comparison", *SIDES}
             and out["comparison"] in reader.COMPARISONS)
    flags = {"text", "images", "annotations", "vectors"}
    for side in SIDES:
        row = out[side]
        _require(type(row) is dict and row.keys() == flags | {"cause", "render", "grid", "outcome"}
                 and all(type(row[k]) is bool for k in flags)
                 and row["cause"] in {"both_empty", "pdfium_empty", "poppler_empty",
                                      "different_tokens", "different_frequency"}
                 and row["render"] in {"unchecked", "ink", "white", "conflict"}
                 and row["grid"] in {"unchecked", "none", "single", "multiple"}
                 and row["outcome"] in RESOLVED | {
                     "geometry", "irregular_grid", "unplaced_token", "pdfium_cell_conflict",
                     "poppler_cell_conflict", "cell_ink_conflict", "page_total_conflict",
                     "text_unavailable", "visual_conflict", "no_grid"})
        if row["outcome"] == "empty_confirmed":
            _require(row["cause"] == "both_empty" and row["render"] == "white" and row["grid"] == "none"
                     and not any(row[k] for k in flags))
        if row["outcome"] == "grid_agreement":
            _require(row["cause"] in {"different_tokens", "different_frequency"}
                     and row["render"] == "ink" and row["grid"] in {"single", "multiple"}
                     and row["text"] and row["vectors"] and not row["images"] and not row["annotations"])
    resolved = sum(out[k]["outcome"] in RESOLVED for k in SIDES)
    _require((out["comparison"] == "unverified") == (resolved < 2))
    return resolved


def _compare(old, new):
    prior._check_bytes(KEY, old, new)
    result = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--inspect-bat"],
                            input=old + new, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=prior.SAFE_ENV, timeout=48, check=True)
    _require(len(result.stdout) <= 4096)
    return json.loads(result.stdout)


def run(store):
    from white_list_archive.acquisition.paired_discovery import _verify
    baseline = _baseline()
    previous, current = _inputs()
    old, _ = _verify(store, previous)
    new, _ = _verify(store, current)
    result = _compare(old, new)
    resolved = _validate(result)
    return dict(scope="long_pdf_grids", review_revision=REVISION, review_job=162185863926,
                state_revision=prior.STATE, comparison_revision=prior.CODE, first_report_sha256=REPORT,
                carried={k: v for k, v in baseline.items() if k != KEY}, inspected=KEY,
                before=baseline[KEY], after=result, verified_originals=2, concordant_pages=429,
                rechecked_pages=2, resolved_pages=resolved, unresolved_pages=2-resolved,
                approvals=0, publications=0, writes=0, bindings=0, promotions=0)


def _revision():
    from review_current_holds import _trusted
    sha = os.environ["GITHUB_SHA"]
    _require(_trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == REPO)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPO
             and event["after"] == sha and event["head_commit"]["message"].split().count(MARKER) == 1)
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                        timeout=10, stderr=subprocess.DEVNULL, env=prior.SAFE_ENV)
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    label = "long_pdf_grids_52418353699"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = _revision()
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            message = json.dumps(dict(result, revision=revision), sort_keys=True)
            _require(len(message) <= 16000)
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return 0


if __name__ == "__main__":
    if not sys.argv[1:]:
        raise SystemExit(main())
    if not sys.flags.isolated or sys.argv[1:] != ["--inspect-bat"]:
        raise SystemExit(1)
    try:
        _child()
    except Exception:
        raise SystemExit(1) from None
