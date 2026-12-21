"""Only the four December originals with independently reviewed profile receipts."""
from pathlib import Path
import hashlib

from . import december_pairs

PROFILES = {
    "cagliari-applicants": [
        "01e2caacdb8a09cc4f099b17229f0b3d211a87da55526061ff8f5c95dbbe6d50",
        {
            "december_pairs.py": "5eaa38da988929d85ad568196cbef566438aacb0d72707410b9bc3de8ee2d4e6",
            "reviewed_pdf_profiles.py": "b35b73e6d7c5b189a581850b1203bb31954002bc56b261890242429636f7ca78",
            "reviewed_successors.py": "8d514543c1cbd2fdf63ef272222c0faffa0033ed942db08f6ae1a11f35ba4e7b"
        }
    ],
    "cagliari-listed": [
        "4689d6e5a26c77ff654b9da3184f414aab872df5093960e6edc7bb4627c01a2a",
        {
            "december_pairs.py": "5eaa38da988929d85ad568196cbef566438aacb0d72707410b9bc3de8ee2d4e6",
            "reviewed_pdf_profiles.py": "b35b73e6d7c5b189a581850b1203bb31954002bc56b261890242429636f7ca78",
            "reviewed_successors.py": "8d514543c1cbd2fdf63ef272222c0faffa0033ed942db08f6ae1a11f35ba4e7b"
        }
    ],
    "lucca-applicants": [
        "72257328501aabe8433bdff82f060717d9ee705ae58e25540df630e20a01b031",
        {
            "december_pairs.py": "5eaa38da988929d85ad568196cbef566438aacb0d72707410b9bc3de8ee2d4e6",
            "reviewed_pdf_profiles.py": "b35b73e6d7c5b189a581850b1203bb31954002bc56b261890242429636f7ca78",
            "reviewed_successors.py": "8d514543c1cbd2fdf63ef272222c0faffa0033ed942db08f6ae1a11f35ba4e7b"
        }
    ],
    "lucca-listed": [
        "5d16f378970a518ce4f8cd2ff1e474c029b41db8be4af93a84520eb45a0e6acd",
        {
            "december_pairs.py": "5eaa38da988929d85ad568196cbef566438aacb0d72707410b9bc3de8ee2d4e6",
            "reviewed_pdf_profiles.py": "b35b73e6d7c5b189a581850b1203bb31954002bc56b261890242429636f7ca78",
            "reviewed_successors.py": "8d514543c1cbd2fdf63ef272222c0faffa0033ed942db08f6ae1a11f35ba4e7b"
        }
    ]
}


def parse(path, cfg, key):
    from white_list_archive.publishing.frozen_release import configuration_sha256
    from white_list_archive.publishing.public_contract import public_record
    from white_list_archive.publishing.public_national_registry import _apply_parser_lineage

    if cfg.get('source_key') != key or key not in PROFILES:
        raise ValueError('Wrong source role')
    expected, code = PROFILES[key]
    if hashlib.sha256(Path(december_pairs.__file__).read_bytes()).hexdigest() != code['december_pairs.py']:
        raise ValueError('Changed reader')
    batch = _apply_parser_lineage(december_pairs.measure(path, cfg), cfg['parser'], '2')
    rows = sorted((public_record(r) for r in batch.records), key=lambda r: r['record_locator'])
    fingerprint = configuration_sha256(dict(
        source_sha256=cfg['sha256'], reference_date=cfg['reference_date'],
        role=cfg['population_scope'], diagnostics=batch.diagnostics,
        records_sha256=configuration_sha256(rows), measurement_code=code))
    if fingerprint != expected:
        raise ValueError('Reviewed batch mismatch')
    return batch
