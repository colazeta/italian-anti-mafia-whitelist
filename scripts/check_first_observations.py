"""Private verification of first observations. Only aggregate counts leave this process."""
import datetime as dt
import hashlib
import logging
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import fitz
import openpyxl
import pdfplumber


def clean(value):
    return ''.join(str(value or '').upper().split())


def pdf_rows(path, width, seat, column, name=0, status=None):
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

            for grid, row in zip(table.rows, table.extract(), strict=True):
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
                yield row, date


def sheet_rows(path, skip, seat, column):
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


def count(path, meta):
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta['sha256']:
        raise ValueError()
    if path.suffix == '.html':
        from check_la_spezia_observation import verify, URL, DIGEST, SIZE, OBSERVED
        if (meta.get('file'), meta.get('role'), meta.get('observed_on'), meta.get('date_field'),
                meta.get('url'), meta.get('sha256'), meta.get('byte_size')) != (
                'la-spezia-applicants.html', 'applicant', OBSERVED, 'application', URL, DIGEST, SIZE):
            raise ValueError()
        return verify(path, meta['count'])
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


if __name__ == '__main__':
    from white_list_archive.publishing.observations import OBSERVATIONS
    logging.disable(logging.CRITICAL)
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    for key, meta in OBSERVATIONS.items():
        try:
            n = count(Path(sys.argv[1])/meta['file'], meta)
            if n < 10 or n != meta['count']:
                raise ValueError()
        except Exception:
            sys.exit('Verification failed: '+key)
        print(key, n)
