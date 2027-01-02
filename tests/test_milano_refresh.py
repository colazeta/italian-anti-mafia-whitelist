"""Synthetic source geometry only. No private HTML in the test suite."""
from hashlib import sha256

import pytest

from white_list_archive.acquisition import milano_refresh as audit


def _inspect(monkeypatch, raw):
    monkeypatch.setattr(audit, '_PIN', (len(raw), sha256(raw).hexdigest()))
    result = audit.inspect(raw)
    assert tuple(result) == audit.FIELDS
    assert all(type(value) in {int, bool} for value in result.values())
    assert not result['source_edition_approved'] and not result['publication_approved']
    return result


def _row(number, state):
    return (f'<tr><td>SECRET</td><td>TEST</td><td>{number:011}</td>'
            f'{state}<td>PRIVATE</td></tr>')


def _source(extra=''):
    header = ''.join(f'<th>{value}</th>' for value in audit.web._HEADER)
    rows = [_row(1, '<td>01/11/2026</td><td>01/11/2027</td>'),
            _row(2, '<td colspan="2">RICHIESTA ISCRIZIONE (02/12/2026)</td>'),
            _row(3, '<td colspan="2">IN AGGIORNAMENTO</td>')]
    page = '<p>03/12/2026</p><script>04/12/2026</script>'
    for i, heading in enumerate(audit.web._EXPECTED_SECTION_PREFIXES):
        page += (f'<table><tr><th colspan="9">{heading}</th></tr><tr>{header}</tr>'
                 + rows[i % 3] + (extra if i == 0 else '') + '</table>')
    return page.encode('cp1252')


def test_milano_exact_identity_and_event_dates(monkeypatch):
    raw = _source('<tr><td></td></tr>')
    assert not audit.inspect(raw)['identity_verified']
    result = _inspect(monkeypatch, raw)
    assert result['read_ok'] and result['census_reconciled'] and result['structure_verified']
    assert (result['tables'], result['physical_rows'], result['blank_rows']) == (10, 31, 1)
    assert result['sector_rows'] == 10 and result['sector_repetitions'] == 7
    assert result['observations'] == result['distinct_identifiers'] == result['nonblank_notes'] == 3
    assert result['listed'] == result['renewal_update_in_progress'] == result['pending'] == 1
    assert result['latest_listing_yyyymmdd'] == 20261101
    assert result['latest_application_yyyymmdd'] == 20261202
    assert result['caption_date_candidates'] == 1
    assert not audit.inspect(raw[:-1] + b'x')['identity_verified']


def test_milano_anomalies_are_counted_without_private_data(monkeypatch, capsys):
    raw = _source(_row(1, '<td>01/11/2026</td><td>01/11/2027</td>')
                  + _row(1, '<td>02/11/2026</td><td>01/11/2026</td>')
                  + _row(4, '<td colspan="2">SECRET</td>')
                  + _row(5, '<td></td><td></td>').replace('00000000005', 'SECRET')
                  + '<tr><td>SECRET</td></tr>')
    result = _inspect(monkeypatch, raw)
    assert result['read_ok'] and not result['census_reconciled']
    assert result['duplicate_sections'] == result['conflicting_identifiers'] == 1
    assert result['reversed_dates'] == result['status_date_errors'] == result['width_errors'] == result['identity_errors'] == 1
    assert 'SECRET' not in str(result) and capsys.readouterr() == ('', '')


@pytest.mark.parametrize('raw', [b'<table><tr><td colspan="SECRET">', b'\x81', b'<table>'])
def test_private_failure_is_opaque(monkeypatch, capsys, raw):
    result = _inspect(monkeypatch, raw)
    assert result['identity_verified'] and not result['read_ok']
    assert not result['census_reconciled'] and capsys.readouterr() == ('', '')


def test_milano_recovery_only_recognises_structure(monkeypatch, capsys):
    raw = _source().replace(b'SECRET', b'\x81', 1)
    result = _inspect(monkeypatch, raw)
    assert result['strict_decode_error'] and result['undefined_cp1252_bytes'] == 1
    assert result['recovery_read_ok'] and not result['read_ok']
    assert result['recovery_tables'] == result['recovery_titles'] == result['recovery_headers'] == 10
    assert result['recovery_physical_rows'] == 30 and result['recovery_sector_rows'] == 10
    assert result['affected_name'] == 1 and result['intact_sector_rows'] == 9
    assert not result['structure_verified'] and not result['census_reconciled']
    assert result['observations'] == result['latest_listing_yyyymmdd'] == 0
    assert capsys.readouterr() == ('', '')


def test_milano_private_errors_separated(monkeypatch):
    assert _inspect(monkeypatch, b'<table>')['strict_closure_error']
    assert _inspect(monkeypatch, b'<table><table>')['strict_html_error']

    def fail(*args):
        raise RuntimeError('SECRET')

    monkeypatch.setattr(audit, '_census', fail)
    result = _inspect(monkeypatch, _source())
    assert result['strict_census_error'] and not result['read_ok'] and result['recovery_read_ok']


@pytest.mark.parametrize('field,needle', [
    ('name', b'SECRET'), ('office', b'TEST'), ('identifier', b'00000000001'),
    ('status_or_start', b'01/11/2026'), ('expiry', b'01/11/2027'), ('note', b'PRIVATE')])
def test_bad_byte_quarantines_the_whole_row(monkeypatch, capsys, field, needle):
    extra = _row(8, '<td>01/11/2026</td><td>01/11/2027</td>')
    result = _inspect(monkeypatch, _source(extra).replace(needle, b'\x81\x8d', 1))
    assert result['strict_decode_error'] and not result['read_ok']
    assert result['localization_ok']
    assert result['affected_' + field] == 2 and result['quarantined_rows'] == 1
    assert result['unlocated_bytes'] == 0 and result['intact_sector_rows'] == 10
    assert result['intact_observations'] == 4 and result['observations'] == 0
    assert not result['census_reconciled'] and capsys.readouterr() == ('', '')


def test_bytes_in_markup_are_not_assigned_to_a_cell(monkeypatch):
    result = _inspect(monkeypatch, b'<!--\x81-->' + _source())
    assert result['unlocated_bytes'] == 1 and not result['quarantined_rows']
    assert result['intact_sector_rows'] == 10 and not result['observations']
    assert not result['read_ok'] and not result['census_reconciled']


def test_geometry_recovery_does_not_confirm_localization(monkeypatch, capsys):
    def fail(*args):
        raise ValueError('PRIVATE')

    monkeypatch.setattr(audit, '_locate', fail)
    result = _inspect(monkeypatch, _source().replace(b'SECRET', b'\x81', 1))
    assert result['recovery_read_ok'] and not result['localization_ok']
    assert result['unlocated_bytes'] == 1 and not result['read_ok']
    assert not result['observations'] and capsys.readouterr() == ('', '')


def test_historical_pair_does_not_change_live_selection(monkeypatch, tmp_path, capsys):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import check_milano_september as check
    a, b = tmp_path / "combined", tmp_path / "listed"
    a.write_bytes(_source())
    b.write_text("<table><tr><td>00000000001</td><td>00000000003</td></tr></table>")
    current = audit._PIN
    assert check.main([a,b]) == 1
    assert "PRIVATE" not in capsys.readouterr().out
    def pin(path):
        return path.stat().st_size, sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(check,"COMBINED",pin(a))
    monkeypatch.setattr(check,"LISTED",pin(b))
    monkeypatch.setattr(check,"EXPECTED",dict(tables=10, sector_rows=10, observations=3, distinct_identifiers=3,
                                             listed=1, renewal_update_in_progress=1, pending=1, nonblank_notes=3))
    assert check.main([a,b]) == 0
    assert '"edition_approved": false' in capsys.readouterr().out
    assert not check.verify(b,a)
    b.write_text(b.read_text().replace("00000000003","00000000002"))
    assert not check.verify(a,b)
    monkeypatch.setattr(check,"LISTED",pin(b))
    assert not check.verify(a,b)
    assert current == audit._PIN
