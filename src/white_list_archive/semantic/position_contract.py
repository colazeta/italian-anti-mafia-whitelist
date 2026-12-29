"""Edition and page-count checks shared by the private position readers."""
from typing import NamedTuple


class Edition(NamedTuple):
    authority: str
    register: str
    role: str
    parser: str
    day: str
    count: int
    sha: str

    def matches(self, cfg):
        return type(cfg.get("expected_source_rows")) is int and self == (
            cfg.get("authority_key"), cfg.get("register_key"), cfg.get("population_scope"),
            cfg.get("parser"), cfg.get("reference_date"), cfg["expected_source_rows"],
            cfg.get("sha256"),
        )


def _pages(batch, cfg, key, pages):
    counts = batch.diagnostics[key]
    if (batch.diagnostics["parser"] != cfg["parser"] or not isinstance(counts, list)
            or len(counts) != pages or any(type(n) is not int or n < 0 for n in counts)
            or sum(counts) != len(batch.records)):
        raise ValueError("Invalid page profile")
    return [[f"p{p}"] for p, count in enumerate(counts, 1) for _ in range(count)]
