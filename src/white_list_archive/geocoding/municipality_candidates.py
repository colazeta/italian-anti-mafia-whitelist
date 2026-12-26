"""Private, read-only geography candidates for national research.

The reference describes one Istat vintage. It does not reconstruct historical
boundaries. Never infer a municipality from the publishing authority.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import re

from .anncsu_linkage import CivicParse, canonical_street_key, parse_street_and_civic
from .italian_address import (
    MunicipalityPrefixMatcher, MunicipalityRecord, PROVINCE_MARKER_RE, _token_spans,
)

RULESET = "istat-office-candidates-v1"
PLATE = re.compile(r"\(\s*([A-Za-z]{2})\s*\)\s*$")
SEPARATORS = " ,;–—-\t\n\r"
# A CAP is only a structural separator. Never derive a territory from it.
CAP = re.compile(r"[,;–—-]\s*[0-9]{5}$")
CIVIC_MARKER = re.compile(
    r"(?i)(?:,\s*|\s+)(?:n\s*[.°º]|num\.|numero)\s*"
    r"([0-9]{1,5}(?:\s*[/\-]\s*[a-z])?)$"
)


@dataclass(frozen=True)
class Territory:
    municipality: MunicipalityRecord
    region_code: str
    nuts3_2024: str
    istat_version: str
    crosswalk_sha256: str


@dataclass(frozen=True)
class Candidate:
    status: str
    territory: Territory | None = None
    street: str = field(default="", repr=False)
    marker_removed: bool = False
    ruleset: str = RULESET

    @property
    def civic(self) -> CivicParse:
        return parse_street_and_civic(self.street)

    @property
    def typed_street_key(self) -> str:
        return canonical_street_key(self.civic.street_text)


def _street(text: str) -> tuple[str, bool]:
    """Accept only a typed street with a name. Keep routes and ranges intact."""
    if (any(c in text for c in "();") or re.search(r"\b[0-9]{5}\b", text)
            or re.search(r"[0-9]\s*[,–—-]\s*[0-9]+$", text)):
        return "", False
    marker = CIVIC_MARKER.search(text)
    if marker:
        text = text[:marker.start()].rstrip(" ,") + " " + marker[1]
    civic = parse_street_and_civic(text)
    key = canonical_street_key(civic.street_text)
    if (not key or key.startswith("unspecified|") or "," in civic.street_text
            or re.search(r"\s[–—-]\s", civic.street_text)):
        return "", False
    return text, bool(marker)


class OfficeMatcher:
    """Compare exact names at either end without changing the frozen pilot."""

    def __init__(self, istat_csv: Path, istat_manifest: Path):
        manifest = json.loads(istat_manifest.read_bytes())
        raw = istat_csv.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        pin = manifest["crosswalk_csv"]
        if (manifest["provider"] != "ISTAT" or digest != pin["sha256"]
                or len(raw) != pin["bytes"]):
            raise ValueError("Istat reference identity mismatch")
        self.version = date.fromisoformat(manifest["provider_version"]).isoformat()
        self.sha256 = digest
        self.units: dict[str, Territory] = {}
        self.names: dict[tuple[str, ...], dict[str, Territory]] = {}
        for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
            code, region, nuts = row["municipality_code"], row["region_code"], row["nuts3_2024"]
            if (not re.fullmatch(r"[0-9]{6}", code) or code in self.units
                    or not re.fullmatch(r"[0-9]{2}", region)
                    or not re.fullmatch(r"IT[A-Z0-9]{3}", nuts)
                    or not re.fullmatch(r"[A-Z]{2}", row["province_plate"])
                    or not re.fullmatch(r"[A-Z][A-Z0-9]{3}", row["cadastral_code"])
                    or not row["municipality_name_it"] or not row["region_name"]):
                raise ValueError("Invalid or duplicate Istat municipality")
            record = MunicipalityRecord(
                code, row["municipality_name"], row["municipality_name_it"],
                row["province_plate"], row["region_name"], row["cadastral_code"],
            )
            unit = self.units[code] = Territory(record, region, nuts, self.version, digest)
            for name in (record.municipality_name, record.municipality_name_it):
                key = tuple(t for t, _, _ in _token_spans(name))
                if key:
                    self.names.setdefault(key, {})[code] = unit
        if not self.units or len(self.units) != manifest["municipality_count"]:
            raise ValueError("Istat municipality count mismatch")
        self.lengths = sorted({len(k) for k in self.names}, reverse=True)
        self.baseline = MunicipalityPrefixMatcher(u.municipality for u in self.units.values())

    def _candidate(self, key: tuple[str, ...], plate: str, street: str, method: str) -> Candidate:
        options = self.names[key].values()
        if plate:
            options = [u for u in options if u.municipality.province_plate == plate.upper()]
            if not options:
                return Candidate("province_mismatch")
        if len(options) != 1:
            return Candidate("ambiguous_municipality")
        unit = next(iter(options))
        if not street:
            return Candidate("municipality_only", unit)
        street, cleaned = _street(street)
        if not street:
            return Candidate("unresolved_street")
        return Candidate(method, unit, street, cleaned)

    def match(self, source_address: str, *, country_code: str = "") -> Candidate:
        if country_code and country_code.strip().upper() != "IT":
            return Candidate("outside_italy")
        text = (source_address or "").strip()
        if not text:
            return Candidate("blank")
        if re.match(r"^[0-9]{5}\s+", text):
            # A leading postal code is only supported for CAP + town + (plate).
            plate = PLATE.search(text)
            if plate:
                key = tuple(t for t, _, _ in _token_spans(text[5:plate.start()]))
                if key in self.names:
                    return self._candidate(key, plate[1], "", "municipality_only")
            return Candidate("unresolved")
        spans = _token_spans(text)
        if not spans:
            return Candidate("no_tokens")
        tokens = tuple(t for t, _, _ in spans)
        # Viale and Contrada are both real municipality names and road types.
        # Do not route all streets beginning with these words to those towns.
        for n in self.lengths:
            key = tokens[:n]
            if n > len(tokens) or key not in self.names:
                continue
            tail = text[spans[n - 1][2]:]
            marker = PROVINCE_MARKER_RE.match(tail)
            if marker:
                tail = tail[marker.end():]
            elif key in {("viale",), ("contrada",)}:
                break
            return self._candidate(
                key, marker[1] if marker else "", tail.strip(SEPARATORS + "'’"), "prefix"
            )

        marker = PLATE.search(text)
        if marker:
            text = text[:marker.start()].rstrip()
            spans = _token_spans(text)
            tokens = tuple(t for t, _, _ in spans)
        for n in self.lengths:
            key = tokens[-n:]
            if n >= len(tokens) or key not in self.names:
                continue
            head = text[:spans[-n][1]].rstrip()
            cap = CAP.search(head)
            if cap:
                head = head[:cap.start()].rstrip()
            separated = head.endswith((",", ";", "–", "—", "-"))
            street = head.rstrip(SEPARATORS)
            if not street:
                break
            # A street named after a town is insufficient. Require a clear
            # boundary and at least one of a civic, CAP or province marker.
            result = self._candidate(key, marker[1] if marker else "", street, "suffix")
            if not result.territory:
                return result
            if result.civic.status in {"civic", "explicit_no_civic"}:
                if separated or marker or cap:
                    return result
            elif cap or (marker and separated):
                return result
            break
        return Candidate("unresolved")
