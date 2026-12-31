"""Bound archive-only Vibo pair with a separate comprehensive cross-check.

This worker retains no names, identifiers, addresses, record-level statuses or
raw text in its summary. The six pins identify bytes, not a population binding
or a published edition. The combined document is never added to pair totals.
"""
from collections import Counter
from contextlib import closing
from datetime import date
from hashlib import sha256
from io import BytesIO
import re
from urllib.parse import urljoin, urlsplit

from white_list_archive.acquisition import rotating_coverage as rotation

HOST = 'https://prefettura.interno.gov.it'
KEY = 'vibo-valentia'
CHECKED = '2026-12-22T11:56:07.235154+00:00'
# robot-report-7, 51048900080, artifact 17543873006; archive metadata
# verified against the successful sweep, not an edition or administrative date.
PINS = {
    'listed': (
        ('/it/prefetture/vibo-valentia/consultazione-iscrizione-sezione-white-list',
         '6ee1fb45aeb03b057b5175e823cf2e278d32b834c3672d3aae71aac142c28b5c', 90788),
        ('/sites/default/files/17/2026-12/aziende_iscritte_2026-12-14.pdf',
         'c67974a32b01912eec72d13b76e0cfa50f51ea6b9476848b91d105611f4017fc', 72166)),
    'applicant': (
        ('/it/prefetture/vibo-valentia/elenco-aziende-richiedenti-liscrizione-white-list',
         '44c9a11b903c846714b1368e932ed3586fc300df77ad71003e90a5695f2b34b0', 79758),
        ('/sites/default/files/17/2026-12/aziende_che_hanno_fatto_richiesta_di_iscrizione_2026-12-14.pdf',
         'b394df6b6bb28e6268cfa5678741605e3189b9b04010b1a9884fc2debfdb8361', 107617)),
    'combined_check_only': (
        ('/it/prefetture/vibo-valentia/stampa-generica-white-list',
         '2754809d2ab552456134b4e2166cc14fbcbe29dc5e45da95f4a357cad9afc5f6', 80034),
        ('/sites/default/files/17/2026-12/stampa_generica_2026-12-14.pdf',
         '00fca6dfaa625166255f13981e316d4500a15f161552f01505075c3d271fd51f', 196082)),
}
ROLE = {
    'listed': re.compile(r'\baziende iscritte\b'),
    'applicant': re.compile(r'\b(?:aziende che hanno fatto richiesta di iscrizione|aziende richiedenti (?:l[’\x27]\s*)?iscrizione)\b'),
    'combined_check_only': re.compile(r'\bstampa generica\b|\belenco onnicomprensivo\b'),
}
# The official listed hub has a generic heading, but the introduction names
# its population and the unqualified PDF is distinct from the ten sector views.
# Only this precise authority/page/target is eligible for the extra role cue.
LISTED_H1 = 'consultazione iscrizione per sezione - white list'
LISTED_INTRO = 'in questa pagina sono allegati gli elenchi delle aziende iscritte alle white list ordinati per sezione di appartenenza.'
GENERAL_LISTED_FILE = re.compile(r'^/sites/default/files/17/20\d{2}-\d{2}/aziende_iscritte_20\d{2}-\d{2}-\d{2}[.]pdf$')
UPDATE = re.compile(r'\b(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:))\s*(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b')


def normal(value):
    return ' '.join((value or '').casefold().split())


def role_hints(value):
    value = normal(value)
    # Reject filenames, role guesses from URL substrings and sector-specific views.
    if re.search(r'\.(?:pdf|xlsx?|docx?|ods)\s*$', value) or re.search(r'\bnella sezione\b', value):
        return set()
    return {role for role, pattern in ROLE.items() if pattern.search(value)}


def visible(node):
    for element in [node, *node.iterancestors()]:
        if not isinstance(element.tag, str):
            return False
        a = element.attrib
        if (element.tag.casefold() in {'script', 'style', 'template', 'noscript'}
                or element.tag.casefold() in {'details', 'dialog'} and 'open' not in a
                or any(k in a for k in ('hidden', 'inert'))
                or a.get('aria-hidden', 'false').strip().casefold() != 'false'):
            return False
        classes = set(a.get('class', '').casefold().split())
        if (classes & {'hidden', 'd-none', 'visually-hidden', 'sr-only', 'hide', 'is-hidden', 'element-invisible'}
                or 'collapse' in classes and 'show' not in classes
                or any(re.fullmatch(r'd-(?:[a-z]+-)?none|(?:hidden|hide)-(?:xs|sm|md|lg|xl|mobile|desktop)', c) for c in classes)):
            return False
        style = re.sub(r'\s+|/\*.*?\*/', '', a.get('style', '').casefold())
        if re.search(r'(?:^|;)(?:display:none|visibility:(?:hidden|collapse)|opacity:(?:0(?:\.0+)?|\.0+))(?:!important)?(?:;|$)', style):
            return False
    return True


def landing_clues(raw, page, target, role):
    from lxml import html
    if not 0 < len(raw) <= rotation.MAX_HTML:
        raise ValueError('HTML bounds')
    root = html.fromstring(raw.decode('utf-8', errors='strict'), parser=html.HTMLParser(no_network=True))
    nodes = root.xpath('//a[@href]')
    if len(nodes) > 10_000:
        raise ValueError('Anchor bounds')
    headings = [normal(' '.join(t.itertext())) for t in root.xpath('//h1') if visible(t)]
    matches = [a for a in nodes if urljoin(page, a.get('href')) == target]
    labels = [role_hints(' '.join(a.itertext())) for a in matches if visible(a)]
    heading_ok = len(headings) == 1 and role_hints(headings[0]) == {role}
    # Distinct exact file and explicit human-readable link or unique visible
    # role heading; a filename alone without role context is insufficient.
    conflicting = any(x - {role} for x in labels) or any(role_hints(v) - {role} for v in headings)
    listed_page, listed_original = PINS['listed']
    scoped_listed = (role == 'listed' and page == HOST+listed_page[0]
                     and target == HOST+listed_original[0])
    paragraph = [normal(' '.join(t.itertext())) for t in root.xpath('//p') if visible(t)]
    # The visible text and exact filename link must independently match.
    # A generic page, hidden cue, arbitrary file, or alternate edition fails.
    intro_ok = (scoped_listed and headings == [LISTED_H1]
                and paragraph.count(LISTED_INTRO) == 1
                and not any(role_hints(v) - {'listed'} for v in paragraph)
                and len(matches) == len(labels) == 1
                and normal(' '.join(matches[0].itertext())) ==
                    listed_original[0].rsplit('/', 1)[-1])
    duplicate_roles = 0
    for a in nodes:
        if not visible(a) or urljoin(page, a.get('href')) == target:
            continue
        u = urljoin(page, a.get('href'))
        other_general_listed = (scoped_listed and u.startswith(HOST+'/')
                                and GENERAL_LISTED_FILE.fullmatch(urlsplit(u).path))
        if (other_general_listed or
                u.startswith(HOST + '/sites/default/files/') and u.casefold().endswith('.pdf')
                and role_hints(' '.join(a.itertext())) == {role}):
            duplicate_roles += 1
    context = len(labels) == 1 and labels[0] == {role} or heading_ok or intro_ok
    return dict(exact_links=len(matches), visible_links=len(labels), role_heading=heading_ok,
                explicit_role_label=len(labels) == 1 and labels[0] == {role}, conflicting_role=conflicting,
                competing_role_links=duplicate_roles, listed_introduction=bool(intro_ok),
                role_association=len(matches) == len(labels) == 1 and context and not conflicting and not duplicate_roles)


def update_dates(text):
    dates = set()
    for m in UPDATE.finditer(normal(text)):
        try:
            dates.add(date(int(m[3]), int(m[2]), int(m[1])).isoformat())
        except ValueError:
            return None
    return dates


def _applicant_cells(page, rendered, textpage, table, extracted, *, width_cols=9, literals=None):
    """Private, positional second read. Refuse ambiguous page coordinates."""
    width, height = rendered.get_size()
    if (page.rotation or rendered.get_rotation()
            or tuple(page.bbox) != (0, 0, page.width, page.height)
            or abs(width - page.width) > .25 or abs(height - page.height) > .25):
        raise ValueError('Unverified geometry')
    pairs = []
    for grid, row in zip(table.rows, extracted, strict=True):
        if len(grid.cells) != width_cols or len(row) != width_cols:
            raise ValueError('Unverified columns')
        other = []
        for col, box in enumerate(grid.cells):
            if box is None:
                # A merged cell cannot match even an empty value. Quarantine
                # only this row and keep the other identifier occurrences.
                other.append(None)
                continue
            x0, top, x1, bottom = box
            if not (0 <= x0 < x1 <= width and 0 <= top < bottom <= height):
                raise ValueError('Invalid cell')
            value = textpage.get_text_bounded(x0, height - bottom, x1, height - top, errors='strict')
            if len(value) > 10_000:
                raise ValueError('Cell bounds')
            if literals is not None and col == 3 and row[col] and len(normal(row[col])) == 16:
                literals.setdefault(normal(row[col]), []).append((row[col], value))
            other.append(normal(value))
        pairs.append((list(map(normal, row)), other))
    return pairs


def _applicant_review(pages, expected, cutoff, *, fiscal=None):
    """Never infer identity or status; withhold conflicts and repeated codes."""
    rows = []
    for page in pages:
        if not page or page[0] != (expected, expected):
            return {'header_verified': False}
        rows.extend(page[1:])
    codes = [Counter(''.join((pair[i][3] or '').split()) for pair in rows) for i in (0, 1)]
    blank = exact = 0
    keys = set()
    for primary, other in rows:
        if primary != other:
            continue
        if not any(primary):
            blank += 1
            continue
        if not (primary[0] and primary[3] and primary[6]):
            continue
        exact += 1
        code, stamp = primary[3], primary[5]
        if (not re.fullmatch(r'[0-9]{11}|[0-9a-z]{16}', code)
                or any(c[code] != 1 for c in codes)):
            continue
        match = re.fullmatch(r'(\d{1,2})[./-](\d{1,2})[./-](20\d{2})', stamp)
        if not match:
            continue
        try:
            day = date(int(match[3]), int(match[2]), int(match[1]))
        except ValueError:
            continue
        if date(2012, 1, 1) <= day <= cutoff:
            keys.add((''.join(primary[0].split()), code, day))
    if fiscal is not None:
        fiscal.extend((name, code) for name, code, _ in sorted(keys))
    result = dict(header_verified=True, exact_candidate_rows=exact, blank_agreement_rows=blank,
                  threshold_met=len(keys) >= 10)
    if result['threshold_met']:
        result.update(candidate_keys=len(keys), held_or_repeated_rows=len(rows)-blank-len(keys))
    return result


def _literal_day(stamp):
    match = re.fullmatch(r'(\d{1,2})[./-](\d{1,2})[./-](20\d{2})', stamp or '')
    if not match:
        return None
    try:
        return date(int(match[3]), int(match[2]), int(match[1]))
    except ValueError:
        return None


def _listed_review(pages, expected, cutoff, *, fiscal=None):
    """Count only independently concordant dated listing-source occurrences.

    This is neither a unique-enterprise census nor an active-status inference.
    A repeated identifier in either reader vetoes the entire key; missing or
    conflicting values are held. No raw fields or locators leave this function.
    """
    rows = []
    for page in pages:
        if not page or page[0] != (expected, expected):
            return {'header_verified': False}
        rows.extend(page[1:])
    if len(expected) != 11 or any(len(side) != 11 for pair in rows for side in pair):
        return {'header_verified': False}
    codes = [Counter(''.join((pair[i][3] or '').split()) for pair in rows)
             for i in (0, 1)]
    blank = exact = 0
    keys = set()
    for primary, other in rows:
        if primary != other:
            continue
        if not any(primary):
            blank += 1
            continue
        if not (primary[0] and primary[3] and primary[8]):
            continue
        exact += 1
        code, stamp = primary[3], primary[6]
        if (not re.fullmatch(r'[0-9]{11}|[0-9a-z]{16}', code)
                or any(c[code] != 1 for c in codes)):
            continue
        registered, expiry = _literal_day(stamp), _literal_day(primary[7])
        if (not registered or not date(2012, 1, 1) <= registered <= cutoff
                or primary[7] and (not expiry or expiry < registered)):
            continue
        keys.add((''.join(primary[0].split()), code, registered))
    held = len(rows)-blank-len(keys)
    if fiscal is not None:
        fiscal.extend((name, code) for name, code, _ in sorted(keys))
    result = dict(header_verified=True, exact_candidate_rows=exact,
                  blank_agreement_rows=blank, threshold_met=len(keys) >= 10)
    if result['threshold_met']:
        result.update(candidate_keys=len(keys), held_or_repeated_rows=held,
                      non_linkable_floor_met=held >= 10)
    return result


def document_profile(raw, role, *, fiscal=None, literals=None):
    """Two independent PDF text readers; no event dates or business values exported."""
    import pdfplumber
    import pypdfium2 as pdfium
    if not raw.startswith(b'%PDF-') or len(raw)>rotation.MAX_ATTACHMENT:
        raise ValueError('PDF bounds')
    counts = dict(pages=0, matching_role_pages=0, authority_pages=0, footer_date_agreement_pages=0,
                  table_pages=0, physical_rows=0, header_rows=0, candidate_rows=0, unresolved_rows=0)
    dates = set()
    applicant_pages = []
    listed_pages = []
    with pdfplumber.open(BytesIO(raw)) as doc:
        other = pdfium.PdfDocument(raw)
        try:
            if not 1 <= len(doc.pages) == len(other) <= 300:
                raise ValueError('Page bounds')
            for i, p in enumerate(doc.pages):
                if not 0 < p.width <= 5000 or not 0 < p.height <= 5000:
                    raise ValueError('Geometry bounds')
                page = other[i]
                try:
                    tp = page.get_textpage()
                    try:
                        if not 0 <= tp.count_chars() <= 250_000:
                            raise ValueError('PDF text bounds')
                        other_text = tp.get_text_bounded(errors='strict')
                    finally:
                        tp.close()
                finally:
                    page.close()
                counts['pages'] += 1
                heading = p.crop((0,0,p.width,p.height/4)).extract_text() or ''
                footer = p.crop((0,p.height*.80,p.width,p.height)).extract_text() or ''
                # Exact role phrase in primary heading and independent full-page reading.
                if role_hints(heading) == {role} and ROLE[role].search(normal(other_text)):
                    counts['matching_role_pages'] += 1
                if all('prefettura di vibo valentia' in normal(s) for s in (heading,other_text)):
                    counts['authority_pages'] += 1
                d, e = update_dates(footer),update_dates(other_text)
                if d and len(d)==1 and d==e:
                    dates.update(d); counts['footer_date_agreement_pages'] += 1
                # The combined source is a corroborating view, never a third population.
                if role == 'combined_check_only':
                    continue
                tables=p.find_tables()
                if len(tables)!=1:
                    counts['unresolved_rows'] += 1
                    continue
                counts['table_pages'] += 1
                table=tables[0].extract()
                if len(table) + counts['physical_rows'] > 20_000:
                    raise ValueError('Row bounds')
                if role == 'applicant' and applicant_pages is not None:
                    # An independent cell failure cannot erase the primary census.
                    try:
                        with closing(other[i]) as rendered, closing(rendered.get_textpage()) as textpage:
                            applicant_pages.append(_applicant_cells(p, rendered, textpage, tables[0], table, literals=literals))
                    except Exception:
                        applicant_pages = None
                if role == 'listed' and listed_pages is not None:
                    try:
                        with closing(other[i]) as rendered, closing(rendered.get_textpage()) as textpage:
                            listed_pages.append(_applicant_cells(p, rendered, textpage, tables[0], table, width_cols=11, literals=literals))
                    except Exception:
                        listed_pages = None
                expected=['ragione sociale','sede legale','sede secondaria','cfis-piva','sezione','data richiesta']+(['data iscrizione','data scadenza'] if role=='listed' else [])+['stato','nun trib','data provv']
                header_seen=False
                for row in table:
                    cells=[normal(c) for c in row]
                    counts['physical_rows']+=1
                    if cells==expected:
                        counts['header_rows']+=1;header_seen=True;continue
                    if (header_seen and len(cells)==len(expected) and cells[0] and cells[3]
                            and cells[expected.index('stato')]):
                        counts['candidate_rows']+=1
                    else:
                        counts['unresolved_rows']+=1
        finally:
            other.close()
    n=counts['pages']
    result=dict(counts, explicit_update_date_clue=next(iter(dates)) if len(dates)==1 and counts['footer_date_agreement_pages']==n else None,
                population_heading_agreement=counts['matching_role_pages']==counts['authority_pages']==n)
    if (role == 'applicant' and result['population_heading_agreement']
            and result['explicit_update_date_clue'] == '2026-12-14'
            and counts['header_rows'] == counts['table_pages'] == n
            and applicant_pages is not None and len(applicant_pages) == n):
        result['application_review'] = _applicant_review(applicant_pages, expected, date(2026, 12, 14), fiscal=fiscal)
    if (role == 'listed' and result['population_heading_agreement']
            and result['explicit_update_date_clue'] == '2026-12-14'
            and counts['header_rows'] == counts['table_pages'] == n
            and listed_pages is not None and len(listed_pages) == n):
        result['listing_review'] = _listed_review(listed_pages, expected, date(2026, 12, 14), fiscal=fiscal)
    result['physical_partition_reviewable']=(role != 'combined_check_only' and counts['table_pages']==n and counts['header_rows']==n and counts['unresolved_rows']==0 and counts['candidate_rows']>0 and counts['physical_rows']==counts['header_rows']+counts['candidate_rows'])
    return result


def inspect(report, store):
    """Existing protected reader validates six exact originals, no SQL or publication."""
    result={'authority':KEY,'state':'not_current','roles':{},'publication_approved':False,'distribution':False}
    proofs={}
    checked=report.get('checked_at')
    start=rotation.transform._capture_timestamp_utc(checked)
    pinned_start=rotation.transform._capture_timestamp_utc(CHECKED)
    if (report.get('authority_key') != KEY or start is None or start < pinned_start
            or report.get('last_successful_check_at') != checked or report.get('status') not in ('baseline','changed','unchanged')):
        return proofs,result
    result.update(state='incomplete_review', checked_at=checked, pin_checked_at=CHECKED)
    try:
        raws={}; identities=set(); capture_ids=set(); landing_matches={}
        for role,(landing,original) in PINS.items():
            for kind,(path,digest,size) in (('landing',landing),('candidate',original)):
                u=HOST+path
                item=rotation._entry(report,u,kind,start)
                expected_mime='text/html' if kind=='landing' else 'application/pdf'
                if kind=='landing':
                    # A later HTML wrapper can change while the originals remain
                    # identical. Rebind the exact current wrapper and reverify its
                    # visible link from scratch; never transfer an earlier approval.
                    current=report.get('resources',{}).get(u,{})
                    landing_matches[role]=(current.get('sha256'),current.get('byte_size'))==(digest,size)
                    if start>pinned_start:
                        digest,size=current.get('sha256'),current.get('byte_size')
                if (not item or report['resources'][u].get('resolved_url')!=u or item['state']['sha256']!=digest or item['state']['byte_size']!=size
                        or str(item['state']['content_type']).split(';')[0].strip().lower()!=expected_mime):
                    raise ValueError('Pinned current capture differs')
                raw,proof=rotation._verify(store,item)
                if len(raw)!=size or sha256(raw).hexdigest()!=digest or proof.get('sha256')!=digest or proof.get('byte_size')!=size:
                    raise ValueError('Archive identity differs')
                if digest in identities or proof.get('capture_id')!=item['state']['capture_id'] or proof['capture_id'] in capture_ids:
                    raise ValueError('Repeated original')
                identities.add(digest);capture_ids.add(proof['capture_id']);proofs[f'{role}_{kind}']=proof;raws[role,kind]=raw
        for role,(landing,original) in PINS.items():
            links = landing_clues(raws[role, 'landing'], HOST+landing[0], HOST+original[0], role)
            document = document_profile(raws[role, 'candidate'], role)
            if not links['role_association']:
                document.pop('application_review', None)
                document.pop('listing_review', None)
            result['roles'][role] = dict(pinned_landing_matches=landing_matches[role],
                                         landing_sha256=sha256(raws[role,'landing']).hexdigest(),
                                         landing_bytes=len(raws[role,'landing']),
                                         original_sha256=sha256(raws[role,'candidate']).hexdigest(),
                                         landing=links, document=document)
        pair=[result['roles'][role] for role in ('listed','applicant')]
        if all(x['landing']['role_association'] and x['document']['population_heading_agreement'] and x['document']['physical_partition_reviewable'] for x in pair):
            result['state']='paired_physical_review_only'
        clues=[x['document']['explicit_update_date_clue'] for x in pair]
        result['same_explicit_update_clue']=bool(clues[0] and clues[0]==clues[1])
    except Exception:
        pass
    return proofs,result
