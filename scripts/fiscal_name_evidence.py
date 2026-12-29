"""Private checks on two selected PDFs. No transfer from peers or previous editions."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO
import json
import logging
import os
from pathlib import Path

from residual_review import detail
from white_list_archive.parsers import cagliari_tables, december_pairs, macerata_tables
from white_list_archive.parsers.multi_prefecture_tables import _clean, _iso_date
from white_list_archive.publishing import companies, presences, small_positions
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.publishing.source_positions import literal

FOLDER = Path("data/publication")
MACERATA = "macerata-listed"
CAGLIARI = "cagliari-listed"
MC_SHA = "7b1518847ea0bcc6bd76bd354ded1ae0e0cc7e7092cb9b7077dbcc689bfe1bce"


class _Hold(ValueError):
    """Fixed, nonidentifying labels only. Never include a parser or provider message."""


def _target(record):
    """Reconstruct only the vacant card and bind its complete approved fingerprint."""
    key, day, ordinal = (record[k] for k in ("source_key", "reference_date", "source_row_ordinal"))
    status, listed, expiry, application, sections = detail(record)
    card = dict(position=f"{key}/{day}/{ordinal}", name="", form="", identifier="", source_codes=[],
                status=status, status_text=status, listed=listed, expiry=expiry,
                application=application, sections=list(sections))
    if key == CAGLIARI:
        return small_positions.confirmed_cagliari(key, day, card, companies)
    if key == MACERATA:
        pin = small_positions.APPROVED.get((key, day, ordinal))
        return bool(pin and companies.digest(companies.encode(dict(card, form=pin[0]))) == pin[1])
    return False


def _reading(second, boxes, cells, name, anchors):
    """Use a second text engine within the original grid, rejecting merged row boundaries."""
    anchor = boxes[anchors[-1]]
    if not anchor or not boxes[name]:
        return "missing_boundary"
    for column in (name, *anchors):
        box = boxes[column]
        if (not box or box[0] >= box[2] or box[1] >= box[3]
                or abs(box[1] - anchor[1]) > 0.5 or abs(box[3] - anchor[3]) > 0.5):
            return "unequal_boundary"
        if _clean(second.get_textbox(box)) != cells[column]:
            return "name_disagreement" if column == name else "anchor_disagreement"
    if not cells[name]:
        return "blank_both"
    if literal(cells[name], companies) is None:
        return "field_hold"
    return "literal_agreement"


def _pdf(store, digest):
    try:
        return store.read_digest_verified(digest)
    except Exception:
        raise _Hold("Archive readback") from None


def _facts(raw, expected):
    import fitz
    import pdfplumber
    with pdfplumber.open(BytesIO(raw)) as first, fitz.open(stream=raw, filetype="pdf") as second:
        if len(first.pages) != len(expected) or len(second) != len(expected):
            raise _Hold("Page count")
        for i, page in enumerate(first.pages):
            other = second[i]
            if (other.rotation or abs(other.rect.width - float(page.width)) > 0.5
                    or abs(other.rect.height - float(page.height)) > 0.5):
                raise _Hold("Coordinate space")
            count = 0
            for table in page.find_tables():
                for cells, row in zip(table.extract(), table.rows, strict=True):
                    count += 1
                    yield i + 1, [_clean(c) for c in cells], row.cells, other
            if count != expected[i] and expected[i] is not None:
                raise _Hold("Grid count")
            page.close()


def _summarise(groups, expected):
    if len(groups) != expected or any(not results for results in groups.values()):
        raise _Hold("Incomplete name evidence")
    counts = Counter()
    for readings in groups.values():
        counts[readings[0] if len(set(readings)) == 1 else "repeat_disagreement"] += 1
    return dict(cards=expected, occurrences=sum(map(len, groups.values())), outcomes=dict(counts))


def _cagliari(store, records):
    day, size, sha, pages, _ = december_pairs.PINS[CAGLIARI]
    stem = "cagliari-" + day
    trial = json.loads((FOLDER / "archive_trials" / (stem + ".json")).read_bytes())
    listed = [r for r in records if r["source_key"] == CAGLIARI]
    if (presences.fingerprint(trial) != presences.SELECTION[stem] or len(listed) != 806
            or records_digest(listed) != trial["changes"][CAGLIARI]["records_sha256"]):
        raise _Hold("Unbound selected records")
    vacant = [r for r in listed if _target(r)]
    if len(vacant) != 1:
        raise _Hold("Cagliari vacancy count")
    target = vacant[0]
    if (target["capture_sha256"] != sha or target["reference_date"] != day
            or not companies._identifier(target)):
        raise _Hold("Unbound target")
    raw = _pdf(store, sha)
    if len(raw) != size or companies.digest(raw) != sha:
        raise _Hold("Cagliari PDF")
    readings, sectors = [], []
    total = 0
    for _, cells, boxes, second in _facts(raw, pages):
        if not cells[0].isdigit():
            continue
        total += 1
        if len(cells) != 9:
            raise _Hold("Cagliari columns")
        if cells[5] != target["identifier_field_raw"]:
            continue
        if (cells[2:5] != [target[k] for k in ("name", "registered_office", "secondary_office")]
                or _iso_date(cells[6]) != target["observed_listing_date"]
                or _iso_date(cells[7]) != target["observed_expiry_date"]
                or cells[8] != target["outcome_raw"]):
            raise _Hold("Ambiguous same-edition observation")
        sectors.append(f"Sezione {cagliari_tables._section_number(cells[1])}")
        readings.append(_reading(second, boxes, cells, 2, (5, 6, 7)))
    if total != 1913 or sectors != target["requested_activities"]:
        raise _Hold("Cagliari section coverage")
    return _summarise({0: readings}, 1)


def _macerata(store, path):
    from company_index import REVIEWED_REGISTRY
    body = Path(path).read_bytes()
    if companies.digest(body) != REVIEWED_REGISTRY:
        raise _Hold("Registry changed")
    records = [r for r in json.loads(body)["records"] if r["source_key"] == MACERATA]
    selected, = (s for s in json.loads(presences.exports(FOLDER)["presenze.json"])["series"]
                 if s["source_key"] == MACERATA)
    if (selected["sha256"] != MC_SHA or selected["reference_date"] != "2026-08-21"
            or selected["presences"] != 1274 or len(records) != 1274):
        raise _Hold("Macerata selection")
    targets = {r["source_row_ordinal"]: r for r in records if _target(r)}
    if len(targets) != 8 or any(r["name"] for r in targets.values()):
        raise _Hold("Unexpected Macerata vacancies")
    raw = _pdf(store, MC_SHA)
    if len(raw) != 1733039 or companies.digest(raw) != MC_SHA:
        raise _Hold("Macerata PDF")
    ordinals = {}
    counts = Counter()
    results = defaultdict(list)
    for page, cells, boxes, second in _facts(raw, [None] * 50):
        if len(cells) != 8:
            raise _Hold("Macerata columns")
        if not macerata_tables._DATE.fullmatch(cells[5]):
            continue
        counts[page] += 1
        ordinal = ordinals.setdefault(tuple(cells), len(ordinals) + 1)
        if ordinal not in targets:
            continue
        record = targets[ordinal]
        if (record["capture_sha256"] != MC_SHA or cells[0] != record["name"]
                or cells[4] != record["identifier_field_raw"]
                or _iso_date(cells[5]) != record["observed_listing_date"]
                or cells[1] != record["registered_office"]):
            raise _Hold("Macerata observation")
        results[ordinal].append(_reading(second, boxes, cells, 0, (4, 5)))
    if (len(ordinals) != 1274 or tuple(counts[i] for i in range(1, 51)) != macerata_tables._EXPECTED_LISTED_PAGE_ROWS
            or any(len(results[i]) != len(r["source_fields"]["physical_locators"]) for i, r in targets.items())):
        raise _Hold("Macerata section coverage")
    return _summarise(results, 8)


def run(store, path, cagliari):
    report = dict(approvals=0, publications=0)
    prior = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            for area, check, source in (("cagliari", _cagliari, cagliari), ("macerata", _macerata, path)):
                try:
                    report[area] = check(store, source)
                except _Hold as hold:
                    report[area] = {"unverified": True, "gate": str(hold)}
                except (Exception, SystemExit):
                    report[area] = {"unverified": True}
    finally:
        logging.disable(prior)
    return report
