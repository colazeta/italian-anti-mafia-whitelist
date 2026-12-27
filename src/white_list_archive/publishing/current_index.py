"""Validate the public index without changing the historical projection."""
import re

from . import companies


def qualified_stem(value):
    if not companies._ALLOWED_NAME.fullmatch(value):
        return None
    match = re.fullmatch(r"(.+?) +(?:UNIPERSONALE|A SOCIO UNICO)", value, re.I | re.ASCII)
    if not match:
        return None
    form = companies.corporate_name(match[1])
    if form and form[0] in {"SRL", "SRLS", "SPA"} and form[1]:
        return match[1]
    return None


def _normalised(data):
    # Validate a copy against the original schema. The original source
    # value (including the qualifier) is always the value hashed and served.
    series = []
    for group in data["series"]:
        rows = []
        for row in group["rows"]:
            name = row["name"]
            stem = qualified_stem(name) if isinstance(name, str) else None
            rows.append(dict(row, name=stem) if stem else row)
        series.append(dict(group, rows=rows))
    return dict(data, series=series)


def validate(data):
    companies.validate(_normalised(data))


def summary(data):
    stats = companies.summary(_normalised(data))
    body = companies.encode(data)
    return dict(stats, sha256=companies.digest(body), bytes=len(body))
