"""Read-only comparison of the exact Lecco December pair with the selected September originals."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import date
from hashlib import sha256
from io import BytesIO, StringIO
import json
import logging
import re
from urllib.parse import urldefrag, urljoin

import pdfplumber
import pypdfium2
from lxml import html
from white_list_archive.acquisition.dec03_landing_review import _Anchors
from white_list_archive.acquisition.first_edition import _PDFIUM
from white_list_archive.parsers import lecco_rect_tables as legacy
from white_list_archive.storage.capture_catalogue import CaptureCatalogue
from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
from successor_review import _visible_hub_node, _verona_labelled_margin_dates

# Exact 28 December robot-state 82bd96a6e05a731057e0704d8095c5672abf5c04.
HOST = 'https://prefettura.interno.gov.it'
SOURCE = 'lecco-robot-discovery'
# The same robot-state document_observations binds both newly discovered
# attachments to the role-specific page, not the generic White List hub.
LANDING = (HOST + '/it/prefetture/lecco/white-list-elenco-imprese-iscritte', '109715cf-c77a-4105-aa20-37578e8e05e6',
           '544cc20093c7649a6b61ad833962f5ad675ac1cb4514cf26167bd5c262f4d0ba', 81546,
           '2026-12-28T13:32:40.667051+00:00', 'text/html', SOURCE)
PAIR = {
    'listed': (HOST + '/sites/default/files/56/2026-12/all_a-attivita-elenco-ditte-non-soggette-a-tentativo-infiltr_mafiosa_8.pdf',
               '19c8f520-9df0-4316-9890-6f21fc244c25', '678bb7c57262274d754eef81ff2800bbc5fed6363623c6814764de5522659293',
               561232, '2026-12-28T13:32:53.167220+00:00', 'application/pdf', SOURCE),
    'applicant': (HOST + '/sites/default/files/56/2026-12/all_b-attivita-elenco-ditte-richiedenti-iscrizione_7.pdf',
                  '06d434fd-5810-4104-986a-6be4462d766f', 'ad3b50191c1d08d6f59a3843dd7f68f426ea927c0324f8e6cf151aa8bef0d39e',
                  230812, '2026-12-28T13:32:50.724947+00:00', 'application/pdf', SOURCE),
}
PREVIOUS = {
    'listed': (HOST + '/sites/default/files/56/2026-09/all_a-attivita-elenco-ditte-non-soggette-a-tentativo-infiltr_mafiosa_2.pdf',
               'ac390a58-c0fb-4fe7-83d5-8bfe7cf24516', legacy._LISTED_SHA256,
               legacy._LISTED_BYTES, '2026-12-28T13:32:45.360640+00:00', 'application/pdf', legacy._LISTED_SOURCE_KEY),
    'applicant': (HOST + '/sites/default/files/56/2026-09/all_b-attivita-elenco-ditte-richiedenti-iscrizione_2.pdf',
                  '7a9b8a59-9854-43cf-a20c-1e0a3f353037', legacy._APPLICANT_SHA256,
                  legacy._APPLICANT_BYTES, '2026-12-28T13:32:42.874125+00:00', 'application/pdf', legacy._APPLICANT_SOURCE_KEY),
}
BASE = {'listed': legacy._LISTED_RECORDS, 'applicant': legacy._APPLICANT_RECORDS}
OBSERVED = date(2026, 12, 28)


def require(ok):
    if not ok:
        raise ValueError('Lecco current pair unverified')


def norm(value):
    return ' '.join((value or '').split())


def checked(raw, pin):
    require(type(raw) is bytes and 0 < len(raw) == pin[3] <= 1_000_000 and sha256(raw).hexdigest() == pin[2])
    return raw


def load(store, pin):
    url, cid, digest, size, captured, mime, source = pin
    manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=source, capture_id=cid)
    require(manifest['resource_url'] == manifest['resolved_url'] == url
            and manifest['sha256'] == digest and manifest['byte_size'] == size
            and manifest['captured_at'] == captured and manifest['http_status'] == 200
            and manifest['content_type'].split(';')[0].strip().lower() == mime
            and manifest.get('reference_date') is None)
    return checked(store.read_verified(manifest), pin), receipt['catalogue_record_sha256']


# Reviewed historical official labels: All.A / All.B aggiornato al DD.MM.YYYY.
# Require the complete visible label, not a filename, protocol or a bare date.
_LABEL = re.compile(r'all\s*\.?\s*([ab])\s+aggiornat[oa]\s+al\s+(\d{1,2})[./](\d{1,2})[./](20\d{2})\.?')


def label_clue(label):
    m = _LABEL.fullmatch(norm(label).casefold())
    if not m:
        return None
    try:
        day = date(int(m[4]), int(m[3]), int(m[2]))
    except ValueError:
        return None
    if not date(2026, 9, 14) < day <= OBSERVED:
        return None
    return ('listed' if m[1] == 'a' else 'applicant', day.isoformat())


def role_links(raw):
    targets = [pin[0] for pin in PAIR.values()]
    require(0 < len(raw) <= 150_000)
    reader = _Anchors(LANDING[0], targets)
    reader.feed(raw.decode('utf-8', errors='strict'))
    reader.close()
    require(reader.current is None)
    root = html.fromstring(raw, parser=html.HTMLParser(encoding='utf-8', no_network=True,
                                                      collect_ids=False, recover=False))
    anchors = root.xpath('//a[@href]')
    require(not root.xpath('//base[@href]') and len(anchors) <= 10_000)
    result = {}
    for role, pin in PAIR.items():
        url = pin[0]
        label = reader.labels[url]
        nodes = [node for node in anchors if urljoin(LANDING[0], node.get('href')) == url]
        visible = [node for node in nodes if _visible_hub_node(node) and not any(
            isinstance(child.tag, str) and not _visible_hub_node(child) and child.text_content().strip()
            for child in node.iterdescendants())]
        a = label_clue(label[0]) if len(label) == 1 else None
        b = label_clue(' '.join(visible[0].itertext())) if len(nodes) == len(visible) == 1 else None
        match = bool(a is not None and a == b and a[0] == role)
        # Match the robot's discovery locator only for diagnosis: stripping
        # a fragment affects the hash target but cannot certify a visible link.
        # Do not relax the existing strict exact-link requirement.
        fragment_only = sum(urljoin(LANDING[0], node.get('href')) != url
                            and urldefrag(urljoin(LANDING[0], node.get('href')))[0] == url
                            for node in anchors)
        result[role] = dict(primary_exact=len(label), independent_exact=len(nodes),
                            independent_fragment_only=fragment_only,
                            independent_visible=len(visible), annex_date_agrees=match,
                            landing_label_date=a[1] if match else None)
    return result


def geometry(white, spec, centre):
    lo, hi, wlo, whi = spec
    candidates = [b for b in white if lo <= b['x0'] <= hi and wlo <= b['width'] <= whi
                  and b['top'] - .01 <= centre <= b['bottom'] + .01]
    if not candidates:
        return None
    # The previously reviewed source family uses the whole enclosing white
    # rectangle rather than the smaller text-line boxes; tied outer boxes hold.
    candidates.sort(key=lambda b: (b['height'], b['width']), reverse=True)
    best = candidates[0]
    ties = [b for b in candidates if (b['height'], b['width']) == (best['height'], best['width'])]
    bounds = {(b['x0'], b['top'], b['x1'], b['bottom']) for b in ties}
    return best if len(bounds) == 1 else None


def compare_rows(left, right):
    # Full-row multiset only; repeated events remain distinct. No individual row,
    # identity key, per-row hash, or absence-based administrative event is printed.
    shared = sum((left & right).values())
    return dict(shared_exact_rows=shared, prior_unmatched=sum(left.values())-shared,
                successor_unmatched=sum(right.values())-shared)


def row_shape_flags(row, role):
    """Historical field-shape clues only, not current administrative statuses."""
    def valid_day(value):
        try:
            legacy._strict_date(value, source_key='diagnostic', locator='diagnostic')
            return True
        except RuntimeError:
            return False
    outcome = row[-1]
    if role == 'listed':
        category = ('blank' if not outcome else 'renewal_wording' if outcome == 'Aggiornamento in corso'
                    else 'collaborative_wording' if outcome == 'Iscritta con Misura Collaborativa Ex Art. 94 Bis D.Lgs. 159/2011 per mesi 12'
                    else 'other')
    else:
        category = ('pending_wording' if outcome.casefold() == 'in istruttoria'
                    else 'denial_wording' if outcome.casefold().startswith('diniego di iscrizione') else 'other')
    return dict(strict_identifier_shape=bool(legacy._strict_identifier(row[3])),
                primary_valid_calendar=valid_day(row[5]),
                expiry_valid_calendar=role == 'listed' and valid_day(row[6]),
                activity_shape=bool(legacy._SECTION.findall(row[4])) and not norm(legacy._SECTION.sub(' ',row[4])),
                outcome_shape=category)


def profile(raw, role):
    require(role in BASE and raw.startswith(b'%PDF-'))
    specs = legacy._LISTED_SPECS if role == 'listed' else legacy._APPLICANT_SPECS
    counters, rows = Counter(), Counter()
    dates_left, dates_right = set(), set()
    with _PDFIUM, pdfplumber.open(BytesIO(raw)) as pdf, closing(pypdfium2.PdfDocument(raw)) as doc:
        require(0 < len(pdf.pages) == len(doc) <= 64)
        counters['pages'] = len(pdf.pages)
        for page_no, page in enumerate(pdf.pages):
            with closing(doc[page_no]) as rendered, closing(rendered.get_textpage()) as txt:
                width,height = rendered.get_size()
                require(page.rotation == rendered.get_rotation() == 0 and tuple(page.bbox) == (0,0,page.width,page.height)
                        and 0 < width <= 3000 and 0 < height <= 3000 and abs(width-page.width) <= .25
                        and abs(height-page.height) <= .25 and 0 <= txt.count_chars() <= 250_000)
                white = [b for b in page.rects if legacy._is_white_rect(b)]
                require(len(white) <= 10_000)
                counters['white_rectangles'] += len(white)
                def primary(b):
                    return norm(page.crop((b['x0'],b['top'],b['x1'],b['bottom'])).extract_text())
                def independent(b):
                    return norm(txt.get_text_bounded(b['x0'],height-b['bottom'],b['x1'],height-b['top'],errors='strict'))
                if page_no in (0,len(pdf.pages)-1):
                    for top,bottom in ((0,height/4),(height*.8,height)):
                        dates_left.update(_verona_labelled_margin_dates(page.crop((0,top,page.width,bottom)).extract_text() or ''))
                        dates_right.update(_verona_labelled_margin_dates(txt.get_text_bounded(0,height-bottom,width,height-top,errors='strict')))
                anchors = set()
                for b in white:
                    if role == 'listed':
                        eligible = 378.8 <= b['x0'] <= 379.2 and 55 <= b['width'] <= 56
                    else:
                        eligible = 442.5 <= b['x0'] <= 443.5 and 52.6 <= b['width'] <= 53.2 and b['height'] > 20
                    if not eligible:
                        continue
                    a, c = primary(b), independent(b)
                    valid_a, valid_c = bool(legacy._DATE.fullmatch(a)), bool(legacy._DATE.fullmatch(c))
                    if not valid_a and not valid_c:
                        continue
                    top,bottom = b['top'],b['bottom']
                    bounds = (b['x0'],top,b['x1'],bottom)
                    if bounds in anchors:
                        counters['duplicate_anchor_rectangles'] += 1
                        continue
                    anchors.add(bounds)
                    counters['date_anchor_candidates'] += 1
                    if not (valid_a and valid_c and a == c):
                        counters['date_anchor_disagreements'] += 1
                        continue
                    cells = [geometry(white, spec, (top+bottom)/2) for spec in specs]
                    if any(cell is None for cell in cells):
                        counters['geometry_held'] += 1
                        continue
                    x,y = tuple(primary(cell) for cell in cells),tuple(independent(cell) for cell in cells)
                    if x != y or x[5] != a or not x[0]:
                        counters['full_cell_held'] += 1
                        continue
                    counters['full_cell_agreement'] += 1
                    rows[x] += 1
                    flags = row_shape_flags(x,role)
                    counters['strict_identifier_shapes'] += flags['strict_identifier_shape']
                    counters['primary_valid_calendar_rows'] += flags['primary_valid_calendar']
                    counters['expiry_valid_calendar_rows'] += flags['expiry_valid_calendar']
                    counters['activity_shape_rows'] += flags['activity_shape']
                    counters['outcome_shape_'+flags['outcome_shape']] += 1
                page.close()
    counters['distinct_agreed_row_values'] = len(rows)
    return dict(counts=dict(counters), agreed_margin_dates=sorted(dates_left & dates_right),
                margin_date_disagreement=dates_left != dates_right), rows


def run(loader, progress):
    progress['stage'] = 'landing'
    raw, receipt = loader(LANDING)
    checked(raw, LANDING)
    progress['stage'] = 'visible_links'
    links = role_links(raw)
    progress['links'] = links
    # Exact visible attachment links suffice to allow source-only diagnostics;
    # an unrecognised label does not silently become a role/date confirmation.
    require(all(x['primary_exact'] == x['independent_exact'] == x['independent_visible'] == 1 for x in links.values()))
    originals = {}
    for role in PAIR:
        originals[role] = {}
        for version,pin in (('previous',PREVIOUS[role]),('current',PAIR[role])):
            progress['stage'] = role + '_' + version + '_archive'
            raw, proof = loader(pin)
            originals[role][version] = (checked(raw,pin), proof)
    result = dict(authority='lecco', diagnostic_only=True, publication_approved=False, edition_approved=False,
                  publications=0, landing_receipt=receipt, links=links, roles={})
    for role, tupled in originals.items():
        findings, private = {}, {}
        for version,(raw,proof) in tupled.items():
            progress['stage'] = role + '_' + version + '_profile'
            findings[version],private[version] = profile(raw,role)
            findings[version]['catalogue_receipt'] = proof
        findings['comparison'] = compare_rows(private['previous'],private['current'])
        findings['previous_selected_count'] = BASE[role]
        findings['previous_anchor_denominator_matches'] = findings['previous']['counts'].get('date_anchor_candidates',0) == BASE[role]
        result['roles'][role] = findings
    return result


def main():
    logging.disable(logging.CRITICAL)
    progress = {'stage':'store_setup'}
    try:
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg),cfg)
            result = run(lambda pin: load(store,pin), progress)
    except Exception:
        print(json.dumps(dict(authority='lecco',status='blocked',diagnostic_only=True,publications=0,**progress)))
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
