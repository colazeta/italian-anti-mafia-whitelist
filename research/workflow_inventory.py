"""Project-specific, declarative workflow inventory. Never load or execute job code.

The repository uses block mappings with two-space indentation and simple lists.
Unsupported declarations raise instead of silently turning into missing triggers.
Only selected metadata is retained. Commands, input values, env and secrets stay out.
"""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = re.compile(r"\.github/workflows/[A-Za-z0-9_-][A-Za-z0-9_.-]*\.ya?ml")
REVISION = re.compile(r"[0-9a-f]{40}")
_KEY = re.compile(r"([a-zA-Z0-9_-]+):(?:[ ]+(.*))?")


def git(*args):
    """Local objects only, including in partial clones."""
    return subprocess.check_output(
        ["git", "-C", str(ROOT), *args], env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
        stderr=subprocess.DEVNULL, timeout=60, text=True, encoding="utf-8")


def sources(revision):
    if not REVISION.fullmatch(revision):
        raise ValueError("Invalid checkout SHA")
    files = {}
    for line in git("ls-tree", "-r", revision, "--", ".github/workflows").splitlines():
        entry, path = line.split("\t", 1)
        if not path.endswith((".yml", ".yaml")):
            continue
        if not WORKFLOW.fullmatch(path) or not entry.startswith(("100644 blob ", "100755 blob ")):
            raise ValueError("Unexpected workflow file")
        files[path] = git("cat-file", "blob", entry.split()[-1])
    if not files:
        raise ValueError("No workflow files at checkout")
    return files


def _mapping(lines, depth):
    fields = {}
    key = None
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent > depth and key is not None:
            fields[key][1].append(line)
            continue
        matched = _KEY.fullmatch(line.strip())
        if indent != depth or not matched or matched[1] in fields:
            raise ValueError("Unsupported or duplicate workflow declaration")
        key = matched[1]
        fields[key] = (matched[2] or "", [])
    return fields


def _block(fields, key, depth):
    value, lines = fields.get(key, ("", []))
    if value:
        raise ValueError("Expected workflow mapping in block style")
    return _mapping(lines, depth)


def _items(field):
    value, lines = field
    if value.startswith("[") and value.endswith("]") and not lines:
        values = value[1:-1].split(",")
    elif not value and lines and all(line.lstrip().startswith("- ") for line in lines):
        values = [line.lstrip()[2:] for line in lines]
    elif value and not lines:
        values = [value]
    else:
        raise ValueError("Unsupported workflow list")
    result = []
    for item in values:
        item = item.strip()
        if item.startswith(("'", '"')) and item.endswith(item[0]):
            item = item[1:-1]
        if not item or not re.fullmatch(r"[a-zA-Z0-9_ .()*/!+?-]+", item):
            raise ValueError("Unsupported workflow item")
        result.append(item)
    return result


def _permissions(fields, depth):
    if "permissions" not in fields:
        return None
    grants = _block(fields, "permissions", depth)
    if any(v not in {"read", "write", "none"} or lines for v, lines in grants.values()):
        raise ValueError("Unsupported permission")
    return {k: v for k, (v, _) in grants.items()}


def _concurrency(fields, depth):
    if "concurrency" not in fields:
        return None
    config = _block(fields, "concurrency", depth)
    value, lines = config["group"]
    group = " ".join(line.strip() for line in lines) if value == ">-" else value
    if not group or set(config) - {"group", "cancel-in-progress"}:
        raise ValueError("Unsupported concurrency rule")
    cancel = config.get("cancel-in-progress", ("false", []))[0]
    fixed = bool(re.fullmatch(r"[a-zA-Z0-9_-]+", group))
    return dict(group=group if fixed else None, dynamic=not fixed,
                template_sha256=sha256(group.encode()).hexdigest(),
                cancel_in_progress=cancel if cancel in {"true", "false"} else "conditional")


def _triggers(fields):
    events = _block(fields, "on", 2)
    if not events:
        raise ValueError("Missing workflow trigger")
    triggers = {}
    for event, (inline, lines) in events.items():
        if inline:
            raise ValueError("Expected block trigger")
        info = {}
        if event == "schedule":
            # Unknown cron syntax and explicit timezones invalidate calendar inference.
            rules = [re.fullmatch(r"""    - cron: (['"])([0-9 *-]+)\1""", line) for line in lines]
            info["cron_utc"] = [rule[2] for rule in rules] if rules and all(rules) else None
        else:
            for name, field in _mapping(lines, 4).items():
                if name == "inputs":
                    if field[0]:
                        raise ValueError("Expected input mapping")
                    inputs = {}
                    for key, (_, body) in _mapping(field[1], 6).items():
                        values = _mapping(body, 8)
                        kind = values.get("type", ("string", []))[0]
                        if kind not in {"string", "boolean", "choice", "number", "environment"}:
                            raise ValueError("Unsupported input type")
                        inputs[key] = dict(type=kind, required=values.get("required", ("false", []))[0] == "true")
                    info[name] = inputs
                elif name in {"branches", "branches-ignore", "paths", "paths-ignore",
                              "types", "tags", "tags-ignore", "workflows"}:
                    items = _items(field)
                    if name in {"paths", "paths-ignore"}:
                        info[name] = dict(patterns=len(items), negated=sum(v.startswith("!") for v in items))
                    else:
                        info[name] = items
                else:
                    raise ValueError("Unsupported trigger field")
        triggers[event] = info
    return triggers


def _job(fields):
    runner = fields["runs-on"][0]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", runner):
        raise ValueError("Unsupported runner")
    timeout = int(fields["timeout-minutes"][0]) if "timeout-minutes" in fields else None
    strategy = _block(fields, "strategy", 6)
    matrix = _block(strategy, "matrix", 8)
    actions = [m[1] for line in fields["steps"][1]
               if (m := re.fullmatch(r"      (?:- |  )uses: ([A-Za-z0-9_.@/-]+)", line))]
    condition = fields.get("if", ("", []))[0]
    return dict(runner=runner, timeout_minutes=timeout, conditional="if" in fields,
                exact_main_guard=condition == "github.ref == 'refs/heads/main'",
                needs=_items(fields["needs"]) if "needs" in fields else [],
                protected_environment="environment" in fields,
                permissions=_permissions(fields, 6), concurrency=_concurrency(fields, 6),
                matrix_axes=sorted(matrix),
                max_parallel=int(strategy["max-parallel"][0]) if "max-parallel" in strategy else None,
                outputs=sorted(_block(fields, "outputs", 6)), actions=sorted(set(actions)))


def inventory(source):
    fields = _mapping(source.splitlines(), 0)
    name = fields["name"][0]
    if not re.fullmatch(r"[A-Za-z0-9 .()_-]+", name):
        raise ValueError("Unexpected workflow title")
    triggers = _triggers(fields)
    jobs = {key: _job(_mapping(body, 4)) for key, (_, body) in _block(fields, "jobs", 2).items()}
    if not jobs or any(set(row["needs"]) - jobs.keys() for row in jobs.values()):
        raise ValueError("Missing job dependency")
    return dict(name=name, file_sha256=sha256(source.encode()).hexdigest(),
                triggers=triggers, permissions=_permissions(fields, 2),
                concurrency=_concurrency(fields, 2), jobs=jobs)
