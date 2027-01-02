from pathlib import Path

import pytest

from white_list_archive.persistence.source_series_registration import _context_for_source_key


def _write_registries(tmp_path: Path) -> tuple[Path, Path]:
    authorities = tmp_path / "authorities.csv"
    authorities.write_text(
        "authority_key,jurisdiction_name,region,office_type,coverage_status,notes\n"
        "test-authority,Test Province,Test Region,prefettura_utg,territorial_authority_seeded,\n",
        encoding="utf-8",
    )
    series = tmp_path / "series.csv"
    series.write_text(
        "source_series_key,authority_key,regime_code,population_scope,sector_scope,"
        "publication_model,series_url,resource_resolution_status,verified_date,notes\n"
        "test-listed,test-authority,WL-REGIME-L190-2012,listed,all,periodic_attachment,"
        "https://official.example.test/white-list,direct_series_page_resolved,2026-09-23,"
        "Synthetic test metadata only\n",
        encoding="utf-8",
    )
    return authorities, series


def test_registration_context_uses_reviewed_logical_series_not_url_identity(tmp_path: Path):
    authorities, series = _write_registries(tmp_path)
    context = _context_for_source_key(
        "test-listed", authority_csv=authorities, series_csv=series
    )
    assert context.source_series_key == "test-listed"
    assert context.authority_key == "test-authority"
    assert context.regime_code == "WL-REGIME-L190-2012"
    assert context.population_types == ("listed",)
    # RegistryContext intentionally has no locator field: a series URL is discovery
    # metadata, not the identity of an acquired document or administrative edition.
    assert not hasattr(context, "series_url")


def test_unreviewed_source_key_is_rejected(tmp_path: Path):
    authorities, series = _write_registries(tmp_path)
    with pytest.raises(ValueError, match="not present in the reviewed source-series inventory"):
        _context_for_source_key(
            "not-reviewed", authority_csv=authorities, series_csv=series
        )


def test_register_selection_separates_existing_special_series_from_ordinary(tmp_path):
    from dataclasses import replace
    from white_list_archive.acquisition.approved_snapshot_backfill import _capture_step
    from white_list_archive.persistence.capture_manifest import ensure_register, ensure_series

    authorities, series = _write_registries(tmp_path)
    ordinary = _context_for_source_key("test-listed", authority_csv=authorities, series_csv=series)
    special = replace(ordinary, source_series_key="test-reconstruction", regime_code="WL-REGIME-ER-SISMA-2012")
    ordinary_code = "WL-REGISTER-TEST-AUTHORITY-ORDINARY"

    class Cursor:
        def execute(self, sql, params):
            assert sql.strip().startswith("SELECT")
            self.params = params
            if "row_security_active" in sql:
                assert self.row is None
                assert "'source.source_series'::regclass" in sql
                assert "r.public_authority_id=%s AND g.regime_code=%s" in sql
                assert params == (special.regime_code, "authority", special.regime_code)
                return
            if params == (ordinary_code,):
                self.row = ("ordinary",)
            else:
                assert "s.series_code=%s" in sql
                assert "LEFT JOIN whitelist.white_list_register r ON r.register_id=s.register_id" in sql
                assert "LEFT JOIN whitelist.white_list_regime g ON g.regime_id=r.regime_id" in sql
                assert params == (special.source_series_key,)

        def fetchone(self):
            return self.row if self.row is not None else self.visibility

        def fetchall(self):
            if isinstance(self.row, list):
                return self.row
            return [] if self.row is None else [self.row] * self.count

    cur = Cursor()
    assert ensure_register(cur, "authority", ordinary) == "ordinary"
    valid = ("special", "authority", special.regime_code, "reconstruction", "authority", "list", "series")
    cur.row = valid
    cur.count = 2
    with pytest.raises(ValueError, match="ambiguous") as error:
        ensure_register(cur, "authority", special)
    assert _capture_step(error.value) == "special_ambiguous"
    cur.count = 1
    assert ensure_register(cur, "authority", special) == "special"
    assert ensure_register(cur, "authority", special) == "special"
    assert cur.params == (special.source_series_key,)
    for index, value in [(1, "other"), (2, ordinary.regime_code), (3, ordinary_code),
                         (4, "other"), (5, "other")]:
        cur.row = valid[:index] + (value,) + valid[index + 1:]
        with pytest.raises(ValueError, match="special-regime"):
            ensure_register(cur, "authority", special)
    cur.row = None
    cur.visibility = None
    with pytest.raises(ValueError, match="special-regime"):
        ensure_register(cur, "authority", special)
    with pytest.raises(ValueError) as error:
        ensure_series(cur, "authority", "special", special)
    assert _capture_step(error.value) == "special_series_missing"

    for rls in (True, False):
        for regime, register, label in [
            (False, False, "no_regime"),
            (True, False, "no_register"),
            (True, True, "register_visible"),
        ]:
            cur.visibility = (rls, regime, register)
            expected = "special_series_missing_" + ("rls_" if rls else "") + label
            with pytest.raises(ValueError, match="special-regime") as error:
                ensure_register(cur, "authority", special)
            assert _capture_step(error.value) == expected
            with pytest.raises(ValueError, match="special-regime") as error:
                ensure_series(cur, "authority", "special", special)
            assert _capture_step(error.value) == expected

    unlinked = (None, None, None, None, *valid[4:])
    no_regime = (*valid[:2], None, *valid[3:])
    for candidate, expected in [
        (unlinked, "special_register_missing"),
        (no_regime, "special_regime_missing"),
        ([valid, unlinked], "special_ambiguous"),
        ([no_regime, valid], "special_ambiguous"),
    ]:
        cur.row = candidate
        with pytest.raises(ValueError, match="special-regime") as error:
            ensure_register(cur, "authority", special)
        assert _capture_step(error.value) == expected
        with pytest.raises(ValueError, match="special-regime") as error:
            ensure_series(cur, "authority", "special", special)
        assert _capture_step(error.value) == expected

    cur.row = valid
    assert ensure_series(cur, "authority", "special", special) == "series"
    with pytest.raises(ValueError) as error:
        ensure_series(cur, "authority", "previous", special)
    assert _capture_step(error.value) == "special_incompatible"
    cur.row = (*valid[:4], "other", *valid[5:])
    with pytest.raises(ValueError) as error:
        ensure_series(cur, "authority", "special", special)
    assert _capture_step(error.value) == "special_incompatible"
    assert _capture_step(ValueError("Missing special-regime register binding")) == "unknown"


@pytest.mark.parametrize(
    "case, expected",
    [
        ("series", "inventory_series_missing"),
        ("blank", "inventory_binding_missing"),
        ("authority", "inventory_authority_missing"),
        ("duplicate_series", "inventory_duplicate_key"),
        ("duplicate_authority", "inventory_duplicate_key"),
    ],
)
def test_inventory_failure_is_bounded_and_local(tmp_path, case, expected):
    from white_list_archive.acquisition.approved_snapshot_backfill import _capture_step

    authorities, series = _write_registries(tmp_path)
    key = "test-listed"
    if case == "series":
        key = "unreviewed"
    elif case in {"blank", "authority"}:
        target = " " if case == "blank" else "unreviewed"
        series.write_text(
            series.read_text(encoding="utf-8").replace("test-authority", target),
            encoding="utf-8",
        )
    else:
        path = series if case == "duplicate_series" else authorities
        row = path.read_text(encoding="utf-8").splitlines()[1]
        with path.open("a", encoding="utf-8") as handle:
            handle.write(row + "\n")
    with pytest.raises(ValueError) as error:
        _context_for_source_key(key, authority_csv=authorities, series_csv=series)
    assert _capture_step(error.value) == expected
    assert _capture_step(type(error.value)("untrusted")) == "unknown"


def test_other_duplicate_inventory_keys_do_not_block_selected_series(tmp_path):
    authorities, series = _write_registries(tmp_path)
    for path in (authorities, series):
        row = path.read_text(encoding="utf-8").splitlines()[1]
        with path.open("a", encoding="utf-8") as handle:
            handle.write((row.replace("test-", "other-") + "\n") * 2)
    context = _context_for_source_key("test-listed", authority_csv=authorities, series_csv=series)
    assert context.authority_key == "test-authority"


@pytest.mark.parametrize("authority", ["other-authority", "", "test-authority "])
def test_transform_authority_must_match_inventory_before_sql(tmp_path, authority):
    from white_list_archive.persistence.source_series_registration import ensure_registered_source_series

    authorities, series = _write_registries(tmp_path)
    with pytest.raises(ValueError, match="Configured authority conflicts"):
        ensure_registered_source_series(
            object(), source_key="test-listed", authority_csv=authorities,
            series_csv=series, expected_authority_key=authority,
        )


def test_matching_transform_authority_reaches_registration(tmp_path):
    from white_list_archive.persistence.source_series_registration import ensure_registered_source_series

    class RegistrationStarted(Exception):
        pass

    class Connection:
        def cursor(self):
            raise RegistrationStarted

    authorities, series = _write_registries(tmp_path)
    with pytest.raises(RegistrationStarted):
        ensure_registered_source_series(
            Connection(), source_key="test-listed", authority_csv=authorities,
            series_csv=series, expected_authority_key="test-authority",
        )
