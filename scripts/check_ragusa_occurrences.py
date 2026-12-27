"""Recheck Ragusa sector occurrences on the pinned public PDFs, never output rows."""
from collections import Counter
import hashlib
from io import BytesIO
import re

import pdfplumber

from white_list_archive.acquisition.ragusa_archive_preflight import PINS

# Physical occurrences, not unique companies. No effective edition date.
COUNTS = dict(zip(('i','ii','iii','iv','v','vi','vii','viii','ix','x','applicant'),
                  (52,28,173,43,174,105,3,4,7,68,42), strict=True))


def check(section, raw):
    _, _, sha, size = next(p for p in PINS if p[0] == section)
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError('Different original')
    applicant = section == 'applicant'
    counts = Counter()
    with pdfplumber.open(BytesIO(raw)) as doc:
        for i, page in enumerate(doc.pages):
            dates = [w for w in page.extract_words(x_tolerance=1)
                     if re.fullmatch(r'\d\d/\d\d/\d{4}', w['text'])]
            # Independent page-local count using only the primary date column.
            left, right = (630,660) if applicant else (540,600)
            count = 0
            for j, table in enumerate(page.find_tables()):
                for k, row in enumerate(table.extract()):
                    cells = [' '.join((c or '').split()) for c in row]
                    counts['slots'] += 1
                    if len(cells) == 1:
                        if i or re.search(r'\d{7}|\d\d/\d\d/', cells[0]):
                            raise ValueError('Unexpected single-column data')
                        continue
                    if i == 0 and j == 0 and (k < 2 or (len(cells) == 9 and k < 5)):
                        if re.search(r'\d{7}|\d\d/\d\d/', ' '.join(cells)):
                            raise ValueError('Unexpected header data')
                        continue
                    if (len(cells) not in (7,9) or not cells[0] or not cells[1]
                            or not re.search(r'\d{11}', cells[-4])
                            or not re.match(r'\d\d/\d\d/\d{4}',cells[-2 if applicant else -3])):
                        raise ValueError('Incomplete table row')
                    count += 1
            if count != sum(left <= w['x0'] < right for w in dates):
                raise ValueError('Page-local date and table counts differ')
            counts['occurrences'] += count
            page.close()
    if counts['occurrences'] != COUNTS[section]:
        raise ValueError('Different occurrence count')
    return dict(counts)


if __name__ == '__main__':
    from pathlib import Path
    import sys
    directory = Path(sys.argv[1])
    for key in COUNTS:
        print(key, check(key, (directory / (key + '.pdf')).read_bytes()))
