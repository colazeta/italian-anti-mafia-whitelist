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
    return dict(documentary_comparison_verified=identity, authority_key='taranto',
                reference_date=expected()['checks'][0]['reference_date'], registry_publications_attributed=0,
                research_csv_sha256=digest(research_csv()), privacy_note_verified=True, rights_contact_verified=True, public_assets={k: digest(v) for k, v in live.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url')
    args = parser.parse_args()
    shell = {k: (ROOT/'public-site'/k).read_bytes() for k in SHELL}
    if args.base_url:
        print(json.dumps(confirm(args.base_url, shell), sort_keys=True))
    else:
        print(json.dumps({'documentary_comparison_prepared': validate(shell)}))
