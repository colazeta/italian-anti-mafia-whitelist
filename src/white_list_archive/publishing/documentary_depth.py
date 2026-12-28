"""Exact replacement groups. See docs/operations/documentary-depth-2026-12-26.md.

A partial release is selected as a unit for each authority. The original
one-group decisions remain reproducible via check_first_observations.
"""

# One exact record per source and role. A retained group keeps its
# original observation date and identity. The URL can differ by role.
DECISIONS = {
    'la-spezia': {
        'listed': (
            'la-spezia-listed-observed-20261226', '2026-12-26', 65, 'raw',
            'ba0726931dd0d5d1bb7ad8b0ebcca021bb08c01646aa93a7eea8158401143d98',
            'https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-iscritte-alla-white-list'),
        'applicant': (
            'la-spezia-observed-20261226', '2026-12-26', 13, 'raw',
            'c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7',
            'https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-hanno-richiesto-iscrizione-alla-white-list'),
    },
    'latina': {
        'listed': (
            'latina-listed-observed-20261226', '2026-12-26', 41, 'raw',
            'd9adc0f12df6ae0426b59768548bba1d7a7c9be976472393dfe9d94eee957d64',
            'https://prefettura.interno.gov.it/sites/default/files/3/2026-12/el_gen_fornitori_rinnovi.doc'),
        'applicant': (
            'latina-observed-20261225', '2026-12-25', 202, 'raw',
            '46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764',
            'https://prefettura.interno.gov.it/sites/default/files/3/2026-12/el_impr_richiedenti_prime-iscrizioni.doc'),
    },
    'mantova': {
        'listed': (
            'mantova-listed-observed-20261226', '2026-12-26', 222, 'raw',
            'a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826',
            'https://prefettura.interno.gov.it/sites/default/files/53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx'),
        'applicant': (
            'mantova-observed-20261226', '2026-12-26', 44, 'raw',
            'a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826',
            'https://prefettura.interno.gov.it/sites/default/files/53/2026-11/wl-mn_agg-30-ottobre-2026.xlsx'),
    },
    'monza-e-della-brianza': {
        'listed': (
            'monza-e-della-brianza-listed-observed-20261226', '2026-12-26', 116, 'raw',
            '6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090',
            'https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf'),
        'applicant': (
            'monza-e-della-brianza-observed-20261226', '2026-12-26', 49, 'raw',
            '6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090',
            'https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf'),
    },
    'novara': {
        'listed': (
            'novara-listed-observed-20261226', '2026-12-26', 10, 'raw',
            'db8376d3a4fc4994e77f1f6261b482753eba7d2325b66513df6b04e0cd09c6e4',
            'https://prefettura.interno.gov.it/sites/default/files/0/2026-12/imprese-iscritte-white-list.xlsx'),
        'applicant': (
            'novara-observed-20261221', '2026-12-21', 244, 'raw',
            '7374d30bc6d5b7391bc19782b1c0890cfd9cd5a26176bda4739b335b04709edc',
            'https://prefettura.interno.gov.it/sites/default/files/0/2026-12/richiesta_di_iscrizione_white_list.xlsx'),
    },
    'ragusa': {
        'listed': (
            'ragusa-listed-observed-20261226', '2026-12-26', 209, 'bundle',
            '82dae9514e4315dc72e7fdf4e136ee1fda480fae55885d08acd88e65dff9089a',
            'https://prefettura.interno.gov.it/it/prefetture/ragusa/white-list-elenco-imprese-iscritte'),
        'applicant': (
            'ragusa-observed-20261221', '2026-12-21', 42, 'raw',
            'f51cb53be28188402e66bb7c8e6a4a71679af32e2e4e70f83e1ef65057cfe8e5',
            'https://prefettura.interno.gov.it/sites/default/files/59/2026-12/elenco-imprese-richiedenti_0.pdf'),
    },
    # Keep the already published listed group byte-for-byte. The separate
    # applicant total counts source positions, not deduplicated identities.
    'rovigo': {
        'listed': (
            'rovigo-observed-20261226', '2026-12-26', 285, 'raw',
            '35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e',
            'https://prefettura.interno.gov.it/sites/default/files/0/2026-12/elenco-ditte-iscritte-wl_1.doc'),
        'applicant': (
            'rovigo-applicant-observed-20261226', '2026-12-26', 42, 'raw',
            '0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa',
            'https://prefettura.interno.gov.it/sites/default/files/0/2026-12/elenco-ditte-richiedenti-iscrizione-wl_1.doc'),
    },
    'salerno': {
        'listed': (
            'salerno-listed-observed-20261226', '2026-12-26', 696, 'bundle',
            '72cc151ba02288a13a553fb4cc232da08d38c8fa8ba807dbd97d31fbd8c2389c',
            'https://prefettura.interno.gov.it/it/prefetture/salerno/evidenza/white-list'),
        'applicant': (
            'salerno-applicant-observed-20261226', '2026-12-26', 352, 'bundle',
            'ebffc7d8bffb3f05ba9f70dc494119d94ded535bf499a9287ffaa36d6f8b333e',
            'https://prefettura.interno.gov.it/it/prefetture/salerno/evidenza/white-list'),
    },
    'sondrio': {
        'listed': (
            'sondrio-listed-observed-20261226', '2026-12-26', 132, 'raw',
            '2536401fdb6a8991060dd62fa34988d616a9ed50f5fa4530fca61d35aaf25532',
            'https://prefettura.interno.gov.it/it/prefetture/sondrio/evidenza/white-list'),
        'applicant': (
            'sondrio-observed-20261226', '2026-12-26', 27, 'raw',
            'ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325',
            'https://prefettura.interno.gov.it/it/prefetture/sondrio/evidenza/white-list'),
    },
    'varese': {
        'listed': (
            'varese-listed-observed-20261226', '2026-12-26', 199, 'semantic',
            '887fc1b34da457f43db23409250e9e3c4e228e5e3065435eac119b572886a2b0',
            'https://prefettura.interno.gov.it/it/prefetture/varese/evidenza/white-list'),
    },
    'vibo-valentia': {
        'listed': (
            'vibo-valentia-listed-observed-20261228', '2026-12-28', 116, 'raw',
            'c67974a32b01912eec72d13b76e0cfa50f51ea6b9476848b91d105611f4017fc',
            'https://prefettura.interno.gov.it/sites/default/files/17/2026-12/aziende_iscritte_2026-12-14.pdf'),
        'applicant': (
            'vibo-valentia-observed-20261226', '2026-12-26', 218, 'raw',
            'b394df6b6bb28e6268cfa5678741605e3189b9b04010b1a9884fc2debfdb8361',
            'https://prefettura.interno.gov.it/sites/default/files/17/2026-12/aziende_che_hanno_fatto_richiesta_di_iscrizione_2026-12-14.pdf'),
    },
    'vicenza': {
        'listed': (
            'vicenza-listed-observed-20261228', '2026-12-28', 265, 'raw',
            'f30cb448c69fcb78c083230584136c28cb135fe74404703da3925d88b6bdf0f5',
            'https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte_4.xlsx'),
        'applicant': (
            'vicenza-observed-20261228', '2026-12-28', 95, 'raw',
            '20fa6c78c683dc39d89005c944e99e60cb7b579500cbb485cd7538c714c68327',
            'https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_6.xlsx'),
    },
}


# The old 21 December groups remain reproducible, but never enter the
# current national selection alongside their 28 December successors.
VICENZA_PREVIOUS = {
    'listed': (
        'vicenza-listed-observed-20261221', '2026-12-21', 266, 'raw',
        '1742e122f107470d29257734722175ad02aa6dc7b036e2dc4f432d3bac53ef89',
        'https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte_3.xlsx'),
    'applicant': (
        'vicenza-observed-20261221', '2026-12-21', 91, 'raw',
        '00c791dac8791a7b48c0aec05154f3bc23793d68f885dfc7c8ab54b6166a3916',
        'https://prefettura.interno.gov.it/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_5.xlsx'),
}

VICENZA_PROOF = "4338924696b704fcba80113d125122417e7db1026df325e9a03d740e5a5fcc87"


def vicenza_proof_counts(proof):
    """Check the exact reviewed pair and its non-linkable replacement scope."""
    from .presences import fingerprint
    if fingerprint(proof) != VICENZA_PROOF:
        raise ValueError('Unbound Vicenza documentary proof')
    if (proof['authority'] != 'vicenza' or proof['decision'] != 'non_linkable_documentary_total_only'
            or proof['date_basis'] != 'observation' or proof['edition_date'] is not None
            or set(proof['roles']) != {'listed', 'applicant'}
            or set(proof['supersedes']) != {'listed', 'applicant'}):
        raise ValueError('Unreviewed Vicenza decision')
    result = {}
    for role, (key, day, count, basis, digest, url) in DECISIONS['vicenza'].items():
        item = proof['roles'][role]
        old_key, old_day, old_count, old_basis, old_digest, old_url = VICENZA_PREVIOUS[role]
        if (basis != 'raw' or old_basis != 'raw'
                or proof['supersedes'][role] != dict(source_key=old_key, observed_on=old_day,
                    observations=old_count, source_sha256=old_digest, source_url=old_url)
                or item['source_key'] != key or item['source_sha256'] != digest
                or item['source_url'] != url or item['observations'] != count
                or proof['observed_on'] != day or not old_day < day
                or count < 10 or item['held'] < 0 or 0 < item['held'] < 10
                or count + item['held'] != item['data_rows']
                or item['data_rows'] + item['header_rows'] + item['blank'] +
                    item['unresolved_single'] != item['physical_rows']):
            raise ValueError('Inconsistent Vicenza documentary proof')
        result[role] = count
    return result


# Bind the newly released total to the exact protected replay; this is not an
# approval to consult individual rows or to combine the three views.
VIBO_LISTED_PROOF = "7d496e87465b3549048851216ff5eb1b806bba30e1bfd02fc14e249cb3cc0ea9"


def vibo_proof_counts(proof):
    import hashlib
    import json
    body = json.dumps(proof, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode()
    if hashlib.sha256(body).hexdigest() != VIBO_LISTED_PROOF:
        raise ValueError('Unbound Vibo documentary proof')
    _, day, count, basis, digest, _ = DECISIONS['vibo-valentia']['listed']
    if (proof['authority'] != 'vibo-valentia' or proof['population_scope'] != 'listed'
            or proof['observed_on'] != day or proof['source_sha256'] != digest
            or proof['observations'] != count or basis != 'raw'
            or proof['decision'] != 'non_linkable_documentary_total_only'
            or min(count, proof['held']) < 10
            or count > proof['exact_rows']
            or proof['exact_rows'] > proof['physical_rows'] - proof['header_rows']
            or count + proof['held'] + proof['blank'] + proof['header_rows'] != proof['physical_rows']):
        raise ValueError('Inconsistent Vibo documentary proof')
    return count


LA_SPEZIA_PROOF = "100193e31a3dada7ac343d114a336af6699d35154111083cc2e126d5a17aa987"


def la_spezia_proof_counts(proof):
    """Bind the non-linkable historical screen and preserve the prior applicant group."""
    from .presences import fingerprint
    if fingerprint(proof) != LA_SPEZIA_PROOF:
        raise ValueError('Unbound La Spezia documentary proof')
    if (proof['authority'] != 'la-spezia' or proof['decision'] != 'non_linkable_documentary_total_only'
            or proof['date_basis'] != 'observation' or proof['edition_date'] is not None
            or proof['continuity_verified_on'] <= proof['observed_on']
            or set(proof['roles']) != {'listed', 'applicant'}):
        raise ValueError('Unreviewed La Spezia decision')
    result = {}
    for role, (_, day, count, basis, digest, _) in DECISIONS['la-spezia'].items():
        item = proof['roles'][role]
        if (basis != 'raw' or proof['observed_on'] != day or item['source_sha256'] != digest
                or item['observations'] != count or item['continuity_sha256'] == digest
                or count < 10 or item['held_rows'] < 0 or 0 < item['held_rows'] < 10
                or item['exact_repetitions'] < 0 or 0 < item['exact_repetitions'] < 10
                or count + item['held_rows'] + item['exact_repetitions'] + item['header_rows']
                    != item['physical_rows']):
            raise ValueError('Inconsistent La Spezia documentary proof')
        result[role] = count
    return result


def groups(key):
    from .observations import AUTHORITY_NAMES
    result = []
    for role, (source, day, count, basis, digest, url) in DECISIONS[key].items():
        if role not in ('listed', 'applicant') or type(count) is not int or count < 10:
            raise ValueError('Unsafe documentary cohort')
        result.append(dict(
            authority_key=key, authority_name=AUTHORITY_NAMES.get(key, 'Prefettura di ' + key.title()),
            register_key=key + '-white-list', source_key=source,
            population_scope=role, reference_date=day, presences=count,
            coverage='documentary_only', date_basis='observation', digest_basis=basis,
            source_url=url, sha256=digest))
    return result


# Dated, exact two-PDF Savona successor, not a population-wide certification.
# The listed document contains expired and renewal wording, not 437 active entries.
SAVONA_DAY = "2026-12-23"
SAVONA_TRIAL = "fbf49f55332dce2b75af946bb163b73ab4b930b3b53dce106ba7e0af2c92f2b6"
SAVONA_INDEX_SHA = "cfa60301be3a5fa7245e512193bbd7c2caa47e2d8cc7004aef864e4652a95350"
SAVONA_URL = "https://prefettura.interno.gov.it/it/prefetture/savona/evidenza/white-list"
SAVONA_COUNTS = {"savona-listed": ("listed", 437, 134,
                                  "9c836659bdb172982f6f53225de69fd9c356890d1a31687241753af7ed095bfc"),
                 "savona-applicants": ("applicant", 29, 0,
                                      "8aa6a54cf13ace64ae60a4a1376b966a8e8acd7500c8a04942fba824bfe21008")}


def savona_source(key):
    role, total, _, raw = SAVONA_COUNTS[key]
    return dict(authority_key="savona", authority_name="Prefettura di Savona",
                register_key="savona-ordinary", source_key=key, population_scope=role,
                reference_date=SAVONA_DAY, presences=total, coverage="documentary_only",
                date_basis="source_reference", digest_basis="raw", sha256=raw, source_url=SAVONA_URL)


def savona_cells(source, group):
    """Only the exact dated subset is consultable; withhold the remaining states."""
    key=source["source_key"]
    if key not in SAVONA_COUNTS:
        raise ValueError("Unverified Savona source")
    role, total, limit, _ = SAVONA_COUNTS[key]
    if (source != savona_source(key) or not group or group["total"] != total
            or any(group[a] != source[b] for a,b in (("key","source_key"),
              ("authority","authority_key"),("register","register_key"),
              ("population","population_scope"),("date","reference_date"),("url","source_url")))
            or len(group["rows"]) > limit
            or any(row["status"] not in {"listed","renewal_update_in_progress"} for row in group["rows"])):
        raise ValueError("Unverified Savona documentary partition")
    # Global identity conflicts may suppress individual rows, never increase the subset.
    return {"documented_request" if role == "applicant" else "withheld": total-len(group["rows"])}


# Oristano: only directly header-bound rows of the 9 December ODS pair.
# The exact already-distributed company asset still has a 353-row listed source;
# its 70 unheaded rows are NOT in this national documentary selection.
ORISTANO_DAY = "2026-12-09"
ORISTANO_TRIAL = "7d785c4cbb05c4bf203d95b364376688c8377105869955116bccfb744343fc6e"
ORISTANO_INDEX_SHA = "77183c1b29ce5c47dfd3288a33f54a422ba6ee0c4a48a70783a983c4e3b73a97"
ORISTANO_COUNTS = {
    "oristano-listed": ("listed", 283, 353, 117,
        "ba2ff1df3201e92d3785a6d85815af4bacfe20fead56bd80ffb0c368a3e46880",
        "https://prefettura.interno.gov.it/it/prefetture/oristano/white-list-elenco-imprese-iscritte"),
    "oristano-applicants": ("applicant", 19, 19, 8,
        "ae36c6de4d7aff793955996d1ccec36444c285373be787d42ea11edada9d0e36",
        "https://prefettura.interno.gov.it/it/prefetture/oristano/white-list-elenco-imprese-richiedenti-iscrizione"),
}


def oristano_source(key):
    role, total, _, _, raw, url = ORISTANO_COUNTS[key]
    return dict(authority_key="oristano", authority_name="Prefettura di Oristano",
                register_key="oristano-ordinary", source_key=key, population_scope=role,
                reference_date=ORISTANO_DAY, presences=total, coverage="documentary_only",
                date_basis="source_reference", digest_basis="raw", sha256=raw, source_url=url)


def oristano_cells(source, group):
    key = source["source_key"]
    if key not in ORISTANO_COUNTS:
        raise ValueError("Unverified Oristano source")
    role, total, original, limit, _, _ = ORISTANO_COUNTS[key]
    if (source != oristano_source(key) or not group or group["total"] != original
            or any(group[a] != source[b] for a,b in (("key","source_key"),
                ("authority","authority_key"),("register","register_key"),
                ("population","population_scope"),("date","reference_date"),("url","source_url")))
            or len(group["rows"]) > limit
            or any(row["status"] != ("listed" if role == "listed" else "pending") for row in group["rows"])):
        raise ValueError("Unverified Oristano documentary partition")
    return {"documented_request" if role == "applicant" else "withheld": total-len(group["rows"])}


# Venezia: both-reader structural and role evidence, without asserting status.
# Retain the already approved company asset's full physical source totals.
VENEZIA_DAY = "2026-12-18"
VENEZIA_TRIAL = "ac2d63c759fa04a0f281d5f40a915d7ea00d12476b2c6fefe174a562f0255830"
VENEZIA_INDEX_SHA = "ab115a4fff6944b1108920740cb3436011e179258f5c9e667a5dbb510db30077"
VENEZIA_PROOF_SHA = "bd16ca4509ded02d5e75ea7a1653bb89adb58368788e50cb8a5120fbc572245a"
VENEZIA_URL = "https://prefettura.interno.gov.it/it/prefetture/venezia/evidenza/white-list"
VENEZIA_COUNTS = {
    "venezia-listed": ("listed", 1499, 1615, 496,
        "c27afbd0209b87e69158c39c8119fecb5222e20083d86e29b14c2184ada9e87d"),
    "venezia-applicants": ("applicant", 251, 307, 166,
        "900b3aad8cca3ad4b3efa919f3d5a72b2bd9ac5bb8997763b1c07af4c25c6194"),
}


def venezia_proof_counts(proof, trial, pin):
    """Bind only the count-only derivative to the exact protected partition.

    Candidate, calendar, identity and status follow the successful structural
    witness and second reader. Header/structure/field/reader holds stay out.
    No held identity, date or status is inferred by subtraction.
    """
    from .presences import fingerprint
    if (fingerprint(proof) != VENEZIA_PROOF_SHA or fingerprint(trial) != VENEZIA_TRIAL
            or pin['trial_sha256'] != VENEZIA_TRIAL or pin['decision'] != 'company_index_only'
            or pin['corporate_projection']['sha256'] != VENEZIA_INDEX_SHA):
        raise ValueError('Unbound Venezia documentary proof')
    if (proof['authority'] != 'venezia' or proof['day'] != VENEZIA_DAY
            or proof['status'] != 'distinct_labelled_pair' or proof['intake_status'] != 'receipts_verified'
            or proof['physical_state'] != 'diagnostic_only' or proof['same_header_date'] is not True
            or proof['pages'] != proof['expected_pages'] or proof['pages'] != 3
            or proof['link_counts'] != {'listed':1,'applicant':1}):
        raise ValueError('Unverified Venezia population binding')
    result = {}
    accepted = {'candidate','calendar','identity','status'}
    unresolved = {'header','structure','fields'}
    for key, (role, selected, original, limit, raw) in VENEZIA_COUNTS.items():
        row = proof['roles'][role]
        ch = trial['changes'][key]
        partition = row['partition']
        pages = 20 if role == 'listed' else 7
        candidate = row['statuses']['listed' if role == 'listed' else 'pending']
        if (row['sha256'] != ch['sha256'] or row['sha256'] != raw or row['header_date'] != VENEZIA_DAY
                or row['header_within_capture'] is not True or row['records_sha256'] != ch['records_sha256']
                or row['statuses'] != ch['statuses'] or row['total'] != ch['count']
                or any(row[k] != pages for k in ('pages','grid_pages','title_pages','grid_tables'))
                or any(row[k] for k in ('opposite_title_pages','conflicting_header_pages','conflicting_page_numbers',
                    'continuation_blocked_rows','outside_grid_identifiers')) or row['column_headers'] != 1
                or set(partition) - (accepted | unresolved | {'reader'})
                or any(type(n) is not int or n < 0 for n in partition.values())
                or sum(partition.values()) != row['total'] or row['total'] != row['observed'] or row['total'] != original
                or sum(partition.get(k,0) for k in unresolved) != row['unresolved']
                or row['reconciled'] + row['unresolved'] != original
                or partition['candidate'] != candidate or row['corporate'] != limit or limit > candidate
                or sum(partition.get(k,0) for k in accepted) != row['reconciled'] - partition.get('reader',0)
                or selected != row['reconciled'] - partition.get('reader',0)):
            raise ValueError('Unverified Venezia documentary partition')
        result[key] = selected
    return result


def venezia_source(key):
    role, total, _, _, raw = VENEZIA_COUNTS[key]
    return dict(authority_key="venezia", authority_name="Prefettura di Venezia",
                register_key="venezia-ordinary", source_key=key, population_scope=role,
                reference_date=VENEZIA_DAY, presences=total, coverage="documentary_only",
                date_basis="source_reference", digest_basis="raw", sha256=raw, source_url=VENEZIA_URL)


def venezia_cells(source, group):
    key=source["source_key"]
    if key not in VENEZIA_COUNTS:
        raise ValueError("Unverified Venezia source")
    role, total, original, limit, _ = VENEZIA_COUNTS[key]
    if (source != venezia_source(key) or not group or group["total"] != original
            or any(group[a] != source[b] for a,b in (("key","source_key"),
                ("authority","authority_key"),("register","register_key"),
                ("population","population_scope"),("date","reference_date"),("url","source_url")))
            or len(group["rows"]) > limit
            or any(row["status"] != ("listed" if role == "listed" else "pending") for row in group["rows"])):
        raise ValueError("Unverified Venezia documentary partition")
    return {"documented_request" if role == "applicant" else "withheld": total-len(group["rows"])}


def validate(rows):
    expected = {s['source_key']: s for key in DECISIONS for s in groups(key)}
    expected.update({key: savona_source(key) for key in SAVONA_COUNTS})
    expected.update({key: oristano_source(key) for key in ORISTANO_COUNTS})
    expected.update({key: venezia_source(key) for key in VENEZIA_COUNTS})
    for row in rows:
        key = row['source_key']
        if row['authority_key'] in DECISIONS or row['authority_key'] in {"savona", "oristano", "venezia"} or key in expected:
            if row != expected.pop(key, None):
                raise ValueError('Unreviewed external observation')
    if expected:
        raise ValueError('Incomplete documentary selection')


# Source selection remains documentary. An independently reviewed derivative
# may complete observations without changing the source total or date basis.
SALERNO_SHA = "6d4f40c6e8e8ffcd39a5d8696f9a818fa104e122b978ed9adb22df0cb308b90f"
SALERNO_BYTES = 433410
SALERNO_ROWS = {"salerno-listed-observed-20261226": 696, "salerno-applicant-observed-20261226": 352}
SALERNO_INPUTS = {
    "listed": "72cc151ba02288a13a553fb4cc232da08d38c8fa8ba807dbd97d31fbd8c2389c",
    "applicant": "ebffc7d8bffb3f05ba9f70dc494119d94ded535bf499a9287ffaa36d6f8b333e",
}


# Authority, source digest, approved derivative digest and length.
PDF_SERIES = {
    "reggio-emilia-observed-20261221": ("reggio-emilia", "listed", 1000,
        "38ed86dec9852fb1d70fd59a57a36da140515af894b4433f1ecb0cd075bb58a2",
        "f29b29649f8c99c72cd3e666cb4d43e74d11b3f978e4e073b1f3197e8d9b15cc", 318810),
    "reggio-calabria-observed-20261221": ("reggio-calabria", "applicant", 669,
        "4268aaaeb290cdd78e807b17ce4f32c62ae9c0e435c880fb64ddaf2cb830b791",
        "020e92e642f70adafa634a106d00e6c5a8d7020481d1bbdc45932f521f00a6d2", 223507),
    "livorno-observed-20261221": ("livorno", "listed", 155,
        "45ed963dbbee7216b8e01d44febbab8b533ade17b503d8978ba7caffade063d6",
        "6e989dd7da892efde6ea12909f71aa240ad64551e0686d2633fb90aab4e61ce9", 48967),
    "pavia-observed-20261221": ("pavia", "listed", 219,
        "2ebff98846759ab6e5f96c93812f704502c505ad0bab31f6b1edd9628feddb0d",
        "f0e0a27df81349658ce2afaec283e08b86f276020d0f4ccccfa53c9d9b3c4b91", 66446),
    "nuoro-observed-20261221": ("nuoro", "listed", 285,
        "754182a24938755c9f552d95e4abce6d5d983b485e0d9c8c2bef659368daa17c",
        "e3cd3f18484ebadc4028219aef3aa344408d0195766e1917eac7e6d9f826f5bc", 87460),
    "massa-carrara-observed-20261221": ("massa-carrara", "listed", 130,
        "e9e136cc190531267b5cabc571108b95b132ced47fb27dd809f744f5f21d9ce2",
        "308327fd54af41a3bd306393e0f02758c7569ce1665112b219587acba358566b", 41806),
    "rimini-observed-20261221": ("rimini", "listed", 426,
        "f87ace18361a4e2b00565eb6fb0c36c4928c5f6fa115ea5706c09f0db33bf2b8",
        "19696344a142693db05029eb15d88e5be41857aeb8a84eecaa90282703095184", 130481),
    "treviso-observed-20261221": ("treviso", "applicant", 57,
        "0c6a6caa39ea0d4f954d3855ea5ae4aff87be4e51f27aa87a07b490c530ab20d",
        "62c7b46511fb2549005f03d62b032016439f91a2c70f0104006eb38f81bc1542", 17515),
    "teramo-observed-20261221": ("teramo", "applicant", 282,
        "d497292647e2e7d70efe94362243daa1c5bf9624643773917f96f515879ae39e",
        "851870e22c278849410184d764afdc0f9fe22121716d46b492472fd36d8bcb74", 87402),
}


def pdf_source(key):
    from .observations import AUTHORITY_NAMES, OBSERVATIONS
    authority, role, count, sha, _, _ = PDF_SERIES[key]
    meta = OBSERVATIONS[authority]
    if (meta["sha256"], meta["count"], meta["role"], meta["observed_on"]) != (sha, count, role, "2026-12-21"):
        raise ValueError("Recheck documentary source")
    return dict(authority_key=authority, authority_name=AUTHORITY_NAMES.get(authority, "Prefettura di "+authority.title()),
                register_key=authority+"-white-list", source_key=key, population_scope=role,
                reference_date="2026-12-21", presences=count, coverage="documentary_only",
                date_basis="observation", source_url=meta["url"], sha256=sha, digest_basis="raw")


def source_cells(source, group):
    if source["source_key"] in SAVONA_COUNTS or source["authority_key"] == "savona":
        return savona_cells(source, group)
    if source["source_key"] in ORISTANO_COUNTS or source["authority_key"] == "oristano":
        return oristano_cells(source, group)
    if source["source_key"] in VENEZIA_COUNTS or source["authority_key"] == "venezia":
        return venezia_cells(source, group)
    role = source["population_scope"]
    label = {"listed": "documented_listing", "applicant": "documented_request"}[role]
    total = source["presences"]
    if total < 10:
        raise ValueError("Unsafe documentary cohort: invalid total")
    if group is None:
        return {label: total}
    key = source["source_key"]
    expected = SALERNO_ROWS.get(key)
    if key in PDF_SERIES:
        approved = source == pdf_source(key)
        expected = PDF_SERIES[key][2]
    else:
        approved = key in SALERNO_ROWS and source in groups("salerno") and source["sha256"] == SALERNO_INPUTS[role]
    if (not approved or group["total"] != total or len(group["rows"]) != expected
            or any(group[a] != source[b] for a, b in (
                ("key", "source_key"), ("authority", "authority_key"), ("register", "register_key"),
                ("population", "population_scope"), ("date", "reference_date"), ("url", "source_url")))
            or any(row["status"] != label for row in group["rows"])):
        raise ValueError("Unsafe documentary cohort: unreviewed rows")
    return {"withheld": total - len(group["rows"])} if len(group["rows"]) < total else {}
