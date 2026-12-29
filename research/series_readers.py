"""Audit which code is bound to the selected publication, including observations.

No new retrieval, parser run or inference of complete extraction. The basic
inventory's raw pilot match remains a distinct metric and is never expanded.
"""
from collections import Counter
from hashlib import sha256
from inspect import getsourcefile
import json
from pathlib import Path
import re

import fiscal_originals as frozen
from white_list_archive.publishing import documentary_depth as depth, presences, structural_rows
from white_list_archive.publishing.observations import OBSERVATIONS

ROOT = Path(__file__).resolve().parents[1]
COHORT = ("authority_key", "register_key", "population_scope", "source_key", "reference_date")
KINDS = {
    "pilota": "Configurazione iniziale ancora selezionata",
    "sostituzione": "Sostituzione adottata da una prova di edizione",
    "parziale": "Selezione documentale da un ingresso parziale",
    "osservazione": "Controllo della prima osservazione",
    "gruppo": "Verifica specifica per documento o gruppo di documenti",
}
WORKBOOKS = {"la-spezia", "latina", "mantova", "monza-e-della-brianza", "novara", "ragusa", "rovigo", "vicenza"}


def require(ok):
    if not ok:
        raise ValueError("Unverified reader binding")


def _module(fn):
    """Fingerprint the source of the checked entry point at this checkout."""
    require(callable(fn))
    filename = Path(getsourcefile(fn)).resolve().relative_to(ROOT)
    require(filename.parts[0] in {"src", "scripts"} and filename.suffix == ".py")
    return dict(modulo_lettore=filename.as_posix(), funzione_lettore=fn.__name__,
                sha256_modulo_lettore=sha256((ROOT / filename).read_bytes()).hexdigest())


def _parser(name):
    """Check the dispatch tables used by the registry without executing parsers."""
    from white_list_archive.parsers import selective
    from white_list_archive.publishing import public_national_registry as registry

    special = {"cosenza_combined_v2": registry._adapt_cosenza,
               registry.PORDENONE_LISTED_PARSER: registry.parse_pordenone_listed_bundle,
               registry.FERRARA_RECONSTRUCTION_PARSER: registry.parse_ferrara_reconstruction_bundle}
    candidates = [special[name]] if name in special else []
    if name in selective.PARSERS:
        candidates.append(selective.parse)
    # Check only tables referenced directly by the actual dispatcher. A parser
    # found in an unrelated module is insufficient. Ambiguity blocks the join.
    for attr in registry._parse_source.__code__.co_names:
        if attr.endswith("PARSERS"):
            table = getattr(registry, attr)
            if name in table:
                candidates.append(table[name])
    require(len(candidates) == 1 and re.fullmatch(r"[a-z][a-z0-9_-]+", name))
    return _module(candidates[0])


def _configured(row, cfg, kind, stem):
    require(all(row[k] == cfg[k] for k in COHORT))
    require(presences._provenance(cfg).items() <= row.items())
    require(kind in {"pilota", "sostituzione", "parziale"})
    require((stem is None) == (kind == "pilota"))
    require(type(row["presences"]) is int and row["presences"] > 0)
    key = row["source_key"]
    n = cfg["expected_source_rows"]
    require(type(n) is int and n >= row["presences"])
    if kind == "parziale":
        sources = {"oristano": (depth.oristano_source, depth.ORISTANO_COUNTS),
                   "savona": (depth.savona_source, depth.SAVONA_COUNTS),
                   "venezia": (depth.venezia_source, depth.VENEZIA_COUNTS)}
        area = row["authority_key"]
        reader, counts = sources[area]
        require(stem in presences.PARTIAL and row == reader(key)
                and n == counts[key][1 if area == "savona" else 2])
        difference = "perimetro documentale" if n != row["presences"] else None
    else:
        require(not row.get("coverage"))
        adjustment = structural_rows.correction(row)
        require(n == row["presences"] + adjustment)
        difference = "intestazioni escluse" if adjustment else None
    return dict(metodo_lettore=kind, prova_lettore=stem, lettore_selezione=cfg["parser"],
                righe_attese_configurazione=n, scarto_documentato=difference, **_parser(cfg["parser"]))


def _settings():
    """Only trials the national selector actually admits, never the latest by date."""
    sources = {key: (cfg, "pilota", None) for key, cfg in frozen._configs().items()}
    seen = set()
    for partial, trials in ((False, presences.SELECTION), (True, presences.PARTIAL)):
        for stem, expected in trials.items():
            trial = json.loads((frozen.BASE / "archive_trials" / (stem + ".json")).read_bytes())
            require(presences.fingerprint(trial) == (expected[0] if partial else expected))
            for cfg in trial["config"]["sources"]:
                key = cfg["source_key"]
                require(key not in seen and (key not in sources) == partial)
                if not partial:
                    require(sources[key][0] == cfg)
                sources[key] = (cfg, "parziale" if partial else "sostituzione", stem)
                seen.add(key)
    return sources


def _observation(row):
    """Keep the original single-source counter separate from later role checks."""
    area, role = row["authority_key"], row["population_scope"]
    if area not in depth.DECISIONS:
        import check_first_observations as initial
        meta = OBSERVATIONS[area]
        require(row["population_scope"] == meta["role"] and row["source_url"] == meta["url"]
                and row["presences"] == meta["count"] and row["reference_date"] == meta["observed_on"]
                and row["date_basis"] == "observation" and row["digest_basis"] == "raw"
                and row["sha256"] == meta["sha256"] and row["register_key"] == area + "-white-list"
                and row["source_key"] == area + "-observed-" + meta["observed_on"].replace("-", ""))
        mode, fn, token = "osservazione", initial.count, area
    else:
        mode = "gruppo"
        require([r for r in depth.groups(area) if r["population_scope"] == role] == [row])
        if area in WORKBOOKS:
            import depth_workbooks as tables
            token = "vicenza-28" if area == "vicenza" else area
            pins = tables.pins(token)
            if row["digest_basis"] == "bundle":
                require(area == "ragusa" and role == "listed" and len(pins) == 11
                        and frozen._members(row, None) == [p["sha256"] for p in pins[:10]])
            else:
                require(row["digest_basis"] == "raw" and sum(
                    p["sha256"] == row["sha256"] for p in pins) == 1)
            fn = tables.analyze
        elif area in frozen.PAIRED:
            import depth_replay as groups
            require(role in frozen.PAIRED[area] and len(groups.receipts(area)) == groups.SIZES[area])
            fn, token = groups.replay, area
        else:
            require(area == "vibo-valentia" and role in {"applicant", "listed"})
            if role == "applicant":
                from check_vibo_observation import verify
            else:
                from check_vibo_listed_observation import verify
            fn, token = verify, area + "-" + role
    return dict(metodo_lettore=mode, prova_lettore=token,
                lettore_selezione=fn.__module__ + "." + fn.__name__,
                righe_attese_configurazione=None, scarto_documentato=None, **_module(fn))


def plan():
    selected, settings = frozen.selection(), _settings()
    require(settings.keys() <= selected.keys())
    result = {}
    for key, row in selected.items():
        require(key == row["source_key"])
        result[key] = _configured(row, *settings[key]) if key in settings else _observation(row)
    return selected, result


def attach(metrics, owners, series):
    require(metrics["files"]["presenze.json"] == frozen.SELECTION)
    selected, bindings = plan()
    require(len(series) == len(selected) and {r["serie"] for r in series} == selected.keys())
    totals, counts = Counter(), Counter()
    for row in series:
        key = row["serie"]
        record = selected[key]
        for field, attr in (("id", "authority_key"), ("registro", "register_key"), ("ruolo", "population_scope"),
                            ("impronta", "sha256"), ("base_impronta", "digest_basis"), ("fonte", "source_url")):
            require(row[field] == record[attr])
        require(type(row["presenze"]) is int and row["presenze"] == record["presences"])
        expected = record["reference_date"]
        require((row["data_fonte"], row["data_osservazione"]) ==
                ((None, expected) if record["date_basis"] == "observation" else (expected, None)))
        require(bindings[key].keys().isdisjoint(row))
        require(row["lettore_configurato"] in (None, bindings[key]["lettore_selezione"]))
        counts[row["id"]] += 1
        totals[row["id"]] += row["presenze"]
    require(len(owners) == len(counts) and {r["id"] for r in owners} == counts.keys())
    for owner in owners:
        require(type(owner["serie"]) is int and type(owner["presenze"]) is int
                and "serie_con_lettore" not in owner and counts[owner["id"]] == owner["serie"]
                and totals[owner["id"]] == owner["presenze"])
    indicators = metrics["indicatori"]
    require("lettori_per_metodo" not in metrics and not indicators.keys() &
            {"lettori_selezione", "lettori_autorita", "lettori_collegati", "riscontri_documentali"})
    for row in series:
        row.update(bindings[row["serie"]])
    for owner in owners:
        owner["serie_con_lettore"] = counts[owner["id"]]
    indicators["lettori_selezione"] = dict(
        definizione="Serie con codice di lettura o riscontro associato alla selezione esatta",
        numeratore=len(bindings), denominatore=len(series))
    indicators["lettori_autorita"] = dict(
        definizione="Autorità con codice di lettura o riscontro associato a ogni serie selezionata",
        numeratore=len(counts), denominatore=len(owners))
    parsers = sum(row["righe_attese_configurazione"] is not None for row in series)
    indicators["lettori_collegati"] = dict(
        definizione="Serie associate a un estrattore configurato per la selezione",
        numeratore=parsers, denominatore=len(series))
    indicators["riscontri_documentali"] = dict(
        definizione="Serie associate al solo controllo documentale o di censimento",
        numeratore=len(series) - parsers, denominatore=len(series))
    metrics["lettori_per_metodo"] = {
        kind: dict(descrizione=label, serie=len(rows), presenze=sum(r["presenze"] for r in rows))
        for kind, label in KINDS.items()
        if (rows := [r for r in series if r["metodo_lettore"] == kind])}
    metrics["limiti"].append(
        "Il collegamento a una funzione disponibile non dimostra l'esecuzione, l'accessibilità dell'originale, "
        "la completezza dell'estrazione o la pubblicabilità. L'impronta riguarda il modulo nel codice esaminato.")
