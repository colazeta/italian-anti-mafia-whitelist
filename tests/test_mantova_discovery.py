"""Mantova's abbreviated White List workbooks remain unbound discoveries."""
from white_list_archive.acquisition.prefecture_robots import discover_links


def test_mantova_uses_observed_local_excel_links_only():
    host = 'prefettura.interno.gov.it'
    page = f'https://{host}/it/prefetture/mantova/evidenza/white-list'
    file = '/sites/default/files/53/2026-08/wl-mn_agg-28-agosto-2026_1.xlsx'
    label = 'WL MN_agg. 28 AGOSTO 2026'

    def pick(path=file, title=label, key='mantova', landing=page, hosts=(host,)):
        raw = f'<a href="{path}">{title}</a>'.encode()
        return discover_links(raw, landing, hosts, key)

    assert pick() == ([f'https://{host}{file}'], [], [])
    assert pick(title='WL MN_agg.  30 ottobre 2026') == pick()
    empty = ([], [], [])
    assert pick(key='macerata') == pick(landing=page + '-other') == pick(hosts=()) == empty
    for bad in (file.replace('/53/', '/52/'), file.replace('wl-mn', 'wl-mi'),
                file.replace('xlsx', 'docx'), file + '?x=2', 'https://other.invalid' + file):
        assert pick(path=bad) == empty
    for other in ('WL MI_agg. 28 agosto 2026', 'modello WL MN_agg. 28 agosto 2026', 'manuale'):
        assert pick(title=other) == empty
