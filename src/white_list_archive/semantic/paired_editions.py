"""Structural checks for reviewed, separate listing and application sources."""


def _nonempty_key(value):
    return isinstance(value, str) and bool(value.strip())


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
    roles = {
        listed_key: ('listed', ('listed', 'renewal_update_in_progress')),
        applicant_key: ('applicant', ('pending',)),
    }
    sources = document['config']['sources']
    changes = document['changes']
    if (len(sources) != 2 or {s['source_key'] for s in sources} != roles.keys()
            or changes.keys() != roles.keys()
            or any(s['register_key'] != register_key for s in sources)):
        raise ValueError('source pair')
    result = {}
    for source in sources:
        key = source['source_key']
        scope, allowed = roles[key]
        row = changes[key]
        if (source['authority_key'] != authority or source['population_scope'] != scope
                or source['reference_date'] != day or row['reference_date'] != day
                or source['sha256'] != row['sha256']):
            raise ValueError('source identity')
        counts = row['statuses']
        if (not set(counts) <= set(allowed) or type(row['count']) is not int
                or any(type(n) is not int or n < 0 for n in counts.values())
                or sum(counts.values()) != row['count']):
            raise ValueError('role balance')
        result.update({k: counts.get(k, 0) for k in allowed})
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
    if any(not isinstance(value, str) or len(value) != 64
           or any(c not in '0123456789abcdef' for c in value)
           for value in expected.values()):
        raise ValueError('invalid version pin')
    if any(source['sha256'] != expected[source['source_key']]
           for source in document['config']['sources']):
        raise ValueError('source version mismatch')
    return counts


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
