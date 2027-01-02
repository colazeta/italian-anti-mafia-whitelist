"""Structural checks for reviewed, separate listing and application sources."""
from dataclasses import dataclass


def _nonempty_key(value):
    return isinstance(value, str) and bool(value.strip())


def _valid_sha256(value):
    return (isinstance(value, str) and len(value) == 64
            and all(c in '0123456789abcdef' for c in value))


ROLE_STATES = {
    'listed': ('listed', 'renewal_update_in_progress'),
    'applicant': ('pending',),
}


def source_role_counts(source, change, authority, day, *, register_key,
                       source_key, population_scope):
    """Check recorded metadata for one explicitly bound population only.

    The other population is not required for this diagnostic. A successful
    result neither proves scope completeness nor identifies original bytes
    independently of the manifest. No missing population is imputed.
    """
    if (not all(_nonempty_key(key) for key in (register_key, source_key))
            or not isinstance(population_scope, str)
            or population_scope not in ROLE_STATES):
        raise ValueError('source role')
    if (source['source_key'] != source_key
            or source['register_key'] != register_key
            or source['authority_key'] != authority
            or source['population_scope'] != population_scope
            or source['reference_date'] != day or change['reference_date'] != day
            or source['sha256'] != change['sha256']):
        raise ValueError('source identity')
    allowed = ROLE_STATES[population_scope]
    counts = change['statuses']
    if (not set(counts) <= set(allowed) or type(change['count']) is not int
            or any(type(n) is not int or n < 0 for n in counts.values())
            or sum(counts.values()) != change['count']):
        raise ValueError('role balance')
    return {key: counts.get(key, 0) for key in allowed}


def paired_counts_for_scope(document, authority, day, *, register_key,
                            listed_key, applicant_key):
    """Check a pair against an explicitly supplied, independently bound scope.

    Source keys are opaque identifiers, not a way to infer population or
    authority. This check compares recorded metadata; it neither reads the
    original bytes nor confers any release approval.
    """
    if (not all(_nonempty_key(key) for key in
                (register_key, listed_key, applicant_key))
            or listed_key == applicant_key):
        raise ValueError('source pair')
    roles = {listed_key: 'listed', applicant_key: 'applicant'}
    sources = document['config']['sources']
    changes = document['changes']
    if (len(sources) != 2 or {s['source_key'] for s in sources} != roles.keys()
            or changes.keys() != roles.keys()
            or any(s['register_key'] != register_key for s in sources)):
        raise ValueError('source pair')
    result = {}
    for source in sources:
        key = source['source_key']
        result.update(source_role_counts(
            source, changes[key], authority, day, register_key=register_key,
            source_key=key, population_scope=roles[key],
        ))
    return result


def paired_counts_for_version(document, authority, day, *, register_key,
                              listed_key, applicant_key, listed_sha256,
                              applicant_sha256):
    """Check a reviewed pair against independently supplied role-specific pins.

    Agreement between the source config and changes alone is insufficient to
    identify a particular version: both can describe a different capture of
    the same date. The caller must obtain the expected hashes independently
    from the candidate document. This is a metadata check, not a byte read
    or a release decision.
    """
    counts = paired_counts_for_scope(
        document, authority, day, register_key=register_key,
        listed_key=listed_key, applicant_key=applicant_key,
    )
    expected = {listed_key: listed_sha256, applicant_key: applicant_sha256}
    if any(not _valid_sha256(value) for value in expected.values()):
        raise ValueError('invalid version pin')
    if any(source['sha256'] != expected[source['source_key']]
           for source in document['config']['sources']):
        raise ValueError('source version mismatch')
    return counts


@dataclass(frozen=True)
class ReplayPin:
    """Independently reviewed parser lineage and record digest for one role."""

    parser: str
    parser_version: str
    records_sha256: str


def _valid_replay_pin(pin):
    return (isinstance(pin, ReplayPin)
            and _nonempty_key(pin.parser)
            and _nonempty_key(pin.parser_version)
            and _valid_sha256(pin.records_sha256))


def _verify_replay_metadata(source, change, parser_version, pin):
    if (source.get('parser') != pin.parser
            or change.get('parser') != pin.parser
            or parser_version != pin.parser_version
            or change.get('records_sha256') != pin.records_sha256):
        raise ValueError('replay identity mismatch')


def source_role_counts_for_replay(source, change, authority, day, *,
                                  register_key, source_key, population_scope,
                                  source_sha256, parser_version, replay,
                                  expected_counts=None):
    """Check independent pins for a single role without requiring its pair.

    parser_version is the recorded version for this source, whereas replay
    and source_sha256 must come from separate reviewed evidence. This
    diagnostic returns only states of the specified role and does not
    establish pair completeness, recompute digests or authorize reuse.
    """
    counts = source_role_counts(
        source, change, authority, day, register_key=register_key,
        source_key=source_key, population_scope=population_scope,
    )
    if not _valid_sha256(source_sha256):
        raise ValueError('invalid version pin')
    if source['sha256'] != source_sha256:
        raise ValueError('source version mismatch')
    if not _valid_replay_pin(replay):
        raise ValueError('invalid replay pin')
    _verify_replay_metadata(source, change, parser_version, replay)
    if expected_counts is not None:
        _verify_expected_role_counts(counts, expected_counts)
    return counts


def paired_counts_for_replay(document, authority, day, *, register_key,
                             listed_key, applicant_key, listed_sha256,
                             applicant_sha256, listed_replay, applicant_replay,
                             expected_counts=None):
    """Check both source identity and a separately pinned extraction result.

    Equal source bytes and role totals do not establish equal parsed records.
    Obtain the replay pins from independently verified evidence, not from
    the candidate being checked. No originals or records are read here;
    the recorded digest is compared, not recomputed. If expected_counts is
    supplied, compare the state distribution against a separately reviewed
    balance rather than treating equal replay metadata as evidence of equal
    projected counts. Omitting it preserves the lineage-only contract.
    This is diagnostic only.
    """
    counts = paired_counts_for_version(
        document, authority, day, register_key=register_key,
        listed_key=listed_key, applicant_key=applicant_key,
        listed_sha256=listed_sha256, applicant_sha256=applicant_sha256,
    )
    pins = {listed_key: listed_replay, applicant_key: applicant_replay}
    if any(not _valid_replay_pin(pin) for pin in pins.values()):
        raise ValueError('invalid replay pin')
    versions = document.get('parser_versions')
    if not isinstance(versions, dict) or versions.keys() != pins.keys():
        raise ValueError('replay identity mismatch')
    for source in document['config']['sources']:
        key = source['source_key']
        pin = pins[key]
        row = document['changes'][key]
        _verify_replay_metadata(source, row, versions[key], pin)
    if expected_counts is not None:
        _verify_expected_role_counts(counts, expected_counts)
    return counts


def _verify_expected_role_counts(counts, expected_counts):
    """Reject a different projection even when source/replay pins agree."""
    if (not isinstance(expected_counts, dict)
            or expected_counts.keys() != counts.keys()
            or any(type(n) is not int or n < 0 for n in expected_counts.values())):
        raise ValueError('invalid role balance pin')
    if counts != expected_counts:
        raise ValueError('role balance mismatch')


def paired_counts(document, authority, day):
    """Compatibility entry point for the established ordinary pair keys.

    New consumers with a trusted scope should call paired_counts_for_scope
    explicitly. Keep the existing key convention and common-register check
    here rather than making them requirements of the structural validator.
    """
    sources = document['config']['sources']
    registers = {s['register_key'] for s in sources}
    if len(registers) != 1:
        raise ValueError('source pair')
    return paired_counts_for_scope(
        document, authority, day, register_key=next(iter(registers)),
        listed_key=authority + '-listed', applicant_key=authority + '-applicants',
    )
