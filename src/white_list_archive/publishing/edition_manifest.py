"""Reviewed national versions. Candidate evidence never selects a publication."""
from dataclasses import dataclass
from hashlib import sha256
import json

from white_list_archive.semantic.paired_editions import paired_counts


@dataclass(frozen=True)
class Trial:
    stem: str
    digest: str

    def verify(self, document):
        raw = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
        if sha256(raw).hexdigest() != self.digest:
            raise ValueError('Trial version mismatch')


@dataclass(frozen=True)
class Edition:
    version: int
    trials: tuple[Trial, ...]
    json_sha256: str
    series: int
    authorities: int
    total: int

    def selection(self):
        pins = {item.stem: item.digest for item in self.trials}
        if len(pins) != len(self.trials):
            raise ValueError('Duplicate edition entry')
        return pins

    def read(self, raw):
        if sha256(raw).hexdigest() != self.json_sha256:
            raise ValueError('National edition mismatch')
        data = json.loads(raw)
        rows = data['series']
        if (len(rows) != self.series or len({r['source_key'] for r in rows}) != self.series
                or len({r['authority_key'] for r in rows}) != self.authorities
                or data['total'] != self.total or sum(r['presences'] for r in rows) != self.total):
            raise ValueError('National edition balance')
        return data


BRESCIA_15 = Trial('brescia-2026-12-15', '13be4ef7582a946fce68d1d665853e18c7a42122bd0b41005c0e1e36a6746629')
BRESCIA_22 = Trial('brescia-2026-12-22', '7e02bfd05eac67d0e1edbdc6c64e0d4db55cffb74869578dd3c76ce439dbb4ec')

V1 = Edition(
    version=1,
    trials=(
        Trial('biella-2026-12-14', 'ddc1f895a89b949a6a490713150300e9eb086e331d1279033a38910f60547c5b'),
        Trial('como-2026-12-15', '8d3ee6fa42d8eb9d1539308a41c5cb3a3b65d890a2a66d2ebd44d42696933197'),
        Trial('taranto-2026-12-18-rcb6684e66ff7aa35', '0505fcb1ead73199b12a07f98a949a225b0325097fc520c206cecba97a5cda8b'),
        Trial('potenza-2026-12-20', '96bf18534c1025858fd3257c18a50a01eba9d000d935b9b704326d45d55f096e'),
        BRESCIA_15,
        Trial('brindisi-2026-12-18', 'd0755f8ab2aa98ee39c9837401c4913c28dd3ca9cf9ee432828e1b09a5628a04'),
        Trial('cagliari-2026-12-13', '4c05146bb905c1a92162ba0abf0f8ba11c13680b1e6254b51f31ffc926d1f9ef'),
        Trial('lucca-2026-12-15', 'b5ab85243db42cfaa91d15c4935d2f05e6840fd1524df9b0fde1746d3f180a9e'),
    ),
    json_sha256='3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09',
    series=188, authorities=106, total=85088,
)
CURRENT = V1


def compare_pair(edition, raw, previous, current_doc, candidate, next_doc, receipt):
    """Read-only counterfactual against a pinned national export and aggregate receipt."""
    national = edition.read(raw)
    if previous not in edition.trials or candidate.stem in edition.selection():
        raise ValueError('Wrong transition base')
    previous.verify(current_doc)
    candidate.verify(next_doc)
    product = receipt['products']['aggregates']
    aggregate = product['aggregate']
    area, day = aggregate['authority'], aggregate['day']
    if (receipt['trial'] != candidate.stem or receipt['trial_sha256'] != candidate.digest
            or candidate.stem != area + '-' + day):
        raise ValueError('Wrong aggregate version')
    old_day = current_doc['config']['sources'][0]['reference_date']
    if day <= old_day:
        raise ValueError('Non-advancing edition')
    before = paired_counts(current_doc, area, old_day)
    after = paired_counts(next_doc, area, day)
    selected = {row['source_key']: row for row in national['series'] if row['authority_key'] == area}
    if set(selected) != set(current_doc['changes']):
        raise ValueError('Unexpected national coverage')
    for doc in (current_doc, next_doc):
        for source in doc['config']['sources']:
            key = source['source_key']
            row = selected[key]
            if (row['reference_date'] != old_day or row['presences'] != current_doc['changes'][key]['count']
                    or row['sha256'] != current_doc['changes'][key]['sha256']
                    or any(row[k] != source[k] for k in ('register_key', 'population_scope'))):
                raise ValueError('Unbound source transition')
    if aggregate['total'] != sum(after.values()) or any(aggregate[k] != v for k, v in after.items()):
        raise ValueError('Unbalanced aggregate receipt')
    delta = {k: after[k] - before[k] for k in before}
    return dict(version=edition.version, selected=previous.stem, candidate=candidate.stem,
                delta=delta, simulated_total=edition.total + sum(delta.values()),
                unchanged_series=edition.series - len(selected), publication_approved=False)
