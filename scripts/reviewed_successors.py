"""Prepare review metadata for a pair of archived replacements.

Only the protected archive worker reads documents. Never print a parser
exception, filename, URL, row, credential, or a full draft.
"""
from __future__ import annotations

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import json
import logging
import os
from pathlib import Path
import tempfile

from white_list_archive.acquisition import capture_bindings, population_scope
from white_list_archive.acquisition.archive_delivery import frozen_state
from white_list_archive.acquisition.archive_selection import _indexed_capture
from white_list_archive.acquisition.auto_transform import _verified_capture
from white_list_archive.publishing import public_national_registry as registry
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for



def draft(national, selector, revision, sources, changes, versions):
    """Apply one complete register to the reviewed baseline, never to main."""
    population_scope.require_compatible(sources)
    keys = {s['source_key'] for s in sources}
    if not sources or len(keys) != len(sources) or keys != set(changes) or keys != set(versions):
        raise ValueError('Missing source metadata')
    scope, = {(s['authority_key'], s['register_key']) for s in sources}
    old = [s for s in national['sources'] if (s['authority_key'], s['register_key']) == scope]
    roles = {s['population_scope'] for s in sources}
    if (len(roles) != len(sources) or roles not in ({'listed', 'applicant'}, {'listed_and_applicant'})
            or {s['source_key'] for s in old} != keys or len(old) != len(keys)):
        raise ValueError('Incomplete selected register')
    updates = {s['source_key']: s for s in sources}
    for prior in old:
        key = prior['source_key']
        item, change = updates[key], changes[key]
        if (item['population_scope'] != prior['population_scope']
                or date.fromisoformat(item['reference_date']) < date.fromisoformat(prior['reference_date'])
                or any(item[k] != change[k] for k in ('parser', 'reference_date', 'sha256'))
                or change['count'] != item['expected_source_rows'] or change['count'] <= 0
                or sum(change['statuses'].values()) != change['count']):
            raise ValueError('Inconsistent comparison')
    if all(s['sha256'] == updates[s['source_key']]['sha256'] for s in old):
        raise ValueError('No new originals')
    stamp = max(s['reference_date'] for s in sources)
    name = f'{scope[0]}-{stamp}-' + digest({s['source_key']:s['sha256'] for s in sources})[:16]
    doc = 'docs/sources/' + name + '.md'
    target = dict(national, sources=[updates.get(s['source_key'], s) for s in national['sources']])
    review = dict(schema_version=1, review_document=doc, baseline_manifest_sha256=digest(selector),
                  source_config_sha256=digest(target))
    request = dict(config=dict(national, sources=[updates[s['source_key']] for s in old]),
                   changes=changes, parser_versions=versions, trial=review, robot_revision=revision)
    return request


def profile(source, raw):
    population_scope.require_compatible([source])
    from urllib.parse import urlsplit
    from white_list_archive.parsers import brescia_openxml as reader
    from white_list_archive.acquisition.auto_transform import _parser_revision
    suffix = Path(urlsplit(source['resource_url']).path).suffix.lower()
    if suffix not in {'.pdf','.xlsx','.xls','.doc','.docx','.ods'}:
        raise ValueError('Review attachment contract')
    from reviewed_pdf_profiles import PINS, known_profile, measure as pdf_measure
    brescia = source['authority_key'] == 'brescia'
    pinned_pdf = known_profile(source) is not None
    # A new acquisition must not silently fall back to a reader that was
    # reviewed against a different original, even on the same edition date.
    if source['source_key'] in PINS and not pinned_pdf:
        raise ValueError('unreviewed PDF version')
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / ('source' + suffix)
        path.write_bytes(raw)
        if brescia:
            batch = reader.measure(path, source)
            registry._apply_parser_lineage(batch, source['parser'], '2')
        elif pinned_pdf:
            if source.get('approval_mode','raw_sha256') != 'raw_sha256' or source.get('resources'):
                raise ValueError('Unexpected PDF source contract')
            if source['authority_key'] in ('cagliari', 'lucca'):
                from white_list_archive.parsers import december_pairs
                batch = december_pairs.measure(path, source)
            else:
                batch = pdf_measure(path,source,cell_shape)
            if source['source_key'] == 'brindisi-applicants':
                expected = known_profile(source)[4]['review_column_bands'] + 1
                if (len(batch.records) != expected or batch.diagnostics.get('unresolved_short_identifiers') != 1
                        or batch.diagnostics.get('administrative_exceptions') != {'applicant_labels': 3}):
                    raise ValueError('Incomplete Brindisi application reconciliation')
            registry._apply_parser_lineage(batch, source['parser'], '2')
        else:
            # Only the existing source-keyed, versioned reader. Its layout,
            # date and source-specific stop conditions remain fully active.
            if source.get('approval_mode','raw_sha256') != 'raw_sha256' or source.get('resources'):
                raise ValueError('Review source contract')
            batch = registry._parse_source(path, source)
            if batch.diagnostics.get('dropped_date_rows') or not batch.records:
                raise ValueError('Incomplete source')
    version = _parser_revision(batch,source['parser']).removeprefix(source['parser']+'@')
    if not version.isascii() or not version.isdecimal():
        raise ValueError('Review parser revision')
    records = [public_record(r) for r in batch.records]
    n = len(records)
    if (len({r['record_locator'] for r in records}) != n or
            any(r['source_key'] != source['source_key'] or r['reference_date'] != source['reference_date']
                or r['capture_sha256'] != source['sha256'] or not r['name'] for r in records)):
        raise ValueError('Record boundary mismatch')
    source['expected_source_rows'] = n
    if 'sector_rows' in batch.diagnostics:
        source['expected_sector_rows'] = batch.diagnostics['sector_rows']
    registry._validate_batch(source, batch)
    counts = dict(Counter(r['source_status'] for r in records))
    if (set(counts) - {'listed', 'pending', 'renewal_update_in_progress'}
            or any(r['population_scope'] != source['population_scope']
                   or r['register_key'] != source['register_key']
                   or r['authority_key'] != source['authority_key'] for r in records)):
        raise ValueError('Review status and scope')
    change = dict(count=n, statuses=counts,
                  reference_date=source['reference_date'], sha256=source['sha256'],
                  parser=source['parser'], records_sha256=records_digest(records))
    diagnostics = batch.diagnostics if (brescia or pinned_pdf) else {
        k:v for k,v in batch.diagnostics.items() if k in ('public_records','sector_rows','source_rows',
        'dropped_date_rows','identifier_coverage','physical_rows','missing_application_dates',
        'malformed_application_dates') and type(v) is int and v >= 0}
    fingerprint = reader.profile_digest(batch) if brescia else digest(diagnostics)
    result = dict(profile_sha256=fingerprint, diagnostics=diagnostics,
                  ambiguous_identifiers=sum(len(r['identifiers']) != 1 for r in records))
    if pinned_pdf:
        import hashlib
        code = {name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                for name in ('reviewed_successors.py', 'reviewed_pdf_profiles.py')}
        if source['authority_key'] in ('cagliari', 'lucca'):
            code['december_pairs.py'] = hashlib.sha256(Path(december_pairs.__file__).read_bytes()).hexdigest()
        if source['authority_key'] == 'brindisi':
            from white_list_archive.semantic.fiscal_audit import measure
            result['fiscal_review'] = measure(records)
        result['measurement_code_sha256'] = code
        result['profile_sha256'] = digest(dict(source_sha256=source['sha256'],
            reference_date=source['reference_date'], role=source['population_scope'],
            records_sha256=change['records_sha256'], diagnostics=diagnostics, measurement_code=code))
    return result, change, version



def cell_shape(authority, role, values):
    """Reuse only structural predicates. No cell or individual row leaves the reader."""
    from white_list_archive.parsers import brindisi_tables as b, cagliari_tables as c
    n = len(values)
    if not any(values):
        return 'empty'
    if authority == 'lucca':
        if n == (6 if role == 'listed' else 5) and values[0].casefold().startswith('ragione sociale'):
            return 'column_header'
        if n == (6 if role == 'listed' else 5) and all(values[:4]):
            return 'matches_prior_shape'
    if authority == 'cagliari' and values[0].isdigit():
        if role == 'listed' and n == 9 and c._section_number(values[1]) is not None:
            if all(c._DATE.fullmatch(v) for v in values[6:8]):
                return 'matches_prior_shape'
            return 'review_dates'
        if role == 'applicant' and n in (7,8) and 'istruttoria' in values[-1].casefold():
            return 'matches_prior_shape' if c._DATE.fullmatch(values[-2]) else 'review_dates'
    if authority == 'brindisi':
        if role == 'listed' and n >= 7 and values[0]:
            if any(token in ' | '.join(values).casefold() for token in b._ADMIN_TOKENS):
                return 'review_header'
            if b._VALID_DATE.fullmatch(values[4]):
                return 'matches_prior_shape'
        if role == 'applicant' and b._IDENTIFIER_LIKE.search(' '.join(values)):
            return 'review_column_bands'
    return 'review_other'



def listed_grid(source,raw):
    """Measure all row classes together, even when the version contract holds."""
    from white_list_archive.parsers import brescia_openxml as reader
    import io
    wb = reader.openpyxl.load_workbook(io.BytesIO(raw),data_only=True,read_only=True)
    stats = Counter()
    columns = None
    for row in wb.worksheets[0].iter_rows(values_only=True):
        values = [reader._clean(x) for x in row]
        if reader._section_from_row(values):
            columns = None
            continue
        header = reader._header_indexes(values, listed=True)
        if header:
            columns = header
            stats['headers'] += 1
            continue
        if columns is None or not any(values):
            continue
        name,office,identity,listing,expiry,update = [values[i] if i<len(values) else '' for i in columns]
        stats['nonempty'] += 1
        if not name and not reader._listed_company_signal(values):
            stats['non_company_shape'] += 1
            continue
        if not name:
            stats['shifted_name'] += 1
        if not identity:
            stats['blank_identifier'] += 1
        if not listing or not expiry:
            stats['both_dates_blank' if not listing and not expiry else
                  'blank_listing' if not listing else 'blank_expiry'] += 1
        if update and update.casefold() not in (reader._STANDARD_UPDATE.casefold(),reader._REVIEWED_NEUTRAL_UPDATE):
            folded = update.casefold()
            stats['other_update'] += 1
            if 'aggiorna' in folded or 'rinnovo' in folded:
                stats['update_wording'] += 1
            if not any(char.isalnum() for char in update):
                stats['punctuation_only'] += 1
    wb.close()
    return dict(counts=dict(stats),qualified=False)


def brindisi_page_evidence(page, rows, role):
    """Second view of unresolved grid rows; emit only fixed aggregate counters.

    Coordinate bands are used independently of the grid-cell strings. A signal
    is not a classified business or evidence that a row can be discarded.
    """
    import re
    from white_list_archive.parsers import brindisi_tables as b

    words = page.extract_words(x_tolerance=1, y_tolerance=2,
                               keep_blank_chars=False, use_text_flow=False)
    date_pattern = re.compile(r'(?<!\d)\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?!\d)')
    out = Counter()
    out['words'] = len(words)
    out['identifier_tokens'] = sum(bool(b._IDENTIFIER_LIKE.search(w['text'])) for w in words)
    out['date_tokens'] = sum(bool(date_pattern.search(w['text'])) for w in words)
    def context(value, prefix):
        # Distinguish application dates, edition wording and repeated page
        # furniture without exposing values or classifying a row by keywords.
        for key, pattern in (
            ('edition_wording', r'\b(?:aggiornament[oi]|aggiornat[oaie]|edizione)\b'),
            ('application_wording', r'\b(?:istanz[ae]|domand[ae]|presentazione)\b'),
            ('pagination', r'\bpag(?:ina)?\.?\s*\d+\b'),
            ('legal_form', r'\bs\.?\s*(?:r\.?\s*l|p\.?\s*a|a\.?\s*s|n\.?\s*c)\b'),
        ):
            if re.search(pattern, value, re.I):
                out[prefix + key] += 1

    if not rows:
        page_text = ' '.join((page.extract_text() or '').split())
        context(page_text, 'tableless_')
        out['tableless'] = 1
        out['page_number_only'] = int(bool(re.fullmatch(
            r'(?i)(?:pag(?:ina)?\.?\s*)?\d+(?:(?:\s*di\s*|/)\d+)?', page_text)))
        out['institutional_heading'] = int(bool(re.search(
            r'\bprefettura\b|\bwhite\s+list\b|\bsezione\b', page_text, re.I)))
        out['signature_or_legal_wording'] = int(bool(re.search(
            r'\bfirma\b|\bfirmato\b|\bdigitale\b|\bdecreto\b|\bai sensi\b', page_text, re.I)))
        return dict(out)

    def applicant_fields(bbox):
        _, top, _, bottom = bbox
        return {field:b._band_text(words, x0, x1, top, bottom)
                for field,(x0,x1) in b._APPLICANT_BANDS.items()}

    for index, (cells, bbox) in enumerate(rows):
        kind = cell_shape('brindisi', role, cells)
        if kind in {'review_other', 'review_header'}:
            out[kind + '_rows'] += 1
            blob = ' '.join(cells)
            context(blob, kind + '_')
            if b._IDENTIFIER_LIKE.search(blob):
                out[kind + '_identifier_signal'] += 1
            if date_pattern.search(blob):
                out[kind + '_date_signal'] += 1
            if any(token in blob.casefold() for token in b._ADMIN_TOKENS):
                out[kind + '_known_header_signal'] += 1
        if role != 'applicant':
            continue
        bands = applicant_fields(bbox)
        if kind == 'review_other':
            # Fixed field names, never text or hashes of individual rows.
            # Adjacent rows are physical candidates only. A compatible
            # empty field does not itself prove a shared logical record.
            occupied = {field for field,value in bands.items() if value}
            for field in occupied:
                out['residual_band_' + field] += 1
            neighbors = []
            for other in (index-1, index+1):
                if not 0 <= other < len(rows):
                    continue
                other_cells, other_box = rows[other]
                if cell_shape('brindisi', role, other_cells) != 'review_column_bands':
                    continue
                # Same horizontal footprint, no overlapping rows, bounded gap.
                if (abs(bbox[0]-other_box[0]) > 2 or abs(bbox[2]-other_box[2]) > 2
                        or not (0 <= max(bbox[1],other_box[1])-min(bbox[3],other_box[3]) <= 2)):
                    continue
                other_bands = applicant_fields(other_box)
                if not b._IDENTIFIER_LIKE.search(other_bands['identifier']):
                    continue
                neighbors.append(other_bands)
            out['residual_neighbor_count_' + ('multiple' if len(neighbors)>1 else str(len(neighbors)))] += 1
            if len(neighbors) == 1:
                donor = neighbors[0]
                conflicts = {field for field in occupied if donor[field]
                             and donor[field].casefold() != bands[field].casefold()}
                for field in conflicts:
                    out['residual_neighbor_conflict_' + field] += 1
                if occupied and not conflicts:
                    out['residual_neighbor_compatible_fields'] += 1
                if conflicts == {'name'}:
                    out['residual_neighbor_name_fragment_only'] += 1
        has_identity = bool(b._IDENTIFIER_LIKE.search(bands['identifier']))
        candidate = has_identity and bool(bands['name']) and bool(bands['office'])
        if candidate:
            out['band_candidates'] += 1
            if kind != 'review_column_bands':
                out['band_candidates_outside_prior_class'] += 1
            if bands['secondary_office']:
                out['band_candidates_secondary_office'] += 1
            if date_pattern.search(bands['application']):
                out['band_candidates_date_signal'] += 1
        elif kind == 'review_column_bands':
            out['prior_class_without_complete_bands'] += 1
    return dict(out)


def independent_pdf_page_summary(raw, page_count):
    """Second extraction using the installed Poppler reader, counts only."""
    import subprocess
    result = subprocess.run(
        ['pdftotext', '-layout', '-enc', 'UTF-8', '-', '-'],
        input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=30, check=True)
    pages = result.stdout.decode('utf-8', errors='strict').split('\f')
    if pages and not pages[-1].strip():
        pages.pop()
    return dict(pages=len(pages), page_count_matches=len(pages) == page_count,
                words_per_page=[len(page.split()) for page in pages],
                textless_pages=sum(not page.strip() for page in pages))


def layout(source, raw):
    """Non-distributable page and table counts for a changed PDF template."""
    import io
    import pdfplumber
    from white_list_archive.parsers.multi_prefecture_tables import _clean
    import seven_readers
    if seven_readers.matches(source):
        return seven_readers.measure(source, raw)
    if source.get('authority_key') in ('bergamo', 'padova'):
        from paired_pdf_review import measure
        return measure(source, raw)
    if source.get('source_key') == 'brescia-listed':
        return listed_grid(source,raw)
    if not raw.startswith(b'%PDF-'):
        return None
    columns, groups, rows = Counter(), Counter(), []
    page_evidence = []
    brindisi = source['authority_key'] == 'brindisi'
    from reviewed_pdf_profiles import PINS, known_profile, require_binding
    import hashlib
    series = source['source_key']
    new_version = series in PINS and not known_profile(source)
    if new_version:
        # Diagnostic only, after verified archive readback. Do not copy any
        # reviewed page exceptions or logical row decisions from the old pin.
        owner, population = series.split('-')
        role = 'applicant' if population == 'applicants' else 'listed'
        if (source['authority_key'] != owner or source['register_key'] != owner+'-ordinary'
                or source['population_scope'] != role or source['parser'] != series.replace('-','_')
                or source.get('approval_mode','raw_sha256') != 'raw_sha256'
                or source.get('resources') or hashlib.sha256(raw).hexdigest() != source['sha256']):
            raise ValueError('Unverified diagnostic original')
    elif brindisi:
        require_binding(source, raw)
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 150:
            raise ValueError('Review page count')
        for page in pdf.pages:
            count = 0
            evidence_rows = []
            for table in page.find_tables():
                extracted = table.extract() or []
                if brindisi and len(extracted) != len(table.rows):
                    raise ValueError('Grid geometry mismatch')
                for i, raw_row in enumerate(extracted):
                    cells = [_clean(cell) for cell in raw_row]
                    columns[len(cells)] += 1
                    groups[cell_shape(source['authority_key'],source['population_scope'],cells)] += 1
                    if brindisi:
                        evidence_rows.append((cells, table.rows[i].bbox))
                    count += 1
            if brindisi:
                page_evidence.append(brindisi_page_evidence(page, evidence_rows, source['population_scope']))
            rows.append(count)
            page.close()
    if sum(columns.values()) != sum(rows) or sum(groups.values()) != sum(rows):
        raise ValueError('Incomplete table accounting')
    result = dict(pages=len(rows), grid_rows=sum(rows), rows_per_page=rows,
                  rows_by_columns=dict(columns), structure=dict(groups), qualified=False)
    if new_version:
        result['state'] = 'unreviewed_pdf_version'
        result['independent_extraction'] = independent_pdf_page_summary(raw, len(rows))
        result['diagnostic_sha256'] = digest(dict(
            source_sha256=source['sha256'], reference_date=source['reference_date'],
            role=source['population_scope'],
            measurement_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            counts=result))
    if brindisi:
        # Bind the second view to the exact original, date, role and measuring code.
        result['residual_page_evidence'] = page_evidence
        result['measurement_code_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        result['residual_profile_sha256'] = digest(dict(
            source_sha256=source['sha256'], reference_date=source['reference_date'],
            role=source['population_scope'], measurement_code_sha256=result['measurement_code_sha256'],
            pages=page_evidence))
    return result


def compare(robot, snapshot, store, national, selector, revision, out):
    import coverage_census
    import refresh_queue
    key = robot['authority_key']
    pair = [s for s in national['sources'] if s['authority_key'] == key]
    pins = {row['source_key']:row for row in robot['capture_bindings']}
    if (len(pair) != 2 or set(pins) != {s['source_key'] for s in pair}
            or not snapshot.get('population_mapping_reviewed')):
        raise ValueError('No closed acquisition pair')
    selected = {s['sha256'] for s in national['sources']}
    selected.update(r['sha256'] for s in national['sources'] for r in s.get('resources', {}).values())
    out['step'] = 'documentary_role'
    proof, evidence = refresh_queue._linked_pair(pair, robot, snapshot, store, selected, coverage_census.classify)
    if evidence['state'] != 'review_replacement_pair' or not proof:
        raise ValueError('No documentary proof')
    from edition_pipeline import observation_checks, OBSERVATION_BASIS
    resolved = observation_checks(pair, evidence, snapshot)
    sources, changes, versions, profiles = [], {}, {}, {}
    out['profiles'], out['checks'] = profiles, {}
    for previous in pair:
        series, role = previous['source_key'], previous['population_scope']
        pin = pins[series]
        checks = resolved[role]
        day = checks['candidate_date']
        out['step'] = 'dates_' + role
        if (not day or date.fromisoformat(day) <= date.fromisoformat(previous['reference_date'])
                or date.fromisoformat(day) > date.fromisoformat(snapshot['checked_at'][:10])
                or evidence['originals'][role] != pin['sha256'] or pin['replaces_sha256'] != previous['sha256']
                or checks['date_signal'] not in {'label_only', 'concordant', 'margin_only', 'observation'}
                or checks['comparison'] != 'different_tokens'):
            raise ValueError('Unverified change')
        out['step'] = 'receipt_' + role
        item = dict(previous, reference_date=day, last_source_update=day,
                    resource_url=pin['url'], sha256=pin['sha256'],
                    last_source_update_basis=('Explicit date in the margin of the reviewed attachment.'
                    if checks['date_signal'] == 'margin_only' else
                    'Explicit date on the reviewed official attachment label.'),
                    notes='Archive comparison. Keep the two source populations and all source exceptions separate.')
        if checks['date_signal'] == 'observation':
            item.update(last_source_update=None, last_source_update_basis=OBSERVATION_BASIS)
        entry = _indexed_capture(snapshot, series, item, day)
        manifest, _, raw = _verified_capture(store, dict(url=pin['url'], state=entry))
        if (manifest['http_status'] != 200 or len(raw) != pin['byte_size']
                or manifest['source_key'] != series or (key == 'brescia' and checks['date_signal'] == 'margin_only')):
            raise ValueError('Unverified receipt or date label')
        out['step'] = 'parser_' + role
        try:
            profiles[series], changes[series], versions[series] = profile(item, raw)
            sources.append(item)
        except Exception as exc:
            from reviewed_pdf_profiles import ReviewHold
            out['checks'][role] = safe_reason(exc)
            if isinstance(exc, ReviewHold):
                out.setdefault('residuals',{})[role] = exc.counts
                if exc.partial and len({s['register_key'] for s in pair}) == 1:
                    from edition_pipeline import edition_key
                    version = edition_key(key, item['register_key'], evidence['originals'])
                    out.setdefault('partial_reconciliation', {})[role] = dict(exc.partial, version=version)
                if exc.reconciled:
                    out.setdefault('reconciled_administrative',{})[role] = exc.reconciled
            try:
                observation = layout(item,raw)
                if observation is not None:
                    out.setdefault('layout',{})[role] = observation
                    if key == 'lucca' and observation.get('state') == 'unreviewed_pdf_version':
                        from paired_pdf_review import LUCCA, lucca_rows
                        if item['sha256'] == LUCCA[series][2]:
                            try:
                                trial = json.loads(Path('data/publication/archive_trials/lucca-2026-12-15-baseline-fffb4094.json').read_bytes())
                                old, = [s for s in trial['config']['sources'] if s['source_key'] == series]
                                prior = frozen_state(trial['robot_revision'])['robots'][key]
                                entry = _indexed_capture(prior, series, old, old['reference_date'])
                                manifest, _, old_raw = _verified_capture(store, dict(url=old['resource_url'], state=entry))
                                if manifest['http_status'] != 200:
                                    raise ValueError('Missing earlier receipt')
                                out.setdefault('version_comparison', {})[role] = lucca_rows(item, raw, old, old_raw)
                            except Exception:
                                out.setdefault('version_comparison', {})[role] = dict(comparisons_unavailable=1)
                    if (series == 'brindisi-applicants' and day == '2026-12-18'
                            and observation.get('state') == 'unreviewed_pdf_version'):
                        # Separate evidence only. Keep the existing hold, regardless of the comparison.
                        try:
                            from brindisi_version_comparison import compare_applicants
                            out['version_comparison'] = compare_applicants(
                                item, raw, store, frozen_state, _indexed_capture, _verified_capture, digest)
                        except Exception:
                            out['version_comparison'] = {'comparisons_unavailable': 1}
            except Exception:
                out.setdefault('layout',{})[role] = dict(qualified=False, state='review_document_layout')
    if out['checks']:
        out['step'] = 'review_layout'
        raise ValueError('review_required')
    out['step'] = 'assemble'
    req = draft(national, selector, revision, sources, changes, versions)
    from reviewed_pdf_profiles import known_profile
    # An unreviewed workbook measurement cannot authorise the production reader.
    if key == 'brescia' or any(known_profile(s) for s in sources):
        out['requires_production_reader_review'] = True
    out.update(step='review_private_draft', changes=changes, versions=versions,
               trial=req['trial'], draft_sha256=digest(req))


def safe_reason(exc):
    # Static categories only. Messages from the readers can include source cells.
    text = str(exc)
    for token in ('unreviewed PDF version', 'unreviewed date typography', 'invalid calendar date', 'ambiguous peer',
                  'reference date', 'required source date', 'section activity', 'worksheet', 'layout', 'header', 'date', 'status', 'section', 'incomplete',
                  'duplicate', 'company name', 'Unbound workbook', 'Record boundary'):
        if token in text:
            return token.lower().replace(' ', '_')
    return 'review_required'


def main():
    if (os.getenv('GITHUB_REF') != 'refs/heads/main'
            or os.getenv('GITHUB_JOB') != 'successors'
            or os.getenv('GITHUB_EVENT_NAME') not in ('push', 'workflow_run')):
        raise SystemExit('Protected worker only')
    logging.disable(logging.CRITICAL)
    result = dict(scope='reviewed_successors', sources=[], distribution=False)
    try:
        with open(os.devnull, 'w') as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = os.environ['ROBOT_STATE_REVISION']
            state = frozen_state(revision)
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            national = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())
            selector = json.loads(Path('data/publication/public_snapshot.json').read_bytes())
            catalog = capture_bindings.enrol(json.loads(Path('data/source_registry/prefecture_robots.json').read_bytes()))
            result.update(revision=revision, selector=selector['release_tag'])
            for robot in catalog['robots']:
                if not any('replaces_sha256' in p for p in robot.get('capture_bindings', [])):
                    continue
                key = robot['authority_key']
                if any(set(s['sha256'] for s in json.loads(p.read_bytes())['config']['sources'])
                       == {pin['sha256'] for pin in robot['capture_bindings']}
                       for p in Path('data/publication/archive_trials').glob(key + '-*.json')):
                    result['sources'].append(dict(authority=key, step='resume_tracked_review'))
                    continue
                out = dict(authority=key, step='check_receipts')
                result['sources'].append(out)
                try:
                    compare(robot, state['robots'][key], store, national, selector, revision, out)
                except Exception as exc:
                    out['hold'] = safe_reason(exc)
    except Exception:
        raise SystemExit('Private successor inputs unavailable') from None
    print(json.dumps(result, sort_keys=True))
    # A recorded hold is a completed review. Other scopes can advance.
    if any('hold' in item for item in result['sources']):
        print('::warning::Review required for one or more successor pairs. Inspect the aggregate step and checks.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
