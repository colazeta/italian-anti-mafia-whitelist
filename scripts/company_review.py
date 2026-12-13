"""Generate a non-publishing corporate worksheet from a single protected receipt."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from white_list_archive.acquisition import reuse_sheet
from white_list_archive.publishing.companies import digest

FILTER = Path('src/white_list_archive/publishing/companies.py')
COUNTS = {'bytes','series','authorities','observations','corporate','identifiers','names'}


def at_revision(path, revision):
    """Use the exact filter and trial from the trusted, successful main run."""
    subprocess.run(['git','merge-base','--is-ancestor',revision,'HEAD'],check=True,
                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    original = subprocess.check_output(['git','cat-file','blob',revision+':'+str(path)],
                                       stderr=subprocess.DEVNULL)
    if path.is_symlink() or original != path.read_bytes():
        raise ValueError('Trial or programme changed after rehearsal')
    return original


def worksheet(stem, result, url):
    path = reuse_sheet.trial_path(stem)
    trial = json.loads(path.read_bytes())
    proof = reuse_sheet.receipt(trial,result,url)
    revision = proof['code_revision']
    if (not re.fullmatch('[a-f0-9]{40}',revision)
            or not re.fullmatch(re.escape(reuse_sheet.RUN)+'[1-9][0-9]*',url)):
        raise ValueError('Require trusted main revision and run URL')
    at_revision(path,revision)
    filter_hash = digest(at_revision(FILTER,revision))
    p = result.get('corporate_projection')
    profile = proof['reuse_evidence']['profile']
    if (type(p) is not dict or set(p) != COUNTS | {'schema_version','sha256'}
            or type(p['schema_version']) is not int or p['schema_version'] != 1
            or not re.fullmatch('[0-9a-f]{64}',p['sha256'])
            or not all(type(p[k]) is int and p[k]>=0 for k in COUNTS)
            or p['series'] != profile['series'] or p['observations'] != profile['rows']
            or not 1 <= p['authorities'] <= p['series']
            or not 1 <= p['identifiers'] <= p['corporate'] <= p['observations']
            or p['names'] > p['corporate'] or not 0 < p['bytes'] <= 100_000_000):
        raise ValueError('Incomplete or unexpected company proof')
    items = {s['source_key']:s for s in trial['config']['sources']}
    lines = ['# Indice delle società · '+stem, '',
        'Scheda istruttoria per ricerca e monitoraggio civico. La distribuzione richiede una decisione distinta.',
        '', '| Serie | Edizione | Presenze nella fonte |', '| --- | --- | ---: |']
    for key, change in sorted(trial['changes'].items()):
        src = items[key]
        day = date.fromisoformat(change['reference_date']).isoformat()
        source = src['source_page_url']
        location = urlsplit(source)
        if (not re.fullmatch('[a-z0-9][a-z0-9_-]{0,119}',key)
                or day != src['reference_date'] or location.scheme != 'https'
                or location.netloc not in {'prefettura.interno.gov.it','www.regione.vda.it'}
                or location.query or location.fragment or re.search(r'[\s\\()<>|@]',source)
                or type(change['count']) is not int or change['count'] < 1):
            raise ValueError('Unverified public reference')
        lines.append(f"| [{key}]({source}) | {day} | {change['count']} |")
    lines += ['', f"Su {p['observations']} presenze risultano ammissibili al controllo tecnico "
        f"{p['corporate']} osservazioni con {p['identifiers']} identificativi distinti. "
        f"Denominazioni integre {p['names']}, omesse {p['corporate']-p['names']}. "
        f"Osservazioni escluse {p['observations']-p['corporate']}. I conflitti tra serie nazionali "
        "possono ridurre ulteriormente i conteggi. Le domande non attestano un’iscrizione.",
        '',f"[Prova protetta]({url}) · {p['bytes']} byte · SHA-256 `{p['sha256']}`.",'',
        'Applicare i [criteri societari](../README.md). Prima del rilascio documentare le condizioni '
        'della fonte, la necessità dei campi, le anomalie, il rischio di identificazione anche per '
        'collegamento, il riesame delle copie e i riferimenti per la rettifica. Il rilascio integrale resta separato.', '']
    document = '\n'.join(lines)
    pin = dict(schema_version=1, decision='pending_company_review', verification_url=url,
               trial_sha256=proof['trial_sha256'], trial_revision=revision, filter_sha256=filter_hash,
               corporate_projection=p, review_sha256=digest(document.encode()))
    return document, pin


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial')
    parser.add_argument('--summary',type=Path,required=True)
    parser.add_argument('--run-url',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    document, pin = worksheet(args.trial,json.loads(args.summary.read_bytes()),args.run_url)
    target = args.output.resolve()
    if any(target.is_relative_to(Path(folder).resolve()) for folder in ('docs/publication','public-site','data')):
        raise ValueError('Use a new private staging directory')
    args.output.mkdir(mode=0o700,parents=False,exist_ok=False)
    (args.output/(args.trial+'.md')).write_bytes(document.encode())
    (args.output/(args.trial+'.json')).write_bytes(reuse_sheet.encoded(pin).encode())


if __name__ == '__main__':
    main()
