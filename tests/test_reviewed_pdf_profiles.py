"""Synthetic tables and acquisition metadata only."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_reviewed_publication_isolation import script


pdf = script('reviewed_pdf_profiles')
review = script('reviewed_successors')


def test_measured_versions_are_pinned_to_the_reviewed_series():
    rows = json.loads(Path('data/source_registry/reviewed_capture_bindings.json').read_bytes())['bindings']
    assert len(pdf.PINS) == 6
    for key, (day, size, sha, pages, shapes) in pdf.PINS.items():
        pin, = [r for r in rows if r['source_key']==key]
        assert pin['sha256']==sha and pin['byte_size']==size
        assert pin['replaces_sha256'] != sha
        assert sum(pages) == sum(shapes.values())
        cfg = dict(pin,register_key=pin['authority_key']+'-ordinary',
                   parser=key.replace('-','_'),reference_date=day)
        with pytest.raises(ValueError,match='Unbound PDF'):
            pdf.require_binding(cfg,b'different file')


class Page:
    def __init__(self, rows, outside=False):
        self.items = rows
        self.outside = outside

    def extract_words(self):
        return [dict(text='00000000000',x0=0,x1=1,top=100,bottom=110)] if self.outside else []

    def find_tables(self):
        return [SimpleNamespace(rows=[None]*len(self.items),extract=lambda:self.items,bbox=(0,0,10,10))]

    def close(self):
        pass


@pytest.mark.parametrize('bad',[None,'date','outside','shape','role','day','status','sha'])
def test_private_lucca_measurement_fails_closed(monkeypatch,tmp_path,bad):
    from contextlib import nullcontext
    cfg = next(s for s in json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
               if s['source_key']=='lucca-listed')
    sample = b'synthetic'
    body = tmp_path/'sample.pdf'
    body.write_bytes(sample)
    day = '2099-12-01'
    sha = hashlib.sha256(sample).hexdigest()
    cfg.update(reference_date=day,sha256=sha)
    rows = [['Ragione sociale','','','','',''],
            ['Sample','City','code','Sector','15/12/2098','15/12/2099']]
    if bad == 'date':
        rows[1][4] = '32/12/2098'
    elif bad == 'status':
        rows[1][5] = 'unknown'
    elif bad == 'shape':
        rows[1].pop()
    elif bad == 'role':
        cfg['population_scope'] = 'applicant'
    elif bad == 'day':
        cfg['reference_date'] = '2099-12-02'
    elif bad == 'sha':
        cfg['sha256'] = '0'*64
    pin = (day,len(sample),sha,[2],{'column_header':1,'matches_prior_shape':1})
    monkeypatch.setitem(pdf.PINS,cfg['source_key'],pin)
    monkeypatch.setattr(pdf.pdfplumber,'open',lambda path:nullcontext(
        SimpleNamespace(pages=[Page(rows,bad=='outside')])))
    if bad:
        with pytest.raises(ValueError):
            pdf.measure(body,cfg,review.cell_shape)
    else:
        batch = pdf.measure(body,cfg,review.cell_shape)
        assert len(batch.records) == 1
        assert batch.diagnostics['public_records'] == 1
        assert batch.diagnostics['physical_rows'] == 2
        assert batch.diagnostics['status_counts'] == {'listed':1}
        assert 'Sample' not in json.dumps(batch.diagnostics)
