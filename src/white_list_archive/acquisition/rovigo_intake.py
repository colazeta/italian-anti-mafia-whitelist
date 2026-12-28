"""Private structural cross-check of the reviewed DOC pair, never a public parser.

The physical reader follows MS-DOC §2.4.1 (FIB, CLX and text pieces) and
the paragraph properties on each 0x07 mark (sprmPFTtp). An empty last
cell is not a row delimiter. Ignore deleted stream content, metadata,
headers, footnotes and document caches when reconstructing the main story.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from datetime import date
from hashlib import sha256
from io import StringIO
import re
import shutil
import subprocess
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory, TemporaryFile
import xml.etree.ElementTree as ET

from .new_authority_archive_probe import MAX_DOCBOOK_BYTES, header_clues
from .rovigo_current_preflight import PINS

# Exact successor pair read back in coverage_census, 16 December 2026.
# Retain the previous pair for historical review; never mix editions.
_SUCCESSOR_PINS = {
    "listed": ("d45a19f74d465c6ed1507adbf8109504965582b48653fafb6716d84e7bd73c5f", 493568),
    "applicant": ("eef1510b0ee4a9a2bdfd99b82002b8d19f1a9b22a38a334208d153c3516fd2c3", 101888),
}


# Distinct labelled originals read back on 21 December; dates not approved.
_DEC21_PINS = {
    "listed": ("35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e", 490496),
    "applicant": ("0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa", 97280),
}


def _span(data, offset, size):
    if offset < 0 or size < 0 or offset + size > len(data):
        raise ValueError('Truncated DOC structure')
    return data[offset:offset+size]


def _word(data, offset):
    return unpack_from('<H', data, offset)[0]


def _long(data, offset):
    return unpack_from('<I', data, offset)[0]


def _pieces(word, table, offset, length, count):
    clx = _span(table, offset, length)
    p = 0
    while clx[p] == 1:  # Skip bounded Prc property records.
        p += 3 + _word(clx, p+1)
    size = _long(clx, p+1)
    if clx[p] != 2 or size != len(clx)-p-5 or size % 12 != 4 or size < 16:
        raise ValueError('Invalid CLX')
    plc = clx[p+5:]
    n = (size-4)//12
    if n > 20000 or _long(plc,0) != 0 or _long(plc,4*n) < count or not 1 <= count <= 1000000:
        raise ValueError('Invalid main story')
    for i in range(n):
        start, stop = unpack_from('<II', plc, 4*i)
        if stop <= start:
            raise ValueError('Non-monotone piece table')
        if start >= count:
            break
        fc = _long(plc,4*(n+1)+8*i+2)
        compressed = bool(fc & 0x40000000)
        if fc & 0x80000000 or (compressed and fc % 2):
            raise ValueError('Invalid character position')
        offset = (fc & 0x3fffffff)//(2 if compressed else 1)
        stride = 1 if compressed else 2
        data = _span(word, offset, (min(count,stop)-start)*stride)
        # Keep UTF-16 code unit offsets aligned with binary paragraph positions.
        text = data.decode('cp1252' if compressed else 'utf-16le',errors='replace')
        if len(text)*stride != len(data):
            raise ValueError('Non-BMP text requires independent reconciliation')
        yield offset, stride, text


def _row_flag(properties, data=b"", trail=()):
    """Parse SPRMs by length. A marker inside another operand is not a flag."""
    i, flag = 2, False  # Skip istd.
    while i < len(properties):
        op = _word(properties,i)
        i += 2
        length = (1,1,2,4,2,2,None,3)[op >> 13]
        if length is None:
            if op in (0xD608,0xD606):  # sprmTDefTable and legacy TDefTable10
                length = _word(properties,i)-1
                i += 2
            else:
                length = properties[i]
                i += 1
        operand = _span(properties,i,length)
        if op == 0x2417:
            if operand[0] not in (0,1):
                raise ValueError('Invalid table terminator')
            flag = bool(operand[0])
        if op in (0x6645,0x6646,0x646B):
            addr = _long(operand,0)
            if addr in trail or len(trail) >= 4:
                raise ValueError('Repeated PAPX reference')
            prl = _span(data,addr+2,_word(data,addr))
            # The table-properties list supplements the paragraph, while
            # HugePapx substitutes its out-of-line paragraph properties.
            indirect = _row_flag(b'\x00\x00'+prl,data,trail+(addr,))
            flag = (flag or indirect) if op == 0x646B else indirect
        i += length
    return flag


def _paragraphs(word, table, offset, length):
    """Collect ordered WordDocument FC runs from the paragraph BTE and FKPs."""
    bte = _span(table,offset,length)
    if length < 12 or length % 8 != 4 or length > 4+8*4096:
        raise ValueError('Invalid paragraph table')
    n = (length-4)//8
    runs = []
    for i in range(n):
        page = _long(bte,4*(n+1+i)) & 0x3fffff
        fkp = _span(word,page*512,512)
        count = fkp[511]
        if not 1 <= count <= 29:
            raise ValueError('Invalid paragraph run count')
        for j in range(count):
            start, end = unpack_from('<II',fkp,4*j)
            if start >= end or (runs and start < runs[-1][1]):
                raise ValueError('Paragraph runs overlap')
            addr = 2*fkp[4*(count+1)+13*j]
            properties = b''
            if addr:
                if addr < 4*(count+1)+13*count:
                    raise ValueError('Invalid paragraph offset')
                if fkp[addr]:
                    properties = _span(fkp[:511],addr+1,2*fkp[addr]-1)
                else:
                    properties = _span(fkp[:511],addr+2,2*fkp[addr+1])
            runs.append((start,end,properties))
    return runs


def _read_streams(word, table, data=b""):
    """Private return value contains table rows and out-of-table paragraphs."""
    if _word(word,0) != 0xa5ec or _word(word,2) < 0xc1 or _word(word,10) & 0x8100:
        raise ValueError('Unsupported DOC')
    long_index = 34+2*_word(word,32)
    count = _long(word,long_index+2+3*4)
    index = long_index+2+4*_word(word,long_index)
    if _word(word,index) < 34:
        raise ValueError('Missing FIB offsets')
    def pair(k):
        return unpack_from('<II',word,index+2+8*k)
    runs = _paragraphs(word,table,*pair(13))
    starts = [run[0] for run in runs]
    rows, outside, cells, fragment = [], [], [], []
    marks = 0
    for start, stride, text in _pieces(word,table,*pair(33),count):
        for i, char in enumerate(text):
            if char != '\x07':
                fragment.append(char)
                continue
            marks += 1
            fc = start + stride*i
            idx = bisect_right(starts,fc)-1
            if idx < 0 or fc >= runs[idx][1]:
                raise ValueError('Unattributed cell mark')
            value = ''.join(fragment)
            fragment = []
            if _row_flag(runs[idx][2], data):
                if value or not cells or len(cells)>63:
                    raise ValueError('Unresolved row boundary')
                rows.append(tuple(cells))
                cells = []
            else:
                if not cells and '\r' in value:
                    pre, _, value = value.rpartition('\r')
                    outside.extend(pre.split('\r'))
                cells.append(value)
            if marks > 100000 or len(cells)>63:
                raise ValueError('DOC cell limit')
    if cells:
        raise ValueError('Unclosed row')
    outside.extend(''.join(fragment).split('\r'))
    if marks != sum(len(row)+1 for row in rows):
        raise ValueError('Unaccounted cell marks')
    return rows, outside


# Two pinned Latina versions exceed the generic compound-file limit.
# Keep the normal bound and all stream, story, cell and paragraph limits.
_LATINA_LISTED_DOC = ("b89d5d226ae0587d3ef3fb4ad63a5abd291ab7fe1564776265b44865f4ab33b4", 1144320)


def _doc_size_allowed(raw):
    from .paired_intake import PAIRS
    return len(raw) <= 1000000 or any(
        len(raw) == size and sha256(raw).hexdigest() == digest
        for digest, size in (_LATINA_LISTED_DOC, PAIRS['latina']['listed']))


def _streams(raw):
    from xlrd.compdoc import CompDoc
    if not raw.startswith(bytes.fromhex('d0cf11e0a1b11ae1')) or not _doc_size_allowed(raw):
        raise ValueError('Unsupported source')
    doc = CompDoc(raw,logfile=StringIO())
    word = doc.get_named_stream('WordDocument')
    table = doc.get_named_stream('1Table' if _word(word,10) & 0x200 else '0Table')
    return word, table, doc.get_named_stream('Data') or b''


def _native(raw):
    return _read_streams(*_streams(raw))


def _header_footer(word, table):
    # FIB ccpText, ccpFtn, ccpHdd describe contiguous parts of the logical
    # story. Header/footer text includes possible separators and fields,
    # never merge its dates with the body or infer a visible page heading.
    long_index = 34+2*_word(word,32)
    if _word(word,long_index)<6:
        raise ValueError('Missing story lengths')
    index = long_index+2+4*_word(word,long_index)
    body, footnotes, length = unpack_from('<III',word,long_index+2+3*4)
    if not length:
        return []
    start = body+footnotes
    text = ''.join(t for _,_,t in _pieces(word,table,*unpack_from('<II',word,index+2+8*33),start+length))
    if len(text)!=start+length:
        raise ValueError('Incomplete header story')
    return [v for v in re.split(r'[\r\x07]',text[start:]) if _normal(v)]



_MONTHS = 'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split()
_DATE = re.compile(r'(?<!\d)([0-3]?\d)(?:\s*[/.-]\s*([01]?\d)\s*[/.-]\s*|\s+(' +
                   '|'.join(_MONTHS) + r')\s+)((?:19|20)\d\d)(?!\d)', re.I)
_EDITION = re.compile(r'\b(?:aggiornat[oaie]|aggiornamento|situazione|elenchi|elenco|versione|'
                      r'iscritt[ei]|richiedent[ei])\s*(?:al|del|alla data del|in data)?\s*[:\-]?\s*$', re.I)
_IDS = re.compile(r'(?<![A-Z0-9])(?:[0-9]{11}|[A-Z0-9]{16})(?![A-Z0-9])',re.I)
_ZERO = re.compile(r'\b(?:nessuna (?:impresa|ditta|domanda|richiesta|istanza)|'
                   r'non (?:risultano|vi sono|sono presenti) (?:imprese|ditte|domande|richieste|istanze))\b')
_LABELS = {
    'name': r'(?:denominazione|ragione sociale)(?: (?:sociale|ditta|impresa|azienda))?|ditta',
    'identifier': r'(?:codice fiscale|c f|p iva|partita iva)(?: (?:e )?(?:partita iva|codice fiscale|p iva|c f))?',
    'address': r'sede(?: legale)?|indirizzo',
    'number': r'n(?: ord| prog| ordine)?|numero|progressivo',
    'sector': r'(?:sezion[ei]|settor[ei]|attività)(?: di (?:iscrizione|attività))?',
    'expiry_date': r'(?:data )?(?:di )?scadenza(?: (?:dell )?iscrizione)?',
    'listing_date': r'data (?:di |prima )?iscrizione',
    'application_date': r'data (?:di )?(?:presentazione )?(?:della |dell )?(?:domanda|istanza|richiesta)(?: di iscrizione)?',
    'status': r'note|annotazioni|esito|stato(?: (?:della )?domanda)?',
}


def _normal(value):
    return ' '.join(value.replace('\x0b',' ').replace('\r',' ').split())


def _dates(value):
    for m in _DATE.finditer(value):
        try:
            month = int(m[2]) if m[2] else 1+_MONTHS.index(m[3].lower())
            stamp = date(int(m[4]),month,int(m[1])).isoformat()
        except ValueError:
            stamp = None
        yield stamp, bool(_EDITION.search(value[:m.start()]))


_UPDATE = re.compile(r'\b(?:aggiornat[oaie]|aggiornamento|situazione|versione|alla data del)\b',re.I)
_SHORT = re.compile(r'(?<!\d)[0-3]?\d\s*[/.-]\s*[01]?\d\s*[/.-]\s*\d{2}(?!\d)')
_DATE_FIELD = re.compile(r'\x13\s*(?:date|savedate|printdate|createdate)\b',re.I)


def _date_signals(paragraphs,prefix):
    # Date hypothesis counts only. No raw text, dynamic field value, company
    # date, abbreviated year or unlabelled date becomes a proposed edition.
    normal = [_normal(p) for p in paragraphs]
    days = [d for p in normal for d,_ in _dates(p)]
    signals = {
        'dates':sum(d is not None for d in days),
        'date_fields':sum(len(_DATE_FIELD.findall(p)) for p in normal),
        'update_labels':sum(bool(_UPDATE.search(p)) for p in normal),
        'dec07':days.count('2026-12-07'), 'dec11':days.count('2026-12-11'),
    }
    if prefix=='outside':
        signals.update(invalid_dates=days.count(None),date_short=sum(len(_SHORT.findall(p)) for p in normal),
                       place_date=sum(bool(re.match(r'^rovigo\s*,?\s*(?:l[iì]\s*)?\d',p,re.I))
                                      and any(_dates(p)) for p in normal))
    else:
        signals['paragraphs']=len(normal)
    return {prefix+'_'+key:value for key,value in signals.items()}


def _residual_signals(rows,candidates,indices,headers):
    signals = Counter()
    for width, columns in headers:
        signals['header_cells'] += width
        signals['header_unmapped'] += width-len({pos for positions in columns.values() for pos in positions})
        for key, positions in columns.items():
            if key in _LABELS:
                signals['header_'+key] += len(positions)
    first = candidates[0][0] if candidates else len(rows)
    last = candidates[-1][0] if candidates else len(rows)
    last_number_index=last
    for i, cells, active, width in indices:
        signals['residual_'+('before' if i<first else 'after' if i>last else 'inside')] += 1
        filled = [x for x in cells if x]
        text = ' '.join(filled)
        signals['residual_single'] += int(len(filled)==1)
        signals['residual_width_change'] += int(width is not None and len(cells)!=width)
        # Keep dates in separate cells separate, so ordinal numbers cannot
        # complete a truncated date across a column boundary.
        days = [d for cell in filled for d,_ in _dates(cell)]
        signals['residual_date'] += int(bool(days))
        signals['residual_dec07'] += days.count('2026-12-07')
        signals['residual_dec11'] += days.count('2026-12-11')
        signals['residual_update_labels'] += int(bool(_UPDATE.search(text)))
        signals['residual_date_fields'] += len(_DATE_FIELD.findall(text))
        signals['residual_identifier'] += int(bool(_IDS.search(text)))
        has_name = has_id = False
        if active and width==len(cells):
            has_name = bool(cells[active['name'][0]])
            has_id = bool(active.get('identifier') and cells[active['identifier'][0]])
            signals['residual_name'] += int(has_name)
        # One primary class per residual row, plus overlapping signals above.
        if len(filled)==1 and re.fullmatch(r'\d{1,4}[.)]?',text):
            kind='number_only'
            if (i==last_number_index+1 and len(active.get('number',[]))==1
                    and len(rows[i-1])==len(cells)==width and active==candidates[-1][2]):
                col=active['number'][0]
                previous=_normal(rows[i-1][col])
                if (cells[col]==text and re.fullmatch(r'\d{1,4}[.)]?',previous)
                        and int(previous.rstrip('.)'))+1==int(text.rstrip('.)'))):
                    signals['residual_trailing_next_number'] += 1
                    last_number_index=i
        elif len(filled)==1 and re.fullmatch(r'sezione\s+[ivx0-9]+[.:]?',text,re.I):
            kind='section'
        elif len(_columns(cells))>=2:
            kind='header'
        elif _IDS.search(text) or has_name or has_id:
            kind='filled_identity'
        elif active and width==len(cells):
            kind='missing_identity'
        elif len(filled)==1 and (_UPDATE.search(text) or _ZERO.search(text.casefold())):
            kind='structural'
        else:
            kind='other'
        signals['residual_'+kind] += 1
    primary=('number_only','section','header','filled_identity','missing_identity','structural','other')
    if sum(signals['residual_'+k] for k in primary)!=len(indices):
        raise ValueError('Unreconciled residual classifications')
    signals['header_rows']=len(headers)
    return dict(signals)


def _columns(row):
    columns = {}
    for i, cell in enumerate(row):
        normalized = ' '.join(re.findall(r'\w+',cell.casefold()))
        clues = header_clues([cell]) | {k for k,p in _LABELS.items() if re.fullmatch(p,normalized)}
        for key in clues:
            columns.setdefault(key,[]).append(i)
    return columns


def _reconcile(rows, paras, population):
    """Return bounded counts plus private replayable row tuples to the local caller only."""
    active, width, candidates = {}, None, []
    counts, widths, anomalies = Counter(), Counter(), Counter()
    clues, headings, seen = [], [], set()
    single_shapes = Counter()
    outside = [_normal(x).casefold() for x in paras if _normal(x)]
    margin = list(outside)
    residual, indices, headers = [], [], []
    for index, raw in enumerate(rows):
        cells = tuple(map(_normal,raw))
        widths[str(len(cells))] += 1
        filled = [x for x in cells if x]
        columns = _columns(cells)
        if not filled:
            counts['blank'] += 1
            continue
        # A request table may omit a fiscal identifier altogether. Require
        # three independent role labels before considering that layout.
        request_header = population=='applicant' and {'name','address','application_date'} <= set(columns)
        if 'name' in columns and ('identifier' in columns or request_header) and len(columns)>=3:
            counts['header'] += 1
            active, width = columns,len(cells)
            headers.append((width,columns))
            headings.append({role:pos for role,pos in sorted(columns.items())})
            if len(active['name'])!=1 or len(active.get('identifier',[]))>1 or (
                    'identifier' not in active and (len(active['address'])!=1 or len(active['application_date'])!=1)):
                active = {}
                anomalies['ambiguous_header'] += 1
            continue
        if len(filled) == 1:
            counts['single_cell'] += 1
            text = filled[0].casefold()
            if _IDS.search(text):
                label = 'identifier_review'
            elif _ZERO.search(text):
                label = 'negative_statement_review'
            elif any(labelled for _,labelled in _dates(text)):
                label = 'labelled_date_review'
            elif re.match(r'^sezione\s+[ivx0-9]+\b',text):
                label = 'section_review'
            elif 'iscritt' in text or 'richiedent' in text:
                label = 'role_review'
            else:
                label = 'other_review'
            single_shapes[label] += 1
            if index in (0,len(rows)-1) and label != 'identifier_review':
                margin.append(text)
            residual.append(cells)
            indices.append((index,cells,active,width))
            continue
        if not active or width!=len(cells):
            counts['unbound'] += 1
            residual.append(cells)
            indices.append((index,cells,active,width))
            continue
        name = cells[active['name'][0]]
        if 'identifier' not in active:
            dates = list(_dates(cells[active['application_date'][0]]))
            if name and cells[active['address'][0]] and len(dates)==1 and dates[0][0]:
                counts['candidate'] += 1
                anomalies['no_identifier_column'] += 1
                candidates.append((index, tuple(raw), dict(active)))
            else:
                counts['incomplete_application'] += 1
                residual.append(cells)
                indices.append((index,cells,active,width))
            continue
        identifier = cells[active['identifier'][0]]
        if not name or not identifier:
            counts['continuation_review' if not (name or identifier) else 'incomplete_identity'] += 1
            residual.append(cells)
            indices.append((index,cells,active,width))
            continue
        counts['candidate'] += 1
        candidates.append((index, tuple(raw), dict(active)))
        values = _IDS.findall(identifier)
        if len(values)!=1:
            anomalies['multiple_identifiers' if values else 'irregular_identifier'] += 1
        if any(len(x)==16 for x in values):
            anomalies['possible_personal_identifier'] += 1
        if identifier in seen:
            anomalies['repeated_identifier'] += 1
        seen.add(identifier)
        for key in ('listing_date','application_date','expiry_date'):
            for col in active.get(key,[]):
                dates = list(_dates(cells[col]))
                if not cells[col]:
                    anomalies['blank_'+key] += 1
                elif len(dates)!=1 or not dates[0][0]:
                    anomalies['review_'+key] += 1
        for col in active.get('status',[]):
            if cells[col]:
                anomalies['nonempty_status_or_note'] += 1
    if sum(counts.values()) != len(rows) or len(residual)+counts['candidate']+counts['header']+counts['blank'] != len(rows):
        raise ValueError('Unreconciled physical rows')
    # No dates from company fields or transport metadata. Recognise only
    # a labelled update, or a separately flagged standalone place/date.
    for text in margin:
        if _DATE_FIELD.search(text):
            continue
        for day,labelled in _dates(text):
            if labelled and day:
                clues.append(day)
            elif labelled:
                anomalies['invalid_document_date'] += 1
            elif re.match(r'^rovigo\s*,?\s*(?:l[iì]\s*)?\d',text):
                anomalies['place_date_only'] += 1
    titles = ' '.join(margin)
    role = r'\biscritt[ei]\b' if population=='listed' else r'\brichiedent[ei]\b|richiesto (?:la |l[’\x27])?iscrizione|in attesa di iscrizione'
    result = dict(physical_rows=len(rows),physical_cells=sum(map(len,rows)),widths=dict(widths),
                  rows_by_kind=dict(counts),unresolved_rows=len(residual),candidate_rows=len(candidates),
                  header_columns=headings[:3],anomalies=dict(anomalies),single_cell_shapes=dict(single_shapes),
                  outside_paragraphs=len(outside),
                  outside_identifier_paragraphs=sum(bool(_IDS.search(x)) for x in outside),
                  outside_tabular_paragraphs=sum('\t' in x for x in paras),
                  authority_cue=bool(re.search(r'\brovigo\b',titles)),
                  role_cue=bool(re.search(role,titles)),explicit_empty_cue=bool(_ZERO.search(titles)),
                  labelled_document_dates=sorted(set(clues))[:3],date_conflict=len(set(clues))>1)
    result.update(_residual_signals(rows,candidates,indices,headers))
    result.update(_date_signals(outside,'outside'))
    return result, candidates, residual


class _DocbookFailure(ValueError):
    def __init__(self,phase):
        super().__init__('DocBook check incomplete')
        self.phase=phase


def _docbook_rows(xml):
    # Accept only the standard antiword declaration, without resolving it.
    if not 0 < len(xml) <= MAX_DOCBOOK_BYTES or b'\x00' in xml:
        raise _DocbookFailure('bounds')
    xml = re.sub(
        rb'<!DOCTYPE book PUBLIC\s+"-//OASIS//DTD DocBook XML V4\.1\.2//EN"\s+"http://www\.oasis-open\.org/docbook/xml/4\.1\.2/docbookx\.dtd"\s*>',
        b'', xml, count=1)
    if re.search(rb'<!\s*(?:DOCTYPE|ENTITY)\b',xml,re.I):
        raise _DocbookFailure('declaration')
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError,LookupError,ValueError):
        raise _DocbookFailure('xml') from None
    rows, paragraphs = [], []
    def visit(node,depth=0):
        if depth > 80:
            raise _DocbookFailure('shape')
        kind = node.tag.rsplit('}',1)[-1]
        if kind == 'row':
            cells = tuple(' '.join(cell.itertext()) for cell in node if cell.tag.rsplit('}',1)[-1]=='entry')
            if not 1<=len(cells)<=63 or len(rows)>=20000:
                raise _DocbookFailure('shape')
            rows.append(cells)
        elif kind in ('para','title','literallayout','screen') and not any(
                n.tag.rsplit('}',1)[-1]=='row' for n in node.iter()):
            paragraphs.append(' '.join(node.itertext()))
        else:
            for child in node:
                visit(child,depth+1)
    visit(root)
    if len(rows) != sum(e.tag.rsplit('}',1)[-1]=='row' for e in root.iter()):
        raise _DocbookFailure('shape')
    return rows,paragraphs


def _docbook(raw):
    binary = shutil.which('antiword')
    if not binary:
        raise _DocbookFailure('missing')
    with TemporaryDirectory() as sandbox, TemporaryFile() as output:
        path = Path(sandbox)/'source.doc'
        path.write_bytes(raw)
        proc = subprocess.run([binary,'-x','db',str(path)],stdout=output,stderr=subprocess.DEVNULL,
                              timeout=30,check=False,env={"HOME":sandbox,"LANG":"C.UTF-8"})
        if proc.returncode:
            raise _DocbookFailure('conversion')
        if not 0 < output.tell() <= MAX_DOCBOOK_BYTES:
            raise _DocbookFailure('bounds')
        output.seek(0)
        return _docbook_rows(output.read(MAX_DOCBOOK_BYTES+1))


def _flat_applicant_text(candidates, paragraphs):
    """Count exact native row texts in independent DocBook paragraphs.

    A converter may flatten a whole table into prose. A unique identifier
    anchors the complete whitespace-token sequence in ONE paragraph. Never
    project text matches as cells, application dates or accepted records.
    """
    positions = {}
    texts = []
    for p, paragraph in enumerate(paragraphs):
        tokens = _normal(paragraph).split()
        texts.append(tokens)
        for i, token in enumerate(tokens):
            # A second occurrence inside punctuation also invalidates the
            # anchor. Keep the token itself untouched for literal comparison.
            for identifier in _IDS.findall(token):
                positions[identifier] = None if identifier in positions else (p, i)

    native_ids = Counter(identifier for _, row, _ in candidates for cell in row
                         for identifier in _IDS.findall(cell))
    eligible = []
    for _, row, columns in candidates:
        fields = ("name", "identifier", "application_date")
        if any(len(columns.get(field, [])) != 1 for field in fields):
            continue
        indices = [columns[field][0] for field in fields]
        if len(set(indices)) != 3 or any(not 0 <= i < len(row) for i in indices):
            continue
        cells = tuple(map(_normal, row))
        name, identifier, day = (cells[i] for i in indices)
        if not _IDS.fullmatch(identifier):
            continue
        if not name or not _DATE.fullmatch(day) or not next(_dates(day))[0]:
            continue
        tokens = " ".join(cells).split()
        if tokens.count(identifier) != 1:
            continue
        eligible.append((identifier, tokens))

    anchors = 0
    intervals = []
    for identifier, tokens in eligible:
        if native_ids[identifier] != 1 or positions.get(identifier) is None:
            continue
        anchors += 1
        p, index = positions[identifier]
        start = index - tokens.index(identifier)
        stop = start + len(tokens)
        if start >= 0 and texts[p][start:stop] == tokens:
            intervals.append((p, start, stop))
    ordered = sorted(intervals)
    overlaps = sum(p == q and end > begin
                   for (p, _, end), (q, begin, _) in zip(ordered, ordered[1:]))
    return dict(native_candidates=len(candidates), eligible_rows=len(eligible),
                unique_anchors=anchors, literal_rows=len(intervals), overlaps=overlaps,
                all_text_in_order=bool(intervals) and len(intervals) == len(candidates)
                and not overlaps and ordered == intervals)


def _listed_keys(matches, occurrences, readings, latest="2026-12-21", *, fiscal=None):
    """Apply identical eligibility rules to two independent coordinate tests."""
    keys = set()
    literals = {}
    for indices, cells in matches:
        name, code, day = (cells[i] for i in indices)
        if (not name or not _IDS.fullmatch(code)
                or any(pool[code.upper()] != 1 for pool in occurrences)
                or not re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", day)):
            continue
        value = next(_dates(day), (None,))[0]
        if value and "2012-01-01" <= value <= latest:
            identity = ("".join(name.upper().split()), code.upper(), value)
            keys.add(identity)
            if fiscal is not None:
                literals.setdefault(identity, (name, code))
    result = dict(threshold_met=len(keys) >= 10)
    if result["threshold_met"] and fiscal is not None:
        fiscal.extend(literals[identity] for identity in sorted(keys))
    if result["threshold_met"]:
        result.update(candidate_keys=len(keys), held_native=len(readings["native"]) - len(keys),
                      held_docbook=len(readings["docbook"]) - len(keys))
    return result


def _single_gap_review(left, right, occurrences, readings, contiguous, latest="2026-12-21", *, fiscal=None):
    """Can exactly one omission explain the entire difference, in order?

    An omission is possible only between the matching prefix and suffix.
    Overlap makes the omitted position ambiguous. A shorter combined match
    leaves a discrepancy. Compare every cell and its column binding.
    """
    shared = sum((Counter(left) & Counter(right)).values())
    result = dict(shared_candidates=shared, contiguous=contiguous, order_verified=False)
    if not contiguous or not right or len(left) != len(right) + 1:
        return result

    def common_prefix(a, b):
        return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), len(right))

    prefix = common_prefix(left, right)
    suffix = common_prefix(reversed(left), reversed(right))
    result.update(prefix_matches=prefix, suffix_matches=suffix, ambiguous_gap=prefix + suffix > len(right))
    if prefix + suffix == len(right):
        result.update(order_verified=True, aligned_rows=len(right),
                      **_listed_keys(right, occurrences, readings, latest, fiscal=fiscal))
    return result


def _listed_reviews(physical, readings, report, latest="2026-12-21", *, fiscal=None):
    """Compare the exact eight-column rows relative to the single shared header.

    The two converters disagree on the preamble. Never search for the best
    offset or match records by identifier alone. A missing or inserted row
    stops its neighbours matching until the coordinates agree again.
    """
    required = ("name", "identifier", "listing_date")
    headers = []
    by_position = []
    occurrences = []
    contiguous = True
    for engine in ("native", "docbook"):
        summary, rows = report[engine], physical[engine]
        if (not summary.get("role_cue") or summary.get("explicit_empty_cue")
                or summary.get("header_rows") != 1 or summary.get("header_cells") != 8
                or any(summary.get("header_" + key) != 1 for key in required)):
            return {"rovigo_listing_review": {"header_verified": False}}
        index = [i for i, row in enumerate(rows)
                 if len(row) == 8 and set(required) <= _columns(row).keys()]
        if len(index) != 1:
            return {"rovigo_listing_review": {"header_verified": False}}
        start = index[0]
        headers.append(rows[start])
        positions = {}
        # Count identifier occurrences in every cell, including excluded rows.
        occurrences.append(Counter(code.upper() for row in rows for cell in row
                                   for code in _IDS.findall(cell)))
        for pos, raw, columns in readings[engine]:
            if (pos <= start or len(raw) != 8 or
                    any(len(columns.get(field, [])) != 1 for field in required)):
                continue
            indices = tuple(columns[field][0] for field in required)
            if len(set(indices)) != 3 or not all(0 <= i < 8 for i in indices):
                continue
            positions[pos-start] = (indices, rows[pos])
        contiguous &= list(positions) == list(range(1, len(rows) - start))
        by_position.append(positions)
    if headers[0] != headers[1]:
        return {"rovigo_listing_review": {"header_verified": False}}

    left, right = by_position
    matched = [item for pos, item in left.items() if right.get(pos) == item]
    strict = dict(header_verified=True, aligned_rows=len(matched),
                  **_listed_keys(matched, occurrences, readings, latest))
    ordered = _single_gap_review(list(left.values()), list(right.values()),
                                 occurrences, readings, contiguous, latest, fiscal=fiscal)
    return dict(rovigo_listing_review=strict, rovigo_ordered_review=ordered)


def _inspect(raw, population, dated_intersection=None, *, fiscal=None):
    report, physical, candidates_by_reader = {}, {}, {}
    compare_flat = (dated_intersection is None and population == "applicant"
                    and (sha256(raw).hexdigest(), len(raw)) == _DEC21_PINS["applicant"])
    compare_listed = (dated_intersection is None and population == "listed"
                      and (sha256(raw).hexdigest(), len(raw)) == _DEC21_PINS["listed"])
    converted_paragraphs = []
    # Converters are independent. Failure of either never confirms absence.
    for key, reader in (('native',_native),('docbook',_docbook)):
        stage='io'
        try:
            rows, paragraphs = reader(raw)
            stage='reconciliation'
            census, candidates, _ = _reconcile(rows,paragraphs,population)
            if key=='native':
                try:
                    word, table, _ = _streams(raw)
                    census.update(_date_signals(_header_footer(word,table),'header_footer'))
                except Exception:
                    census['header_footer_unresolved']=True
            report[key] = census
            physical[key] = [tuple(map(_normal,row)) for row in rows]
            if dated_intersection is not None or compare_flat or compare_listed:
                candidates_by_reader[key] = candidates
            if compare_flat and key == "docbook":
                converted_paragraphs = paragraphs
        except Exception as exc:
            report[key+'_unresolved'] = True
            if key=='docbook':
                if isinstance(exc,_DocbookFailure) and exc.phase in {
                        'missing','conversion','bounds','declaration','xml','shape'}:
                    stage=exc.phase
                elif isinstance(exc,subprocess.TimeoutExpired):
                    stage='timeout'
                report['docbook_'+stage]=True
    if len(physical)==2:
        left, right = physical['native'], physical['docbook']
        report['same_geometry'] = bool(left) and list(map(len,left))==list(map(len,right))
        report['exact_rows_same_position'] = sum(a==b for a,b in zip(left,right))
        report['intersection_rows'] = sum((Counter(left)&Counter(right)).values())
        if compare_listed:
            report.update(_listed_reviews(physical, candidates_by_reader, report, fiscal=fiscal))
        if compare_flat and not report["same_geometry"] and not candidates_by_reader["docbook"]:
            report["flat_applicant_text"] = _flat_applicant_text(
                candidates_by_reader["native"], converted_paragraphs)
        if dated_intersection is not None:
            report['dated_intersection'] = dated_intersection(
                candidates_by_reader['native'], candidates_by_reader['docbook'], population)
    return report


def inspect_pair(originals):
    """Both receipts are mandatory. Never echo values, converter diagnostics or paths."""
    if set(originals) != {'listed','applicant'}:
        raise ValueError('Missing population')
    if any(not isinstance(raw, bytes) for raw in originals.values()):
        raise ValueError('Unexpected Rovigo original')
    identities = {role: (sha256(raw).hexdigest(), len(raw)) for role, raw in originals.items()}
    previous = {role: (checksum, size) for role, _, checksum, size, _ in PINS}
    if identities not in (previous, _SUCCESSOR_PINS, _DEC21_PINS):
        raise ValueError('Unexpected Rovigo original')
    return {role:_inspect(originals[role],role) for role in ('listed','applicant')}
