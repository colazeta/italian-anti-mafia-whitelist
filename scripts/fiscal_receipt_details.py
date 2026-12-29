"""Replay only the six retained research datasets from survey job 161698447137."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import json
import logging
import os

import documentary_six as six
from white_list_archive.publishing import companies
from white_list_archive.semantic import fiscal_audit as fiscal


# Run 52286277532, commit d35cfa2cf8e8498c4c0f7e2697306bc52cce8a72.
# Uncompressed size and digest of the *research* file, then the separate
# name/date projection digest. Do not fetch a projection as if it held tax data.
PINS = {
    "la-spezia": (2652, "476ae762f587f6bc6e29cc6d6ae8e08d124cafc2767afb6b8d5de4eb89c67fa9",
                  "31a579a5bdf209b4e6cb3790339eae6e5d0c183fb0c0709acf31325fe754ad42"),
    "siena": (2780, "1ae944a9f9ebd19cc83bb8b1470444d59dc71431d0b74777777b04395b27cd85",
              "d1ece348f764f6a8bb24069a88b64f6b48ff5ad41741740486a3988eeec92a8e"),
    "trieste": (7563, "53cfbd9a40693fe924d1a156c44ad77b3f37562c9e4c367765d5a2ebb60753e6",
                "22abcf5c402b48e8acd75ee23192107b0ce2713617a66c63cc6e8e8d45e653b0"),
    "isernia": (7810, "8813a9c0ee180abf52bcbabe4a7766c790892ae1d4d0a36fcd297009dc37f47f",
                "c9e1badbd2eba8e1f3340a3288c2aa9cdea195e1a61432edf77ad3f45b2c99d3"),
    "verbano-cusio-ossola": (13263, "029e5d9b2ce130c9d27f6c3ddb9769cfcd615f9efb109ca500eecd95690f6fdd",
                            "c82029da501a1a37d4e1758d9b2fcea31fa788fdf2652688d46bedadb9bbe584"),
    "vercelli": (15917, "0ef7605b4228921a6cd3f66a20bdbdcbfce7f07d73e117a724605892cc110b39",
                 "9618d7259509a15e427571ed36401b33e4fba8b1c8e849359190d42a46446db6"),
}


def _read(store, area):
    size, digest, _ = PINS[area]
    stream = store.client.get_object(Bucket=store.config.bucket,
                                     Key=f"history/v1/observations/{digest}.json.gz")["Body"]
    try:
        with gzip.GzipFile(fileobj=stream) as f:
            body = f.read(size + 1)
    finally:
        stream.close()
    if len(body) != size or companies.digest(body) != digest:
        raise ValueError("Unverified research file")
    data = json.loads(body)
    if companies.encode(data) != body:
        raise ValueError("Non-canonical research file")
    return data


def _rows(area, item, data):
    meta = six.OBSERVATIONS[area]
    count, passed = fiscal.receipt(item)
    listed = meta["role"] == "listed"
    group = "iscrizioni" if listed else "domande"
    date_field = "data_iscrizione" if listed else "data_domanda"
    label = "La Spezia" if area == "la-spezia" else area.title()
    header = dict(schema_version=2, prefettura=label, osservazione=meta["observed_on"], fonte=meta["url"])
    if area != "la-spezia":
        header["sha256_fonte"] = meta["sha256"]
    if area == "trieste":
        header["sezione"] = "I"
    if (header != {k: v for k, v in data.items() if k != group}
            or not count or len(data[group]) != count):
        raise ValueError("Different receipt scope")
    pairs, result = [], []
    numeric_pass = 0
    for row in data[group]:
        name, raw = row["denominazione"], row["campo_originale"]
        if not name.strip() or not isinstance(raw, str):
            raise ValueError("Missing research field")
        # Match the reader's existing treatment of line breaks on these three lists.
        text = "".join(raw.split()) if area in ("siena", "isernia", "vercelli") else raw
        fields = six.linkage_fields(text)
        fields["campo_originale"] = raw
        if companies.encode(row) != companies.encode(dict(fields, denominazione=name, **{date_field: row[date_field]})):
            raise ValueError("Research field drift")
        pairs.append((name, row[date_field]))
        numeric_pass += fields["controllo_numero"] is True
        # These tokens are present in the retained structured fields. Preserve
        # the source cell too, including whitespace, ambiguous pairs and failures.
        tokens = [fields[k] for k in ("numero_11", "cf_alfanumerico") if fields[k]]
        result.append(dict(item, name=name, identifier_field_raw=raw, identifiers=tokens))
    projection = companies.encode(six.project(area, pairs))
    if companies.digest(projection) != PINS[area][2] or numeric_pass != passed:
        raise ValueError("Projection or fiscal receipt mismatch")
    return result


def replay(store, series, supplement):
    """Return private details and a separate log-safe outcome. Keep failures on their receipts."""
    existing = {r["source_key"] for r in supplement}
    added, outcomes = [], {}
    prior = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            for area in PINS:
                key = area + "-observed-20261226"
                candidates = [s for s in series if s["source_key"] == key]
                if not candidates:
                    outcomes[area] = "not_selected"
                    continue
                stage = "selection"
                try:
                    item, = candidates
                    meta = six.OBSERVATIONS[area]
                    if (item["authority_key"] != area or not fiscal.receipt(item)[0]
                            or item["coverage"] != "documentary_only" or item["date_basis"] != "observation"
                            or item["digest_basis"] != "raw" or item["source_url"] != meta["url"]
                            or item["sha256"] != meta["sha256"] or item["population_scope"] != meta["role"]):
                        raise ValueError("Changed source")
                    if key in existing:
                        outcomes[area] = "already_supplied"
                        continue
                    stage = "readback"
                    data = _read(store, area)
                    stage = "projection"
                    verified = _rows(area, item, data)
                except Exception:
                    outcomes[area] = "held_" + stage
                    continue
                added.extend(verified)
                outcomes[area] = "verified"
    finally:
        logging.disable(prior)
    return added, dict(detailed=len(added), outcomes=outcomes)
