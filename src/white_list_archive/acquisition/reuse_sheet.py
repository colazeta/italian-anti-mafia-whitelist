"""Generate a factual reuse sheet. A separate, pre-existing decision may cover a release."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from .reuse_decision import policy_template, recurring_template, render_approved
from .reuse_evidence import validate_evidence
from .reuse_profile import profile_reuse
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest

ROOT = Path('data/publication')
POLICIES = ROOT/'reuse_policies'
PREFIX = 'docs/sources/auto-reuse-'
RUN = 'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/'
LABELS = {
    'name_rows':'Denominazione presente',
    'office_rows':'Sede presente',
    'identifier_rows':'Campo identificativo valorizzato',
    'identifier_shape_rows':'Formato di 16 caratteri nel campo identificativo',
    'other_field_shape_rows':'Formato di 16 caratteri in altri campi',
    'raw_only_rows':'Identificativo disponibile solo nel testo originario',
    'contact_clue_rows':'Possibili recapiti',
    'notes_rows':'Annotazioni o esiti in testo',
    'status_review_rows':'Stato da approfondire',
    'malformed_date_rows':'Righe con date anomale segnalate dal parser',
    'additional_review_rows':'Righe con almeno un segnale specifico',
    'unique_status_dates_rows':'Combinazione unica di stato e date nella serie',
    'unique_status_dates_activities_rows':'Combinazione unica aggiungendo le attività',
}


def _exact(value, pattern):
    if type(value) is not str or not re.fullmatch(pattern, value):
        raise ValueError('Invalid assessment reference')
    return value


def trial_path(stem):
    return ROOT/'archive_trials'/(_exact(stem, '[a-z0-9][a-z0-9_-]{0,100}')+'.json')


def receipt(trial, summary, url):
    """Select only aggregate fields from a successful trusted job, never its entire logs."""
    if (summary['private_trial_verified'] is not True or summary['private_readback'] is not True
            or summary['approved'] is not False or summary['hosted_database_used'] is not False
            or summary['publications'] != 0 or summary['trial_sha256'] != digest(trial)
            or summary['reuse_sha256'] != digest(summary['reuse_evidence'])):
        raise ValueError('Incomplete protected rehearsal')
    validate_evidence(summary['reuse_evidence'], trial['changes'])
    profile = summary['reuse_evidence']['profile']
    if (summary['records'], summary['sources']) != (profile['rows'], profile['series']):
        raise ValueError('Incomplete aggregate profile')
    return {k:summary[k] for k in ('code_revision','trial_sha256','reuse_evidence','reuse_sha256')} | {
        'verification_url':_exact(url, re.escape(RUN)+r'[1-9]\d*(?:/job/[1-9]\d*)?')}


def draft(trial, proof):
    """The factual document cannot be consumed as a distribution decision."""
    if (set(proof) != {'verification_url','code_revision','trial_sha256','reuse_evidence','reuse_sha256'}
            or digest(trial) != proof['trial_sha256'] or digest(proof['reuse_evidence']) != proof['reuse_sha256']):
        raise ValueError('Assessment no longer matches the trial')
    revision = _exact(proof['code_revision'], '[0-9a-f]{40}')
    url = _exact(proof['verification_url'], re.escape(RUN)+r'[1-9]\d*(?:/job/[1-9]\d*)?')
    validate_evidence(proof['reuse_evidence'], trial['changes'])
    profile = proof['reuse_evidence']['profile']
    template = policy_template(trial,profile)
    counts = profile['counts']
    if counts.keys() != LABELS.keys():
        raise ValueError('Field coverage changed')
    lines = [
        '# Scheda di riuso · White List delle Prefetture','',
        '**Ricerca storica e monitoraggio civico.** Il progetto documenta come cambiano nel tempo '
        'gli elenchi delle Prefetture. Permette a cittadini, ricercatori e associazioni di misurare '
        'la copertura territoriale, la frequenza degli aggiornamenti e la composizione delle attività. '
        'Le differenze tra versioni non dimostrano revoche, illeciti o variazioni della posizione giuridica di una singola impresa.','',
        f"**Perimetro verificato** · {profile['rows']} osservazioni documentali in {profile['series']} serie. "
        'La stessa impresa può comparire più volte. La data di riferimento può indicare il giorno della rilevazione o un aggiornamento della pagina; da sola non attesta la data di un’edizione o di un provvedimento.','',
        '## Fonti e copertura','',
        '| Serie | Data di riferimento | Righe | Metodo |','| --- | --- | ---: | --- |']
    for src in trial['config']['sources']:
        k = _exact(src['source_key'],'[a-z0-9][a-z0-9_-]*')
        parser = _exact(src['parser'], '[A-Za-z0-9_.-]+')
        version = _exact(trial['parser_versions'][k], '[A-Za-z0-9_.-]+')
        spec = trial['changes'][k]
        lines.append(f"| {k} | {src['reference_date']} | {spec['count']} | {parser}@{version} |")
    lines += ['', '## Valutazione per uso','',
        '| Uso | Valutazione |','| --- | --- |',
        '| Ricerca storica e statistiche | Per confrontare consistenze, attività e frequenza bastano conteggi. Evitare combinazioni granulari e riesaminare i gruppi piccoli. |',
        '| Consultazione civica | Verificare le posizioni attuali alla fonte. Valutare separatamente la necessità di una ricerca nominativa storica e le attese degli interessati. |',
        '| Analisi longitudinale interna | Documentare necessità, base, limitazioni di accesso e conservazione. Considerare la pseudonimizzazione quando occorrono collegamenti. |',
        '| Esportazione integrale e copie storiche | La diffusione consente indicizzazione e incroci successivi difficili da correggere. Non è dimostrata dalla sola utilità statistica. |','',
        '## Risultati dei controlli automatici','',
        '| Indicatore | Righe |','| --- | ---: |',
        *(f'| {label} | {counts[k]} |' for k,label in LABELS.items()),'',
        'I segnali possono sovrapporsi. Un formato non dimostra l’identità di una persona. '
        'La distinguibilità è misurata per serie con stato e date di iscrizione, scadenza e domanda, '
        'poi aggiungendo le attività nell’ordine della fonte. I valori mancanti restano vuoti. '
        'Una combinazione unica segnala un possibile rischio, senza dimostrare la reidentificazione.','',
        '## Decisioni che richiedono evidenza','',
        'Questa compilazione automatica non autorizza la pubblicazione di dati individuali. '
        'Il titolare deve documentare chi decide il trattamento e come contattarlo in via riservata, '
        'le condizioni di riuso delle fonti, la base giuridica per ogni uso, la necessità dei singoli '
        'campi, le garanzie, l’informativa, i diritti e i criteri di conservazione. '
        'Per un progetto privato occorre valutare, se applicabile, interesse legittimo, necessità e bilanciamento. '
        'L’utilità civica da sola non attribuisce un compito pubblico.','',
        '[Criteri di valutazione](https://github.com/colazeta/italian-anti-mafia-whitelist/blob/main/docs/publication/valutazione-riuso.md) · '
        '[Regolamento (UE) 2016/679, artt. 5, 6, 14, 25 e 89](https://eur-lex.europa.eu/eli/reg/2016/679/oj/ita)','',
        '## Riproducibilità','',f'[Verifica protetta]({url}) · revisione `{revision}`','',
        f"Impronta SHA-256 della prova `{proof['trial_sha256']}`",'',
        f"Impronta SHA-256 del profilo e degli aggregati `{proof['reuse_sha256']}`",'']
    for key,s in sorted(trial['changes'].items()):
        lines += [f"- {key} · fonte `{s['sha256']}` · osservazioni `{s['records_sha256']}`"]
    return '\n'.join(lines)+'\n', template


def active(template):
    # This directory is separate from auto-generated proposals. Removing the
    # approved object revokes it for subsequent export and cache checks.
    path = POLICIES/(template['source_scope_sha256']+'.json')
    if path.is_symlink() or POLICIES.is_symlink():
        raise ValueError('Untrusted policy path')
    if not path.exists():
        return None
    policy = json.loads(path.read_bytes())
    if (type(policy) is not dict or policy.get('source_scope_sha256') != template['source_scope_sha256']
            or policy.get('schema_version') != template['schema_version']):
        raise ValueError('Decision does not match its path')
    return policy


def matching_policy(trial, profile):
    """Look up both exact scopes. Never choose between competing decisions."""
    original = active(policy_template(trial, profile))
    try:
        template = recurring_template(trial, profile)
    except ValueError:
        # A v1 decision predating recurring support retains only its exact scope.
        return original
    recurring = active(template)
    if original is not None and recurring is not None:
        raise ValueError('Ambiguous reuse decisions')
    return recurring if recurring is not None else original


def proposal(stem, trial, proof, *, today):
    draft(trial, proof)
    profile = proof['reuse_evidence']['profile']
    policy = matching_policy(trial, profile)
    if policy is None:
        return None
    revision = proof['code_revision']
    document = render_approved(trial, revision, profile, policy, today=today)
    doc = PREFIX+stem+'.md'
    request = {k:trial[k] for k in ('config','changes','parser_versions')}
    request['publication'] = dict(trial['trial'], review_document=doc)
    request['archive_delivery'] = dict(schema_version=1, trial_revision=revision, trial_file=str(trial_path(stem)),
        robot_revision=trial['robot_revision'],review_sha256=hashlib.sha256(document.encode()).hexdigest(),
        reuse_profile=profile)
    return document, request


def recheck(trial, marker, raw, *, registry=None, today=None):
    """Require the actual current policy and recompute the profile before exporting rows."""
    profile = marker['reuse_profile']
    if registry is not None and digest(profile_reuse(registry, trial['changes'])) != digest(profile):
        raise ValueError('Changed reuse profile')
    policy = matching_policy(trial, profile)
    expected = render_approved(trial, marker['trial_revision'], profile, policy,
                               today=today or datetime.now(timezone.utc).date())
    if expected.encode() != raw:
        raise ValueError('Stale distribution decision')


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+'\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial',help='Name of the tracked trial without .json')
    parser.add_argument('--summary',type=Path,help='Single private_trial_verified JSON from the trusted job')
    parser.add_argument('--job-url')
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--propose-in',type=Path)
    args = parser.parse_args()
    trial = json.loads(trial_path(args.trial).read_bytes())
    folder = Path('docs/publication/riuso')/args.trial
    target = folder/'verifica.json'
    if args.summary:
        proof = receipt(trial, json.loads(args.summary.read_bytes()), args.job_url)
    else:
        proof = json.loads(target.read_bytes())
    sheet, template = draft(trial,proof)
    for path,body in ((target,encoded(proof)),(folder/'scheda.md',sheet),(folder/'proposta.json',encoded(template))):
        if args.check or path.exists():
            if not path.is_file() or path.read_bytes()!=body.encode():
                raise ValueError('Conflicting or missing assessment product')
        else:
            folder.mkdir(parents=True,exist_ok=True)
            with path.open('x',encoding='utf-8') as out:
                out.write(body)
    if args.propose_in:
        prepared = proposal(args.trial, trial, proof, today=datetime.now(timezone.utc).date())
        if prepared:
            document, request = prepared
            args.propose_in.mkdir(parents=True,exist_ok=False)
            (args.propose_in/f'auto-reuse-{args.trial}.md').write_text(document,encoding='utf-8')
            (args.propose_in/f'{args.trial}.json').write_text(encoded(request),encoding='utf-8')
            print('Finite proposal for independent review. No rows exported.')
        else:
            print('No applicable standing decision. Factual assessment only.')


if __name__ == '__main__':
    main()
