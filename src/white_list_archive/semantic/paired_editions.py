"""Structural checks for reviewed, separate listing and application sources."""


def paired_counts(document, authority, day):
    roles = {
        authority + '-listed': ('listed', ('listed', 'renewal_update_in_progress')),
        authority + '-applicants': ('applicant', ('pending',)),
    }
    sources = document['config']['sources']
    changes = document['changes']
    if (len(sources) != 2 or {s['source_key'] for s in sources} != roles.keys()
            or changes.keys() != roles.keys()
            or len({s['register_key'] for s in sources}) != 1):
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
