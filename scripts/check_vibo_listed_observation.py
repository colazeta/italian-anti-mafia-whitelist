"""Reproduce only the approved non-linkable Vibo listed documentary total."""
import json
from hashlib import sha256
from pathlib import Path
import sys

import vibo_successor_review as vibo
from white_list_archive.publishing.documentary_depth import vibo_proof_counts

PROOF = Path(__file__).resolve().parents[1] / 'data/publication/documentary/vibo-listed-2026-12-28.json'


def verify(landing, original):
    proof = json.loads(PROOF.read_bytes())
    n = vibo_proof_counts(proof)
    raw = []
    for path, digest, length in ((landing, proof['landing_sha256'], proof['landing_bytes']),
                                 (original, proof['source_sha256'], proof['source_bytes'])):
        with Path(path).open('rb') as source:
            body = source.read(length+1)
        if len(body) != length or sha256(body).hexdigest() != digest:
            raise ValueError('Unbound original')
        raw.append(body)
    page, pdf = vibo.PINS['listed']
    links = vibo.landing_clues(raw[0], vibo.HOST+page[0], vibo.HOST+pdf[0], 'listed')
    report = vibo.document_profile(raw[1], 'listed')
    review = report.get('listing_review', {})
    if not (links['role_association'] and links['listed_introduction']
            and report['explicit_update_date_clue'] == proof['document_date_clue']
            and report['population_heading_agreement'] and report['physical_rows'] == proof['physical_rows']
            and report['header_rows'] == proof['header_rows']
            and review.get('header_verified') is True and review.get('threshold_met') is True
            and review.get('non_linkable_floor_met') is True
            and review.get('candidate_keys') == n
            and review.get('exact_candidate_rows') == proof['exact_rows']
            and review.get('held_or_repeated_rows') == proof['held']
            and review.get('blank_agreement_rows') == proof['blank']):
        raise ValueError('Aggregate verification failed')
    return n


if __name__ == '__main__':
    try:
        if len(sys.argv) != 3:
            raise ValueError()
        count = verify(*sys.argv[1:])
    except Exception:
        print('Vibo listed documentary proof unavailable or mismatched', file=sys.stderr)
        sys.exit(1)
    print('vibo-valentia listed documentary observations', count)
