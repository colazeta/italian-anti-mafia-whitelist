"""Exact archived landing/attachment association, not edition approval.

Only finite aggregate flags leave the protected review. An attachment URL,
filename, HTTP timestamp or a landing-page date alone is not an edition date.
"""
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
import re
from urllib.parse import urljoin

HOST = "https://prefettura.interno.gov.it"
MAX_HTML = 250_000
MAX_ATTACHMENT = 2_500_000
MAX_ANCHORS = 10_000
MAX_LABEL = 2_000

# Exact current robot-state originals, 2026-12-03, blob 2bb6193c586f51d79d18333a7fca4ea2db47f32d.
# These dates are candidate clues only; None means no known explicit edition date.
PINS = {
    "reggio-calabria": (
        (HOST + "/it/prefetture/reggio-calabria/evidenza/white-list",
         "6e05ce9be3b175af411653e69e1625411e365b9d0ab271713e0907981c9a9b2e", 133301),
        (
            ("listed", HOST + "/sites/default/files/0/2026-12/white-list-foglio-unico-nuove-attivita-02-dic-2026.pdf",
             "446975a169f90c9d0200be0eaa73965e4d8cec0a4cbef3a40a2f96491c12893b", 283916, "2026-12-02"),
            ("applicant", HOST + "/sites/default/files/0/2026-12/elenco-richieste-iscrizioni-white-list-foglio-del-02-dic-2026.pdf",
             "d559adfd3b22549b9f617186f7e8b7330af15ae243c86b31180d969ba7e4374c", 351388, "2026-12-02"),
        ),
    ),
    "catanzaro": (
        (HOST + "/it/prefetture/catanzaro/provvedimenti-whitelist-elenchi",
         "8953a57fb0661d0dfe86f7e6cbbd0c082b4377e0cef6c5ec8c8e83b285ddcce7", 85587),
        (
            ("listed", HOST + "/sites/default/files/0/2026-12/elencoditteiscritteinwhitelistal01122026.pdf",
             "3d49fab86c02f2fb1919bdff6face3ba38915e6c63ed931545902616dfdf6a5b", 639327, "2026-12-01"),
            ("applicant", HOST + "/sites/default/files/0/2026-12/elencoditterichiedentiiscrizioneinwhitelistal01122026.pdf",
             "9b2dd56852019eeaca5d68365ecb0953b893d909792a871b6a573efbf0c4bd31", 327878, "2026-12-01"),
        ),
    ),
    "rieti": (
        (HOST + "/it/prefetture/rieti/evidenza/white-list",
         "688c8ae5f632c350590a7e206dbd67a63c2687824972e99fdb6f9afeebf08833", 118492),
        (
            ("listed", HOST + "/sites/default/files/7/2026-12/iscritti-new.xlsx",
             "ac66f4ef718f630bf4467714845d94c32d4f5bdbb39027b64ac6395ad2553105", 50427, None),
            ("applicant", HOST + "/sites/default/files/7/2026-12/richiedenti-iscrizione-new.xlsx",
             "0e1d6ea01ae0e9d2e5daeaac0d74f870675692a46d05ba7c3ea937e4bf125443", 46469, None),
        ),
    ),
    "perugia": (
        (HOST + "/it/prefetture/perugia/evidenza/white-list",
         "e4ad6ae267a4714550d5112175d06c90baed9d1a85bd70cdfd2505b2a0d9eefc", 118870),
        (
            ("listed", HOST + "/sites/default/files/0/2026-11/elenco-delle-imprese-iscritte-white_list_perugia_2.pdf",
             "4c0274951f6bc4297fe98180e30e3d801e4a3a2e2e46f31b740984d5059635f2", 2294329, "2026-11-26"),
            ("applicant", HOST + "/sites/default/files/0/2026-11/elenco-delle-imprese-richiedenti-l-iscrizione_2.pdf",
             "db4c88c0ed01e440e4493c44e2c2716e1280a1b2241a587bcee6c604fd5a694b", 1910724, "2026-11-26"),
        ),
    ),
}


# Separate current pairs from robot-state 45f954a104059e12906f28b78a747597db38d6d3
# (state blob 57d8080e5114bf65f164def47fa53525a447db55). No capture-date inference.
CURRENT_ROBOT_REVISION = "45f954a104059e12906f28b78a747597db38d6d3"
CURRENT_PINS = {
    "genova": (
        (HOST + "/it/prefetture/genova/elenco-imprese-iscritte-white-list",
         "1da295ee643dc3ecef586c31b77056ef9641fce60a39050ba836a18086c0d491", 87920),
        (
            ("listed", HOST + "/sites/default/files/0/2026-12/wl-03-12-26.pdf",
             "f0ec14e666044c35b5edcc6981bac215a0b333d4ee1a1a6e3b85594847a1c64d", 1031388, "2026-12-03"),
            ("applicant", HOST + "/sites/default/files/0/2026-12/sez-richiedenti-03-12-26.pdf",
             "08017a8da23704f548fe52e68a9613c77ff69dcf6882a158f9333ece09fc3b11", 341102, "2026-12-03"),
        ),
    ),
    "cagliari": (
        (HOST + "/it/prefetture/cagliari/evidenza/white-list",
         "5c0f2ac247f4ad673d16dc3d9084df3316df92de0ec72ecb5d533c4f21a7643b", 116965),
        (
            ("listed", HOST + "/sites/default/files/1/2026-12/white-list-elenco-ditte-iscritte-al-30-novembre-2026.pdf",
             "4e4a32c92e1b765748b84e4fdaca82165792e4155b4b466b55d0f6bd63b1e2db", 1515270, "2026-11-30"),
            ("applicant", HOST + "/sites/default/files/1/2026-12/white-list-elenco-ditte-richiedenti-iscrizione-al-30-novembre-2026.pdf",
             "4459f1c2614ae879f84df62984aba03145fa616f224b215a8787c68d1737debe", 107014, "2026-11-30"),
        ),
    ),
    "vicenza": (
        (HOST + "/it/prefetture/vicenza/evidenza/white-list",
         "c7430ef74374830c2b89aa42b8959ecebfa1a9feb140fcac9d97308637fa9973", 117347),
        (
            ("listed", HOST + "/sites/default/files/85/2026-12/antimafia-white_list-imprese_iscritte.xlsx",
             "a1855d994e1ca2928a1cf585f1d3f337d31eb316f5fd2bc60c0cd2ae0195b9bd", 67572, None),
            ("applicant", HOST + "/sites/default/files/85/2026-12/antimafia-white-list-imprese-richiedenti_0.xlsx",
             "772b1093ad414f4e3bab2afca4cd9a8c85deb7279bf937b268ce56d005b07da7", 10931, None),
        ),
    ),
    "rovigo": (
        (HOST + "/it/prefetture/rovigo/evidenza/white-list",
         "8091e2821faca467cab57bf53761bdea3c19f38d44d82288773c1f516eb315c3", 145987),
        (
            ("listed", HOST + "/sites/default/files/0/2026-11/elenco-ditte-iscritte-wl_3.doc",
             "d7aceb212d54ce17511d1a50a81233688e9b834a9107f7047c29366212d71acf", 486400, None),
            ("applicant", HOST + "/sites/default/files/0/2026-11/elenco-ditte-richiedenti-iscrizione-wl_3.doc",
             "30dd29db04f8a80530682fb29ff767e07c709e8723b8fdd8f9c935a3101d0387", 109056, None),
        ),
    ),
}


class _Anchors(HTMLParser):
    def __init__(self, base, targets):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.targets = set(targets)
        self.labels = {target: [] for target in targets}
        self.current = None
        self.parts = []
        self.length = 0
        self.count = 0
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag != "a" or self.hidden:
            return
        if self.current is not None:
            raise ValueError("Nested target anchor")
        self.count += 1
        if self.count > MAX_ANCHORS:
            raise ValueError("HTML anchor bound")
        href = dict(attrs).get("href")
        if href:
            resolved = urljoin(self.base, href)
            if resolved in self.targets:
                self.current = resolved
                self.parts = []
                self.length = 0

    def handle_data(self, data):
        if self.current is not None and not self.hidden:
            self.length += len(data)
            if self.length > MAX_LABEL:
                raise ValueError("HTML label bound")
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if tag == "a" and self.current is not None and not self.hidden:
            self.labels[self.current].append(" ".join(" ".join(self.parts).casefold().split()))
            self.current = None
            self.parts = []


def _population_label(label):
    # Filename text alone is never a human-readable date attribution.
    if re.search(r"\.(?:pdf|xlsx?|docx?|ods)\s*$", label):
        return None
    applicant = bool(re.search(r"\brichiedent[ie]\b|\brichieste?\s+(?:di\s+)?iscrizion[ei]\b", label))
    # The singular alone is authority-specific. See capture_bindings.reviewed_label.
    listed = bool(re.search(r"\biscritt[ei]\b|\belenchi\s+dei\s+fornitori\b", label))
    if applicant and listed:
        return "ambiguous_combined"
    return "applicant" if applicant else "listed" if listed else None


def _date_label(label, expected):
    if expected is None:
        return False
    d = date.fromisoformat(expected)
    months = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
              "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")
    numeric = rf"(?<!\d)0?{d.day}\s*[/.-]\s*0?{d.month}\s*[/.-]\s*{d.year}(?!\d)"
    written = rf"(?<!\d)0?{d.day}\s+{months[d.month - 1]}\s+{d.year}(?!\d)"
    population = r"(?:iscritt[ei]|richiedent[ie](?:\s+(?:l['’]\s*)?iscrizion[ei])?)"
    population_as_at = rf"{population}(?:\s+in\s+white\s+list)?\s+al"
    # Require explicit update/edition wording, not a document filename or bare date.
    return bool(re.search(
        rf"\b(?:aggiornat[oaie]\s+(?:all['’]|al)|aggiornamento\s*(?:al|del|:)|del|edizione\s*(?:del|:)|{population_as_at})\s*(?:{numeric}|{written})",
        label))


def review_html(raw, base, attachments):
    if len(raw) > MAX_HTML:
        raise ValueError("HTML size bound")
    p = _Anchors(base, [pin[1] for pin in attachments])
    p.feed(raw.decode("utf-8", errors="strict"))
    p.close()
    if p.current is not None:
        raise ValueError("Unclosed target anchor")
    results = []
    for population, url, digest, size, expected in attachments:
        labels = p.labels[url]
        matches = [label for label in labels if _population_label(label) == population]
        conflicts = sum(_population_label(label) not in {None, population} for label in labels)
        results.append({
            "population": population, "attachment_sha256": digest,
            "attachment_bytes": size, "matched_exact_attachment_anchors": len(labels),
            "population_label_matches": len(matches), "conflicting_population_labels": conflicts,
            "explicit_candidate_date_label_matches": sum(_date_label(label, expected) for label in matches),
            "date_clue_checked": expected is not None,
        })
    return results


def _read(store, digest, size, limit):
    if not 0 < size <= limit:
        raise ValueError("Pinned size outside bound")
    raw = store.read_digest_verified(digest)
    if not isinstance(raw, bytes) or len(raw) != size or sha256(raw).hexdigest() != digest:
        raise ValueError("Pinned original identity mismatch")
    return raw


def audit(store, pins=PINS):
    results = []
    for authority, (landing, attachments) in pins.items():
        url, digest, size = landing
        item = {"authority": authority, "landing_sha256": digest, "landing_bytes": size,
                "landing_readback_verified": False}
        try:
            raw = _read(store, digest, size, MAX_HTML)
            item["landing_readback_verified"] = True
            rows = review_html(raw, url, attachments)
        except Exception as exc:
            item["landing_error_type"] = type(exc).__name__
            rows = [{"population": pin[0], "attachment_sha256": pin[2],
                     "attachment_bytes": pin[3]} for pin in attachments]
        for row, (_, _, attachment_sha, attachment_size, _) in zip(rows, attachments, strict=True):
            try:
                _read(store, attachment_sha, attachment_size, MAX_ATTACHMENT)
                row["attachment_readback_verified"] = True
            except Exception as exc:
                row["attachment_readback_verified"] = False
                row["attachment_error_type"] = type(exc).__name__
        item["results"] = rows
        item["exact_pair_linked_to_verified_landing"] = (
            item["landing_readback_verified"] and len(rows) == 2 and
            {row["population"] for row in rows} == {"listed", "applicant"} and
            all(row["attachment_readback_verified"] and
                row.get("matched_exact_attachment_anchors", 0) > 0 and
                not row.get("conflicting_population_labels", 0) for row in rows)
        )
        if (authority == "reggio-calabria" and (landing, attachments) == PINS[authority]
                and item["exact_pair_linked_to_verified_landing"]):
            from .dec10_candidate_readback import selected_from_environment
            from .reggio_december_comparison import local_dates, MARKER
            if selected_from_environment(marker=MARKER):
                try:
                    item["reggio_local_date_counts"] = local_dates(raw, url, attachments)
                except Exception as exc:
                    item["reggio_local_date_error_type"] = type(exc).__name__
        results.append(item)
    return {
        "scope": "dec03_exact_landing_attachment_pair_provenance",
        "review_only": True, "authorities_reviewed": len(results),
        "exact_pairs_linked": sum(x["exact_pair_linked_to_verified_landing"] for x in results),
        "landing_readbacks_verified": sum(x["landing_readback_verified"] for x in results),
        "attachment_readbacks_verified": sum(row["attachment_readback_verified"]
                                             for x in results for row in x["results"]),
        "official_edition_date_approved": False, "source_edition_approved": False,
        "privacy_approved": False, "public_release_eligible": False,
        "postgresql_writes": 0, "public_promotions": 0, "results": results,
    }


def audit_current(store):
    """Read current exact pairs separately from the 3 December evidence."""
    return {**audit(store, CURRENT_PINS),
            "scope": "dec04_exact_landing_attachment_pair_provenance",
            "robot_revision": CURRENT_ROBOT_REVISION}


# Two distinct captured landing snapshots, never transfer a date or QA between editions.
# The 30 November pair was captured before the 4 December update (robot-state
# 45f954a...); the 4 December pair is newly recorded in 27fb75a....
ALESSANDRIA_LANDING_PINS = (
    ("45f954a104059e12906f28b78a747597db38d6d3", "2026-11-30", {
        "alessandria": (
            (HOST + "/it/prefetture/alessandria/evidenza/white-list",
             "6f6298ae0884f5d072e01616a7cfd383e0625420c2e88fc96b838f07c776bd9b", 114033),
            (
                ("listed", HOST + "/sites/default/files/14/2026-11/white-list-30-novembre-2026.pdf",
                 "99267e31da086c128faacd681d60491668f6dfb23dc1888a5d83ce01a804380d", 1322794, "2026-11-30"),
                ("applicant", HOST + "/sites/default/files/14/2026-11/elenco-imprese-richiedenti-iscrizione-in-white-list-30-novembre-2026.pdf",
                 "8fe9a58c82e54b4ea9dc1ede9740f3bae4736d247dbee8629eee295c583f193b", 159812, "2026-11-30"),
            ),
        ),
    }),
    ("27fb75ad1750f7d7f5211344fe3dcdc910d6be89", "2026-12-04", {
        "alessandria": (
            (HOST + "/it/prefetture/alessandria/evidenza/white-list",
             "aa8f05c4e7b635bafe0dc3c8550908aef393da42604c105c704865079f9fde59", 114026),
            (
                ("listed", HOST + "/sites/default/files/14/2026-12/white-list-4-dicembre-2026.pdf",
                 "facdea91811faa206932a2dc083f98f40a4e64b71f253ebc57242c457722fc8f", 1323068, "2026-12-04"),
                ("applicant", HOST + "/sites/default/files/14/2026-12/elenco-imprese-richiedenti-iscrizione-in-white-list-4-dicembre-2026.pdf",
                 "49025d59acc38a0a70f45a636ed655d3448e0779be2106d78a7917d62048cc57", 161314, "2026-12-04"),
            ),
        ),
    }),
)


def audit_alessandria_landings(store):
    """Report each exact pair separately; no date inheritance or row-level output."""
    reports = []
    for revision, candidate_date, pins in ALESSANDRIA_LANDING_PINS:
        report = audit(store, pins)
        rows = report["results"][0]["results"]
        reports.append({
            **report,
            "scope": "alessandria_exact_edition_landing_review",
            "robot_revision": revision,
            "candidate_date_not_approved": candidate_date,
            "positive_population_labels": sum(
                row.get("population_label_matches", 0) > 0
                and not row.get("conflicting_population_labels", 0)
                for row in rows
            ),
            "explicit_candidate_date_labels": sum(
                row.get("explicit_candidate_date_label_matches", 0) > 0
                for row in rows
            ),
        })
    return reports


# Exact 7 December Novara landing and four alternative originals. The 331 and
# 455 filename suffixes are not dates or counts. No PDF/XLSX is preferred here.
NOVARA_LANDING_REVISION = "b78d66562504a2907a221a39eaf475c12e708799"
NOVARA_LANDING = (
    HOST + "/it/prefetture/novara/evidenza/white-list",
    "2a56f0c9cf7b0610e439af29691582d1ae25f68f521542f3b91b6731622d3306", 105673,
)
_NOVARA_ROOT = HOST + "/sites/default/files/8/2026-11/"
NOVARA_ALTERNATIVES = (
    ("listed", _NOVARA_ROOT + "imprese-iscritte-white-list-331.xlsx",
     "6749d8c1b9e5f9ec5bcd6c15a7bbc7b84d17cc6502ff135e4447a37c88eee5b2", 37006, None),
    ("listed", _NOVARA_ROOT + "imprese-iscritte-white-list-331.pdf",
     "68bf14d684b39e04a434b56fbab239ad43de7a25f1ebc3113d04be4838c1d315", 1071220, None),
    ("applicant", _NOVARA_ROOT + "white-list-richieste-da-evadere-455.xlsx",
     "f1f0976ae3c10226cd4973eb7786e48070c1d63c6eb8a6483b42106434f5689d", 32214, None),
    ("applicant", _NOVARA_ROOT + "white-list-richieste-da-evadere-455.pdf",
     "48a287404d1a4cd9824c5b7b2d4f9f9f460719df39d9e0339db2f6b203a8f4c7", 875632, None),
)


def audit_novara_alternative_landings(store, *, landing=NOVARA_LANDING, pins=NOVARA_ALTERNATIVES):
    """Check all four links separately; no date or cross-format identity inference."""
    pairs = {(pin[0], pin[1].rsplit(".", 1)[-1]) for pin in pins}
    if (len(pins) != 4 or pairs != {(role, fmt) for role in ("listed", "applicant")
                                    for fmt in ("pdf", "xlsx")}
            or len({pin[1] for pin in pins}) != 4
            or len({pin[2] for pin in pins}) != 4
            or any(pin[4] is not None for pin in pins)):
        raise ValueError("Four distinct undated Novara alternatives required")
    report = audit(store, {"novara": (landing, pins)})
    item = report["results"][0]
    rows = item["results"]
    for row, pin in zip(rows, pins, strict=True):
        row["format"] = pin[1].rsplit(".", 1)[-1]
    # The generic two-attachment pair flag cannot be used for four alternatives.
    item.pop("exact_pair_linked_to_verified_landing")
    report.pop("exact_pairs_linked")
    positive = sum(row["attachment_readback_verified"]
                   and row.get("matched_exact_attachment_anchors") == 1
                   and row.get("population_label_matches") == 1
                   and row.get("conflicting_population_labels") == 0 for row in rows)
    return {**report, "scope": "novara_four_alternatives_exact_landing_source_only",
            "robot_revision": NOVARA_LANDING_REVISION,
            "positive_exact_population_anchors": positive,
            "all_four_population_anchors_verified": bool(item["landing_readback_verified"] and positive == 4),
            "format_equivalence_approved": False, "logical_population_approved": False}


def main_novara_landing():
    import json
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit_novara_alternative_landings(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(report["landing_readbacks_verified"] != 1
               or report["attachment_readbacks_verified"] != 4)
