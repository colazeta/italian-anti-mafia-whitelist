"""Read only the pinned PDF members supporting the exceptional Pordenone expiry."""

import hashlib
import io
import re
import subprocess
from collections import Counter

from white_list_archive.publishing.public_snapshot import download
from white_list_archive.semantic.temporal_review import literal_on_page

_BUNDLE = "bundle:ce7759de3f7bc81c9f79298c8ad427a387446e8d61ff2d9f1c78cb8ad258e4a3"


def _member(member):
    url = member["resource_url"]
    if not re.fullmatch(
        r"https://prefettura\.interno\.gov\.it/sites/default/files/74/2026-0[89]/[a-z0-9_-]+\.pdf",
        url,
    ):
        raise ValueError("Unexpected sector origin")
    body = download(url, 32 * 1024 * 1024)
    if hashlib.sha256(body).hexdigest() != member["sha256"]:
        raise ValueError("Sector PDF differs from the selected edition")
    return body


def check_pordenone(cfg, selected):
    """Count once per logical observation, requiring all its sector coordinates."""
    import pdfplumber
    from white_list_archive.parsers import pordenone_tables as reader

    members = cfg["resources"]
    if set(members) != set(reader._LISTED_SECTIONS):
        raise ValueError("Unexpected sector set")
    payload = "".join(members[k]["sha256"] for k in sorted(members)).encode("ascii")
    if (
        cfg["source_key"] != "pordenone-provincial-listed"
        or cfg["reference_date"] != "2026-09-01"
        or cfg["sha256"] != _BUNDLE
        or "bundle:" + hashlib.sha256(payload).hexdigest() != _BUNDLE
        or len(selected) != 1
    ):
        raise ValueError("Unverified sector edition")
    row = selected[0]
    fields = row["source_fields"]
    ordinal = row["source_row_ordinal"]
    locators = fields["physical_locators"]
    expiry = row["observed_expiry_date"]
    if (
        row["capture_sha256"] != _BUNDLE
        or any(
            row[k] != cfg[k]
            for k in (
                "source_key",
                "reference_date",
                "authority_key",
                "population_scope",
                "register_key",
            )
        )
        or type(ordinal) is not int
        or not 1 <= ordinal <= 401
        or row["record_locator"]
        != f"{cfg['source_key']}:{cfg['reference_date']}:{ordinal}"
        or not expiry.startswith("0027-")
        or not locators
        or len(set(locators)) != len(locators)
        or {s.split(":")[0] for s in locators} != set(fields["sections"])
    ):
        raise ValueError("Unexpected sector observation")
    confirmed = True
    for locator in locators:
        match = re.fullmatch(r"([IVX]+):p([1-9]\d*):r([1-9]\d*)", locator)
        if not match or match[1] not in members:
            raise ValueError("Invalid sector pointer")
        section, page, rank = match[1], int(match[2]), int(match[3])
        body = _member(members[section])
        with pdfplumber.open(io.BytesIO(body)) as pdf:
            if len(pdf.pages) != reader._LISTED_SECTIONS[section] or page > len(
                pdf.pages
            ):
                raise ValueError("Unexpected sector pagination")
            tables = pdf.pages[page - 1].extract_tables()
            if len(tables) != 1 or rank > len(tables[0]):
                raise ValueError("Unexpected sector geometry")
            cells = [reader._clean(c) for c in tables[0][rank - 1]]
        if len(cells) not in (7, 8) or reader._is_structural(cells):
            raise ValueError("Invalid sector row")
        name, office, secondary = reader._party_fields(cells)
        if (
            fields["expiry_date_raw_variants"] != [cells[-2]]
            or fields["listing_date_raw_variants"] != ([cells[-3]] if cells[-3] else [])
            or reader._normalise_date_or_blank(cells[-2]) != expiry
            or reader._listed_status(cells[-1]) != row["source_status"]
        ):
            raise ValueError("Sector state or dates differ")
        if row["identifiers"]:
            if reader._strict_identifiers(cells[-4]) != row["identifiers"]:
                raise ValueError("Sector identifier mismatch")
        elif any(
            reader._fold(value) != reader._fold(row[key])
            for value, key in (
                (name, "name"),
                (office, "registered_office"),
                (secondary, "secondary_office"),
            )
        ):
            raise ValueError("Sector party mismatch")
        text = subprocess.run(
            ["pdftotext", "-f", str(page), "-l", str(page), "-layout", "-", "-"],
            input=body,
            capture_output=True,
            check=True,
            timeout=60,
        ).stdout.decode("utf-8")
        confirmed &= literal_on_page(text, expiry)
    return Counter({"raw_and_page" if confirmed else "raw_only": 1})
