"""Private, aggregate-only diagnostic for the exact December Rovigo pair."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import depth_rovigo as reader
from depth_siena import _fiscal

EXPECTED = dict(listed=285, listed_rows=297, applicant=37, applicant_rows=48,
                doc_body_rows=42, applicant_agree_rows=42, doc_layout_equal=1,
                doc_roles=2, doc_reader_ready=1, doc_unclassified_rows=5,
                doc_complete_rows=37, doc_duplicate_rows=0, doc_overlap_rows=0,
                valid_code=37, named=42, complete_dates=42, no_note=42)


def _require(ok):
    if not ok:
        raise ValueError("Unverified Rovigo hold audit")


def _shape(raw):
    # No correction, reconstruction, extracted identifiers or status decisions.
    if reader._identifier(raw):
        return "valid_exact_eleven_digit"
    if not raw.strip():
        return "blank"
    if re.fullmatch(r"[0-9]{11}", raw):
        return "zero_prefix" if raw[:7] == "0000000" else "checksum_failure"
    if re.fullmatch(r"[0-9]+", raw):
        return "short_digits" if len(raw) < 11 else "long_digits"
    if _fiscal(raw):
        return "literal_fiscal_checksum_valid"
    if re.fullmatch(r"[A-Za-z0-9]{16}", raw):
        return "literal_fiscal_shape_unverified"
    if len(re.findall(r"[0-9]{11}", raw)) > 1:
        return "multiple_digit_runs"
    if re.search(r"[0-9]{11}", raw):
        return "embedded_digit_run"
    return "other_nonexact"


POSITION_FLAGS = {
    "all_held_names_have_literal_shape",
    "all_held_names_unique_in_applicant_table",
    "all_held_names_without_listing_text_match",
    "all_held_dates_and_blank_status_attested",
    "all_held_rows_without_semantic_veto",
}


def _position_context(col, rows, veto):
    # This is an edition-local documentary check, not an identifier repair
    # or a legal/privacy decision. Reject text collisions conservatively;
    # neither exact matches nor their absence establish identity.
    from white_list_archive.publishing import companies, source_positions
    names = Counter(reader._token(row[col["name"]]) for row in rows)
    held = [row for row in rows if not reader._identifier(row[col["identifier"]])]
    _require(len(held) == 5)
    flags = {
        "all_held_names_have_literal_shape": all(
            source_positions.literal(row[col["name"]], companies) is not None
            for row in held),
        "all_held_names_unique_in_applicant_table": all(
            names[reader._token(row[col["name"]])] == 1 for row in held),
        "all_held_names_without_listing_text_match": all(
            not any(reader._token(row[col["name"]]) in text for text in veto)
            for row in held),
        "all_held_dates_and_blank_status_attested": all(
            reader._day(row[col["application_date"]]) and not row[col["status"]]
            for row in held),
        "all_held_rows_without_semantic_veto": all(
            not any(reader._HOLD.search(reader._token(c)) for c in row)
            and not any(reader.word._DATE.search(c) for j, c in enumerate(row)
                        if j != col["application_date"]) for row in held),
    }
    # Keep the new output boolean-only; no per-position output, code,
    # name, date, ordinal, or small-cell count is added.
    return {**flags, "source_position_context_matches": all(flags.values())}

def _classify(native, other, veto):
    receipt = reader._screen(native, other, veto)
    _require(all(receipt.get(k) == v for k, v in EXPECTED.items()))
    left, right = reader._layout(*native), reader._layout(*other)
    _require(left and right and left == right)
    col, table, okay = left
    _require(okay and len(table) == 43)
    shapes = Counter()
    held_other = 0
    for row in table[1:]:
        shape = _shape(row[col["identifier"]])
        if shape == "valid_exact_eleven_digit":
            continue
        shapes[shape] += 1
        # Independently report co-occurring semantic vetoes without repairing
        # or treating a literal fiscal-code shape as an admissible company.
        held_other += int(any(reader._HOLD.search(reader._token(c)) for c in row)
                          or any(reader.word._DATE.search(c) for j, c in enumerate(row)
                                 if j != col["application_date"]))
    _require(sum(shapes.values()) == EXPECTED["doc_unclassified_rows"])
    return {"identifier_hold_rows": EXPECTED["doc_unclassified_rows"],
            "restricted_shape_counts": dict(sorted(shapes.items())),
            "held_rows_with_additional_semantic_veto": held_other,
            "position_context": _position_context(col, table[1:], veto),
            "approval": False, "publications": 0}


def audit(listed, applicant):
    # Reuse the exact existing pin, two readers, and listing veto. Do not
    # access a new source, change the reader, or emit exception details.
    try:
        for role, raw in (("listed", listed), ("applicant", applicant)):
            digest, size = reader.word._DEC21_PINS[role]
            _require(type(raw) is bytes and len(raw) == size and sha256(raw).hexdigest() == digest)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            veto = reader._legacy(listed, applicant)
            native, other = reader.word._native(applicant), reader._writer(applicant)
            return _classify(native, other, veto)
    except Exception:
        raise ValueError("Unverified Rovigo hold audit") from None

# Use the same immutable catalogue binding that succeeded in the original
# Rovigo replay. The Word converters run in a separate process with no
# storage credentials. No source body or personal field is emitted.
def load_pair(store, folder):
    from depth_workbooks import PAIRS, pins, checked
    from white_list_archive.storage.capture_catalogue import CaptureCatalogue
    from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
    evidence = []
    for i, ((source, cid), pin) in enumerate(zip(PAIRS["rovigo"], pins("rovigo"), strict=True)):
        manifest, receipt = load_catalogued_capture(
            CaptureCatalogue(store), source_key=source, capture_id=cid)
        _require(manifest["resource_url"] == manifest["resolved_url"] == pin["url"]
                 and manifest["sha256"] == pin["sha256"]
                 and manifest["byte_size"] == pin["byte_size"]
                 and manifest["captured_at"][:10] == "2026-12-26")
        raw = checked(store.read_verified(manifest), pin)
        with (folder / f"{i}.bin").open("xb") as target:
            target.write(raw)
        evidence.append({"sha256": pin["sha256"], "byte_size": pin["byte_size"],
                         "catalogue_sha256": receipt["catalogue_record_sha256"]})
    _require(len(evidence) == 2)
    return evidence


SHAPES = {"blank", "zero_prefix", "checksum_failure", "short_digits",
          "long_digits", "literal_fiscal_checksum_valid", "literal_fiscal_shape_unverified",
          "multiple_digit_runs", "embedded_digit_run", "other_nonexact"}


def validate_result(result):
    _require(set(result) == {"identifier_hold_rows", "restricted_shape_counts",
                             "held_rows_with_additional_semantic_veto", "position_context", "approval", "publications"})
    _require(type(result["identifier_hold_rows"]) is int and result["identifier_hold_rows"] == 5
             and result["approval"] is False
             and type(result["publications"]) is int and result["publications"] == 0)
    counts = result["restricted_shape_counts"]
    _require(type(counts) is dict and counts.keys() <= SHAPES
             and all(type(v) is int and 0 < v <= 5 for v in counts.values())
             and sum(counts.values()) == 5)
    veto = result["held_rows_with_additional_semantic_veto"]
    _require(type(veto) is int and 0 <= veto <= 5)
    context = result["position_context"]
    _require(type(context) is dict and set(context) == POSITION_FLAGS | {"source_position_context_matches"}
             and all(type(value) is bool for value in context.values())
             and context["source_position_context_matches"] == all(context[k] for k in POSITION_FLAGS)
             and context["all_held_rows_without_semantic_veto"] == (veto == 0))
    return result


def review_summary(result, evidence):
    # The protected child receipt stays in memory. Public Actions logs must
    # not repeat the five-row shape histogram or further small cells.
    result = validate_result(result)
    return {"scope": "rovigo_exact_five_identifier_holds", "evidence": evidence,
            "identifier_hold_rows": result["identifier_hold_rows"],
            "position_context": result["position_context"],
            "approval": False, "publications": 0, "public_promotions": 0,
            "postgresql_writes": 0}


def main(args):
    stage = "catalogue"
    try:
        if len(args) == 1:
            folder = Path(args[0])
            result = validate_result(audit((folder / "0.bin").read_bytes(),
                                           (folder / "1.bin").read_bytes()))
        else:
            _require(not args)
            from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()), TemporaryDirectory() as root:
                cfg = StoreConfig.from_env()
                folder = Path(root)
                evidence = load_pair(EvidenceStore(client_for(cfg), cfg), folder)
                stage = "offline"
                child = subprocess.run([sys.executable, __file__, root],
                                       env={"PYTHONUTF8": "1"}, capture_output=True,
                                       timeout=300, check=True)
                result = validate_result(json.loads(child.stdout))
            result = review_summary(result, evidence)
    except Exception:
        print(json.dumps({"scope": "rovigo_exact_five_identifier_holds",
                          "status": "blocked", "stage": stage}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
