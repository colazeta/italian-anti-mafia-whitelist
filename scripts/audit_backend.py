"""Read-only inventory of first-party Python and paired edition receipts."""
import ast
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def dependencies(tree, package):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            parts = package.split('.') if node.level else []
            if node.level > 1:
                parts = parts[:1-node.level]
            base = '.'.join(filter(None, [*parts, node.module]))
            for item in node.names:
                yield base + '.' + item.name


def inventory(root):
    modules = {}
    files = list(root.rglob('*.py'))
    for path in files:
        rel = path.relative_to(root)
        if rel.parts[0] not in ('scripts', 'src'):
            continue
        name = '.'.join(rel.with_suffix('').parts).removeprefix('src.')
        modules[name.removesuffix('.__init__')] = path
    sizes, functions, bodies, graph = {}, {}, Counter(), defaultdict(set)
    signals = Counter()
    for name, path in modules.items():
        source = path.read_text(encoding='utf-8-sig')
        sizes[name] = len(source.splitlines())
        tree = ast.parse(source)
        package = name if path.name == '__init__.py' else name.rpartition('.')[0]
        for target in dependencies(tree, package):
            if target not in modules and target.split('.')[0] not in ('scripts', 'white_list_archive'):
                target = 'scripts.' + target
            while target and target not in modules:
                target = target.rpartition('.')[0]
            if target and target != name:
                graph[name].add(target)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = node.end_lineno - node.lineno + 1
                functions[name + '.' + node.name + '@' + str(node.lineno)] = length
                if length >= 20:
                    bodies[sha256(ast.dump(ast.Module(body=node.body, type_ignores=[])).encode()).digest()] += 1
        for key, pattern in [('date', r'202[0-9]-[01]\d-[0-3]\d'), ('digest', r'\b[a-f0-9]{64}\b'),
                             ('brescia', 'brescia'), ('selection', r'\bSELECTION\b')]:
            if re.search(pattern, source, re.I):
                signals[key] += 1
    edges = [(a, b) for a, targets in graph.items() for b in targets]
    reverse = [(a, b) for a, b in edges if a.startswith('white_list_archive.') and b.startswith('scripts.')]
    return dict(modules=len(modules), lines=sum(sizes.values()), functions=len(functions),
                large=sum(n >= 500 for n in sizes.values()), longest=Counter(sizes).most_common(5),
                long_functions=sum(n >= 100 for n in functions.values()), top=Counter(functions).most_common(3),
                repeated_bodies=sum(n-1 for n in bodies.values()), signals=signals,
                edges=len(edges), mutual=sum(a in graph.get(b, ()) for a, b in edges)//2,
                reverse=len(reverse), examples=sorted(reverse)[:3],
                incoming=Counter(b for _, b in edges).most_common(5),
                tests=len(list((root/'tests').rglob('test_*.py'))),
                sql=len(list((root/'db').rglob('*.sql'))),
                workflows=len(list((root/'.github/workflows').glob('*.y*ml'))))


def reconcile(document, receipt):
    """Check one two-role aggregate receipt. No authorisation or selector change."""
    data = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    aggregate = receipt['products']['aggregates']['aggregate']
    authority, day = aggregate['authority'], aggregate['day']
    if receipt['trial'] != authority + '-' + day or sha256(data.encode()).hexdigest() != receipt['trial_sha256']:
        raise ValueError('edition identity')
    changes = document['changes']
    roles = {'listed': {'listed', 'renewal_update_in_progress'}, 'applicants': {'pending'}}
    if set(changes) != {authority + '-' + role for role in roles}:
        raise ValueError('source pair')
    total = 0
    for role, allowed in roles.items():
        row = changes[authority + '-' + role]
        counts = row['statuses']
        if (row['reference_date'] != day or not set(counts) <= allowed
                or any(type(n) is not int or n < 0 for n in counts.values())
                or sum(counts.values()) != row['count']
                or any(counts.get(k, 0) != aggregate[k] for k in allowed)):
            raise ValueError('role balance')
        total += row['count']
    if total != aggregate['total']:
        raise ValueError('aggregate balance')
    return total


if __name__ == '__main__':
    print(json.dumps(inventory(ROOT), indent=2))
