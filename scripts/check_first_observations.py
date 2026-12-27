"""Private verification of first observations. Only aggregate counts leave this process."""
import argparse
import datetime as dt
import hashlib
from importlib import import_module
import logging
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


# Lazy imports keep --list independent of PDF and spreadsheet readers.
# Only these reviewed filenames can select a dedicated verifier.
REPLAYS = {
    'trieste-section-i.pdf': ('check_trieste_observation', 'listed', 'listing'),
    'mantova-combined.xlsx': ('check_mantova_observation', 'applicant', 'review'),
    'monza-combined.pdf': ('check_monza_observation', 'applicant', 'application'),
    'siena-listed.pdf': ('check_siena_observation', 'listed', 'listing'),
    'verbano-applicants.pdf': ('check_verbano_observation', 'applicant', 'application'),
    'vercelli-listed.pdf': ('check_vercelli_observation', 'listed', 'listing'),
    'verona-applicants.pdf': ('check_verona_observation', 'applicant', 'application'),
}


def clean(value):
    return ''.join(str(value or '').upper().split())


def pdf_rows(path, width, seat, column, name=0, status=None, *, coordinates=False, evidence=None, ordered=None):
    import fitz
    import pdfplumber

    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    with pdfplumber.open(path) as doc, fitz.open(path) as other:
        for i, page in enumerate(doc.pages):
            words = other[i].get_text('words')
            if name and other[i].rotation:
                matrix = other[i].rotation_matrix
                words = [(*tuple(fitz.Rect(w[:4]) * matrix), *w[4:]) for w in words]
            tables = page.find_tables()
            if not tables:
                continue
            table = tables[0]

            def read(box):
                a, b, c, d = box
                return clean(''.join(w[4] for w in words if a < (w[0]+w[2])/2 < c and b < (w[1]+w[3])/2 < d))

            for ordinal, (grid, row) in enumerate(zip(table.rows, table.extract(), strict=True)):
                if evidence is not None and len(row) == width:
                    evidence[i, ordinal] = tuple(bool(grid.cells[k]) and clean(row[k]) == read(grid.cells[k])
                                                  for k in (name, column))
                if ordered is not None and len(row) == width and grid.cells[name] and not evidence[i,ordinal][0]:
                    rect = fitz.Rect(grid.cells[name]) * other[i].derotation_matrix
                    ordered[i,ordinal] = clean(other[i].get_textbox(rect)) == clean(row[name])
                    if not ordered[i,ordinal]:
                        # Use character centres instead of splitting at word boundaries.
                        glyphs = []
                        for block in other[i].get_text("rawdict",clip=fitz.Rect(rect.x0-2,rect.y0-2,rect.x1+2,rect.y1+2))["blocks"]:
                            for line in block.get("lines",[]):
                                for span in line["spans"]:
                                    for char in span["chars"]:
                                        a,b,c,d = char["bbox"]
                                        if rect.contains(fitz.Point((a+c)/2,(b+d)/2)):
                                            glyphs.append((b,a,char["c"]))
                        ordered[i,ordinal] = clean("".join(v for _,_,v in sorted(glyphs))) == clean(row[name])
                    if not ordered[i,ordinal] and len(clean(row[name])) >= 8:
                        # Independent page transcription, bounded to this row's
                        # vertical band and name column with a 1pt tolerance.
                        import shutil
                        import subprocess
                        binary = shutil.which("pdftotext")
                        if binary:
                            x,y,right,bottom = grid.cells[name]
                            cmd = [binary,"-f",str(i+1),"-l",str(i+1),"-layout","-r","72",
                                   "-x",str(max(0,int(x)-1)),"-y",str(max(0,int(y)-1)),
                                   "-W",str(int(right-x)+3),"-H",str(int(bottom-y)+3),str(path),"-"]
                            probe = subprocess.run(cmd, capture_output=True, timeout=10)
                            ordered[i,ordinal] = (probe.returncode==0 and
                                clean(probe.stdout.decode("utf8",errors="replace"))==clean(row[name]))
                if len(row) != width or not clean(row[name]) or not clean(row[seat]):
                    continue
                if status is not None and (clean(row[status]) != 'ISCRITTA' or read(grid.cells[status]) != 'ISCRITTA'):
                    continue
                value = clean(row[column])
                if read(grid.cells[column]) != value or not read(grid.cells[name]):
                    continue
                if name and clean(row[name]) != read(grid.cells[name]):
                    continue
                if name and re.fullmatch(r'\d{1,2}-[A-Z]{3}-\d{2}', value):
                    day, month, year = value.split('-')
                    months = 'GEN FEB MAR APR MAG GIU LUG AGO SET OTT NOV DIC'.split()
                    if month not in months:
                        continue
                    value = f'{day}/{months.index(month)+1}/20{year}'
                if not re.fullmatch(r'\d{1,2}[./-]\d{1,2}[./-]\d{4}', value):
                    continue
                try:
                    date = dt.datetime.strptime(re.sub('[.-]', '/', value), '%d/%m/%Y')
                except ValueError:
                    continue
                if coordinates:
                    yield i, ordinal, row, date
                else:
                    yield row, date


def sheet_rows(path, skip, seat, column):
    import openpyxl

    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    with zipfile.ZipFile(path) as z:
        xml = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
    values = {c.get('r'): c.findtext('{*}v') for c in xml.iterfind('.//{*}c')}
    # A formatted tail in Terni reaches Excel's last row. Bound by actual payload.
    last = max(int(r.get('r')) for r in xml.iterfind('.//{*}row')
               if any(c.find('{*}v') is not None or c.find('{*}is') is not None
                      or c.find('{*}f') is not None for c in r))
    if last > 10000:
        raise ValueError()
    rows = book.worksheets[0].iter_rows(min_row=skip+1, max_row=last, max_col=column+1, values_only=True)
    for i, row in enumerate(rows, skip+1):
        date = row[column]
        if not clean(row[0]) or not clean(row[seat]) or not isinstance(date, dt.datetime):
            continue
        if all(values.get(k+str(i)) for k in 'AB') and openpyxl.utils.datetime.from_excel(
                float(values[chr(65+column)+str(i)]), book.epoch) == date:
            yield row, date
    book.close()


LINKED = {
    'salerno-section-i.html': ('salerno', 'listed', 'listing'),
    'sondrio-applicants.html': ('sondrio', 'applicant', 'application'),
    'varese-section-i.pdf': ('varese', 'listed', 'listing'),
}


def original_bytes(path, size, digest):
    if path.is_symlink() or not path.is_file():
        raise ValueError()
    with path.open('rb') as source:
        original = source.read(size + 1)
    if len(original) != size or hashlib.sha256(original).hexdigest() != digest:
        raise ValueError()
    return original


def linked_count(path, meta, original):
    from white_list_archive.publishing.presences import _LINKED_GROUPS

    key, role, field = LINKED[meta['file']]
    expected_role, n, basis, digest = _LINKED_GROUPS[key]
    if (path.name != meta['file'] or expected_role != role
            or meta['companion'] != path.stem + '-second' + path.suffix
            or meta['url'] != f'https://prefettura.interno.gov.it/it/prefetture/{key}/evidenza/white-list'
            or (meta['role'], meta['date_field'], meta['observed_on'], meta['count']) != (
                role, field, '2026-12-26', n)):
        raise ValueError()
    other = original_bytes(path.parent / meta['companion'], meta['companion_size'], meta['companion_sha256'])
    if basis == 'raw':
        if other != original or meta['sha256'] != digest or 'semantic_sha256' in meta:
            raise ValueError()
    elif basis != 'semantic' or meta['semantic_sha256'] != digest or other == original:
        raise ValueError()
    reader = import_module('review_' + key)
    result = reader.review([original] if key == 'salerno' else [original, other])
    if result['sha256'] != digest or result['count'] != n:
        raise ValueError()
    return n


def count(path, meta):
    original = original_bytes(path, meta['byte_size'], meta['sha256'])
    if meta.get('file') in LINKED:
        return linked_count(path, meta, original)
    if meta.get('file') in REPLAYS:
        module, role, field = REPLAYS[meta['file']]
        check = import_module(module)
        if (meta.get('role'), meta.get('date_field'), meta.get('observed_on'), meta.get('url'),
                meta.get('sha256'), meta.get('byte_size')) != (
                role, field, check.OBSERVED, check.URL, check.DIGEST, check.SIZE):
            raise ValueError()
        return check.verify(path, meta['count'])
    if path.suffix == '.html':
        from check_la_spezia_observation import verify, URL, DIGEST, SIZE, OBSERVED
        if (meta.get('file'), meta.get('role'), meta.get('observed_on'), meta.get('date_field'),
                meta.get('url'), meta.get('sha256'), meta.get('byte_size')) != (
                'la-spezia-applicants.html', 'applicant', OBSERVED, 'application', URL, DIGEST, SIZE):
            raise ValueError()
        return verify(path, meta['count'])
    if meta.get('file') == 'rovigo-listed.doc':
        from check_rovigo_observation import verify
        if (meta.get('role'), meta.get('observed_on'), meta.get('date_field')) != (
                'listed', '2026-12-26', 'listing'):
            raise ValueError()
        return verify(path, path.parent / meta['companion'], meta['count'])
    if meta.get('file') == 'isernia-listed.pdf':
        from check_single_pdf_observation import verify
        if (meta.get('role'), meta.get('observed_on'), meta.get('date_field')) != (
                'listed', '2026-12-26', 'listing'):
            raise ValueError()
        return verify('isernia', path, meta['count'])
    if path.suffix == '.doc':
        from check_latina_observation import verify
        if (meta.get('role'), meta.get('observed_on')) != ('applicant', '2026-12-25'):
            raise ValueError()
        return verify(path.parent / meta['companion'], path, meta['count'])
    if meta.get('file') == 'vibo-valentia-applicants.pdf':
        from check_vibo_observation import verify
        if (meta.get('role'), meta.get('observed_on')) != ('applicant', '2026-12-26'):
            raise ValueError()
        return verify(path.parent / meta['companion'], path, meta['count'])
    reader = pdf_rows if path.suffix == '.pdf' else sheet_rows
    return len({(clean(row[meta['layout'][3] if len(meta['layout']) > 3 else 0]), clean(row[meta['layout'][1]]), date.date())
                for row, date in reader(path, *meta['layout'])
                if dt.date(2012, 1, 1) <= date.date() <= (dt.date(2028, 12, 21) if meta.get('date_field') == 'expiry' else dt.date(2026, 12, 21))})


def main(args):
    from white_list_archive.publishing.observations import OBSERVATIONS

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('directory', nargs='?', type=Path, help='Private directory of archived originals')
    parser.add_argument('--authority', action='append', metavar='KEY',
                        help='Check a specific authority. Repeat for more. Default is all.')
    parser.add_argument('--list', action='store_true', help='List required files without opening them')
    parser.add_argument('--candidate-siena', action='store_true',
                        help='Private diagnostic on the exact Siena listed original')
    selected = parser.parse_args(args)
    if selected.candidate_siena:
        if selected.authority or selected.list or selected.directory is None:
            parser.error('Supply only a private directory with siena-listed.pdf')
        from white_list_archive.acquisition.siena_presence_audit import audit, PINS
        import json
        try:
            with (selected.directory / 'siena-listed.pdf').open('rb') as source:
                report = audit(source.read(PINS['listed'][2] + 1))
        except Exception:
            report = {'state': 'unverified'}
        print(json.dumps(report, sort_keys=True))
        return 0 if report.get('state') == 'diagnostic_only' else 1
    keys = selected.authority or list(OBSERVATIONS)
    if len(set(keys)) != len(keys) or set(keys) - OBSERVATIONS.keys():
        parser.error('Unknown or repeated authority. Use --list for the available keys.')
    if selected.list:
        for key in keys:
            meta = OBSERVATIONS[key]
            print(key, meta['file'], *([meta['companion']] if 'companion' in meta else []))
        return 0
    if selected.directory is None:
        parser.error('Supply the private directory of archived originals or use --list.')
    results = {}
    for key in keys:
        meta = OBSERVATIONS[key]
        try:
            n = count(selected.directory / meta['file'], meta)
            if type(n) is not int or n < 10 or n != meta['count']:
                raise ValueError()
        except Exception:
            print('Verification failed: ' + key, file=sys.stderr)
            return 1
        results[key] = n
    for key, n in results.items():
        print(key, n)
    return 0


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    sys.exit(main(sys.argv[1:]))
