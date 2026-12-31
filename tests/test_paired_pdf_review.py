"""Private observations are never release receipts."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import pytest


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    import paired_pdf_review
    return paired_pdf_review


def test_pins_are_exact_current_bindings(review):
    # The approval registry may eventually move to a later successor.
    assert len(review.PINS) == 4 and len(set(v[0] for v in review.PINS.values())) == 4
    assert {k:v[1] for k,v in review.PINS.items()} == {
        'bergamo-listed':139, 'bergamo-applicants':58, 'padova-listed':116, 'padova-applicants':8}


def test_positioned_comparison_never_exports_a_cell(review, monkeypatch):
    from edition_pipeline import OBSERVATION_BASIS
    import reviewed_successors
    words = [dict(x0=40, x1=90, top=118, text='private'), dict(x0=200,x1=210,top=118,text='city')]
    page = SimpleNamespace(height=595, extract_words=lambda **kwargs: words, close=lambda: None)
    from contextlib import nullcontext
    monkeypatch.setattr(review.pdfplumber, 'open', lambda _: nullcontext(SimpleNamespace(pages=[page])))
    monkeypatch.setattr(review, '_poppler', lambda _: [None])
    monkeypatch.setattr(review, '_words', lambda _: words)
    sha = hashlib.sha256(b'fixture').hexdigest()
    monkeypatch.setitem(review.PINS,'bergamo-applicants',(sha,1))
    source = dict(authority_key='bergamo', source_key='bergamo-applicants',
                  register_key='bergamo-ordinary', population_scope='applicant',
                  parser='bergamo_positioned_applicants', reference_date='2026-12-11',
                  sha256=sha, last_source_update=None, last_source_update_basis=OBSERVATION_BASIS)
    result = reviewed_successors.layout(source,b'fixture')
    assert result['occupied'] == result['diagnostics']['agree_all_cells'] == 1
    assert result['diagnostics']['application_blank'] == 1
    assert not result['qualified'] and result['edition'] is None
    assert 'private' not in json.dumps(result)
    for change in (dict(last_source_update='2026-12-11'),dict(reference_date='2026-12-12'),
                   dict(population_scope='listed'),dict(sha256='0'*64)):
        with pytest.raises(ValueError):
            review.measure(dict(source,**change),b'fixture')
    with pytest.raises(ValueError):
        review.measure(source,b'other')
    monkeypatch.setattr(review, '_poppler', lambda _: [])
    with pytest.raises(ValueError):
        review.measure(source,b'fixture')


def test_padova_headers_and_exceptions_separate(review):
    row = ['private','','','', '1'] + ['']*9 + ['31/02/2026','123/2026','']
    table = SimpleNamespace(extract=lambda: [['Ragione Sociale']+['']*16, row, row[:15]],
                            rows=[SimpleNamespace(cells=[None]*17),SimpleNamespace(cells=[(0,0,10,10)]*17), None])
    counts = Counter()
    assert review._grid(SimpleNamespace(find_tables=lambda:[table]), [], 'applicant', counts) == 1
    assert counts['headers'] == counts['invalid_primary_date'] == counts['wrong_width'] == 1
    assert not counts['invalid_protocol'] and not counts['agree_all_cells']
    assert 'private' not in json.dumps(counts)


def test_second_reader_namespace_and_position(review,monkeypatch):
    xml = b'<html xmlns="http://www.w3.org/1999/xhtml"><page><word xMin="1" xMax="3" yMin="2" yMax="4">sample</word></page></html>'
    monkeypatch.setattr(review.subprocess, 'run', lambda *args,**kwargs: SimpleNamespace(stdout=xml))
    page, = review._poppler(b'fixture')
    assert review._words(page) == [dict(x0=1,x1=3,top=2,bottom=4,text='sample')]


@pytest.mark.parametrize('x0,x1,top,bottom,other_text,outcome', [
    (25, 190, 118, 126, 'other', 'disagree_no_crossing'),
    (179, 191, 118, 126, '', 'disagree_equal_interiors'),
    (40, 90, 112, 120, 'other', 'disagree_distinct_interiors'),
    (40, 90, 150, 158, '', 'disagree_equal_interiors'),
])
def test_disagreement_is_one_private_band_not_an_agreement(
        review, x0, x1, top, bottom, other_text, outcome):
    primary = [dict(x0=x0, x1=x1, top=top, bottom=bottom, text='private')]
    other = [dict(x0=40, x1=90, top=118, bottom=126, text=other_text)] if other_text else []
    page = SimpleNamespace(height=595, chars=primary, extract_words=lambda **kwargs: primary)
    counts = Counter()
    assert review._positioned(page, other, 'applicant', 1, counts) == 1
    assert counts['agree_all_cells'] == 0
    assert {k: v for k, v in counts.items() if k.startswith('disagree_')} == {outcome: 1}
    assert 'private' not in json.dumps(counts)


def test_two_disputed_cells_count_once_and_touching_is_not_crossing(review):
    primary = [dict(x0=x, x1=x+10, top=160, bottom=165, text='private') for x in (180, 190)]
    page = SimpleNamespace(height=595, chars=primary, extract_words=lambda **kwargs: primary)
    counts = Counter()
    assert review._positioned(page, [], 'listed', 1, counts) == 1
    assert counts['disagree_no_crossing'] == counts['one_reader_only'] == 1
    assert counts['glyph_inside_only'] == 1
    assert sum(v for k, v in counts.items() if k.startswith('glyph_')) == 1


@pytest.mark.parametrize('top,bottom,text,expected', [
    (110, 115, 'private', 'glyph_no_overlap'),
    (115, 120, 'private', 'glyph_inside_only'),
    (110, 120, 'private', 'glyph_crossing'),
    (149, 155, 'private', 'glyph_crossing'),
    (110, 120, ' ', 'glyph_no_overlap'),
    (119, 119, 'private', 'glyph_no_overlap'),
])
def test_glyph_margins_require_positive_overlap(review, top, bottom, text, expected):
    chars = [dict(x0=40, x1=45, top=top, bottom=bottom, text=text)]
    assert review._glyph_margin(chars, 'applicant', 115, 150, ['name']) == expected


def test_word_across_border_can_have_only_interior_glyphs(review):
    left, right = review.bergamo._BANDS['applicant']['name']
    def item(x0, x1):
        return dict(x0=x0, x1=x1, top=118, bottom=126, text='private')

    chars = [item(left, left+1), item(right, right+1)]
    assert review._glyph_margin(chars, 'applicant', 115, 150, ['name']) == 'glyph_inside_only'
    chars.append(item(right-1, right+1))
    assert review._glyph_margin(chars, 'applicant', 115, 150, ['name']) == 'glyph_crossing'


@pytest.mark.parametrize('vertical', [True, False])
def test_raster_requires_dark_pixels_on_both_sides(review, vertical):
    from PIL import Image
    page = SimpleNamespace(width=850, height=595, bbox=(0, 0, 850, 595))
    page.mediabox = page.bbox
    image = Image.new('L', (3400, 2380), 255)
    right = review.bergamo._BANDS['applicant']['name'][1]
    x, y = (right, 120) if vertical else (40, 115)
    char = dict(x0=x-1, x1=x+1, top=y-1, bottom=y+1, text='private')
    args = image, page, [char], 'applicant', 115, 150, ['name']
    i, j = round(x*4), round(y*4)
    image.putpixel((i, j), 0)
    assert review._ink_at_edges(*args) == 'raster_no_bridge'
    other = (i-1, j) if vertical else (i, j-1)
    image.putpixel(other, 128)
    assert review._ink_at_edges(*args) == 'raster_no_bridge'
    image.putpixel(other, 127)
    assert review._ink_at_edges(*args) == 'raster_bridge'
    char['text'] = ' '
    assert review._ink_at_edges(*args) == 'raster_no_bridge'
    page.bbox = (1, 0, 850, 595)
    with pytest.raises(ValueError, match='Unaligned'):
        review._ink_at_edges(*args)


@pytest.mark.parametrize('vertical', [True, False])
def test_margin_continuity_counts_once_per_band(review, vertical):
    from PIL import Image
    page = SimpleNamespace(width=850, height=595, bbox=(0, 0, 850, 595))
    page.mediabox = page.bbox
    image = Image.new('L', (3400, 2380), 255)
    right = review.bergamo._BANDS['applicant']['name'][1]
    x, y = (right, 120) if vertical else (40, 115)
    char = dict(x0=x-1, x1=x+1, top=y-1, bottom=y+1, text='test')
    args = image, page, [char, char], 'applicant', 115, 150, ['name']

    def measure():
        counts = Counter()
        review._ink_at_edges(*args, counts=counts)
        return dict(counts)

    def paint(offset, value):
        for side in (-1, 0):
            dx, dy = (side, offset) if vertical else (offset, side)
            image.putpixel((round(x*4)+dx, round(y*4)+dy), value)

    assert measure() == {}
    for offset in range(-12, 12):
        paint(offset, 0)
    assert measure() == {'bridge_continuous': 1}
    for offset in (-12, 0, 11):
        paint(offset, 128)
        assert measure() == {'bridge_interrupted': 1}
        paint(offset, 127)
    assert measure() == {'bridge_continuous': 1}
