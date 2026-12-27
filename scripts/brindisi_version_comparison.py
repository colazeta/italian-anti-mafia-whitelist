"""Protected December applicant comparison. No changes to parser pins or approvals."""

import hashlib
import io
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

DAY = "2026-12-18"
SERIES = "brindisi-applicants"
OLD_REVISION = "29ccf467cdfc82c31f10fc609cc1a5d355d444d3"
TRIAL = "d0755f8ab2aa98ee39c9837401c4913c28dd3ca9cf9ee432828e1b09a5628a04"
OLD = (334162, "a359ba6b7c90582aa81f7efb628381420f1af91a49540c0e2dd2ed16852c34b1")
NEW = (334164, "4452fabf8e1fc9b27a8403330ab4539a593c1289f46f249547b42b3c29cf42b3")


def _check(source, raw, pin):
    if (
        source["authority_key"] != "brindisi"
        or source["register_key"] != "brindisi-ordinary"
        or source["source_key"] != SERIES
        or source["population_scope"] != "applicant"
        or source["parser"] != "brindisi_applicants"
        or source["reference_date"] != DAY
        or source.get("approval_mode", "raw_sha256") != "raw_sha256"
        or source.get("resources")
        or source["sha256"] != pin[1]
        or (len(raw), hashlib.sha256(raw).hexdigest()) != pin
    ):
        raise ValueError("Unbound PDF comparison")


def _poppler(raw, *args):
    return subprocess.run(
        list(args),
        input=raw,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=20,
    ).stdout


def _view(raw):
    import pdfplumber

    from white_list_archive.parsers import brindisi_tables as b

    pages = _poppler(raw, "pdftotext", "-layout", "-enc", "UTF-8", "-", "-").split(
        b"\f"
    )
    if not pages[-1].strip():
        pages.pop()
    if len(pages) != 3 or any(not page.strip() for page in pages):
        raise ValueError("Incomplete second extraction")
    rasters, cells, bands = [], {}, Counter()
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if len(pdf.pages) != 3:
            raise ValueError("Unexpected page count")
        for n, page in enumerate(pdf.pages, 1):
            if not 840 <= page.width <= 843:
                raise ValueError("Unexpected width")
            if n == 1:
                b._validate_applicant_header(page, SERIES)
            rendered = _poppler(
                raw,
                "pdftoppm",
                "-singlefile",
                "-scale-to",
                "1800",
                "-f",
                str(n),
                "-l",
                str(n),
                "-",
            )
            if not rendered.startswith(b"P6\n"):
                raise ValueError("Missing raster")
            rasters.append(hashlib.sha256(rendered).digest())
            words = page.extract_words(
                x_tolerance=1,
                y_tolerance=2,
                keep_blank_chars=False,
                use_text_flow=False,
            )
            tables = page.find_tables()
            if not tables:
                raise ValueError("Missing table")
            for t, table in enumerate(tables):
                for i, (row, values) in enumerate(
                    zip(table.rows, table.extract(), strict=True)
                ):
                    for j, (box, value) in enumerate(
                        zip(row.cells, values, strict=True)
                    ):
                        cells[n, t, i, j] = (box, value)
                    _, top, _, bottom = row.bbox
                    fields = {
                        k: b._band_text(words, left, right, top, bottom)
                        for k, (left, right) in b._APPLICANT_BANDS.items()
                    }
                    # Include every non-empty band, including headings and residuals.
                    # Never infer the number of new applications from a grid.
                    if any(fields.values()):
                        bands[
                            tuple(
                                fields[k]
                                for k in (
                                    "name",
                                    "office",
                                    "secondary_office",
                                    "identifier",
                                    "activity",
                                    "application",
                                    "outcome",
                                )
                            )
                        ] += 1
            page.close()
    if not cells or not bands:
        raise ValueError("Empty grid")
    return pages, rasters, cells, bands


def _counts(before, after, prior):
    pages, images, cells, bands = before
    other_pages, other_images, other_cells, other_bands = after
    shared = cells.keys() & other_cells.keys()
    return dict(
        pages_compared=len(pages),
        changed_text_pages=sum(a != b for a, b in zip(pages, other_pages, strict=True)),
        changed_raster_pages=sum(
            a != b for a, b in zip(images, other_images, strict=True)
        ),
        shared_cell_positions=len(shared),
        changed_cell_geometry=sum(cells[k][0] != other_cells[k][0] for k in shared),
        changed_cell_values=sum(cells[k][1] != other_cells[k][1] for k in shared),
        added_cell_positions=len(other_cells.keys() - cells.keys()),
        removed_cell_positions=len(cells.keys() - other_cells.keys()),
        removed_band_occurrences=sum((bands - other_bands).values()),
        added_band_occurrences=sum((other_bands - bands).values()),
        reviewed_occurrences=sum(prior.values()),
        matched_in_original=sum((prior & bands).values()),
        matched_in_replacement=sum((prior & other_bands).values()),
    )


def compare_applicants(source, raw, store, frozen_state, indexed, verified, digest):
    """The caller already verified the new capture at the current frozen revision."""
    _check(source, raw, NEW)
    trial = json.loads(
        Path("data/publication/archive_trials/brindisi-2026-12-18.json").read_bytes()
    )
    if digest(trial) != TRIAL or trial["robot_revision"] != OLD_REVISION:
        raise ValueError("Trial changed")
    (old,) = [s for s in trial["config"]["sources"] if s["source_key"] == SERIES]
    if old["sha256"] != OLD[1] or old["resource_url"] == source["resource_url"]:
        raise ValueError("Unexpected original")
    snapshot = frozen_state(OLD_REVISION)["robots"]["brindisi"]
    entry = indexed(snapshot, SERIES, old, DAY)
    manifest, _, previous = verified(store, dict(url=old["resource_url"], state=entry))
    if manifest["http_status"] != 200 or manifest["source_key"] != SERIES:
        raise ValueError("Invalid earlier receipt")
    _check(old, previous, OLD)
    # Only the independently reviewed original may enter the dated reader.
    from white_list_archive.parsers import brindisi_december

    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "original.pdf"
        path.write_bytes(previous)
        records = brindisi_december.parse(path, old).records
    prior = Counter()
    for r in records:
        fields = r["source_fields"]
        dates = fields["application_date_raw_variants"]
        outcome = r["outcome_raw"]
        prior[
            (
                r["name"],
                r["registered_office"],
                r["secondary_office"],
                r["identifier_field_raw"],
                fields["requested_activities_source"],
                dates[0] if dates else "",
                "" if outcome == "richiedente iscrizione" else outcome,
            )
        ] += 1
    return _counts(_view(previous), _view(raw), prior)
