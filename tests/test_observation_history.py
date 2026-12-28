"""Private archive fixtures only, without external traffic."""
import gzip
import io
from types import SimpleNamespace
import pytest


@pytest.fixture
def history(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import observation_history
    return observation_history


class Memory:
    def __init__(self):
        self.items = {}
        self.client = self
        self.config = SimpleNamespace(bucket="private")

    def put_object(self, **args):
        assert args["IfNoneMatch"] == "*"
        if args["Key"] in self.items:
            error = RuntimeError()
            error.response = {"Error": {"Code": "412"}}
            raise error
        self.items[args["Key"]] = args["Body"]

    def get_object(self, **args):
        return {"Body": io.BytesIO(self.items[args["Key"]])}


def test_complete_versions_and_repeated_occurrences(history):
    store = Memory()
    rows = [{"status": "expired_observed"}]*2 + [{"status": "renewal_update_in_progress"}]
    original = history.encoded(rows)
    key = history.retain(store, "observations", original)
    assert history.retain(store, "observations", original) == key
    assert history.retain(store, "observations", history.encoded(rows[1:])) != key
    assert len(store.items) == 2 and gzip.decompress(next(iter(store.items.values()))) == original
    store.items[next(iter(store.items))] = gzip.compress(b"changed")
    with pytest.raises(ValueError):
        history.retain(store, "observations", original)


def test_reference_inventory_keeps_repeated_capture_and_missing_authority(history):
    entry = dict(capture_id="first", sha256="a"*64)
    state = {"robots": {"a": {"resources": {"url": {"capture_history": [entry, dict(entry, capture_id="second")]}}},
                        "b": {"resources": {}}}}
    result = history.capture_index(Memory(), state, "a"*40)
    assert (result["roster"], result["with_references"], result["references"]) == (2,1,2)


def test_catalogue_proves_day_when_timestamp_is_null(history, monkeypatch):
    from white_list_archive.storage import catalogue_recovery
    from white_list_archive.storage import capture_catalogue
    key = "reggio-emilia"
    meta = history.OBSERVATIONS[key]
    event = dict(sha256=meta["sha256"], captured_at=None, capture_id="legacy")
    state = {"robots": {key: {"resources": {meta["url"]: {"capture_history": [event]}}},
                        "reggio-calabria": {"resources": {}}}}
    seen = []
    def lookup(*args, **kwargs):
        seen.append(kwargs["capture_id"])
        return dict(resource_url=meta["url"], resolved_url=meta["url"], captured_at="2025-12-21"), {}
    monkeypatch.setattr(capture_catalogue, "CaptureCatalogue", lambda store: None)
    monkeypatch.setattr(catalogue_recovery, "load_catalogued_capture", lookup)
    assert history.locate(None, [state]) == {} and seen == ["legacy"]


def test_retention_selects_series_without_status_filter(history, tmp_path):
    import json
    from retain_editions import preserve
    path = tmp_path / "edition.json"
    path.write_text('{"changes":{"a":{}}}')
    rows = [dict(source_key=k, source_status=s) for k, s in (
        ("a", "expired_observed"), ("a", "renewal_update_in_progress"),
        ("b", "expired_observed"), ("a", "expired_observed"))]
    store = Memory()
    report = preserve(store, path, {}, dict(records=rows))
    assert (report["rows"], report["expired"], report["updating"]) == (3, 2, 1)
    assert json.loads(gzip.decompress(next(iter(store.items.values()))))["records"] == rows[:2]+rows[3:]


@pytest.mark.parametrize("key", ["reggio-emilia", "reggio-calabria"])
def test_source_rows_keep_coordinates_nulls_and_repeats(history, key):
    import json
    from depth_reggio import save
    store = Memory()
    pages = [[], [[["header"], *([["test", None]] * history.OBSERVATIONS[key]["count"])],
                  [["extra"]]]]
    result = save(store, key, pages)
    assert result["table_rows"] == result["distinct"] + 2
    assert result["pages_without_tables"] == 1
    assert json.loads(gzip.decompress(next(iter(store.items.values()))))["pages"] == pages
    with pytest.raises(ValueError):
        save(store, key, [[]])


def test_balance_explains_each_row_and_preserves_duplicate(history):
    import datetime as dt
    from depth_reggio import balance
    meta = dict(layout=[3, 1, 2], count=1)
    row = ["Impresa", "Sede", "01/02/2025"]
    pages = [[[["Denominazione", "Sede", "Data iscrizione"], row, row, [None]*3,
               ["Impresa", "Sede", "?"], ["x", None, None]], [["other"]]]]
    result = balance(meta, pages, [(0, i, row, dt.datetime(2025,2,1)) for i in [1,2]])
    assert [r[3] for r in result] == ["header", "distinct", "repeat", "blank",
                                     "unverified", "missing_field", "other_table"]
    assert result[1][-1] == result[2][-1] and result[1][:3] != result[2][:3]


def test_documentary_candidates_and_exceptions(history, monkeypatch):
    import datetime as dt
    import json
    from depth_reggio import candidate, exceptions
    key = "reggio-calabria"
    meta = dict(history.OBSERVATIONS[key], count=1)
    monkeypatch.setitem(history.OBSERVATIONS, key, meta)
    row = ["", "ALFA SRL", "Comune", "", "", "", "12-GEN-22", ""]
    accepted = [(0, 0, row, dt.datetime(2022,1,12))]
    for agree in (True, False):
        item = json.loads(candidate(key, accepted, {(0,0):(agree,True)}))[0][2]
        assert item["name"] == ("ALFA SRL" if agree else "")
        assert item["application"] == "2022-01-12" and not item["listed"]
        assert item["status"] == "documented_request" and not item["identifier"]
    assert exceptions(meta, [[[row]]], [[0,0,0,"unverified",None]], {(0,0):(True,False)}) == [[1,1,"date_readers"]]


@pytest.mark.parametrize("authority", ["reggio-emilia","reggio-calabria","livorno","nuoro","pavia","massa-carrara","rimini","treviso","teramo"])
def test_public_pdf_fixture(history, authority, monkeypatch):
    from white_list_archive.publishing import documentary_depth as depth, companies
    from white_list_archive.publishing.public_artifact import validate_position
    import company_index
    key = authority + "-observed-20261221"
    src = depth.pdf_source(key)
    listed = src["population_scope"] == "listed"
    expiry = authority in {"livorno","pavia"}
    status = "documented_listing" if listed else "documented_request"
    day = src["reference_date"]
    items = [[key, day, dict(position=f"{key}/{day}/{n+1}", name="ALFA SRL" if n else "",
              form="SRL" if n else "", identifier="", source_codes=[], sections=[], expiry=day if expiry else "",
              listed=day if listed and not expiry else "", application="" if listed else day,
              status=status, status_text=status)] for n in range(src["presences"])]
    from white_list_archive.publishing.source_positions import literal
    for _, _, row in items[1:]:
        row["form"] = literal(row["name"], companies)
    body = companies.encode(items)
    with pytest.raises(ValueError):
        company_index.pdf_series(key, body)
    monkeypatch.setitem(depth.PDF_SERIES, key, (*depth.PDF_SERIES[key][:4], companies.digest(body), len(body)))
    group = company_index.pdf_series(key, body)
    assert depth.source_cells(src, group) == {}
    with pytest.raises(ValueError):
        validate_position(group, dict(group["rows"][0], expiry=day,listed=day), set())


def test_same_edition_only(history):
    import company_index as ci
    from white_list_archive.publishing import companies
    from white_list_archive.publishing.public_artifact import validate_index
    group = dict(key="test-listed",authority="test",label="Test",register="ordinary",date="2026-10-10",
                 url="https://prefettura.interno.gov.it/test",population="listed",total=2)
    item = dict(identifier="12345678903",name="",form=companies.corporate_name("ALFA SRL")[0],
                status=sorted(companies.STATUS)[0],listed="",application="",expiry="",sections=[])
    group["rows"] = [dict(item),dict(item)]
    data = dict(schema_version=1,series=[group])
    updates = [[group["key"], group["date"],companies.digest(companies.encode(item)),name]
               for name in ("ALFA SRL","BETA SRL")]
    ci.complete_names(data,[[group["key"], "2025-01-01",*updates[0][2:]]])
    assert not group["rows"][0]["name"]
    with pytest.raises(ValueError):
        ci.complete_names(data,updates[:1])
    ci.complete_names(data,updates)
    assert sorted(r["name"] for r in group["rows"]) == ["ALFA SRL","BETA SRL"]
    validate_index(data)


def test_rovigo_role_groups_are_separate_and_only_aggregate():
    from white_list_archive.publishing import documentary_depth as depth, observations
    from copy import deepcopy
    listed, applicant = depth.groups("rovigo")
    baseline = observations.OBSERVATIONS["rovigo"]
    assert listed == dict(authority_key="rovigo", authority_name="Prefettura di Rovigo",
                          register_key="rovigo-white-list", source_key="rovigo-observed-20261226",
                          population_scope=baseline["role"], reference_date=baseline["observed_on"],
                          presences=baseline["count"], coverage="documentary_only",
                          date_basis="observation", source_url=baseline["url"],
                          sha256=baseline["sha256"], digest_basis="raw")
    assert applicant["source_key"] != listed["source_key"]
    assert applicant["population_scope"] == "applicant" and applicant["presences"] == 42
    assert applicant["sha256"] == "0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa"
    assert applicant["reference_date"] == listed["reference_date"] == "2026-12-26"
    assert applicant["date_basis"] == "observation"
    assert set(applicant) == set(listed)
    assert depth.source_cells(listed, None) == {"documented_listing": 285}
    assert depth.source_cells(applicant, None) == {"documented_request": 42}
    with pytest.raises(ValueError):
        depth.source_cells(applicant, {"total": 42, "rows": []})
    data = observations.append_observations(dict(series=[], total=0, authorities=0, partial_authorities=0))
    assert [s for s in data["series"] if s["authority_key"] == "rovigo"] == [applicant, listed]
    assert data["authorities"] == data["partial_authorities"] == len(observations.OBSERVATIONS)
    assert data["total"] == sum(s["presences"] for s in data["series"])
    with pytest.raises(ValueError, match="Incomplete documentary selection"):
        depth.validate(data["series"])
    depth.validate(data["series"] + [depth.savona_source(key) for key in depth.SAVONA_COUNTS]
                   + [depth.oristano_source(key) for key in depth.ORISTANO_COUNTS]
                   + [depth.venezia_source(key) for key in depth.VENEZIA_COUNTS])
    changed = deepcopy(data["series"])
    next(r for r in changed if r["source_key"] == applicant["source_key"])["presences"] = 37
    with pytest.raises(ValueError):
        depth.validate(changed)
    with pytest.raises(ValueError):
        depth.validate([r for r in data["series"] if r["source_key"] != applicant["source_key"]])
