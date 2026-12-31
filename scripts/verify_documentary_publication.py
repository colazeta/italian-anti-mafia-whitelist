"""Verify the approved documentary comparison independently of the five registry files."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.error import URLError

from white_list_archive.publishing.public_snapshot import PAGES_URL, download, verify

ROOT = Path(__file__).resolve().parents[1]
SHELL = ('index.html', 'robots.js', 'styles.css', 'app.js')
COMPARISON = re.compile(rb"^const DOCUMENTARY_CHECKS = (.+); // reviewed aggregate only$", re.M)
JOB = re.compile(r'https://github\.com/colazeta/italian-anti-mafia-whitelist/actions/runs/[1-9]\d*/job/[1-9]\d*')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(body):
    return hashlib.sha256(body).hexdigest()


def expected():
    folder = ROOT/'data/publication'
    proof = json.loads((ROOT/'docs/publication/taranto-2026-12-11.json').read_bytes())
    trial = json.loads((folder/'archive_trials/taranto-2026-12-11.json').read_bytes())
    prior = json.loads((folder/'archive_replay_requests/taranto-2026-11-06.json').read_bytes())
    if (set(proof) != {'verification_url', 'trial_sha256', 'code_revision', 'malformed_date_cells'}
            or not JOB.fullmatch(proof['verification_url'])
            or not re.fullmatch('[a-f0-9]{40}', proof['code_revision'])
            or proof['trial_sha256'] != digest(canonical(trial))
            or proof['malformed_date_cells'] != 8):
        raise ValueError('Unreviewed comparison evidence')
    listed, pending = (trial['changes'][f'taranto-{k}'] for k in ('listed', 'applicants'))
    a, b = (prior['changes'][f'taranto-{k}'] for k in ('listed', 'applicants'))
    urls = {s['source_key']: s['resource_url'] for s in trial['config']['sources']}
    if (listed['reference_date'] != pending['reference_date'] or a['reference_date'] != b['reference_date']
            or a['reference_date'] >= listed['reference_date']
            or sum(listed['statuses'].values()) != listed['count']
            or pending['statuses'] != {'pending': pending['count']}):
        raise ValueError('Inconsistent population coverage')
    row = dict(authority_key='taranto', authority_name='Taranto', reference_date=listed['reference_date'],
               previous_date=a['reference_date'], listed_source=listed['count'], applicants=pending['count'],
               previous_listed_source=a['count'], previous_applicants=b['count'], listed=listed['statuses']['listed'],
               renewal_update_in_progress=listed['statuses']['renewal_update_in_progress'],
               malformed_date_cells=proof['malformed_date_cells'], listed_url=urls['taranto-listed'],
               applicants_url=urls['taranto-applicants'], verification_url=proof['verification_url'])
    return dict(schema_version=1, checks=[row])


# Finite clearance for one-dimensional counts only, separate from the company
# derivative. The three values cover all documentary observations in one register,
# including outcomes of applications. Never publish the cross-tabulation by series.
# Prior decisions stay bound to the exact earlier trials, including Taranto's split dates.
PREVIOUS_STATUS_TRIALS = {
    'brescia-2026-12-15': ('13be4ef7582a946fce68d1d665853e18c7a42122bd0b41005c0e1e36a6746629',
                       50800509268, 156773142108, 'edizione'),
    'brindisi-2026-12-18': ('d0755f8ab2aa98ee39c9837401c4913c28dd3ca9cf9ee432828e1b09a5628a04',
                       50869912362, 157013758227, 'edizione'),
    'biella-2026-12-14': ('ddc1f895a89b949a6a490713150300e9eb086e331d1279033a38910f60547c5b',
                       49868998091, 153673823028, 'edizione'),
    'como-2026-12-15': ('8d3ee6fa42d8eb9d1539308a41c5cb3a3b65d890a2a66d2ebd44d42696933197',
                       49868998091, 153673823028, 'edizione'),
    'potenza-2026-12-20': ('96bf18534c1025858fd3257c18a50a01eba9d000d935b9b704326d45d55f096e',
                       50615579148, 156181492219, 'osservazione'),
    'taranto-2026-12-18-rcb6684e66ff7aa35': ('0505fcb1ead73199b12a07f98a949a225b0325097fc520c206cecba97a5cda8b',
                       50484870932, 155774606352, 'edizioni_distinte'),
}
STATUS_TRIALS = {
    'biella-2026-12-21': ('7c20c28bc0a581a89e33a0d1fef503ea2acf186accb85a06b8622a151bc3241b',
                       51965307510, 160667589610, 'edizione'),
    'brescia-2026-12-22': ('7e02bfd05eac67d0e1edbdc6c64e0d4db55cffb74869578dd3c76ce439dbb4ec',
                       52704899044, 163112888713, 'edizione'),
    'brindisi-2026-12-23': ('bb1c1d28dd1b0015c3a8d46f4e8ea8b7d3ce68023b888640fb0bed943fd09af0',
                       52338980422, 161879960220, 'edizione'),
    'cagliari-2026-12-13': ('4c05146bb905c1a92162ba0abf0f8ba11c13680b1e6254b51f31ffc926d1f9ef',
                       50874622713, 157030133744, 'edizione'),
    'como-2026-12-24': ('b2bda0c622fd944975f7023bbed78038e04e5fcf45b4c9c294386b8c87cf7f49',
                       51965307510, 160667589610, 'edizione'),
    'lucca-2026-12-15': ('b5ab85243db42cfaa91d15c4935d2f05e6840fd1524df9b0fde1746d3f180a9e',
                       50874622713, 157030133744, 'edizione'),
    'potenza-2026-12-25': ('68ced3224dcd04764dd34b0544c4881f21da55deb0308d58142e737e5b128b9d',
                       51965307510, 160667589610, 'osservazione'),
    'taranto-2026-12-23': ('d71e3f9fde9e630f7c7ed92e9c823bc55351a1744bd8e24ada8bd5ffad152315',
                       51965307510, 160667589610, 'edizione'),
}
BRESCIA_REGISTER = re.compile(rb"^const BRESCIA_REGISTER_STATUS = (.+); // selected register edition$", re.M)
STATUS_DATA = re.compile(rb"^const STATUS_TOTALS = (.+); // documentary counts$", re.M)
CATEGORIES = ('listed', 'renewal_update_in_progress', 'pending')


def status_row(stem, trial, pin):
    from datetime import date
    sha, run, job, basis = pin
    if digest(canonical(trial)) != sha or basis not in ('edizione', 'osservazione', 'edizioni_distinte'):
        raise ValueError('Unverified aggregate trial')
    sources = trial['config']['sources']
    changes = trial['changes']
    keys = {src['source_key'] for src in sources}
    roles = sorted(src['population_scope'] for src in sources)
    if (len(keys) != len(sources) or keys != changes.keys() or keys != trial['parser_versions'].keys()
            or roles not in (['applicant', 'listed'], ['listed_and_applicant'])):
        raise ValueError('Incomplete aggregate populations')
    authority = sources[0]['authority_key']
    dates = {s['population_scope']: date.fromisoformat(s['reference_date']).isoformat() for s in sources}
    split = basis == 'edizioni_distinte'
    if split:
        if (stem != 'taranto-2026-12-18-rcb6684e66ff7aa35' or pin != PREVIOUS_STATUS_TRIALS[stem]
                or dates != {'listed': '2026-12-16', 'applicant': '2026-12-18'}):
            raise ValueError('Unreviewed source date combination')
    elif len(set(dates.values())) != 1:
        raise ValueError('Unexpected different source dates')
    day = max(dates.values())
    if not re.fullmatch('[a-z][a-z-]*', authority) or not stem.startswith(authority+'-'+day):
        raise ValueError('Unrecognised aggregate authority or day')
    counts = dict.fromkeys(CATEGORIES, 0)
    for src in sources:
        change = changes[src['source_key']]
        values = change['statuses']
        if (src['authority_key'] != authority or src['register_key'] != authority+'-ordinary'
                or src['reference_date'] != dates[src['population_scope']] or change['reference_date'] != src['reference_date']
                or src['sha256'] != change['sha256'] or src['parser'] != change['parser']
                or not values or values.keys() - counts.keys()
                or any(type(n) is not int or n < 0 for n in values.values())
                or type(change['count']) is not int or not 0 < change['count'] == sum(values.values())
                or src['expected_source_rows'] != change['count']):
            raise ValueError('Inconsistent aggregate series')
        for category, n in values.items():
            counts[category] += n
    # Hold the whole comparison, including the total, if subtraction could reveal a small cell.
    if min(counts.values()) < 10:
        raise ValueError('Small or missing aggregate category')
    url = f'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/{run}/job/{job}'
    if not JOB.fullmatch(url):
        raise ValueError('Invalid aggregate proof')
    result = dict(authority=authority, day=None if split else day, basis=basis,
                  total=sum(counts.values()), **counts, proof=url)
    if split:
        result['dates'] = dates
    return result


def status_totals():
    folder = ROOT/'data/publication/archive_trials'
    rows = [status_row(stem, json.loads((folder/(stem+'.json')).read_bytes()), pin)
            for stem, pin in STATUS_TRIALS.items()]
    # The older Taranto research comparison remains separate in expected().
    if {r['authority'] for r in rows} != {'biella','brescia','brindisi','cagliari','como','lucca','potenza','taranto'}:
        raise ValueError('Incomplete aggregate coverage')
    if len({r['authority'] for r in rows}) != len(rows):
        raise ValueError('Duplicate aggregate authority')
    return sorted(rows, key=lambda row: row['authority'])


POTENZA_HISTORY = re.compile(rb"^const POTENZA_HISTORY = (.+); // observed history$", re.M)


VICENZA_HISTORY = re.compile(rb"^const VICENZA_HISTORY = (.+); // observed pairs$", re.M)


def vicenza_history():
    """Only independent, complete observation pairs. No addition to the current register."""
    proof = 'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52774738691/job/163348260089'
    rows = [dict(day='2026-12-'+day, listed=n, applicant=m, proof=proof)
            for day, n, m in [('04', 265, 86), ('10', 263, 90), ('14', 269, 92)]]
    decision = json.loads((ROOT/'data/publication/documentary/vicenza-2026-12-28.json').read_bytes())
    for key, day, n, m, url in [
        ('supersedes', '2026-12-21', 266, 91,
         'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51959544116/job/160649426035'),
        ('roles', '2026-12-28', 265, 95, decision['verification_url']),
    ]:
        pair = decision[key]
        if (set(pair) != {'listed', 'applicant'} or not JOB.fullmatch(url)
                or any(pair[role]['observations'] != count or pair[role].get('observed_on', decision['observed_on']) != day
                       for role, count in [('listed', n), ('applicant', m)])):
            raise ValueError('Unverified Vicenza comparison')
        rows.append(dict(day=day, listed=n, applicant=m, proof=url))
    rows[-1]['sha'] = {role: item['source_sha256'] for role, item in decision['roles'].items()}
    return rows


def potenza_history():
    stem = 'potenza-2026-12-13'
    pin = ('c64ba7bd3914d7b6d62d0b54367243a52fb64297f6f149ccb7850cec2b2bd039',
           49120304516, 151099850375, 'osservazione')
    prior = status_row(stem, json.loads((ROOT/'data/publication/archive_trials'/
                                         (stem+'.json')).read_bytes()), pin)
    middle = status_row('potenza-2026-12-16', json.loads((ROOT/'data/publication/archive_trials/potenza-2026-12-16.json').read_bytes()), ('e0dc7abc234679e7e60481519fcdf0b86c8c9101a03d0eff01f24e1a83505647',
                           50041753211, 154265424534, 'osservazione'))
    previous_stem = 'potenza-2026-12-20'
    previous = status_row(previous_stem, json.loads((ROOT/'data/publication/archive_trials'/
                         (previous_stem+'.json')).read_bytes()), PREVIOUS_STATUS_TRIALS[previous_stem])
    current, = [r for r in status_totals() if r['authority'] == 'potenza']
    if (any(row['basis'] != 'osservazione' for row in (prior, middle, previous, current))
            or not prior['day'] < middle['day'] < previous['day'] < current['day']):
        raise ValueError('Unverified Potenza chronology')
    return [prior, middle, previous, current]


def status_identities():
    return {row['authority']: digest(canonical({k: v for k, v in row.items() if k != 'proof'}))
            for row in status_totals()}


# A distinct, non-linkable marker count, not a row status or a new selection.
VENEZIA_MARKER_PIN = "49f4fea1edec878e4a95b52fd3d4885c3828960dbceb915a2f1e365d5d3be5e0"
VENEZIA_MARKER_DATA = re.compile(rb"^const VENEZIA_MARKER = (.+); // evidence-bound marker aggregate$", re.M)


def venezia_marker_row(proof, census, trial, pin):
    from white_list_archive.publishing.documentary_depth import (
        VENEZIA_DAY, VENEZIA_URL, venezia_proof_counts,
    )
    if digest(canonical(proof)) != VENEZIA_MARKER_PIN:
        raise ValueError('Unverified Venezia marker receipt')
    selected = venezia_proof_counts(census, trial, pin)['venezia-listed']
    source = census['roles']['listed']
    cohort, marker, other = (proof[k] for k in ('eligible_cohort', 'observed_update_marker', 'other_or_unclassified'))
    if (set(proof) != {'schema_version','authority','source_key','population_scope','day','raw_sha256',
                      'records_sha256','trial_sha256','packet_sha256','code_revision','verification_url',
                      'official_policy_url','selected_presences','eligible_cohort','observed_update_marker',
                      'other_or_unclassified','decision'}
            or proof['schema_version'] != 1 or proof['authority'] != 'venezia'
            or proof['source_key'] != 'venezia-listed' or proof['population_scope'] != 'listed'
            or proof['day'] != VENEZIA_DAY or proof['official_policy_url'] != VENEZIA_URL
            or proof['raw_sha256'] != source['sha256'] or proof['records_sha256'] != source['records_sha256']
            or proof['trial_sha256'] != census['trial_sha256'] or proof['packet_sha256'] != census['packet_sha256']
            or proof['code_revision'] != '5b94bbb9ac2b5ff5d1fd44ed00c0f63af6fabac9'
            or proof['verification_url'] != 'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52287557783/job/161702913551'
            or proof['decision'] != 'non_linkable_aggregate_only'
            or proof['selected_presences'] != selected or cohort != source['partition']['calendar']
            or any(type(n) is not int for n in (cohort, marker, other))
            or min(marker, other) < 10 or marker + other != cohort
            or cohort + source['corporate'] > selected):
        raise ValueError('Inconsistent Venezia marker aggregate')
    # Collapse every other note category into one complement. Never emit the
    # rare note count, dates, locators, identities, or status-labelled rows.
    return dict(authority='venezia', source_key='venezia-listed', day=VENEZIA_DAY,
                source_sha256=source['sha256'], selected_presences=selected,
                eligible_cohort=cohort, observed_update_marker=marker,
                other_or_unclassified=other, proof=proof['verification_url'],
                official_policy=VENEZIA_URL)


def venezia_marker():
    folder = ROOT/'data/publication'
    proof = json.loads((folder/'documentary/venezia-marker-2026-12-18.json').read_bytes())
    census = json.loads((folder/'documentary/venezia-2026-12-18.json').read_bytes())
    trial = json.loads((folder/'archive_trials/venezia-2026-12-18.json').read_bytes())
    pin = json.loads((ROOT/'docs/publication/societa/editions/venezia-2026-12-18.json').read_bytes())
    return venezia_marker_row(proof, census, trial, pin)


def refresh_status_totals():
    path = ROOT/'public-site/app.js'
    original = path.read_bytes()
    if len(STATUS_DATA.findall(original)) != 1:
        raise ValueError('Expected exactly one aggregate declaration')
    if len(VICENZA_HISTORY.findall(original)) != 1:
        raise ValueError('Missing Vicenza comparison')
    original = VICENZA_HISTORY.sub(lambda _: b'const VICENZA_HISTORY = '+canonical(vicenza_history())
                                     +b'; // observed pairs', original)
    if len(POTENZA_HISTORY.findall(original)) != 1:
        raise ValueError('Missing Potenza comparison')
    original = POTENZA_HISTORY.sub(lambda _: b'const POTENZA_HISTORY = '+canonical(potenza_history())
                                    +b'; // observed history', original)
    if len(VENEZIA_MARKER_DATA.findall(original)) != 1:
        raise ValueError('Missing Venezia marker declaration')
    original = VENEZIA_MARKER_DATA.sub(lambda _: b'const VENEZIA_MARKER = '+canonical(venezia_marker())
                                       +b'; // evidence-bound marker aggregate', original)
    if len(DOCUMENT_DATA.findall(original)) != 1:
        raise ValueError('Missing documentary counts declaration')
    original = DOCUMENT_DATA.sub(lambda _: b'const DOCUMENT_COUNTS = '+canonical(document_counts())
                                 +b'; // document occurrences', original)
    path.write_bytes(STATUS_DATA.sub(lambda _: b'const STATUS_TOTALS = '+canonical(status_totals())
                                     +b'; // documentary counts', original))


RESEARCH = re.compile(rb"^const TARANTO_RESEARCH = (.+); // evidence-bound research$", re.M)
ASSESSMENT = ROOT/'docs/publication/riuso/taranto-2026-12-11'
ROMAN = 'I II III IV V VI VII VIII IX X'.split()


def research():
    """Only these one-dimensional counts are approved for the public download."""
    proof = json.loads((ASSESSMENT/'verifica.json').read_bytes())
    row = expected()['checks'][0]
    trial = json.loads((ROOT/'data/publication/archive_trials/taranto-2026-12-11.json').read_bytes())
    data = proof['reuse_evidence']
    counts = data['sections']
    total = row['listed_source'] + row['applicants']
    if (proof['trial_sha256'] != digest(canonical(trial))
            or proof['reuse_sha256'] != digest(canonical(data))
            or not JOB.fullmatch(proof['verification_url'])
            or data['profile']['rows'] != total or set(counts) != set(ROMAN)
            or any(v is not None and (type(v) is not int or not 10 <= v <= total-10)
                   for v in counts.values())):
        raise ValueError('Unverified research summary')
    return dict(sections=[counts[k] for k in ROMAN], job=proof['verification_url'])


def research_csv():
    r = expected()['checks'][0]
    total = r['listed_source'] + r['applicants']
    groups = [('stato', key, r[key]) for key in ('listed','renewal_update_in_progress','applicants')]
    groups += [('sezione', key, value) for key,value in zip(ROMAN, research()['sections'])]
    lines = ['prefettura,data_fonte,dimensione,categoria,osservazioni,totale_righe,dato_oscurato']
    for group,key,n in groups:
        lines.append(f"Taranto,{r['reference_date']},{group},{key},{n if n is not None else ''},{total},{int(n is None)}")
    return ('\n'.join(lines)+'\n').encode()


# Public project inbox supplied by the controller. No personal data from the
# selected record may be copied into a link, a mail subject or a request body.
INBOX = b'colazeta.research@gmail.com'
GUIDANCE = b'https://github.com/colazeta/italian-anti-mafia-whitelist/blob/main/docs/publication/criteri-riuso.md'


def check_rights(shell):
    page = shell['index.html']
    start = b'<section class="view" id="view-privacy"'
    notice = page.partition(start)[2].partition(b'</section>')[0]
    link = b'<a id="privacy-contact" href="mailto:' + INBOX + b'">' + INBOX + b'</a>'
    if (page.count(start) != 1 or page.lower().count(b'mailto:') != 1
            or page.count(b'id="privacy-contact"') != 1 or notice.count(link) != 1
            or not all(item in notice for item in (b'id="privacy-controller"', b'id="privacy-objection"',
                b'<a id="privacy-reuse" href="' + GUIDANCE + b'">'))
            or not all(item in shell['app.js'] for item in (b'id="detail-rights" href="#privacy"',
                                                            b'id="registry-reuse" href="#privacy"'))):
        raise ValueError('Missing or changed privacy contact and rights information')


DOCUMENT_DATA = re.compile(rb"^const DOCUMENT_COUNTS = (.+); // document occurrences$", re.M)
DOCUMENT_COUNTS = dict(
    proof='https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50356901244/job/155348513688',
    rows=[
        dict(name='Oristano', day='2026-12-09', listed=353, applicant=19,
             basis='sezione', groups=[
                 ['Sezione I', 73], ['Sezione II', 36], ['Sezione III', 57], ['Sezione IV', 22],
                 ['Sezione V', 68], ['Sezione VI', 32], ['Sezione VII', 5], ['Sezione VIII', 5],
                 ['Sezione IX', 10], ['Sezione X', 45]],
             note='La stessa impresa può comparire in più sezioni. Alcune intestazioni restano da verificare.'),
        dict(name='Savona', day='2026-12-18', listed=438, applicant=28,
             basis='esito riportato', groups=[
                 ['Nulla osta', 36], ['Rinnovo', 130], ['In fase di rinnovo', 68],
                 ['Nulla osta scaduto', 128], ['Rinnovo scaduto', 76]],
             note='Gli esiti descrivono il documento alla data indicata. Un identificativo resta incerto.'),
    ],
)


# The latest Savona pair is already cleared for the company index and
# documentary totals, not for individual status or complementary status counts.
SAVONA_DOCUMENT_TRIAL = 'fbf49f55332dce2b75af946bb163b73ab4b930b3b53dce106ba7e0af2c92f2b6'
SAVONA_DOCUMENT_DECISION = 'ad5859808658308284642c13c2502461929f55fb229db2be8b61d5b5251be657'
SAVONA_DOCUMENT_PROOF = 'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52260478768/job/161613044860'


def savona_document_count(trial, decision):
    if (digest(canonical(trial)) != SAVONA_DOCUMENT_TRIAL
            or digest(canonical(decision)) != SAVONA_DOCUMENT_DECISION
            or decision['decision'] != 'company_index_only'
            or decision['trial_sha256'] != SAVONA_DOCUMENT_TRIAL):
        raise ValueError('Unverified Savona documentary totals')
    sources = trial['config']['sources']
    changes = trial['changes']
    counts = {}
    shas = {}
    for src in sources:
        role = src['population_scope']
        change = changes[src['source_key']]
        if (role not in ('listed', 'applicant') or role in counts
                or src['authority_key'] != 'savona'
                or src['reference_date'] != '2026-12-23'
                or change['reference_date'] != src['reference_date']
                or src['sha256'] != change['sha256']
                or src['expected_source_rows'] != change['count']
                or type(change['count']) is not int
                or not re.fullmatch('[a-f0-9]{64}', src['sha256'])):
            raise ValueError('Inconsistent Savona documentary sources')
        counts[role] = change['count']
        shas[role] = src['sha256']
    if (counts != {'listed': 437, 'applicant': 29}
            or sum(counts.values()) != decision['corporate_projection']['observations']):
        raise ValueError('Inconsistent Savona documentary totals')
    return dict(name='Savona', day='2026-12-23', **counts,
                basis=None, groups=[], historical=False, source_shas=shas, proof=SAVONA_DOCUMENT_PROOF,
                note='Totali documentali dell’edizione del 23 dicembre; nessun dettaglio per stato delle posizioni sospese.')


def document_counts():
    stem = 'savona-2026-12-23.json'
    trial = json.loads((ROOT/'data/publication/archive_trials'/stem).read_bytes())
    decision = json.loads((ROOT/'docs/publication/societa/editions'/stem).read_bytes())
    old = DOCUMENT_COUNTS['rows']
    # Preserve the older breakdown explicitly as history rather than presenting
    # it as the currently selected pair. No new status breakdown is released.
    return dict(rows=[
        {**old[0], 'historical': False, 'proof': DOCUMENT_COUNTS['proof']},
        savona_document_count(trial, decision),
        {**old[1], 'historical': True, 'proof': DOCUMENT_COUNTS['proof'],
         'note': 'Edizione storica del 18 dicembre; gli esiti non descrivono quella del 23 dicembre. Un identificativo resta incerto.'},
    ])


def validate(shell):
    approved = expected()
    if (RESEARCH.findall(shell['robots.js']) != [canonical(research())]
            or (ASSESSMENT/'dati.csv').read_bytes() != research_csv()
            or b'download="taranto-2026-12-11.csv"' not in shell['robots.js']
            or b'riuso/taranto-2026-12-11/scheda.md' not in shell['robots.js']):
        raise ValueError('Invalid downloadable research material')
    if COMPARISON.findall(shell['robots.js']) != [canonical(approved)]:
        raise ValueError('Missing, duplicate or unreviewed documentary comparison')
    if not all(token in shell['index.html'] for token in (b'id="view-privacy"', b'data-view="privacy"',
                                                          b'2016/679/oj/ita', b'3134436')):
        raise ValueError('Missing public privacy note')
    check_rights(shell)
    counts = document_counts()
    for row in counts['rows']:
        groups = row['groups']
        if (not JOB.fullmatch(row['proof']) or len(dict(groups)) != len(groups)
                or (groups and (row['basis'] is None or sum(n for _, n in groups) != row['listed']))
                or (not groups and (row['name'], row['day'], row['basis']) != ('Savona', '2026-12-23', None))
                or any(type(n) is not int or n < 0 for _, n in groups)):
            raise ValueError('Inconsistent document groups')
    if (DOCUMENT_DATA.findall(shell['app.js']) != [canonical(counts)]
            or b'download="dettaglio-elenchi.csv"' not in shell['app.js']
            or b'download="occorrenze-documentali.csv"' not in shell['app.js']):
        raise ValueError('Unverified document occurrences or missing export')
    if (VICENZA_HISTORY.findall(shell['app.js']) != [canonical(vicenza_history())]
            or b'download="vicenza-osservazioni.csv"' not in shell['app.js']):
        raise ValueError('Unverified Vicenza comparison')
    if (POTENZA_HISTORY.findall(shell['app.js']) != [canonical(potenza_history())]
            or b'download="potenza-osservazioni.csv"' not in shell['app.js']):
        raise ValueError('Unverified Potenza comparison')
    # The presence register still displays the earlier pair. Never attach the new totals to it.
    stem = 'brescia-2026-12-15'
    trial = json.loads((ROOT/'data/publication/archive_trials'/(stem+'.json')).read_bytes())
    prior = status_row(stem, trial, PREVIOUS_STATUS_TRIALS[stem])
    if BRESCIA_REGISTER.findall(shell['app.js']) != [canonical(prior)]:
        raise ValueError('Unverified Brescia register aggregate')
    if (STATUS_DATA.findall(shell['app.js']) != [canonical(status_totals())]
            or b'download="stati-documentali.csv"' not in shell['app.js']
            or b'id="source-totals"' not in shell['app.js']):
        raise ValueError('Unverified aggregate comparison or missing export')
    if (VENEZIA_MARKER_DATA.findall(shell['app.js']) != [canonical(venezia_marker())]
            or b'id="venezia-marker-evidence"' not in shell['app.js']
            or b'download="venezia-diciture-2026-12-18.csv"' not in shell['app.js']):
        raise ValueError('Unverified Venezia marker aggregate or missing export')
    # A different source URL for the same counts is not another update.
    row = {k: v for k, v in approved['checks'][0].items() if not k.endswith('_url')}
    return digest(canonical(row))


def confirm(base_url, shell, *, fetch=download, sleep=time.sleep):
    if base_url.rstrip('/')+'/' != PAGES_URL:
        raise ValueError('Unexpected public origin')
    identity = validate(shell)
    live = {}
    for name in SHELL:
        item = dict(bytes=len(shell[name]), sha256=digest(shell[name]))
        for attempt in range(1, 5):
            try:
                url = f"{PAGES_URL}{name}?proof={item['sha256']}&attempt={attempt}"
                live[name] = fetch(url, item['bytes'])
                verify(live[name], item, name)
                break
            except (ValueError, URLError, TimeoutError, ConnectionError):
                if attempt == 4:
                    raise
                sleep(5*attempt)
    if validate(live) != identity:
        raise ValueError('Online comparison identity changed')
    return dict(venezia_marker_verified=digest(canonical(venezia_marker())),
                potenza_history_verified=digest(canonical(potenza_history())), document_counts=document_counts(), status_totals_verified=status_identities(), documentary_comparison_verified=identity, authority_key='taranto',
                reference_date=expected()['checks'][0]['reference_date'], registry_publications_attributed=0,
                research_csv_sha256=digest(research_csv()), privacy_note_verified=True, rights_contact_verified=True, public_assets={k: digest(v) for k, v in live.items()})


def confirm_presences(base_url):
    from white_list_archive.publishing.presences import exports
    expected_files = exports(ROOT/'data/publication')
    result = {}
    for name, body in expected_files.items():
        for attempt in range(4):
            try:
                url = f"{base_url.rstrip('/')}/data/{name}?proof={digest(body)}&attempt={attempt}"
                if download(url, len(body)) != body:
                    raise ValueError('Live national register mismatch')
                result[name] = digest(body)
                break
            except (ValueError, URLError, TimeoutError, ConnectionError):
                if attempt == 3:
                    raise
                time.sleep(5*(attempt+1))
    data = json.loads(expected_files['presenze.json'])
    return dict(files=result, total=data['total'], latest=data['latest'],
                authorities=data['authorities'], series=len(data['series']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--base-url')
    mode.add_argument('--refresh-totals', action='store_true', help='Regenerate only reviewed documentary aggregates')
    args = parser.parse_args()
    if args.refresh_totals:
        refresh_status_totals()
    shell = {k: (ROOT/'public-site'/k).read_bytes() for k in SHELL}
    if args.base_url:
        proof = confirm(args.base_url, shell)
        proof['national_presences_verified'] = confirm_presences(args.base_url)
        print(json.dumps(proof, sort_keys=True))
    else:
        print(json.dumps({'documentary_comparison_prepared': validate(shell)}))
