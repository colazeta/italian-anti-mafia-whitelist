from hashlib import sha256
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_rovigo_identifier_holds as audit
from test_depth_rovigo import _grid, _set


@pytest.mark.parametrize("value,shape", [
    ("", "blank"), ("00000000000", "zero_prefix"),
    ("12345678901", "checksum_failure"), ("1234567890", "short_digits"),
    ("123456789012", "long_digits"), ("ID 12345678903", "embedded_digit_run"),
    ("12345678903 / 12345678903", "multiple_digit_runs"),
    ("abcdefghijklmnop", "literal_fiscal_shape_unverified"), ("?", "other_nonexact"),
    ("12345678903", "valid_exact_eleven_digit"),
])
def test_shapes(value, shape):
    assert audit._shape(value) == shape


def grid_with_holds():
    grid = _grid()
    for i, bad in enumerate(("?", "12345678901", "1234567890", "ID 12345678903", "abcdefghijklmnop")):
        _set(grid, i, 3, bad)
    return grid


def test_exact_partition(monkeypatch, capsys):
    # Ensure no fixture hold intersects the admitted cohort or listing veto.
    grid = grid_with_holds()
    assert audit.reader._screen(grid, grid, [])["applicant"] == 37
    raw = (b"example-left", b"example-right")
    monkeypatch.setattr(audit.reader.word, "_DEC21_PINS",
                        {r: (sha256(v).hexdigest(), len(v)) for r, v in zip(("listed", "applicant"), raw)})
    monkeypatch.setattr(audit.reader, "_legacy", lambda *_: [])
    monkeypatch.setattr(audit.reader.word, "_native", lambda *_: grid_with_holds())
    monkeypatch.setattr(audit.reader, "_writer", lambda *_: grid_with_holds())
    result = audit.audit(*raw)
    assert sum(result["restricted_shape_counts"].values()) == 5
    assert result["approval"] is False and result["publications"] == 0
    assert capsys.readouterr() == ("", "")
    with pytest.raises(ValueError):
        audit.audit(raw[0], b"changed")


def test_no_stale_receipt_or_disagreement():
    with pytest.raises(ValueError):
        audit._classify(_grid(), _grid(), [])
    grid, other = grid_with_holds(), grid_with_holds()
    _set(other, 0, 3, "different")
    with pytest.raises(ValueError):
        audit._classify(grid, other, [])


def test_output_boundary_rejects_unexpected_or_unreconciled_values():
    report = {"identifier_hold_rows": 5, "restricted_shape_counts": {"short_digits": 5},
              "held_rows_with_additional_semantic_veto": 0, "approval": False, "publications": 0}
    assert audit.validate_result(report) == report
    for changes in ({"restricted_shape_counts": {"PRIVATE": 5}},
                    {"restricted_shape_counts": {"short_digits": 4}},
                    {"approval": True}, {"extra": "PRIVATE"},
                    {"held_rows_with_additional_semantic_veto": 6}):
        with pytest.raises(ValueError):
            audit.validate_result({**report, **changes})


def test_child_failure_outputs_only_finite_stage(tmp_path, capsys):
    assert audit.main([str(tmp_path)]) == 1
    result = capsys.readouterr()
    assert "blocked" in result.out and str(tmp_path) not in result.out
    assert result.err == ""
