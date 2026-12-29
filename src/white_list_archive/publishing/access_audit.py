"""Audit already approved public counts. Never infer why an individual is missing."""
from collections import Counter


def partition(national, companies, minimal):
    """Return one line per selected series, including zero-count series."""
    from .consultation import validated_partition
    prior, separate = validated_partition(national, companies, minimal)
    index = {s['key']: s for s in companies['series']}
    keys = {s['source_key'] for s in national['series']}
    if (len(index) != len(companies['series']) or len(keys) != len(national['series'])
            or keys != set(minimal['series'])):
        raise ValueError('Ambiguous access series')
    rows = []
    for source in national['series']:
        key = source['source_key']
        kind = source.get('coverage', 'national')
        item = minimal['series'][key]
        cells = item['cells']
        total = source['presences']
        if (item['date'] != source['reference_date'] or type(total) is not int or total < 0
                or any(type(n) is not int or n <= 0 for n in cells.values())):
            raise ValueError('Invalid edition or multiplicity')
        residual = sum(cells.values())
        if kind == 'documentary_only':
            from .documentary_depth import source_cells
            group = index.get(key)
            if prior["series"][key]["cells"] != source_cells(source, group):
                raise ValueError("Invalid documentary partition")
            if key in separate and group is not None:
                raise ValueError("Overlapping consultation channels")
            count = len(group["rows"]) if group else separate.get(key, 0)
        else:
            company = index.get(key)
            if (kind not in ('national', 'corporate_only') or not company
                    or any(source[a] != company[b] for a, b in (
                        ('authority_key', 'authority'), ('register_key', 'register'),
                        ('population_scope', 'population'), ('reference_date', 'date')))):
                raise ValueError('Unmatched corporate edition')
            count = len(company['rows'])
            if ((kind == 'corporate_only' and cells)
                    or (kind == 'national' and total != company['total'])):
                raise ValueError('Unexpected series scope')
        if count + residual != total:
            raise ValueError('Unbalanced access series')
        rows.append((source['authority_key'], source['register_key'], source['population_scope'],
                     key, source['reference_date'], kind, total, count, residual))
    counts = Counter()
    for *_, kind, total, count, residual in rows:
        counts['total'] += total
        counts['corporate'] += count
        counts['minimal'] += residual
        counts[kind] += residual
    if (counts['total'] != national['total'] or counts['corporate'] != minimal['corporate']
            or counts['minimal'] != minimal['minimal']
            or len({row[0] for row in rows}) != national['authorities']):
        raise ValueError('Unbalanced access totals')
    return counts, sorted(rows)


def dashboard(national, companies, minimal):
    counts, rows = partition(national, companies, minimal)
    lines = [
        '### Consultabilità per elenco',
        f"{counts['total']} presenze · {counts['corporate']} schede consultabili · "
        f"{counts['minimal']} minimizzate ({counts['documentary_only']} solo documentali, "
        f"{counts['national']} residue nelle serie nazionali).",
        '',
        'La data è quella del registro e può indicare la sola osservazione. '
        'La ripartizione non identifica la causa individuale né misura le righe escluse a monte.',
        '',
        '|Autorità|Registro|Ruolo|Serie|Data|Copertura|Presenze|Schede|Minimizzate|',
        '|---|---|---|---|---|---|---:|---:|---:|',
    ]
    for row in rows:
        lines.append('|' + '|'.join(map(str, row)) + '|')
    return '\n'.join(lines) + '\n'
