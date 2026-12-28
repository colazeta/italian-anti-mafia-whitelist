"""Reproduce the two count-only Vicenza documentary totals from exact originals."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from depth_vicenza import profile_28
from white_list_archive.publishing.documentary_depth import vicenza_proof_counts

PROOF = Path(__file__).resolve().parents[1] / "data/publication/documentary/vicenza-2026-12-28.json"


def verify(listed, applicant):
    proof = json.loads(PROOF.read_bytes())
    counts = vicenza_proof_counts(proof)
    originals = []
    for role, path in (("listed", listed), ("applicant", applicant)):
        item = proof["roles"][role]
        with Path(path).open("rb") as source:
            raw = source.read(item["source_bytes"] + 1)
        if len(raw) != item["source_bytes"] or sha256(raw).hexdigest() != item["source_sha256"]:
            raise ValueError("Unbound original")
        originals.append(raw)
    actual = profile_28(*originals)
    if any(actual[role] != counts[role] or actual[role+"_rows"] != proof["roles"][role]["data_rows"]
           for role in counts) or actual["applicant_strict"] != counts["applicant"]:
        raise ValueError("Aggregate verification failed")
    return counts


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3:
            raise ValueError()
        counts = verify(*sys.argv[1:])
    except Exception:
        print("Vicenza documentary proof unavailable or mismatched", file=sys.stderr)
        sys.exit(1)
    print("vicenza documentary observations", json.dumps(counts, sort_keys=True))
