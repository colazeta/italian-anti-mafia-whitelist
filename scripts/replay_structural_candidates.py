"""Recheck only the eleven dated or paginated refusals from #916."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import logging
import os
from pathlib import Path
import tempfile

from review_quarantines_914 import cohort, refusal, queue, StoreConfig, EvidenceStore, client_for
from white_list_archive.parsers import successor_candidates as successor


def check(store, job, previous):
    revision = os.environ["GITHUB_SHA"]
    identity = queue._identity(job, revision)
    if identity["implementation"] == previous["identity"]["implementation"]:
        raise ValueError("No version change")
    result = queue.extract_one(job, store=store, code_revision=revision)
    receipt = queue._read_existing(store, queue._key(identity), identity)
    if (not result["private_readback"] or not receipt or receipt["publication_approved"] is not False
            or receipt["capture_manifest_sha256"] != previous["capture_manifest_sha256"]
            or receipt["capture_id"] != previous["capture_id"]):
        raise ValueError("Unverified retention")
    if not receipt["records"]:
        manifest, _, data = queue._verified_capture(store, dict(url=job["url"], state=job["capture"]))
        cfg = dict(job["config"], reference_date="", resource_url=job["url"], sha256=manifest["sha256"])
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / ("candidate"+queue._suffix(job["url"]))
            path.write_bytes(data)
            successor.parse(path, cfg)
        raise ValueError("Failed output validation")
    if ("successor_review" not in receipt["qa_flags"] or
            any(r["reference_date"] or r["source_status"] != "other_or_unknown" for r in receipt["records"])):
        raise ValueError("Unexpected interpretation")
    return dict(rows=len(receipt["records"]), held=len(receipt["diagnostics"]["held_positions"]))


def profile(job, store):
    from collections import Counter
    import pdfplumber
    _, _, data = queue._verified_capture(store, dict(url=job["url"], state=job["capture"]))
    counts = Counter()
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages[:200]:
            counts["pages"] += 1
            text = page.extract_text() or ""
            counts["text_pages"] += bool(text.strip())
            counts["digits"] += len(successor.re.findall(r"(?<!\d)[0-9]{11}(?!\d)", text))
            counts["fiscal_label"] += bool(successor.re.search("fiscale|partita iva", text, successor.re.I))
            counts["sections"] += "Sezion" in text
            for table in page.extract_tables():
                for raw in table:
                    if 1 <= len(raw) <= 24:
                        counts[f"width_{len(raw)}"] += 1
                        for i, cell in enumerate(raw):
                            token = "".join((cell or "").split())
                            if successor.re.fullmatch("[0-9]{11}", token):
                                counts[f"id_column_{i}"] += 1
                            elif any(x.isalpha() for x in token):
                                counts[f"text_column_{i}"] += 1
            if job["authority_key"] == "forli-cesena":
                for label, pattern in {
                    "form": r"modul[oi]|fac.simile|modello",
                    "applicant": r"sottoscritt[oa]|dichiara di|chiede|richiede",
                    "signature": r"firma|sottoscrizione",
                    "blanks": r"_{4,}|\.{6,}",
                    "instructions": r"istruzioni|modalit. di|come presentare",
                    "attachment": r"allegato",
                    "update": r"aggiornamento|rinnovo",
                    "privacy": r"trattamento dei dati|informativa",
                    "request": r"istanza|domanda",
                    "registry": r"elenco delle imprese|elenco delle ditte",
                    "cf": r"[A-Z]{6}\d\d[A-Z]\d\d[A-Z]\d{3}[A-Z]",
                }.items():
                    counts[label] += len(successor.re.findall(pattern, text, successor.re.I))
                counts["images"] += len(page.images)
                counts["words"] += len(text.split())
                counts["tables"] += len(page.find_tables())
            page.close()
    return dict(counts)


def main():
    logging.disable(logging.CRITICAL)
    cfg = StoreConfig.from_env()
    store = EvidenceStore(client_for(cfg), cfg)
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        cases = cohort(store)
    selected = [x for x in cases if x[2]["config"]["source_key"] in successor.ROUTES]
    if len(selected) != 11 or {x[2]["config"]["source_key"] for x in selected} != set(successor.ROUTES):
        raise ValueError("Prior cohort mismatch")
    errors = 0
    for shard, slot, job, old in selected:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = check(store, job, old)
        except Exception as exc:
            errors += 1
            result = refusal(exc)
        if job["authority_key"] in {"palermo", "forli-cesena"} and "error" in result:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result["profile"] = profile(job, store)
            info = result["profile"]
            if (job["authority_key"] == "forli-cesena" and info["pages"] == 1
                    and not any(info[k] for k in ("tables", "cf", "digits", "registry"))
                    and info["applicant"] and info["signature"] and info["blanks"] >= 3):
                # Positive evidence of an unfilled form. Do not fabricate a record.
                from white_list_archive.storage.private_observations import save_snapshot
                digest = save_snapshot(store, dict(schema_version=1, review="form_candidate",
                    capture=old["capture_manifest_sha256"], evidence=info, publication_approved=False))
                result = dict(review="form_candidate", verified=bool(digest), profile=info)
                errors -= 1
        print("successor_case", job["authority_key"], json.dumps(result, sort_keys=True))
    return int(errors > 0)


if __name__ == "__main__":
    raise SystemExit(main())
