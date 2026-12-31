"""Private occurrence ledger for documentary cohorts. No publication decision."""
from collections import Counter, defaultdict
from html import unescape
import json
from pathlib import Path
import re

from white_list_archive.publishing import access_audit, companies, consultation, presences, public_snapshot
from white_list_archive.semantic import fiscal_audit as fiscal
from white_list_archive.storage.private_observations import save_snapshot


TARGETS = {'venezia': 1088, 'terni': 383, 'savona': 332, 'vicenza': 322, 'rovigo': 296}


def require(ok):
    if not ok:
        raise ValueError('Documentary version or balance changed')


def _name(value):
    return ' '.join((value or '').split())


def _numbers(row):
    values = set(fiscal.TOKEN.findall(fiscal.clean(row.get('identifier_field_raw'))))
    for item in row.get('identifiers') or ():
        values.add(fiscal.clean(item.get('raw_value') if isinstance(item, dict) else item))
    return {value for value in values if fiscal.NUMBER.fullmatch(value)}


def separate(records, cards, names, expected):
    """Match only inside one bound series. Never break a tie by record order."""
    require(not (cards and names))
    require(len(records) == len(cards) + len(names) + expected)
    by_number, by_name = defaultdict(set), defaultdict(set)
    for i, row in enumerate(records):
        for number in _numbers(row):
            by_number[number].add(i)
        name = _name(row.get('name'))
        if name:
            by_name[name].add(i)
            form = companies.corporate_name(name)
            if form and form[1]:
                by_name[form[1]].add(i)
    groups = Counter()
    for card in cards:
        number, name = card['identifier'], _name(card['name'])
        hits = by_number[number] if number else by_name[name]
        if number and not hits and name:
            hits = {i for i in by_name[name] if not _numbers(records[i])}
        # A recovered literal on a held row does not make it an index row.
        # Documentary-only HTML has no such status and uses the separate loop below.
        if card.get('status') in companies.STATUS:
            hits = {i for i in hits if records[i].get('source_status') == card['status']}
        if len(hits) > 1 and name and hits & by_name[name]:
            hits = hits & by_name[name]
        groups[frozenset(hits)] += 1
    for name in names:
        groups[frozenset(by_name[_name(name)])] += 1

    visible, ambiguous = set(), set()
    for hits, count in groups.items():
        if len(hits) < count or hits & (visible | ambiguous):
            # Preserve the whole cohort for review if a subtraction is unproved.
            return ['unresolved'] * len(records)
        if count == len(hits):
            visible.update(hits)
        else:
            ambiguous.update(hits)
    return [('visible' if i in visible else 'ambiguous' if i in ambiguous else 'residual')
            for i in range(len(records))]


def recover(source, records, cards, names, expected):
    require(len(records) == source['presences'] and all(
        fiscal.key(row) == fiscal.key(source) for row in records))
    states = separate(records, cards, names, expected)
    ledger = []
    for ordinal, (row, state) in enumerate(zip(records, states, strict=True), 1):
        if state == 'visible':
            continue
        evidence = {k: row[k] for k in (
            'name', 'identifier_field_raw', 'identifiers', 'verified_fiscal_columns',
            'record_locator', 'fiscal_hold', 'reader_review', 'source_status') if k in row}
        locator = (row.get('source_fields') or {}).get('physical_locator')
        if locator:
            evidence['physical_locator'] = locator
        flags = fiscal.measure([row])
        form = companies.corporate_name(_name(row.get('name')))
        ledger.append(dict(ordinal=ordinal, state=state, evidence=evidence,
                           single=bool(flags['confirmed_single']),
                           corporate_name=bool(form and form[1] == _name(row.get('name')))))
    found = states.count('residual')
    require(found <= expected and len(ledger) >= expected)
    return dict(source=source, expected=expected, isolated=found,
                pending=expected-found, rows=ledger)


def _live(national):
    def read(path, size):
        return public_snapshot.download(public_snapshot.PAGES_URL + path, size)

    raw = read('data/companies.json', 200_000_000)
    require(companies.digest(raw) == consultation.INDEX)
    index = json.loads(raw)
    minimal = json.loads(read('data/minime.json', 2_000_000))
    require(consultation.authorised() and 'consultation' in minimal)
    pages = {}

    def page(path, size):
        body = read(path, size)
        pages[Path(path).stem] = [unescape(value) for value in
                                  re.findall(r'<li><h2>([^<]*)</h2>', body.decode())]
        return body

    consultation.online(national, minimal, consultation.INDEX, companies.corporate_name, page)
    _, partition = access_audit.partition(national, index, minimal)
    return {g['key']: g['rows'] for g in index['series']}, pages, {r[3]: r[-1] for r in partition}


def run(store, current, measured):
    raw = presences.exports(Path('data/publication'))['presenze.json']
    national = json.loads(raw)
    require(national['series'] == current and companies.digest(raw) == consultation.NATIONAL)
    index, pages, remaining = _live(national)
    grouped = defaultdict(list)
    for row in measured:
        if row['authority_key'] in TARGETS:
            grouped[fiscal.key(row)].append(row)
    cohorts = []
    for source in current:
        if source['authority_key'] not in TARGETS:
            continue
        key = source['source_key']
        require(source['coverage'] == 'documentary_only')
        cohorts.append(recover(source, grouped.pop(fiscal.key(source)), index.get(key, []),
                               pages.get(key, []), remaining[key]))
    require(not grouped)
    summary = {}
    isolated = []
    for area, target in TARGETS.items():
        selected = [c for c in cohorts if c['source']['authority_key'] == area]
        require(sum(c['expected'] for c in selected) == target)
        found = sum(c['isolated'] for c in selected)
        summary[area] = dict(expected=target, complete=found == target)
        if min(found, target-found) >= 10 or found in (0, target):
            summary[area]['isolated'] = found
        isolated.extend(row for c in selected for row in c['rows'] if row['state'] == 'residual')
    digest = save_snapshot(store, dict(schema_version=1, method='documentary_occurrences_v2',
                                       national=consultation.NATIONAL, index=consultation.INDEX,
                                       consultation=consultation.RECEIPT, cohorts=cohorts,
                                       publication_approved=False))
    result = dict(areas=summary, series=len(cohorts), verified_sha256=digest, publication_approved=False)
    for label, n in [('named', sum(bool(_name(r['evidence'].get('name'))) for r in isolated)),
                     ('single', sum(r['single'] for r in isolated)),
                     ('corporate_names', sum(r['corporate_name'] for r in isolated))]:
        if 10 <= n <= len(isolated)-10 or n == len(isolated) >= 10:
            result[label] = n
    return result
