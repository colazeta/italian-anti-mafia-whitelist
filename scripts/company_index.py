"""Publish corporate observations independently of the five-file national selector."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.error import HTTPError, URLError

from white_list_archive.publishing import public_snapshot as snapshot
from white_list_archive.publishing.companies import corporate_name, digest, encode, project, summary, validate

ROOT = Path('docs/publication/societa')
TRIALS = Path('data/publication/archive_trials')
SITE = Path('public-site')
FILTER = Path('src/white_list_archive/publishing/companies.py')
SELECTOR = Path('data/publication/public_snapshot.json')
REPO = 'https://github.com/' + snapshot.REPOSITORY
SHA = re.compile('[a-f0-9]{64}')
COUNT = {'bytes','series','authorities','observations','corporate','identifiers','names'}


def output(key, value):
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
            print(key+'='+encode(value).decode(), file=f)


def reviews():
    pins = {}
    seen = set()
    for path in sorted((ROOT/'editions').glob('*.json')):
        if path.is_symlink() or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,100}', path.stem):
            raise ValueError('Unsafe company review')
        trial_path = TRIALS/path.name
        trial = json.loads(trial_path.read_bytes())
        pin = json.loads(path.read_bytes())
        review = path.with_suffix('.md').read_bytes()
        if (set(pin) != {'schema_version','trial_sha256','trial_revision','filter_sha256',
                         'review_sha256','decision','corporate_projection','verification_url'}
                or type(pin['schema_version']) is not int or pin['schema_version'] != 1
                or pin['decision'] != 'company_index_only'
                or not re.fullmatch(re.escape(REPO) + '/actions/runs/[0-9]+', pin['verification_url'])
                or not re.fullmatch('[0-9a-f]{40}', pin['trial_revision'])
                or pin['trial_sha256'] != digest(encode(trial))
                or pin['filter_sha256'] != digest(FILTER.read_bytes())
                or pin['review_sha256'] != digest(review) or pin['verification_url'].encode() not in review
                or not trial['changes'] or set(trial['changes']) & seen):
            raise ValueError('Unbound corporate decision or duplicate series')
        seen.update(trial['changes'])
        p = pin['corporate_projection']
        if (set(p) != COUNT | {'schema_version','sha256'} or not SHA.fullmatch(p['sha256'])
                or type(p['schema_version']) is not int or p['schema_version'] != 1
                or not all(type(p[k]) is int and p[k]>=0 for k in COUNT)
                or p['series'] != len(trial['changes']) or p['sha256'] in pins
                or p['observations'] != sum(c['count'] for c in trial['changes'].values())
                or not 1 <= p['identifiers'] <= p['corporate'] <= p['observations']
                or p['names'] > p['corporate'] or not 1 <= p['authorities'] <= p['series']
                or not 0 < p['bytes'] <= 100_000_000 or p['sha256'].encode() not in review):
            raise ValueError('Invalid corporate proof')
        pins[p['sha256']] = (trial_path, pin)
    return pins


def checked(body, path, pin):
    p = pin['corporate_projection']
    snapshot.verify(body, p, 'company edition')
    data = json.loads(body)
    if encode(data) != body or encode(summary(data)) != encode(p):
        raise ValueError('Unverified corporate release')
    trial = json.loads(path.read_bytes())
    sources = {s['source_key']:s for s in trial['config']['sources']}
    if {s['key'] for s in data['series']} != set(trial['changes']):
        raise ValueError('Incomplete series')
    for s in data['series']:
        src = sources[s['key']]
        ch = trial['changes'][s['key']]
        if (s['total'] != ch['count'] or s['date'] != ch['reference_date']
                or [s[k] for k in ('authority','label','register','date','url','population')] !=
                [src[k] for k in ('authority_key','authority_name','register_key','reference_date',
                                  'source_page_url','population_scope')]):
            raise ValueError('Company source mismatch')
    return data


def fetch(sha, entry):
    url = f'{REPO}/releases/download/companies-{sha}/{sha}.json'
    body = read_release(url, entry[1]['corporate_projection']['bytes'])
    return checked(body, *entry)


# Aggregate proof produced by the protected replay of the selected trial pairs.
LEGACY_SHA = "234f170993c6b7ae92575695b68bb5d2851fd212082f4a93df39dd7d0478490c"
STRUCTURED_SHA = "da7118551cbc14039916062e6c545a39aedb48ac72a9ec77eac134e88d093281"
SOURCE_PROOF = "7d40de1e7f372ccc214ef841bafa09bbb9a831db12134992eb643b886dfaff81"
EXTRA_SHA = "ea6330d60faefd3664e0610a57372be153cd6c0c294b68264e047bc782692261"
EXTRA_BYTES = 2311061
EXTRA_COUNT = 7484
NAME_PROOF = "d9effc875d7f5b0774c095d7b725a12368cd92ccef6dc7d1d562adb9a9da5cde"
INTERNAL_COUNT = 103
INTERNAL_SHA = "4b96b46a54fe917e71865d1b71c424f9d13e9a1579ae743bdc7bf09b5fe4d56d"
EXTRA_TRIALS = {
    'biella-2026-12-14': 'ddc1f895a89b949a6a490713150300e9eb086e331d1279033a38910f60547c5b',
    'como-2026-12-15': '8d3ee6fa42d8eb9d1539308a41c5cb3a3b65d890a2a66d2ebd44d42696933197',
    'taranto-2026-12-18-rcb6684e66ff7aa35': '0505fcb1ead73199b12a07f98a949a225b0325097fc520c206cecba97a5cda8b',
    'potenza-2026-12-20': '96bf18534c1025858fd3257c18a50a01eba9d000d935b9b704326d45d55f096e',
    'brescia-2026-12-15': '13be4ef7582a946fce68d1d665853e18c7a42122bd0b41005c0e1e36a6746629',
    'brindisi-2026-12-18': 'd0755f8ab2aa98ee39c9837401c4913c28dd3ca9cf9ee432828e1b09a5628a04',
    'cagliari-2026-12-13': '4c05146bb905c1a92162ba0abf0f8ba11c13680b1e6254b51f31ffc926d1f9ef',
    'lucca-2026-12-15': 'b5ab85243db42cfaa91d15c4935d2f05e6840fd1524df9b0fde1746d3f180a9e',
}


PARTIAL_APPROVED = {
    'oristano-2026-12-09': ('7d785c4cbb05c4bf203d95b364376688c8377105869955116bccfb744343fc6e',
        {"oristano-applicants":8,"oristano-listed":117}),
    'savona-2026-12-18': ('626133ef2d1a5c2eb2d9846b40d8465e8edb3891e66e1aefd4d5e28b367b5741',
        {"savona-applicants":0,"savona-listed":135}),
    'venezia-2026-12-18': ('ac2d63c759fa04a0f281d5f40a915d7ea00d12476b2c6fefe174a562f0255830',
        {"venezia-applicants":166,"venezia-listed":496}),
}


def checked_extra(body):
    if len(body) != EXTRA_BYTES or digest(body) != EXTRA_SHA:
        raise ValueError("Unreviewed replacement bytes")
    rows = json.loads(body)
    if len(rows) != EXTRA_COUNT or encode(sorted(rows, key=encode)) != body:
        raise ValueError("Unexpected replacement cohort")
    from white_list_archive.publishing.presences import fingerprint
    sources = {}
    trials = {**EXTRA_TRIALS, **{k: v[0] for k, v in PARTIAL_APPROVED.items()}}
    allowed = SUPERSEDED.union(*(counts.keys() for _, counts in PARTIAL_APPROVED.values()))
    for stem, expected in trials.items():
        trial = json.loads((TRIALS / (stem + ".json")).read_bytes())
        if fingerprint(trial) != expected:
            raise ValueError("Changed source for approved additions")
        for source in trial["config"]["sources"]:
            sources[source["source_key"]] = source
    for key, day, item in rows:
        src = sources[key]
        if (day != src["reference_date"] or key not in allowed or companies._date(day) != day or not day
                or not (item.get('source_name') or item.get('position'))):
            raise ValueError("Unexpected replacement metadata")
        from white_list_archive.publishing.public_artifact import validate_index
        validate_index(dict(schema_version=1, series=[dict(
            key=key, date=day, label=src["authority_name"], authority=src["authority_key"],
            register=src["register_key"], population=src["population_scope"],
            url=src["source_page_url"], total=src["expected_source_rows"], rows=[item])]))
    return rows


def fetch_extra():
    url = f"{REPO}/releases/download/companies-{EXTRA_SHA}/{EXTRA_SHA}.json"
    return checked_extra(read_release(url, EXTRA_BYTES))


def missing_extra():
    try:
        fetch_extra()
    except HTTPError as exc:
        if exc.code != 404:
            raise
        return True
    return False


def prepare_extra(directory):
    if not missing_extra():
        return 0
    import logging
    from contextlib import redirect_stdout, redirect_stderr
    from audit_replacements import measure

    prior = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            body = measure(bundle=True, official=True, exact=True, partial=True, expanded=True, positions=True)
            checked_extra(body)
    except (Exception, SystemExit):
        raise ValueError("Reviewed replacement replay unavailable") from None
    finally:
        logging.disable(prior)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / (EXTRA_SHA + ".json")).open("xb") as target:
        target.write(body)
    return 1


def add_extra(data, rows):
    """Retire an addition as soon as its edition has been superseded."""
    from white_list_archive.publishing import public_artifact as current_index
    from white_list_archive.publishing.presences import SELECTION
    selected = set()
    for stem, expected in EXTRA_TRIALS.items():
        if SELECTION.get(stem) == expected:
            selected.update(json.loads((TRIALS / (stem + ".json")).read_bytes())["changes"])
    dates = {s["key"]: s["date"] for s in data["series"] if s["key"] in selected}
    existing = {r["identifier"] for s in data["series"] for r in s["rows"]}
    variants = defaultdict(set)
    for key, day, item in rows:
        variants[item["identifier"]].add(item["form"])
    extra = defaultdict(list)
    for key, day, item in rows:
        if dates.get(key) != day:
            continue
        if item["identifier"] in existing or len(variants[item["identifier"]]) != 1:
            continue
        extra[key].append(item)
    result = dict(data, series=[dict(s, rows=sorted(s["rows"] + extra[s["key"]], key=encode))
                                for s in data["series"]])
    current_index.validate_index(result)
    return result, sum(map(len, extra.values()))


from white_list_archive.publishing.documentary_depth import (
    SALERNO_SHA, SALERNO_BYTES, SALERNO_ROWS, PDF_SERIES, pdf_source, groups as documentary_groups, source_cells,
)


def salerno_series(body):
    from white_list_archive.publishing.public_artifact import validate_index
    if len(body) != SALERNO_BYTES or digest(body) != SALERNO_SHA:
        raise ValueError("Unreviewed Salerno positions")
    entries = json.loads(body)
    result = []
    for src in documentary_groups("salerno"):
        key = src["source_key"]
        items = [row for k, date, row in entries if (k, date) == (key, src["reference_date"])]
        group = dict(key=key, label=src["authority_name"], authority="salerno",
                     register=src["register_key"], date=src["reference_date"], population=src["population_scope"],
                     url=src["source_url"], total=src["presences"], rows=sorted(items, key=encode))
        source_cells(src, group)
        result.append(group)
    if len(entries) != sum(SALERNO_ROWS.values()):
        raise ValueError("Salerno release mismatch")
    validate_index(dict(schema_version=1, series=result))
    return result


def fetch_salerno():
    url = f"{REPO}/releases/download/companies-{SALERNO_SHA}/{SALERNO_SHA}.json"
    return salerno_series(read_release(url, SALERNO_BYTES))


def missing_salerno():
    try:
        fetch_salerno()
    except HTTPError as exc:
        if exc.code != 404:
            raise
        return True
    return False


def prepare_salerno(directory):
    if not missing_salerno():
        return 0
    import logging
    from contextlib import redirect_stdout, redirect_stderr
    from salerno_release import reproduce
    prior = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            raw = reproduce()
            salerno_series(raw)
    except (Exception, SystemExit):
        raise ValueError("Salerno replay unavailable") from None
    finally:
        logging.disable(prior)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / (SALERNO_SHA + ".json")).open("xb") as target:
        target.write(raw)
    return 1


PDF_SERIES_ASSETS = {v[4]: k for k, v in PDF_SERIES.items()}


NAMES_SHA = "eda6560f0aaa339a3c1f76ce01a80bf300b4813be2e6923aa62cb310e613f849"
NAMES_SIZE = 22609


def checked_names(body):
    from white_list_archive.publishing.source_positions import edition_form as literal
    if len(body) != NAMES_SIZE or digest(body) != NAMES_SHA:
        raise ValueError("Unreviewed names")
    entries = json.loads(body)
    for key, day, fingerprint, name in entries:
        if not SHA.fullmatch(fingerprint) or not name or literal(name, companies) is None:
            raise ValueError("Unexpected name fields")
    return entries


def read_release(url, size):
    # A probe before publication may have cached a negative response.
    # A fresh query is only for readback. The pinned digest is always checked.
    return snapshot.download(url+"?readback="+str(time.time_ns()), size)


def fetch_names():
    url = f"{REPO}/releases/download/companies-{NAMES_SHA}/{NAMES_SHA}.json"
    return checked_names(read_release(url,NAMES_SIZE))


def missing_names():
    try:
        fetch_names()
    except HTTPError as exc:
        if exc.code != 404:
            raise
        return True
    return False


def recover_positions(data, records, original):
    from white_list_archive.publishing.reviewed_initials import CELLS
    from residual_review import difference, detail
    from white_list_archive.publishing.field_boundaries import display_name, trade_form
    from white_list_archive.publishing.small_positions import APPROVED, recover_name, aligned_observation
    keys = {k for k, _, _ in CELLS.keys() | APPROVED.keys()} & original
    sources = defaultdict(list)
    for record in records:
        if record["source_key"] in keys:
            sources[record["source_key"]].append(record)
    for group in data["series"]:
        key = group["key"]
        if key not in keys:
            continue
        for ordinal, record in difference(sources[key], group):
            identity = key, group["date"], ordinal
            status, listed, expiry, application, sections = detail(record)
            if identity in APPROVED:
                name = recover_name(sources[key], ordinal, companies, sources)
                form, proof = APPROVED[identity]
                if aligned_observation(*identity):
                    # Only the name and expiry were aligned independently.
                    sections = ()
            else:
                name = display_name(key, record["name"])
                if CELLS.get(identity) != name:
                    continue
                form = trade_form(name, companies)
                if not form or status not in companies.STATUS:
                    raise ValueError("Unexpected reviewed position")
            item = dict(position=f'{key}/{group["date"]}/{ordinal}',
                name=name, form=form, status=status, status_text=status, listed=listed,
                expiry=expiry, application=application, sections=list(sections),
                identifier="", source_codes=[])
            if identity in APPROVED and digest(encode(item)) != proof:
                raise ValueError("Reviewed position drift")
            group["rows"].append(item)
        group["rows"].sort(key=encode)


def reviewed_initials(records):
    """Bind the literal to the reviewed edition and the exact unnamed target."""
    key, day = "trapani-listed", "2026-09-11"
    matches = [r["name"] for r in records if r["source_key"] == key
               and r["reference_date"] == day and companies._identifier(r) == "02795040811"]
    if matches != ["I.TEL S.R.L.S. - UNIPERSONALE"]:
        return []
    return [(key, day, "8bcc222bba887634f96c1cd0446cad4a1f5509e36c888368f5db1345c43b3b55", matches[0])]


def complete_names(data, entries):
    from white_list_archive.publishing.source_positions import edition_form as literal
    targets = defaultdict(list)
    for key, day, fingerprint, name in entries:
        targets[key, day, fingerprint].append(name)
    count = 0
    for group in data["series"]:
        blank = Counter(digest(encode(r)) for r in group["rows"] if not r["name"])
        for fingerprint, n in blank.items():
            batch = targets.get((group["key"],group["date"],fingerprint), [])
            if batch and len(batch) != n:
                raise ValueError("Changed multiplicity")
        for item in group["rows"]:
            if item["name"]:
                continue
            key = group["key"],group["date"],digest(encode(item))
            names = targets.get(key)
            if not names:
                continue
            name = names.pop()
            if "position" in item:
                item["form"] = literal(name,companies)
            else:
                item["edition_literal"] = True
            item["name"] = name
            count += 1
        group["rows"].sort(key=encode)
    print(encode(dict(recovered_names=count, retired_names=len(entries)-count)).decode())


def pdf_series(key, body):
    from white_list_archive.publishing.public_artifact import validate_index
    src = pdf_source(key)
    sha, size = PDF_SERIES[key][-2:]
    if len(body) != size or digest(body) != sha:
        raise ValueError("Unreviewed documentary positions")
    entries = json.loads(body)
    rows = [r for k, d, r in entries if k == key and d == src["reference_date"]]
    if len(rows) != len(entries):
        raise ValueError("Wrong selection")
    group = dict(key=key, label=src["authority_name"], authority=src["authority_key"],
                 register=src["register_key"], date=src["reference_date"], population=src["population_scope"],
                 url=src["source_url"], total=src["presences"], rows=sorted(rows, key=encode))
    source_cells(src, group)
    validate_index(dict(schema_version=1, series=[group]))
    return group


def fetch_documentary(key):
    sha, size = PDF_SERIES[key][-2:]
    url = f"{REPO}/releases/download/companies-{sha}/{sha}.json"
    return pdf_series(key, read_release(url, size))


def missing_documentary():
    missing = []
    for key in PDF_SERIES:
        try:
            fetch_documentary(key)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            missing.append(key)
    return missing


SMALL_SHA = "33d637e62c6d5d93d19e4bd794721cb7fb1df603b3751f6aa08dcf9fb9b0a0a4"
SMALL_SIZE = 3552
SMALL_COUNT = 13


def checked_small(body):
    from white_list_archive.publishing.small_positions import matched_form, confirmed_cagliari
    if len(body) != SMALL_SIZE or digest(body) != SMALL_SHA:
        raise ValueError("Unreviewed residual positions")
    entries = json.loads(body)
    if len(entries) != SMALL_COUNT or len({r["position"] for _,_,r in entries}) != SMALL_COUNT:
        raise ValueError("Invalid residual count")
    for key, day, row in entries:
        if confirmed_cagliari(key, day, row, companies):
            continue
        if (row["identifier"] or row["source_codes"] or not row["name"]
                or not row["position"].startswith(f"{key}/{day}/")
                or matched_form(key, day, row["name"]) != row["form"]
                or row["status_text"] != row["status"] or row["status"] not in companies.STATUS):
            raise ValueError("Unexpected residual fields")
    return entries


def fetch_small():
    url = f"{REPO}/releases/download/companies-{SMALL_SHA}/{SMALL_SHA}.json"
    return checked_small(read_release(url, SMALL_SIZE))


def missing_small():
    try:
        fetch_small()
    except HTTPError as exc:
        if exc.code != 404:
            raise
        return True
    return False


def add_small(data, entries):
    groups = {(g["key"],g["date"]):g for g in data["series"]}
    for key, day, row in entries:
        group = groups.get((key, day))
        if not group:
            continue
        if (len(group["rows"]) >= group["total"]
                or any(old.get("position")==row["position"] for old in group["rows"])):
            raise ValueError("Overlapping residual position")
        group["rows"].append(row)
        group["rows"].sort(key=encode)


def prepare_documentary(directory):
    import gzip
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    missing = missing_documentary()
    if missing_names():
        missing.append(None)
    if missing_small():
        missing.append("small")
    if not missing:
        return 0
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for key in missing:
        if key == "small":
            sha, size = SMALL_SHA, SMALL_SIZE
        else:
            sha, size = PDF_SERIES[key][-2:] if key else (NAMES_SHA, NAMES_SIZE)
        try:
            stream = store.client.get_object(Bucket=config.bucket, Key=f"history/v1/observations/{sha}.json.gz")["Body"]
            try:
                with gzip.GzipFile(fileobj=stream) as f:
                    body = f.read(size+1)
            finally:
                stream.close()
            if key == "small":
                checked_small(body)
            elif key:
                pdf_series(key, body)
            else:
                checked_names(body)
        except Exception:
            raise ValueError("Verified documentary replay unavailable") from None
        with (directory / (sha+".json")).open("xb") as target:
            target.write(body)
    return len(missing)


def savona_supplement(pins):
    # No supplemental authority follows from the historical worksheet.
    folder = ROOT / "supplements"
    if not folder.exists() and not folder.is_symlink():
        return None
    from savona_supplement import load
    return load(ROOT, pins)


def prepare_consultation(directory):
    """Emit only reviewed HTML to the short-lived Pages handoff, never the source object."""
    from contextlib import redirect_stderr, redirect_stdout
    import gzip
    from io import BytesIO
    import logging
    from white_list_archive.publishing import consultation, presences

    if (os.getenv("GITHUB_REPOSITORY") != snapshot.REPOSITORY or os.getenv("GITHUB_JOB") != "prepare-companies"
            or os.getenv("GITHUB_EVENT_NAME") not in {"push", "workflow_dispatch"}
            or os.getenv("GITHUB_REF") != "refs/heads/main" or not consultation.authorised()):
        raise ValueError("Protected documentary delivery only")
    sha = os.environ["GITHUB_SHA"]
    revs = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"], timeout=10)
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Bad delivery revision")
    if revs.decode("ascii").splitlines() != [sha, sha] or directory.exists() or directory.is_symlink():
        raise ValueError("Unverified documentary destination")
    national = json.loads(presences.exports(SELECTOR.parent)["presenze.json"])
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from replay_companies import EvidenceStore, StoreConfig, client_for, read_private
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            key = f"history/v1/observations/{consultation.RECEIPT}.json.gz"
            packed = read_private(store, key, consultation.SIZE + 65536)
            with gzip.GzipFile(fileobj=BytesIO(packed)) as f:
                raw = f.read(consultation.SIZE + 1)
            pages = consultation.project(raw, national, corporate_name)
            consultation._readback(national, pages, corporate_name)
    except (Exception, SystemExit):
        raise ValueError("Documentary handoff unavailable") from None
    finally:
        logging.disable(previous)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    for key, body in pages.items():
        with (directory / (key + ".html")).open("xb") as target:
            target.write(body)
    print("Approved documentary observations", consultation.COUNT)


def probe():
    pins = reviews()
    supplement = savona_supplement(pins)
    missing = supplement.missing() if supplement else False
    for sha, entry in pins.items():
        try:
            fetch(sha, entry)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            missing = True
    output('missing', missing or missing_extra() or missing_salerno() or bool(missing_documentary()) or missing_names() or missing_small())


def prepare(directory, *, include_extra=False):
    generated = (prepare_extra(directory) + prepare_salerno(directory) + prepare_documentary(directory)) if include_extra else 0
    pins = reviews()
    supplement = savona_supplement(pins) if include_extra else None
    for sha, entry in pins.items():
        receipt = ROOT/'review_receipts'/entry[0].name
        if receipt.exists() or receipt.is_symlink():
            from verify_company_review_receipts import verify
            verify(receipt)
        try:
            fetch(sha, entry)
            continue
        except HTTPError as exc:
            if exc.code != 404:
                raise
        # Only the protected main-branch step imports the archive adapter.
        from replay_companies import replay
        body = replay(*entry)
        checked(body, *entry)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (directory/(sha+'.json')).open('xb') as f:
            f.write(body)
        generated += 1
    if supplement:
        generated += supplement.prepare(directory)
    output('generated', generated)
    print('New verified corporate files', generated)


def retain(directory):
    pins = reviews()
    paths = sorted(directory.iterdir())
    ordinary = {EXTRA_SHA, SALERNO_SHA, NAMES_SHA, SMALL_SHA, *PDF_SERIES_ASSETS, *pins}
    supplement = savona_supplement(pins) if any(path.stem not in ordinary for path in paths) else None
    supplemental_sha = supplement.sha if supplement else None
    if not paths:
        raise ValueError('No verified corporate assets')
    for path in paths:
        if (path.is_symlink() or not path.is_file() or path.name != path.stem+'.json'
                or (path.stem not in ordinary and path.stem != supplemental_sha)):
            raise ValueError('Unexpected corporate asset')
        if path.stem == supplemental_sha:
            supplement.selection()
            supplement.checked(path.read_bytes())
        elif path.stem == SMALL_SHA:
            checked_small(path.read_bytes())
        elif path.stem == NAMES_SHA:
            checked_names(path.read_bytes())
        elif path.stem in PDF_SERIES_ASSETS:
            pdf_series(PDF_SERIES_ASSETS[path.stem], path.read_bytes())
        elif path.stem == SALERNO_SHA:
            salerno_series(path.read_bytes())
        elif path.stem == EXTRA_SHA:
            checked_extra(path.read_bytes())
        else:
            checked(path.read_bytes(), *pins[path.stem])
    for path in paths:
        sha = path.stem
        if sha == supplemental_sha:
            title = "Savona · indice societario del 23 dicembre 2026"
            notes = f"Denominazioni e limiti {REPO}/blob/{os.environ['GITHUB_SHA']}/{ROOT}/supplements/savona-2026-12-23.md"
        elif sha == SMALL_SHA:
            title = "Posizioni riconciliate nelle edizioni sostitutive"
            notes = "Grafie verificate sulle singole edizioni. Vedi #845."
        elif sha == NAMES_SHA:
            title = "Denominazioni riconciliate per edizione"
            notes = "Solo corrispondenze con la medesima posizione. Vedi #817."
        elif sha in PDF_SERIES_ASSETS:
            src = pdf_source(PDF_SERIES_ASSETS[sha])
            title = src["authority_name"] + " · osservazioni del 21 dicembre 2026"
            notes = "Osservazioni documentali. Stato attuale non verificato. " + src["source_url"]
        elif sha == SALERNO_SHA:
            title = "Salerno · osservazioni del 26 dicembre 2026"
            notes = f"Iscrizioni e prime istanze documentate. {REPO}/blob/{os.environ['GITHUB_SHA']}/{ROOT}/README.md"
        elif sha == EXTRA_SHA:
            title = "Riesame delle forme societarie nelle edizioni sostitutive"
            notes = f"Verifica e limiti {REPO}/blob/{os.environ['GITHUB_SHA']}/{ROOT}/README.md"
        else:
            trial, pin = pins[sha]
            title = 'Indice delle società · '+trial.stem
            notes = (f"Indice parziale delle società. {pin['corporate_projection']['corporate']} presenze societarie. "
                     f"Fonti, limiti e verifica {REPO}/blob/{os.environ['GITHUB_SHA']}/{ROOT}/editions/{trial.stem}.md")
        # On retry, skip a release only after verifying the exact payload.
        def verify_remote():
            if sha == supplemental_sha:
                supplement.fetch()
            elif sha == SMALL_SHA:
                fetch_small()
            elif sha == NAMES_SHA:
                fetch_names()
            elif sha in PDF_SERIES_ASSETS:
                fetch_documentary(PDF_SERIES_ASSETS[sha])
            elif sha == SALERNO_SHA:
                fetch_salerno()
            elif sha == EXTRA_SHA:
                fetch_extra()
            else:
                fetch(sha, pins[sha])

        try:
            verify_remote()
        except HTTPError as exc:
            if exc.code != 404:
                raise
        else:
            continue
        # The probe and creation are not atomic. A competing writer can win.
        # Never replace its asset. Only the original payload validator can
        # establish success, even when the CLI reports a duplicate tag.
        try:
            subprocess.run(['gh','release','create','companies-'+sha,str(path),'--prerelease',
                            '--target',os.environ['GITHUB_SHA'],'--title',title,
                            '--notes',notes],check=True)
        except subprocess.CalledProcessError:
            print("Release creation failed. Checking for a verified concurrent publication.")
        # All newly retained assets can take time to reach the public CDN.
        # Retry only HTTP 404 within a finite budget, never digest failures or 403.
        attempts = 9
        for attempt in range(attempts):
            try:
                verify_remote()
                break
            except HTTPError as exc:
                if exc.code != 404 or attempt == attempts-1:
                    raise
                time.sleep(3*(attempt+1))


def combine(base, supplements):
    """Replace a whole reviewed batch. Never roll a newer series back."""
    from white_list_archive.publishing.companies import corporate_name
    validate(base)
    series = {s['key']: s for s in base['series']}
    changed = set()
    for data in supplements:
        validate(data)
        upgrades = []
        for new in data['series']:
            k = new['key']
            if k in changed:
                raise ValueError('Repeated corporate series')
            changed.add(k)
            prior = series.get(k)
            if prior and any(prior[f] != new[f] for f in ('authority','register','population')):
                raise ValueError('A corporate series changed its scope')
            upgrades.append(not prior or new['date'] > prior['date'])
        if all(upgrades):
            series.update({s['key']:s for s in data['series']})
        elif any(upgrades):
            raise ValueError('Partial company batch requires reconciliation')
    # A previously withheld field must not reappear through another series.
    identities = defaultdict(set)
    for s in series.values():
        for r in s['rows']:
            ident = corporate_name(r['name'])[2] if r['name'] else (r['form'], '')
            identities[r['identifier']].add(ident)
    clean = []
    for _, s in sorted(series.items()):
        accepted = []
        for r in s['rows']:
            variants = identities[r['identifier']]
            if len(variants) > 1:
                if len({v[0] for v in variants}) > 1 or len({v[1] for v in variants if v[1]}) > 1:
                    continue
                # A suppressed name is not evidence of a conflicting identity.
                # Preserve all consistent corporate columns and suppress it everywhere.
                r = dict(r, name='')
            accepted.append(r)
        clean.append(dict(s, rows=sorted(accepted, key=encode)))
    return dict(schema_version=1,series=clean)


def report(data):
    from white_list_archive.publishing import public_artifact as current_index
    result = current_index.index_summary(data)
    # Recompute the same compact, non-identifying breakdown from the live bytes.
    # This includes zero-yield series and is independent of the national selector.
    by_authority = defaultdict(dict)
    for s in data['series']:
        by_authority[s['authority']][s['key']] = [
            s['date'], s['total'], len(s['rows']), sum(bool(row['name']) for row in s['rows'])]
    result['editions'] = dict(by_authority)
    # Retain the original receipt for consumers comparing the Taranto baseline.
    if 'taranto' in by_authority:
        local = [s for s in data['series'] if s['authority'] == 'taranto']
        result['taranto'] = current_index.index_summary(dict(schema_version=1, series=local))
        result['taranto']['editions'] = by_authority['taranto']
    return result


def pending_preview(path, pin):
    """Use only the selected source metadata in PR previews. No unapproved rows."""
    from white_list_archive.publishing.presences import SELECTION, fingerprint
    trial = json.loads(path.read_bytes())
    if fingerprint(trial) != pin['trial_sha256']:
        raise ValueError('Unbound preview')
    from white_list_archive.publishing.documentary_depth import SAVONA_TRIAL
    # The exact Savona document totals need no name-bearing bytes to render
    # a PR preview. The main release still requires the approved asset.
    if SELECTION.get(path.stem) != pin['trial_sha256'] and not (
            path.stem == 'savona-2026-12-23' and pin['trial_sha256'] == SAVONA_TRIAL):
        return None
    data = dict(schema_version=1, series=[
        dict(key=s['source_key'], authority=s['authority_key'], label=s['authority_name'],
             register=s['register_key'], date=s['reference_date'], url=s['source_page_url'],
             population=s['population_scope'], total=s['expected_source_rows'], rows=[])
        for s in trial['config']['sources']])
    validate(data)
    return data


from white_list_archive.publishing import companies
from white_list_archive.acquisition.reuse_profile import _row_flags, _SHAPE, _texts


def reason(row, number, form, variants):
    if not number:
        ids = row.get("identifiers", [])
        if not ids:
            return "missing_id"
        if len(ids) != 1:
            return "multiple_ids"
        token = ids[0]
        if isinstance(token, dict):
            token = token.get("raw_value")
        return "raw_label_or_mismatch" if companies.valid_number(token) else "id_format_or_check"
    if not form:
        if not companies._FORM.search(companies._fold(row["name"])):
            return "unrecognised_suffix"
        return "name_or_form_conflict"
    if row["source_status"] not in companies.STATUS:
        return "status"
    flags = _row_flags(row)
    if flags["contact_clue_rows"] or flags["identifier_shape_rows"]:
        return "contact_or_shape"
    if flags['other_field_shape_rows'] and (
        _SHAPE.search(row['name']) or any(
            any(c.isdigit() for c in m[0]) for text in _texts([
                row.get(k) for k in ('registered_office','secondary_office','outcome_raw',
                                     'requested_activities_raw','requested_activities','source_fields')])
            for m in _SHAPE.finditer(text))):
        return "other_field"
    if len(variants) != 1:
        return "identity_conflict"
    return "admitted"


def review_form(name):
    """Recognise only a trailing qualifier on an otherwise accepted corporate name."""
    if not companies._ALLOWED_NAME.fullmatch(name):
        return None
    match = re.fullmatch(r"(.+?) +(?:UNIPERSONALE|A SOCIO UNICO)", name, re.I | re.ASCII)
    if not match:
        return None
    form = companies.corporate_name(match[1])
    if not form or form[0] not in {"SRL", "SRLS", "SPA"}:
        return None
    # Compare identities without inventing a shorter display name.
    return form[0], "", form[2]


def suffix_group(name):
    folded = companies._fold(name)
    if re.search(r"\b(?:S *N *C|S *A *S|S *A *P *A|S *S)$", folded):
        return "partnership_marker"
    if re.search(r"\b(?:INDIVIDUALE|TITOLARE|PERSONA FISICA)\b", folded):
        return "individual_marker"
    if review_form(name):
        return "single_member"
    return "unresolved"


def diagnose(registry, base, merged, national, *, collect=None):
    """Match the historic filter context, but count only still-selected editions."""
    identities = defaultdict(set)
    qualified = defaultdict(set)
    detail = Counter()
    candidates = 0
    analysed = defaultdict(list)
    for row in registry["records"]:
        number = companies._identifier(row)
        form = companies.corporate_name(row["name"]) if number else None
        if number:
            identities[number].add(form[2] if form else None)
            alternative = form or review_form(row["name"])
            qualified[number].add(alternative[2] if alternative else None)
        analysed[row["source_key"]].append((row, number, form))
    previous = {s["key"]: s for s in base["series"]}
    current = {s["key"]: s for s in merged["series"]}
    totals = Counter()
    residual = 0
    for series in national["series"]:
        if series.get("coverage", "national") != "national":
            continue
        key = series["source_key"]
        old = previous[key]
        active = current[key]
        # Diagnose the unmodified historical registry before structural exclusions.
        from white_list_archive.publishing.structural_rows import correction
        gross = series["presences"] + correction(series)
        gap = gross - len(active["rows"])
        residual += gap
        if old["date"] != active["date"]:
            totals["replacement_requires_replay"] += gap
            continue
        counts = Counter()
        for row, number, form in analysed[key]:
            cause = reason(row, number, form, identities[number])
            counts[cause] += 1
            if cause == "unrecognised_suffix":
                group = suffix_group(row["name"])
                if collect is not None:
                    from suffix_markers import classify
                    group = classify(row["name"], group)
                detail[group] += 1
                alternative = review_form(row["name"])
                if alternative and reason(row, number, alternative, qualified[number]) == "admitted":
                    candidates += 1
                    if collect is not None:
                        collect[key].append((alternative[2], dict(
                            name="", identifier=number, form=alternative[0], status=row["source_status"],
                            listed=companies._date(row.get("observed_listing_date")),
                            expiry=companies._date(row.get("observed_expiry_date")),
                            application=companies._date(row.get("application_date")),
                            sections=companies._sections(row.get("requested_activities", [])))))
        admitted = counts.pop("admitted", 0)
        if (admitted != len(old["rows"]) or admitted < len(active["rows"])
                or sum(counts.values()) + admitted != gross):
            raise ValueError("Corporate diagnostic drift")
        totals.update(counts)
        totals["combined_conflicts"] += admitted - len(active["rows"])
    if sum(totals.values()) != residual:
        raise ValueError("Residual diagnostic drift")
    report = dict(total=residual, first_failure=dict(totals))
    if detail:
        report.update(suffix_detail=dict(detail), qualified_for_review=candidates)
    return report


REVIEWED_COHORT = "436c2ac1efd44f286c25935028d68c84a9752645791e0c7d92fdad4527f83646"
REVIEWED_REGISTRY = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"


# These series had already been superseded at review. Never restore their old rows.
SUPERSEDED = frozenset("""
biella-applicants biella-listed
brescia-applicants brescia-listed
brindisi-applicants brindisi-listed
cagliari-applicants cagliari-listed
como-applicants como-listed
lucca-applicants lucca-listed
potenza-combined taranto-applicants
taranto-listed
""".split())


def reviewed_additions(registry, base, data, additions):
    """Authenticate the original set even when later editions displace a subset."""
    dates = {s["key"]: s["date"] for s in data["series"]}
    original = [s for s in base["series"] if s["key"] not in SUPERSEDED]
    if any(dates[s["key"]] != s["date"] for s in original):
        frozen = dict(series=[dict(source_key=s["key"], presences=s["total"]) for s in original])
        additions = defaultdict(list)
        diagnose(registry, base, base, frozen, collect=additions)
    reviewed = [[s["key"], s["date"], item] for s in original
                for _, item in additions.get(s["key"], [])]
    if len(reviewed) != 373 or digest(encode(sorted(reviewed, key=encode))) != REVIEWED_COHORT:
        raise ValueError("Unrecognised single-member cohort")
    return {s["key"]: additions[s["key"]] for s in original
            if s["key"] in additions and dates[s["key"]] == s["date"]}


def recover(data, additions):
    """Only add observations in the active, unchanged editions. Reject collisions."""
    existing = defaultdict(set)
    for series in data["series"]:
        for item in series["rows"]:
            identity = companies.corporate_name(item["name"])[2] if item["name"] else (item["form"], "")
            existing[item["identifier"]].add(identity)
    updated = []
    accepted = []
    for series in data["series"]:
        key = series["key"]
        rows = list(series["rows"])
        for identity, item in additions.get(key, []):
            if existing.get(item["identifier"]):
                raise ValueError("Additional corporate identity needs reconciliation")
            rows.append(item)
            accepted.append([key, series["date"], item])
        updated.append(dict(series, rows=sorted(rows, key=encode)))
    if len(accepted) != sum(map(len, additions.values())):
        raise ValueError("Unselected company series")
    result = dict(data, series=updated)
    validate(result)
    return result, digest(encode(sorted(accepted, key=encode)))


BENEFIT_SHA = "ec402aff280bcb64144a17256c96422e619e92b79ab9cb82c72a8b9015784923"


def benefit_rows(records, base, data, original):
    from white_list_archive.publishing.public_artifact import benefit_stem
    taken = {r["identifier"] for s in data["series"] for r in s["rows"]}
    variants = defaultdict(set)
    candidates = []
    frozen = {s["key"] for s in base["series"]} - SUPERSEDED
    for row in records:
        number = companies._identifier(row)
        if not number:
            continue
        name = row["name"]
        variants[number].add(name)
        if row["source_key"] in frozen and "BENEFIT" in name.upper():
            stem = benefit_stem(name, recognition_only=True)
            if stem and suffix_group(name) == "unresolved":
                candidates.append((row, number, companies.corporate_name(stem)))
    admitted = defaultdict(list)
    for row, number, form in candidates:
        if reason(row, number, form, variants[number]) == "admitted":
            admitted[row["source_key"]].append(dict(
                name=row["name"] if form[1] else "", identifier=number, form=form[0],
                status=row["source_status"], listed=companies._date(row.get("observed_listing_date")),
                expiry=companies._date(row.get("observed_expiry_date")),
                application=companies._date(row.get("application_date")),
                sections=companies._sections(row.get("requested_activities", []))))
    reviewed = [[s["key"], s["date"], row] for s in base["series"] for row in admitted[s["key"]]]
    if digest(encode(sorted(reviewed, key=encode))) != BENEFIT_SHA:
        raise ValueError("Unexpected benefit observations")
    print(encode(dict(benefit_candidates=len(candidates), benefit_count=len(reviewed),
                      benefit_names=sum(bool(row["name"]) for _, _, row in reviewed),
                      benefit_digest=digest(encode(sorted(reviewed, key=encode))))).decode())
    selected = []
    for s in data["series"]:
        if s["key"] in original:
            rows = [r for r in admitted[s["key"]] if r["identifier"] not in taken]
            selected.extend(rows)
            s["rows"] = sorted(s["rows"] + rows, key=encode)
    print(encode(dict(benefit_published=len(selected), names=sum(bool(r["name"]) for r in selected))).decode())


def examples(records, selected, additions):
    """Report only closed-vocabulary shapes. No arbitrary source tokens."""
    from form_review import FORM
    from suffix_markers import classify, subtype
    from white_list_archive.publishing import public_artifact as current_index
    wanted = {r["identifier"] for entries in additions.values() for _, r in entries if not r["name"]}
    shapes = defaultdict(Counter)
    labels = {"DI", "DEL", "DELLA", "DEI", "DE", "DA", "IN", "LIQUIDAZIONE",
              "A", "SOCIO", "UNICO", "CON", "UNIPERSONALE", "SEMPLIFICATA",
              "SOCIETA", "BENEFIT", "AGRICOLA", "SOCIALE", "IN", "BREVE", "FORMA", "COOPERATIVA", "CONSORTILE", "RESPONSABILITA", "LIMITATA"}

    def mask(value):
        return " ".join(w if w in labels else "ACT" if w in current_index.ACTIVITY_WORDS
                        else "KNOWN" if w in companies._BUSINESS else "NUM" if w.isdigit()
                        else "INITIAL" if len(w) == 1 else "WORD" for w in value.split())

    for row in records:
        if row["source_key"] not in selected:
            continue
        number = companies._identifier(row)
        name = row["name"]
        if not number or companies._FORM.search(companies._fold(name)):
            continue
        group = classify(name, suffix_group(name))
        text = companies._fold(name)
        if number in wanted:
            category = "name"
        elif group == "corporate_inside":
            category = subtype(name, group)
        elif group in {"partnership_marker", "other_form_inside"}:
            match = re.search(r"\b(?:S *N *C|S *A *S)\b", text)
            if match:
                shapes["partnership"][mask(text[:match.start()]) + " PART " + mask(text[match.end():])] += 1
            continue
        else:
            continue
        hit = FORM.search(text)
        if hit:
            shapes[category][mask(text[:hit.start()]) + " FORM " + mask(text[hit.end():])] += 1
    for category, totals in sorted(shapes.items()):
        print(encode(dict(shape=category, examples=totals.most_common(5))).decode())


def restore_names(registry, additions, *, expanded=False):
    """Preserve each literal name only when all occurrences agree."""
    from white_list_archive.publishing import public_artifact as current_index
    def accepted(name):
        stem = current_index.qualified_stem(name)
        return bool(stem and (expanded or companies.corporate_name(stem)[1]))

    wanted = {item["identifier"] for entries in additions.values() for _, item in entries}
    values = defaultdict(set)
    flags = defaultdict(set)
    per_source = defaultdict(set)
    for row in registry["records"]:
        key = companies._identifier(row)
        if key in wanted:
            name = row["name"]
            values[key].add(name if accepted(name) else "")
            per_source[row.get("source_key"), key].add(name)
            if not accepted(name):
                folded = companies._fold(name)
                flags[key].add("link" if companies._LINK.search(folded) else
                               "ambiguous_words" if review_form(name) else "other_form")
    held = Counter()
    count = 0
    for source, entries in additions.items():
        for identity, item in entries:
            names = values[item["identifier"]]
            if expanded and len(names) > 1 and "" not in names and len({companies._fold(n) for n in names}) == 1:
                names = per_source[source, item["identifier"]]
            if len(names) == 1 and "" not in names:
                name, = names
                if review_form(name)[2] != identity:
                    raise ValueError("Mismatched qualified identity")
                item["name"] = name
                count += 1
            else:
                reasons = flags[item["identifier"]]
                held[next(iter(reasons)) if len(reasons) == 1 and len(names) == 1 else "variants"] += 1
    print(encode(dict(name_holds=dict(held))).decode())
    return count


def restore_edition_names(data, records, selected, *, allow_repeated=False):
    """Match only already released observations of the exact approved edition."""
    from white_list_archive.publishing.official_names import parse, MIXED
    from white_list_archive.publishing.public_artifact import validate_index
    targets = defaultdict(list)
    stats = Counter()
    for series in data["series"]:
        for item in series["rows"]:
            if not item["name"]:
                if series["key"] not in selected:
                    stats["replacement"] += 1
                else:
                    targets[series["key"], series["date"], item["identifier"]].append(item)
    candidates = defaultdict(list)
    for row in records:
        key = row["source_key"], row["reference_date"], companies._identifier(row)
        if key in targets:
            candidates[key].append(row)
    for key, items in targets.items():
        rows = candidates[key]
        repeated = len(rows) != 1 or len(items) != 1
        if repeated and (not allow_repeated or len(rows) != len(items)
                         or len({r["name"] for r in rows}) != 1):
            stats["multiplicity"] += len(items)
            continue
        row = rows[0]
        fields = parse(row["name"], companies.FORMS)
        if not fields:
            cause = "mixed_marker" if MIXED.search(companies._fold(row["name"])) else "unresolved_text"
            stats[cause] += len(items)
            continue
        if any(reason(r, key[2], fields, {r["name"]}) != "admitted" for r in rows):
            stats["source_hold"] += len(items)
            continue
        expected = Counter(encode([
            fields["form"], r["source_status"], companies._date(r.get("observed_listing_date")),
            companies._date(r.get("observed_expiry_date")), companies._date(r.get("application_date")),
            companies._sections(r.get("requested_activities", []))]) for r in rows)
        actual = Counter(encode([item[k] for k in ("form", "status", "listed", "expiry", "application", "sections")])
                         for item in items)
        if expected != actual:
            stats["mismatch"] += len(items)
            continue
        for item in items:
            item.update(fields)
        stats["repeated" if repeated else "restored"] += len(items)
    for series in data["series"]:
        series["rows"].sort(key=encode)
    validate_index(data)
    print(encode(dict(edition_review=stats)).decode())
    return stats


def summary_names(data):
    rows = [r for s in data["series"] for r in s["rows"]]
    return dict(observations=len(rows), visible=sum(bool(r["name"]) for r in rows),
                missing=sum(not r["name"] for r in rows))


def apply_official(data, entries, active, *, existing_only=()):
    """Match complete observations within each edition, preserving multiplicity."""
    from white_list_archive.publishing.public_artifact import validate_index
    def signature(r):
        return encode([r[k] for k in ("identifier", "form", "status", "listed", "expiry", "application", "sections")])

    metrics = Counter()
    by_series = defaultdict(list)
    forms = defaultdict(set)
    for s in data["series"]:
        for r in s["rows"]:
            forms[r["identifier"]].add(r["form"])
    for key, day, item in entries:
        if active.get(key) == day:
            by_series[key].append(item)
            forms[item["identifier"]].add(item["form"])
    for s in data["series"]:
        key = s["key"]
        existing = defaultdict(list)
        prepared = defaultdict(list)
        for i, row in enumerate(s["rows"]):
            existing[row["identifier"]].append(i)
        for item in by_series[key]:
            prepared[item["identifier"]].append(item)
        for number, candidates in prepared.items():
            if len(forms[number]) != 1:
                metrics["form_conflict"] += len(candidates)
                continue
            remaining = list(candidates)
            matches = []
            # Reserve literal matches first. Blank legacy rows can take only
            # the remaining observations with identical non-name fields.
            for index in sorted(existing[number], key=lambda i: not s["rows"][i]["name"]):
                old = s["rows"][index]
                literal = old.get("source_name", old["name"])
                pos = next((i for i, item in enumerate(remaining)
                            if signature(item) == signature(old)
                            and (not literal or literal == item["source_name"])), None)
                if pos is not None:
                    matches.append((index, remaining.pop(pos)))
            for index, item in matches:
                metrics["restored"] += int(not s["rows"][index]["name"])
                s["rows"][index] = item
            if key not in existing_only and len(matches) == len(existing[number]):
                s["rows"].extend(remaining)
                metrics["added"] += len(remaining)
            else:
                metrics["unmatched"] += len(remaining)
        s["rows"].sort(key=encode)
    validate_index(data)
    for s in data["series"]:
        for row in s["rows"]:
            if "source_name" in row:
                metrics[row["form"]] += 1
                for field in ("annotation", "abbreviation", "single_member"):
                    metrics[field] += int(bool(row[field]))
    print(encode(dict(official_result=metrics)).decode())
    return metrics


def build(preview=False, site=SITE):
    from white_list_archive.publishing import public_artifact as current_index
    manifest = json.loads(SELECTOR.read_bytes())
    snapshot.validate_manifest(manifest)
    body = (site/'data/registry.json').read_bytes()
    snapshot.verify(body, manifest['files']['registry.json'], 'registry.json')
    registry = json.loads(body)
    base = project(registry)
    supplements = []
    pins = reviews()
    for sha, entry in pins.items():
        try:
            supplements.append(fetch(sha, entry))
        except HTTPError as exc:
            if not preview or exc.code != 404:
                raise
            pending = pending_preview(*entry)
            if pending is not None:
                supplements.append(pending)
            print('Preview only. The new corporate release is pending protected replay.')
    data = combine(base, supplements)
    from white_list_archive.publishing import presences, edition_projections
    files = presences.exports(SELECTOR.parent, body)
    national = edition_projections.read_exports(files)
    for name in presences.FILES:
        existing = site / 'data' / name
        if existing.exists() and existing.read_bytes() != files[name]:
            raise ValueError('Portal presence edition mismatch')
    additions = defaultdict(list)
    baseline = diagnose(registry, base, data, national, collect=additions)
    from suffix_markers import breakdown
    active = {s["key"]: s["date"] for s in data["series"]}
    original = {s["key"] for s in base["series"] if active[s["key"]] == s["date"]}
    detail = breakdown((r for r in registry["records"] if r["source_key"] in original), suffix_group)
    if sum(detail.values()) != baseline["first_failure"].get("unrecognised_suffix", 0):
        raise ValueError("Unbalanced lexical audit")
    print(encode(dict(before_recovery=baseline, detail=detail)).decode())
    from form_review import scan
    checks, internal = scan(registry["records"], original)
    print(encode(dict(field_review=checks)).decode())
    if digest(body) == REVIEWED_REGISTRY:
        additions = reviewed_additions(registry, base, data, additions)
        data, cohort = recover(data, additions)
        restored = restore_names(registry, additions, expanded=True)
        examples(registry["records"], original, additions)
        for group in data["series"]:
            group["rows"].sort(key=encode)
        current_index.validate_index(data)
        print(encode(dict(restored_names=restored)).decode())
        count = sum(map(len, additions.values()))
        print(encode(dict(recovered=count, cohort_sha256=cohort, residual=baseline["total"]-count)).decode())
    try:
        official = fetch_extra()
    except HTTPError as exc:
        if not preview or exc.code != 404:
            raise
        old = "c6b5f54d05bb272eced57300b34995b52efab7f59bf16d797232de741369ae23"
        prior_release = snapshot.download(f"{REPO}/releases/download/companies-{old}/{old}.json", 1580222)
        if digest(prior_release) != old:
            raise ValueError("Invalid preview reference")
        official = json.loads(prior_release)
        print("Preview only. Awaiting verified source observations.")
    legacy = snapshot.download(f"{REPO}/releases/download/companies-{LEGACY_SHA}/{LEGACY_SHA}.json", 5339)
    if len(legacy) != 5339 or digest(legacy) != LEGACY_SHA:
        raise ValueError("Changed historical supplement")
    extra = json.loads(legacy)
    data, inserted = add_extra(data, extra)
    print(encode(dict(replacement_recovered=inserted, replacement_reviewed=len(extra),
                      replacement_names=sum(bool(row["name"]) for _, _, row in extra))).decode())
    if digest(body) == REVIEWED_REGISTRY:
        # Reproduce the reviewed set against the original dates even after
        # refreshes, then retire superseded keys and check cross-edition IDs.
        frozen = {s["key"] for s in base["series"]} - SUPERSEDED
        if original != frozen:
            _, internal = scan(registry["records"], frozen)
        reviewed = [[s["key"], s["date"], row] for s in base["series"]
                    for row in internal.get(s["key"], [])]
        if len(reviewed) != INTERNAL_COUNT or digest(encode(sorted(reviewed, key=encode))) != INTERNAL_SHA:
            raise ValueError("Unrecognised internal-form additions")
        taken = {r["identifier"] for s in data["series"] for r in s["rows"]}
        approved = [[s["key"], s["date"], row] for s in data["series"] if s["key"] in original
                    for row in internal.get(s["key"], []) if row["identifier"] not in taken]
        print(encode(dict(internal_count=len(approved), internal_sha=digest(encode(sorted(approved, key=encode))))).decode())
        new_ids = {row["identifier"] for _, _, row in approved}
        literals = defaultdict(set)
        for record in registry["records"]:
            number = companies._identifier(record)
            if number in new_ids:
                literals[number].add(record["name"])
        displayed = 0
        for _, _, row in approved:
            names = literals[row["identifier"]]
            if len(names) == 1:
                name, = names
                if current_index.prefix_stem(name):
                    row["name"] = name
                    displayed += 1
        print(encode(dict(internal_names=displayed)).decode())
        for s in data["series"]:
            if s["key"] not in original:
                continue
            s["rows"].extend(r for r in internal.get(s["key"], []) if r["identifier"] not in taken)
            s["rows"].sort(key=encode)
        benefit_rows(registry["records"], base, data, original)
        from white_list_archive.publishing.official_names import candidates
        evidence, stats = candidates(registry["records"], frozen, companies, reason)
        if digest(encode(evidence)) != NAME_PROOF:
            raise ValueError("Unreviewed names in base registry")
        print(encode(dict(official_digest=NAME_PROOF, official_metrics=stats)).decode())
        current = {k: active[k] for k in original & frozen}
    else:
        evidence, current = [], {}
    from white_list_archive.publishing.presences import SELECTION
    for stem, expected in EXTRA_TRIALS.items():
        if SELECTION.get(stem) == expected:
            for k in json.loads((TRIALS / (stem + ".json")).read_bytes())["changes"]:
                if k in active:
                    current[k] = active[k]
    if digest(body) == REVIEWED_REGISTRY:
        from residual_review import proposals
        updates = proposals(registry["records"], frozen)
        if digest(encode(sorted(updates, key=encode))) != STRUCTURED_SHA:
            raise ValueError("Unreviewed annotation changes")
        evidence.extend(updates)
    previous = summary_names(data)
    if digest(body) == REVIEWED_REGISTRY:
        prior = [(k, r["identifier"]) for k, entries in additions.items() for _, r in entries if not r["name"]]
    from white_list_archive.publishing.presences import PARTIAL
    partial_keys = set()
    for stem, pair in PARTIAL_APPROVED.items():
        if PARTIAL.get(stem) == pair:
            for key, count in pair[1].items():
                group = next(s for s in data["series"] if s["key"] == key)
                if len(group["rows"]) != count:
                    raise ValueError("Partial coverage changed")
                partial_keys.add(key)
                current[key] = active[key]
    positions = [entry for entry in official if "position" in entry[2]]
    official = [entry for entry in official if "position" not in entry[2]]
    apply_official(data, evidence + official, current, existing_only=partial_keys)
    if digest(body) == REVIEWED_REGISTRY:
        restore_edition_names(data, registry["records"], original & frozen, allow_repeated=True)
    from white_list_archive.publishing.official_names import structured
    types = Counter()
    for group in data["series"]:
        for row in group["rows"]:
            if row.get("annotation") and "annotation_type" not in row:
                details = structured(row["source_name"], companies.FORMS)
                if details and all(row[k] == v for k, v in details.items() if k in row):
                    row.update(details)
            if row.get("annotation_type"):
                types[row["annotation_type"]] += 1
        group["rows"].sort(key=encode)
    print(encode(dict(annotation_types=types)).decode())
    if digest(body) == REVIEWED_REGISTRY:
        from residual_review import batch
        additions_by_source, metrics = batch(registry["records"], data["series"], original & frozen)
        if original == frozen and digest(encode(additions_by_source)) != SOURCE_PROOF:
            raise ValueError("Unreviewed source observations")
        # A later selection can retire keys, never introduce new source
        # records here. Each surviving row comes from the pinned registry.
        if not original.issubset(frozen):
            raise ValueError("Unreviewed source edition")
        positions.extend(additions_by_source)
    groups = {g["key"]: g for g in data["series"]}
    metrics = Counter()
    for k, day, row in positions:
        if k not in current or k in partial_keys or current[k] != day:
            continue
        groups[k]["rows"].append(row)
        metrics["published"] += 1
        metrics["no_form"] += int(not row["form"])
        metrics["multiple_codes"] += int(len(row["source_codes"]) > 1)
        metrics["invalid_code"] += int(any(not i["valid"] for i in row["source_codes"]))
        metrics["no_display_code"] += int(not row["source_codes"])
        metrics["other_status"] += int(row["status"] not in companies.STATUS)
    for group in data["series"]:
        group["rows"].sort(key=encode)
    print(encode(dict(source_positions=metrics)).decode())
    if all(src in national["series"] for src in documentary_groups("salerno")):
        try:
            salerno = fetch_salerno()
        except HTTPError as exc:
            if not preview or exc.code != 404:
                raise
            print("Salerno pending verified replay on main")
        else:
            data["series"].extend(salerno)
            data["series"].sort(key=lambda s: s["key"])
            print(encode(dict(salerno_verified={g["key"]: len(g["rows"]) for g in salerno})).decode())
    for key in PDF_SERIES:
        if pdf_source(key) not in national["series"]:
            continue
        try:
            data["series"].append(fetch_documentary(key))
        except HTTPError as exc:
            if not preview or exc.code != 404:
                raise
    data["series"].sort(key=lambda s: s["key"])
    try:
        complete_names(data, fetch_names())
    except HTTPError as exc:
        if not preview or exc.code != 404:
            raise
    if digest(body) == REVIEWED_REGISTRY:
        complete_names(data, reviewed_initials(registry["records"]))
        recover_positions(data, registry["records"], original)
    try:
        add_small(data, fetch_small())
    except HTTPError as exc:
        if not preview or exc.code != 404:
            raise
    from white_list_archive.publishing.structural_rows import correction, excluded
    for series in national["series"]:
        amount = correction(series)
        if amount:
            group = groups[series["source_key"]]
            if (sum(map(excluded, registry["records"])) != amount
                    or group["total"] != series["presences"] + amount):
                raise ValueError("Structural exclusion mismatch")
            group["total"] = series["presences"]
    from white_list_archive.publishing.minimal_positions import render_selected
    minimal = render_selected(SELECTOR.parent, body, data, national)
    supplement = savona_supplement(pins)
    if supplement:
        data = supplement.apply(data, national, minimal, preview)
    after = summary_names(data)
    coverage = {s["source_key"]: s.get("coverage", "national") for s in national["series"]}
    remaining = Counter()
    for group in data["series"]:
        key = group["key"]
        scope = "original" if key in original else "replacement" if key in current and key not in partial_keys else coverage.get(key, "other")
        remaining[scope] += sum(not r["name"] for r in group["rows"])
    rows = [r for s in data["series"] for r in s["rows"] if r["name"]]
    fields = {k: sum(bool(r.get(k)) for r in rows) for k in ("annotation", "abbreviation", "single_member")}
    print(encode(dict(remaining_by_scope=remaining, final_fields=fields, visible_forms=Counter(r["form"] for r in rows))).decode())
    print(encode(dict(name_balance=dict(before=previous, after=after))).decode())
    if digest(body) == REVIEWED_REGISTRY:
        named = {(s["key"], r["identifier"]) for s in data["series"] for r in s["rows"] if r["name"]}
        old_extra = [(k, r["identifier"]) for k, day, r in extra if not r["name"] and current.get(k) == day]
        print(encode(dict(supplement_holds=len(old_extra), now_named=sum(pair in named for pair in old_extra))).decode())
        print(encode(dict(previous_holds=len(prior), now_named=sum(pair in named for pair in prior))).decode())
    result = report(data)
    from white_list_archive.publishing import consultation
    active = consultation.authorised()
    if preview and (site/'data'/consultation.FOLDER).exists():
        raise ValueError("Protected handoff not allowed in a preview")
    minimal = consultation.local(site, national, minimal, result["sha256"], corporate_name,
                                 required=active and not preview)
    dest = site/'data/companies.json'
    if dest.is_symlink():
        raise ValueError('Unexpected index path')
    from white_list_archive.publishing.access_audit import partition
    partition(national, data, json.loads(minimal))
    identifiers = edition_projections.identifier_index(data)
    if len(identifiers) != result["identifiers"]:
        raise ValueError('Company identifier balance')
    dest.write_bytes(encode(data))
    snapshot.verify(dest.read_bytes(),result,dest.name)
    output('companies', dict(result, minimal_file=dict(bytes=len(minimal), sha256=digest(minimal))))
    print(encode(result).decode())


def public_positions(national, companies):
    """Match only the approved corporate subset of the selected edition."""
    from white_list_archive.publishing import public_artifact as current_index
    current_index.validate_index(companies)
    by_key = {s['key']: s for s in companies['series']}
    selected = {}
    for entry in national['series']:
        key = entry['source_key']
        series = by_key.get(key)
        if series and entry.get('coverage') == 'documentary_only' and entry.get('authority_key') == 'oristano':
            from white_list_archive.publishing.documentary_depth import oristano_cells
            oristano_cells(entry, series)
            selected[key] = series['rows']
            continue
        if series and entry.get('coverage') == 'documentary_only' and entry.get('authority_key') == 'venezia':
            from white_list_archive.publishing.documentary_depth import venezia_cells
            venezia_cells(entry, series)
            selected[key] = series['rows']
            continue
        size = len(series['rows']) if series and entry.get('coverage') == 'corporate_only' else (series or {}).get('total')
        if series and entry['presences'] == size and all(entry[k] == series[v] for k, v in (
                ('authority_key', 'authority'), ('register_key', 'register'),
                ('population_scope', 'population'), ('reference_date', 'date'),
                )):
            selected[key] = series['rows']
    return selected


def access_report(national, companies):
    selected = public_positions(national, companies)
    counts = Counter()
    for entry in national['series']:
        counts[entry['authority_key']] += len(selected.get(entry['source_key'], ()))
    return dict(total=national['total'], public_positions=sum(counts.values()),
                matching_series=len(selected), authorities=sum(n > 0 for n in counts.values()),
                partial={r['authority_key']: counts[r['authority_key']] for r in national['series'] if r.get('coverage') == 'corporate_only'},
                pilots={k: counts[k] for k in ('brindisi', 'cagliari', 'lucca')})


def confirm(expected, attempts=6):
    expected = dict(expected)
    minimal_file = expected.pop('minimal_file', None)
    if os.environ.get('PAGES_URL','').rstrip('/')+'/' != snapshot.PAGES_URL:
        raise ValueError('Untrusted deployment')
    if not SHA.fullmatch(expected['sha256']) or not 1 <= expected['bytes'] <= 200_000_000:
        raise ValueError('Invalid corporate comparison')
    for attempt in range(attempts):
        try:
            def read(name, size):
                return snapshot.download(snapshot.PAGES_URL+name+'?companies='+expected['sha256']+
                                         '&attempt='+str(attempt), size)
            body = read('data/companies.json',expected['bytes'])
            snapshot.verify(body, expected, 'live company index')
            if encode(report(json.loads(body))) != encode(expected):
                raise ValueError('Unexpected corporate metrics')
            for name in ('index.html','app.js','companies.js','styles.css'):
                target = (SITE/name).read_bytes()
                if read(name,len(target)) != target:
                    raise ValueError('Corporate interface is not live')
            from white_list_archive.publishing.presences import exports
            files = exports(SELECTOR.parent)
            national = files['presenze.json']
            for name, content in files.items():
                if read('data/' + name, len(content)) != content:
                    raise ValueError('Different live national selection')
            if minimal_file:
                if not 0 < minimal_file['bytes'] < 2_000_000:
                    raise ValueError('Invalid minimal register size')
                raw = read('data/minime.json', minimal_file['bytes'])
                snapshot.verify(raw, minimal_file, 'minimal positions')
                report_min = json.loads(raw)
                from white_list_archive.publishing import consultation
                if consultation.authorised() != ("consultation" in report_min):
                    raise ValueError("Missing or withdrawn documentary release")
                consultation.online(json.loads(national), report_min, expected["sha256"], corporate_name, read)
                from white_list_archive.publishing.access_audit import (
                    national_balance, partition, render_dashboard,
                )
                counts, rows = partition(json.loads(national), json.loads(body), report_min)
                table = render_dashboard(counts, rows)
                print(encode(dict(live_balance=national_balance(counts, rows))).decode())
                print(encode(dict(minimal_verified=minimal_file, corporate=report_min['corporate'],
                                  minimal=report_min['minimal'], series=len(report_min['series']))).decode())
            access = access_report(json.loads(national), json.loads(body))
            if minimal_file and "consultation" in report_min:
                access.update(public_positions=report_min["corporate"], separate_consultation=consultation.COUNT,
                              matching_series=sum(bool(r[-2]) for r in rows),
                              authorities=len({r[0] for r in rows if r[-2]}))
            print(encode(dict(national_access=access)).decode())
            print(encode(dict(verified_online=True,companies=expected)).decode())
            if minimal_file and os.environ.get('GITHUB_STEP_SUMMARY'):
                with Path(os.environ['GITHUB_STEP_SUMMARY']).open('a', encoding='utf-8') as out:
                    out.write('\n' + table)
            return
        except (URLError, OSError, ValueError):
            if attempt+1 == attempts:
                raise
            time.sleep(5*(attempt+1))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['probe','prepare','consult','retain','build','verify'])
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()
    if args.action == 'probe':
        from white_list_archive.publishing import consultation
        output('consultation', consultation.authorised())
        probe()
    elif args.action == 'build':
        build(args.preview)
    elif args.action == 'verify':
        confirm(json.loads(os.environ['COMPANIES']))
    else:
        if os.environ.get('GITHUB_REF') != 'refs/heads/main' or os.environ.get('GITHUB_EVENT_NAME') not in ('push','workflow_dispatch'):
            raise SystemExit('Protected main release only')
        directory = Path(os.environ['RUNNER_TEMP'])/'approved-companies'
        if args.action == 'consult':
            prepare_consultation(directory.parent/'consultazione')
        elif args.action == 'prepare':
            prepare(directory, include_extra=True)
        else:
            retain(directory)
