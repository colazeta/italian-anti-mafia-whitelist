"""Private observations and candidate relations within a single archived PDF."""
from collections import Counter, defaultdict
import re

from second_pass import interpret
from check_first_observations import clean


def key(value):
    return " ".join((value or "").upper().split())


def reconstruct(meta, pages, links, residual):
    width, seat, column, *extra = meta["layout"]
    name = extra[0] if extra else 0
    status = extra[1] if len(extra) > 1 else None
    positions = {}
    ordinals = {}
    anchors = defaultdict(set)
    dates = defaultdict(set)
    occurrences = []
    for p, r, token in links:
        row = pages[p][0][r]
        label = key(row[name])
        town = key(row[seat])
        if not label or not town or (p, r) in positions:
            raise ValueError("Invalid source anchor")
        ordinal = positions[p, r] = ordinals.get(token, len(occurrences)+1)
        if token not in ordinals:
            ordinals[token] = ordinal
            occurrences.append([])
        occurrences[ordinal-1].append([p, 0, r])
        anchors[label, town].add(ordinal)
        stamp = interpret(row[column])[0]
        if stamp:
            dates[label, stamp].add(ordinal)
    if len(occurrences) != meta["count"]:
        raise ValueError("Edition size changed")

    rows = []
    counts = Counter()
    seen = set()
    for p, t, r, reason, stamp in residual:
        coord = p, t, r
        if coord in seen or (not t and (p, r) in positions):
            raise ValueError("Overlapping observations")
        seen.add(coord)
        row = pages[p][t][r]
        item = dict(cell=coord, reason=reason, date=stamp)
        if not t and len(row) == width:
            item.update(date_field=meta.get("date_field", "application"), raw_date=row[column])
        candidates = set()
        if t:
            cells = [key(v) for v in row if key(v)]
            if not cells:
                kind = "empty_grid_row"
            elif any(clean(v) in {"RAGIONESOCIALE","DENOMINAZIONE","DATAISCRIZIONE","SCADENZA",
                                   "DATAISTANZA","DATAAGGIORNAMENTO"} for v in cells):
                kind = "grid_header"
            elif len(row) == 1:
                kind = "section_label" if re.search(r"\b(SEZIONE|SETTORE|ATTIVITÀ)\b", cells[0]) else "single_cell"
            else:
                kind = "secondary"
                for i, label in enumerate(cells):
                    for j, town in enumerate(cells):
                        if i != j:
                            candidates.update(anchors.get((label, town), ()))
        elif reason == "optional_seat" and stamp:
            kind = "missing_seat"
            candidates.update(dates.get((key(row[name]), stamp), ()))
        elif status is not None and len(row) == width and reason == "different_status":
            state = clean(row[status])
            markers = [k for k, token in (("update","AGGIORN"),("expiry","SCADUT")) if token in state]
            kind = "_".join(markers) or "other_status"
            item.update(status_text=row[status])
            if key(row[name]) and key(row[seat]):
                candidates.update(anchors.get((key(row[name]), key(row[seat])), ()))
        else:
            kind = reason
        item.update(kind=kind, candidate_positions=sorted(candidates))
        rows.append(item)
        counts[kind] += 1
        if candidates:
            counts["unique_candidate" if len(candidates)==1 else "ambiguous"] += 1
    if len(seen)+len(links) != sum(len(t) for page in pages for t in page):
        raise ValueError("Incomplete partition")
    counts["repeat_occurrences"] = len(links)-len(occurrences)
    return dict(occurrences=occurrences, residual=rows), dict(counts)
