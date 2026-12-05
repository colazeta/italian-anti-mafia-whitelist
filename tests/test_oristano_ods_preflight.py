from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from white_list_archive.acquisition.oristano_ods_preflight import MIME, audit, profile_ods

SAMPLE = """<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">
<office:body><office:spreadsheet><table:table table:name="private-sheet"><table:table-header-rows>
<table:table-row><table:table-cell><text:p>private-source-value</text:p></table:table-cell></table:table-row>
</table:table-header-rows>
<table:table-row table:number-rows-repeated="2"><table:table-cell table:number-columns-repeated="3"
table:formula="private-formula" office:value="78"/></table:table-row>
<table:table-row table:number-rows-repeated="7"><table:table-cell/></table:table-row>
</table:table></office:spreadsheet></office:body></office:document-content>"""


def ods(xml=SAMPLE, mime=MIME, duplicate=False):
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        archive.writestr("mimetype", mime)
        archive.writestr("content.xml", xml)
        if duplicate:
            with pytest.warns(UserWarning):
                archive.writestr("content.xml", xml)
    return out.getvalue()


def test_physical_slots_are_bounded_and_no_cell_values_leave():
    result = profile_ods(ods())
    assert result == {"sheet_count": 1, "sheet_profiles": [{
        "physical_xml_rows": 3, "expanded_row_slots": 10, "nonempty_row_slots": 3,
        "repeated_nonempty_runs": 1, "max_populated_columns": 3, "formula_slots": 6,
    }]}
    assert "private" not in repr(result)


@pytest.mark.parametrize("pack", [b"not-ods", ods(mime=b"text/plain"), ods(duplicate=True),
                                  ods(xml='<!DOCTYPE root>' + SAMPLE),
                                  ods(xml=SAMPLE.replace('repeated="7"', 'repeated="1048577"')),
                                  ods(xml=SAMPLE.replace('repeated="3"', 'repeated="16385"'))])
def test_bad_structure_refused(pack):
    with pytest.raises(Exception):
        profile_ods(pack)


def test_one_missing_pair_does_not_verify_or_approve_the_other_edition():
    raw = ods()
    pins = {"listed": (sha256(raw).hexdigest(), len(raw)), "applicant": ("0" * 64, len(raw))}
    class Store:
        def read_digest_verified(self, key):
            return raw
    report = audit(Store(), pins)
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 1
    assert report["results"][1]["review_status"] == "original_readback_unverified"
    assert report["publication_eligible"] is report["edition_approved"] is report["privacy_approved"] is False
