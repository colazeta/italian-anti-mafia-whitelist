"""Finite archive-only intake for replacement URLs and role-specific hubs.

The selected URL may still return the old edition. Discovery captures remain
discovery captures; link/title clues are not population bindings or approval.
"""
import re
from collections import Counter
from contextlib import closing
from datetime import date
from hashlib import sha256
from io import BytesIO

from white_list_archive.acquisition import rotating_coverage as rotation, worksheet_titles
from white_list_archive.acquisition.dec03_landing_review import (
    _Anchors, _population_label, _date_label,
)

HOST = "https://prefettura.interno.gov.it"
PINS = {
    # Exact current discovery originals, not dated editions or population approval.
    "savona": ("2026-12-18T10:39:57.443001+00:00", None, "expansion", (
        ("listed", "/it/prefetture/savona/evidenza/white-list",
         "eb4e8213f1b5815c72977ca951efdda0d32d0fa2319f30a6670fbcd430013b62", 107646,
         "/sites/default/files/0/2026-12/whitelist-175-3.pdf",
         "2a1cc92579061b2d374db85a9f8f2dbd6d8ed7c2375f1dcc5ead7df9e5bb1ed2", 347003),
        ("applicant", "/it/prefetture/savona/evidenza/white-list",
         "eb4e8213f1b5815c72977ca951efdda0d32d0fa2319f30a6670fbcd430013b62", 107646,
         "/sites/default/files/0/2026-12/richieste-175-2.pdf",
         "b8893f4a9ddb8fe092e334c980679957b9d39dffa8b2a6c32efc3f903d2dacf7", 27738),
    )),
    "teramo": ("2026-12-17T11:11:10.600773+00:00", None, "expansion", (
        ("listed", "/it/prefetture/teramo/evidenza/white-list",
         "7aebdcdadfa051916e8b00f1b59b62d6e294b18abb7f568fea64a663c9b2c69a", 115179,
         "/sites/default/files/83/2026-12/elenco-dei-fornitori_0.pdf",
         "de0cc88bb21704dca4ba0fde3f0012483271377a3c23a02920f683f1cf4799b5", 2607559),
        ("applicant", "/it/prefetture/teramo/evidenza/white-list",
         "7aebdcdadfa051916e8b00f1b59b62d6e294b18abb7f568fea64a663c9b2c69a", 115179,
         "/sites/default/files/83/2026-12/elenco-delle-imprese-richiedenti-l-iscriz-nelle-white-list_0.pdf",
         "d497292647e2e7d70efe94362243daa1c5bf9624643773917f96f515879ae39e", 1191065),
    )),
    "latina": ("2026-12-18T17:53:45.139917+00:00", None, "expansion", (
        ("listed", "/it/prefetture/latina/evidenza/white-list",
         "4b0af6fc138520c8a3d81f93b5e50edcc064c546b10b3f0fcb8ec7932e14491c", 125497,
         "/sites/default/files/3/2026-12/el_gen_fornitori_rinnovi.doc",
         "d9adc0f12df6ae0426b59768548bba1d7a7c9be976472393dfe9d94eee957d64", 1154048),
        ("applicant", "/it/prefetture/latina/evidenza/white-list",
         "4b0af6fc138520c8a3d81f93b5e50edcc064c546b10b3f0fcb8ec7932e14491c", 125497,
         "/sites/default/files/3/2026-12/el_impr_richiedenti_prime-iscrizioni.doc",
         "46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764", 400896),
    )),
    "treviso": ("2026-12-28T13:35:44.017242+00:00", None, "expansion", (
        ("listed", "/it/prefetture/treviso/evidenza/white-list",
         "0e7685a1cb1247ab20e14d0136408c889abbaf4d88d5a7e09dd3371833af0cca", 126754,
         "/sites/default/files/95/2026-12/imprese-iscritte-nella-white-list-23.12.26.pdf",
         "1668264de7b1b63284171388e95ecb49c6b7a616a900bf4ece9869afc4a4c78b", 808927),
        ("applicant", "/it/prefetture/treviso/evidenza/white-list",
         "0e7685a1cb1247ab20e14d0136408c889abbaf4d88d5a7e09dd3371833af0cca", 126754,
         "/sites/default/files/95/2026-11/imprese-in-attesa-d-iscrizione-nella-white-list-19.11.26.pdf",
         "0c6a6caa39ea0d4f954d3855ea5ae4aff87be4e51f27aa87a07b490c530ab20d", 220111),
    )),
    # No edition day is established for this pair; neither filename nor check time is a date.
    "siena": ("2026-12-16T15:33:12.820111+00:00", None, "expansion", (
        ("listed", "/it/prefetture/siena/elenco-ditte-white-list",
         "762f1be7e7492bedef88f466f0f4160e2e1971f240c417c7bbe097b670a4656d", 77840,
         "/sites/default/files/94/2026-12/white-nuova-27.pdf",
         "ac5d8ade308fbb3ad7eb04031bda414b276ad0eee3b078d7c02c5abf8de42357", 947909),
        ("applicant", "/it/prefetture/siena/imprese-richiedenti-iscrizione-white-list-0",
         "5ad9ee0eaa9151b2cdda1f8a288e76cf5446e393b41fbfd8ed9b0728b3a513ad", 77901,
         "/sites/default/files/94/2026-12/white-list-iscrizione-19.doc",
         "1c98fc568e1d2b6b3b84956814ac5e8f2ad0f9198dd64eedceb23159cf578e52", 356864),
    )),
    "fermo": ("2026-12-13T02:35:25.888629+00:00", "2026-10-09", "refresh", (
        ("listed", "/it/prefetture/fermo/white-list-elenco-imprese-richiedenti-e-iscritte",
         "2cfde616da0e7b81be678773b5446bcdf3d184409bd15e5b5f4832c7a1f972be", 97874,
         "/sites/default/files/103/2026-10/elenco-imprese-iscritte-wl-aggiornato-al-09.10.26.xlsx",
         "47045bdf0257af3a8dd03019d951b7f4744e7a97cc63e8e88d0e9720cb5db952", 81656),
        ("applicant", "/it/prefetture/fermo/white-list-elenco-imprese-richiedenti-e-iscritte",
         "2cfde616da0e7b81be678773b5446bcdf3d184409bd15e5b5f4832c7a1f972be", 97874,
         "/sites/default/files/103/2026-10/elenco-imprese-richiedenti-iscrizione-wl-aggiornato-al-09.10.26.xlsx",
         "b30dc4e8bd6ff8c8559196009751d09b64c0f9bec566ea6a18049251fd0bf640", 76612),
    )),
    # Foggia's roles have distinct date clues; no shared edition day.
    "foggia": ("2026-12-18T10:50:27.494964+00:00", None, "refresh", (
        ("listed", "/it/prefetture/foggia/evidenza/white-list",
         "6cf143f52d06ffbe9f13d0aee7df748571add0c5024a15b24a84bbe49c940314", 121294,
         "/sites/default/files/43/2026-12/white-list-elenco-imprese-iscritte-aggiornato-al-17-12-2026.pdf",
         "c60ebfbd4e977b383a64fd13322e453a66c1a7698632ef64f09433a3dca31caf", 691410),
        ("applicant", "/it/prefetture/foggia/evidenza/white-list",
         "6cf143f52d06ffbe9f13d0aee7df748571add0c5024a15b24a84bbe49c940314", 121294,
         "/sites/default/files/43/2026-12/elenco_imprese_richiedenti_iscrizione_elenco_fornitori_agg_16-12-2026.pdf",
         "60ca516fee5358b630ce3a467ef838291e62fa65be253312f74939ae0df61d5e", 808472),
    )),
    "genova": ("2026-12-13T02:29:51.103461+00:00", "2026-12-10", "refresh", (
        ("listed", "/it/prefetture/genova/elenco-imprese-iscritte-white-list",
         "34579ceebe714017ff869c1725861919d0e17e05d4c7287ef591c3a16f3c045b", 87709,
         "/sites/default/files/0/2026-12/wl-10-12-26.pdf",
         "0c3a9c060245340f859a0f6e44c47ce0ea09c82478f99ef5e6ae84c91fc99a15", 1036654),
        ("applicant", "/it/prefetture/genova/elenco-imprese-iscritte-white-list",
         "34579ceebe714017ff869c1725861919d0e17e05d4c7287ef591c3a16f3c045b", 87709,
         "/sites/default/files/0/2026-12/sez-richiedenti-10-12-26.pdf",
         "55c52155feef4bcb1057ef455f6cfd69b05caa93a96452cc1da25bd9449f12fb", 336576),
    )),
    "verona": ("2026-12-13T02:37:42.830188+00:00", "2026-12-04", "expansion", (
        ("listed", "/it/prefetture/verona/white-list-elenco-imprese-iscritte",
         "452466b61ce4fb1d662ed746ca1f017a03a4303961e48559d989642daae676a1", 78633,
         "/sites/default/files/89/2026-12/iscritte-4-12-2026.pdf",
         "75db8555f5c7a18f14f79448eac1fa9926cb1927ae21123cf393950bc612b315", 1052111),
        ("applicant", "/it/prefetture/verona/white-list-elenco-imprese-richiedenti-iscrizione",
         "72eafd0e0283cb2abd06ca6614b4545b9e7360b09912380c3f4ca25fbc1c2379", 78263,
         "/sites/default/files/89/2026-12/richiedenti-4-12-2026.xls_.pdf",
         "58553572741d3ba6b5f8e0183fabdb0a5c8232c47b27edbd055067dcf2992bd0", 333514),
    )),
}


# The previous undated Siena pair stays in PINS for historical replays.
# Exact discovery metadata from robot-state 9135ea0765bf417b1adc0c81efc554b59d288c33.
SIENA_WHEN = "2026-12-26T00:02:44.915984+00:00"
# First observation of the exact listed attachment, not an edition date.
SIENA_LISTED_FIRST = "2026-12-18T10:42:39.338661+00:00"
SIENA_PINS = (
    ("listed", "/it/prefetture/siena/elenco-ditte-white-list",
     "50b3673890dfe14ab64bec7cd0aafbafabad7dd50599198153b0dbf4ec4d2a6a", 77835,
     "/sites/default/files/94/2026-12/white-nuova-28.pdf",
     "219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7", 951475),
    ("applicant", "/it/prefetture/siena/imprese-richiedenti-iscrizione-white-list-0",
     "713bf6d24487e8281d624e1270116eaafa8088b47fd2200c30cbb6abdeadd693", 77898,
     "/sites/default/files/94/2026-12/white-list-iscrizione-22.doc",
     "39903b29dcbfc39319002a146048e84bc5c2853b44406e0c7d9f3682c0b2d693", 356864),
)


# Preserve the December 4 Verona pins above as the historical review.
# Current discovery evidence from robot-state 81508d37038e71d3f59f234dac6aeb0361303246,
# robot-report-6, run 51048900080. No date is derived from either PDF filename.
VERONA_HUB_WHEN = "2026-12-22T11:55:43.757782+00:00"
VERONA_HUB_PINS = (
    ("listed", "/it/prefetture/verona/white-list-elenco-imprese-iscritte",
     "d20b0d1e113d18af800c810984a279d05976ea9d17948a02840d5aa9f8b5ff17", 78008,
     "/sites/default/files/89/2026-12/iscritte-21-12-2026.pdf",
     "eaf28cd789e67ab24d9f5bb8509df8ed6cf1023ac01dabc5b423eacfc7eee827", 1057355),
    ("applicant", "/it/prefetture/verona/white-list-elenco-imprese-richiedenti-iscrizione",
     "a6017ac1aa2178e843775a81476477545c7fdf7ad00e9b93c813bab66853d42f", 77642,
     "/sites/default/files/89/2026-12/richiedenti-21-12-2026ori.xls_.pdf",
     "774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c", 334446),
)


def link_clues(raw, page, target, role, day, authority=None):
    from coverage_census import Headings, classify
    parser, headings = _Anchors(page, [target]), Headings()
    for reader in (parser, headings):
        reader.feed(raw.decode("utf-8", errors="strict"))
        reader.close()
    if parser.current is not None:
        raise ValueError("Unclosed anchor")
    labels = parser.labels[target]
    # Reuse the exact authority-specific visible-label rules from the census.
    # Other authorities retain the existing successor-review behaviour.
    roles = [classify(label, authority) if authority in {"latina", "treviso", "teramo", "siena"}
             else _population_label(label) for label in labels]
    return dict(exact_links=len(labels), matching_role_labels=roles.count(role),
                conflicting_role_labels=sum(r not in (None, role) for r in roles),
                explicit_date_labels=sum(day is not None and r == role and _date_label(label, day)
                                         for r, label in zip(roles, labels, strict=True)),
                role_specific_heading=len(headings.titles) == 1
                and classify(headings.titles[0]) == role)


_FOOTER_MONTHS = (
    "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre"
).split()
_FOOTER_LINE = re.compile(
    r"(?:(?P<label>elenco aggiornato al|aggiornato al|data di aggiornamento:?|"
    r"luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica)\s+)?"
    r"(?P<day>\d{1,2})\s+(?P<month>" + "|".join(_FOOTER_MONTHS) + r")\s+(?P<year>20\d{2})\.?"
)


def teramo_footer_clues(pages):
    """Emit bounded aggregate clues only, never raw footer text or an edition decision."""
    hits = set()
    for page in pages[-2:]:
        footer = page.crop((0, page.height * .8, page.width, page.height))
        for line in (footer.extract_text() or "").splitlines():
            match = _FOOTER_LINE.fullmatch(" ".join(line.casefold().split()))
            if not match:
                continue
            try:
                value = date(int(match["year"]), _FOOTER_MONTHS.index(match["month"]) + 1,
                             int(match["day"])).isoformat()
            except ValueError:
                continue
            label = match["label"] or ""
            kind = "labelled_update" if "aggiornamento" in label or "aggiornato" in label else "unlabelled"
            hits.add((value, kind))
    return [{"date": value, "kind": kind} for value, kind in sorted(hits)]



# Same syntactic shapes as the existing physical reader. Neither an exact
# token nor positional agreement constitutes a validated identifier or row.
_TERAMO_TOKEN = re.compile(r"(?<![A-Za-z0-9])(?:[A-Za-z0-9]{16}|[0-9]{11})(?![A-Za-z0-9])")


def _teramo_id_shape(value):
    return bool(re.fullmatch(r"[0-9]{11}", value) or (
        re.fullmatch(r"[A-Za-z0-9]{16}", value) and re.search(r"[A-Za-z]", value)))


def _embedded_position_tokens(text):
    return Counter(m.group() for m in _TERAMO_TOKEN.finditer(text)
                   if _teramo_id_shape(m.group()) and not m.group().isalpha())


def _verona_application_grid(rows, geometry, width, height, textpage, review, *, chain=None, page=1):
    """Compare entire applicant rows at their physical coordinates, within a single table."""
    from white_list_archive.acquisition.rovigo_intake import _columns, _dates
    counts, occurrences, verified = review
    counts["tables"] += 1
    def clean(cell):
        return " ".join(str(cell or "").split()).casefold()
    rows = [tuple(map(clean, row)) for row in rows]
    headings = [(i, cols) for i, row in enumerate(rows)
                if "name" in (cols := _columns(row)) and "application_date" in cols]
    if not rows or len(geometry) != len(rows):
        return
    # Any role change invalidates the entire grid, including a second
    # heading after valid applicants on the first page.
    def header_clue(row):
        return bool(set(_columns(row)) & {"name", "application_date", "listing_date", "expiry_date"})
    inherited = not headings
    header = -1 if inherited else headings[0][0]
    if len(headings) > 1 or any(i != header and header_clue(row) for i, row in enumerate(rows)):
        if chain is not None:
            chain["blocked"] = True
        return
    if inherited:
        if (chain is None or chain.get("last") != page - 1
                or len(rows[0]) != chain["size"]):
            return
        columns = chain["columns"]
    else:
        columns = headings[0][1]
    second = "identifier" if "identifier" in columns else "address"
    fields = ("name", second, "application_date")
    if (any(len(columns.get(field, [])) != 1 for field in fields)
            or "listing_date" in columns or "expiry_date" in columns):
        return
    positions = [columns[k][0] for k in fields]
    if len(set(positions)) != 3:
        return

    size = chain["size"] if inherited else len(rows[header])
    explicit = not inherited and chain is not None and page == 1
    signature = None
    if inherited or explicit:
        source = geometry[max(header, 0)].cells
        if len(source) == size and all(box is not None for box in source):
            signature = (width, height, *((x, right) for x, _, right, _ in source))
        if inherited and signature != chain["signature"]:
            chain["blocked"] = True
            return

    def key(cells):
        if len(cells) != size:
            return None
        name, secondary, stamp = (cells[pos] for pos in positions)
        if (not name or not secondary or (second == "identifier" and (not _teramo_id_shape(secondary) or secondary.isalpha()))
                or not re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", stamp)):
            return None
        day = next(_dates(stamp), (None,))[0]
        if day and "2012-01-01" <= day <= VERONA_HUB_WHEN[:10]:
            return "".join(name.split()), second, "".join(secondary.split()), day

    paired = Counter()
    direct, accepted = set(), set()
    for i in range(max(header, 0), len(rows)):
        row, boxes = rows[i], geometry[i].cells
        other = []
        if len(row) == size == len(boxes):
            for box in boxes:
                if box is None:
                    break
                x0, top, x1, bottom = box
                if not (0 <= x0 < x1 <= width and 0 <= top < bottom <= height):
                    break
                value = textpage.get_text_bounded(x0, height-bottom, x1, height-top, errors="strict")
                if len(value) > 10_000:
                    raise ValueError("Verona cell bounds")
                other.append(clean(value))
        if i == header:
            if tuple(other) != row:
                return
            continue
        if row != tuple(other) and header_clue(other):
            if chain is not None:
                chain["blocked"] = True
            return
        primary, alternate = key(row), key(other)
        paired.update({k for k in (primary, alternate) if k is not None})
        if primary and row == tuple(other):
            direct.add(primary)
        if (primary and row == tuple(other) and signature is not None
                and signature[2:] == tuple((x, right) for x, _, right, _ in boxes)):
            accepted.add(primary)
    if not inherited:
        counts["verified_headers"] += 1
        occurrences.update(paired)
        verified.update(direct)
    if explicit and signature is not None and accepted:
        chain.update(signature=signature, last=page, size=size, columns=columns,
                     occurrences=paired, accepted=accepted, rows=len(rows)-header-1)
    elif inherited:
        if not accepted:
            chain["blocked"] = True
            return
        chain["occurrences"].update(paired)
        chain["accepted"].update(accepted)
        chain["rows"] += len(rows)
        chain["last"] = page


def _verona_continuation_summary(chain, pages, headers):
    result = dict(seed_verified="signature" in chain, consecutive_pages=chain.get("last", 0),
                  complete=False)
    if headers != 1 or chain.get("blocked") or chain.get("last") != pages or pages < 2:
        return result
    n = sum(chain["occurrences"][key] == 1 for key in chain["accepted"])
    result.update(complete=True, threshold_met=n >= 10, bound_rows=chain["rows"])
    if n >= 10:
        result.update(candidate_keys=n, held_bound_rows=chain["rows"]-n)
    return result


def _verona_application_summary(review):
    counts, occurrences, verified = review
    n = sum(occurrences[key] == 1 for key in verified)
    result = dict(tables=counts["tables"], verified_headers=counts["verified_headers"],
                  threshold_met=n >= 10)
    if n >= 10:
        result["candidate_keys"] = n
    return result


def _teramo_page_reader_comparison(page, rendered, textpage, counts, *, embedded_positions=False, applications=None, chain=None):
    """Compare exact occurrences in memory; never export a token or locator."""
    if (not 0 < page.width <= 5000 or not 0 < page.height <= 5000
            or not 0 <= textpage.count_chars() <= 250_000):
        raise ValueError("Teramo PDF page bounds")
    text = textpage.get_text_bounded(errors="strict")
    if len(text) > 250_000:
        raise ValueError("Teramo PDF text bounds")
    independent = Counter(m.group() for m in _TERAMO_TOKEN.finditer(text)
                          if _teramo_id_shape(m.group()))
    table_tokens, embedded = Counter(), Counter()
    width, height = rendered.get_size()
    aligned = (getattr(page, "rotation", None) == 0 and rendered.get_rotation() == 0
               and tuple(page.bbox) == (0, 0, page.width, page.height)
               and abs(width - page.width) <= .25 and abs(height - page.height) <= .25)
    tables = page.find_tables()
    if chain is not None and sum(len(table.columns) >= 3 for table in tables) != 1:
        chain["blocked"] = True
    for table in tables:
        rows = table.extract() or []
        geometry = getattr(table, "rows", ())
        for index, row in enumerate(rows):
            counts["table_rows"] += 1
            counts["table_cells"] += len(row)
            if counts["table_rows"] > 20_000 or counts["table_cells"] > 200_000:
                raise ValueError("Teramo PDF census bounds")
            layout = getattr(geometry[index], "cells", ()) if index < len(geometry) else ()
            embedded_row = Counter()
            for j, cell in enumerate(row):
                value = str(cell or "").strip()
                if len(value) > 10_000:
                    raise ValueError("Teramo PDF cell bounds")
                if not _teramo_id_shape(value):
                    embedded.update(m.group() for m in _TERAMO_TOKEN.finditer(value)
                                    if _teramo_id_shape(m.group()))
                    if embedded_positions:
                        # Compare multiplicities in the same cell, not across
                        # cells or pages. Exclude sixteen-letter prose.
                        tokens = _embedded_position_tokens(value)
                        if tokens:
                            bbox = layout[j] if len(layout) == len(row) else None
                            outcome = "unavailable"
                            if aligned and bbox is not None:
                                x0, top, x1, bottom = bbox
                                if 0 <= x0 < x1 <= width and 0 <= top < bottom <= height:
                                    other = textpage.get_text_bounded(x0, height - bottom, x1,
                                                                     height - top, errors="strict")
                                    if len(other) > 250_000:
                                        raise ValueError("Embedded PDF cell text bounds")
                                    outcome = ("exact" if tokens == _embedded_position_tokens(other)
                                               else "disagrees")
                            counts["embedded_position_cells"] += 1
                            counts["embedded_position_occurrences"] += sum(tokens.values())
                            counts["embedded_position_cells_" + outcome] += 1
                            counts["embedded_position_occurrences_" + outcome] += sum(tokens.values())
                            embedded_row[outcome] += 1
                    continue
                table_tokens[value] += 1
                bbox = layout[j] if len(layout) == len(row) else None
                if not aligned or bbox is None:
                    counts["position_unavailable"] += 1
                    continue
                x0, top, x1, bottom = bbox
                if not (0 <= x0 < x1 <= width and 0 <= top < bottom <= height):
                    counts["position_unavailable"] += 1
                    continue
                # PDFPlumber uses top-origin positions; PDFium uses bottom-origin.
                # Require the same literal whole cell, not a fuzzy match or join.
                other = textpage.get_text_bounded(x0, height - bottom, x1, height - top,
                                                 errors="strict").strip()
                counts["position_exact" if other == value else "position_disagrees"] += 1
            if embedded_row:
                counts["embedded_position_rows"] += 1
                outcome = ("unavailable" if embedded_row["unavailable"] else
                           "disagrees" if embedded_row["disagrees"] else "exact")
                counts["embedded_position_rows_" + outcome] += 1
        if applications is not None and aligned:
            _verona_application_grid(rows, geometry, width, height, textpage, applications,
                                     chain=chain, page=counts["pages"]+1)
    # Preserve the original broad comparison. Partition every surplus occurrence
    # on the same page, including 16-letter words that match the old pattern.
    # An embedded match is lexical evidence only, never a row assignment.
    for value, n in (independent - table_tokens).items():
        if value.isalpha():
            counts["surplus_letters_only"] += n
            continue
        overlap = min(n, embedded[value])
        suffix = "digits" if len(value) == 11 else "mixed"
        counts["surplus_embedded_" + suffix] += overlap
        counts["surplus_unlocated_" + suffix] += n - overlap
    common = sum((table_tokens & independent).values())
    left, right = sum(table_tokens.values()), sum(independent.values())
    counts["pages"] += 1
    counts["table_identifier_occurrences"] += left
    counts["independent_text_occurrences"] += right
    counts["page_multiset_common_occurrences"] += common
    counts["table_only_occurrences"] += left - common
    counts["text_only_occurrences"] += right - common
    counts["pages_with_disagreement"] += table_tokens != independent


def _bounded_identifier_pdf_clues(raw, role, authority):
    """Compare identifier occurrences only on the exact reviewed successor pins."""
    if authority not in {"teramo", "treviso", "verona"}:
        raise ValueError("Unreviewed independent reader scope")
    import pdfplumber
    import pypdfium2

    source_pins = VERONA_HUB_PINS if authority == "verona" else PINS[authority][3]
    pins = [p for p in source_pins if p[0] == role]
    if (len(pins) != 1 or not isinstance(raw, bytes) or not raw.startswith(b"%PDF-")
            or len(raw) != pins[0][6] or len(raw) > 3_000_000
            or sha256(raw).hexdigest() != pins[0][5]):
        raise ValueError("Independent PDF reader pin mismatch")
    counts = Counter(dict.fromkeys((
        "pages", "table_rows", "table_cells", "table_identifier_occurrences",
        "independent_text_occurrences", "page_multiset_common_occurrences",
        "table_only_occurrences", "text_only_occurrences", "pages_with_disagreement",
        "position_exact", "position_disagrees", "position_unavailable"), 0))
    # Verona has no filename-derived edition date: collect only explicitly
    # labelled update lines independently in the header/footer margins.
    if authority == "verona":
        for unit in ("cells", "occurrences", "rows"):
            for suffix in ("", "_exact", "_disagrees", "_unavailable"):
                counts["embedded_position_" + unit + suffix] = 0
    applications = (Counter(), Counter(), set()) if (authority, role) == ("verona", "applicant") else None
    chain = {} if applications is not None else None
    margin_reader_dates = {"plumber": set(), "pdfium": set()}
    date_comparison_unavailable = 0
    with pdfplumber.open(BytesIO(raw)) as pdf, closing(pypdfium2.PdfDocument(raw)) as document:
        if not 1 <= len(pdf.pages) == len(document) <= 300:
            raise ValueError("Independent PDF reader page-count mismatch")
        for index, page in enumerate(pdf.pages):
            with closing(document[index]) as rendered, closing(rendered.get_textpage()) as textpage:
                _teramo_page_reader_comparison(page, rendered, textpage, counts,
                                                embedded_positions=authority == "verona",
                                                applications=applications, chain=chain)
                if authority == "verona":
                    width, height = rendered.get_size()
                    if (page.rotation != 0 or rendered.get_rotation() != 0
                            or tuple(page.bbox) != (0, 0, page.width, page.height)
                            or abs(width - page.width) > .25 or abs(height - page.height) > .25):
                        date_comparison_unavailable += 1
                    else:
                        for top, bottom in ((0, height / 4), (height * .8, height)):
                            margin_reader_dates["plumber"].update(_verona_labelled_margin_dates(
                                page.crop((0, top, page.width, bottom)).extract_text() or ""))
                            margin_reader_dates["pdfium"].update(_verona_labelled_margin_dates(
                                textpage.get_text_bounded(0, height - bottom, width, height - top,
                                                         errors="strict")))
            page.close()
    if (counts["table_identifier_occurrences"] != counts["position_exact"]
            + counts["position_disagrees"] + counts["position_unavailable"]
            or counts["table_identifier_occurrences"] != counts["page_multiset_common_occurrences"]
            + counts["table_only_occurrences"]
            or counts["independent_text_occurrences"] != counts["page_multiset_common_occurrences"]
            + counts["text_only_occurrences"]
            or counts["text_only_occurrences"] != sum(n for k, n in counts.items() if k.startswith("surplus_"))):
        raise ValueError("Independent PDF identifier comparison not reconciled")
    result = {"state": "compared", "counts": dict(counts),
              "logical_record_census_approved": False,
              "official_edition_date_approved": False}
    if authority == "verona":
        for unit in ("cells", "occurrences", "rows"):
            key = "embedded_position_" + unit
            if counts[key] != sum(counts[key + "_" + outcome]
                                  for outcome in ("exact", "disagrees", "unavailable")):
                raise ValueError("Embedded PDF positions not reconciled")
        a, b = margin_reader_dates["plumber"], margin_reader_dates["pdfium"]
        if applications is not None and not date_comparison_unavailable:
            result["application_review"] = _verona_application_summary(applications)
            result["continuation_review"] = _verona_continuation_summary(
                chain, counts["pages"], applications[0]["verified_headers"])
        result["margin_update_date_clues"] = sorted(a & b)
        result["margin_update_dates_disagree"] = a != b
        result["margin_comparison_unavailable_pages"] = date_comparison_unavailable
        result["unique_agreed_margin_date_clue"] = next(iter(a)) if a == b and len(a) == 1 and not date_comparison_unavailable else None
    return result


_VERONA_UPDATE_LINE = re.compile(
    r"(?:elenco\s+aggiornat[oaie]\s+al|aggiornat[oaie]\s+al|data\s+di\s+aggiornamento\s*:?|aggiornamento\s*(?:al|del|:)|edizione\s*(?:del|:))\s*(?P<day>\d{1,2})"
    r"(?:[./-](?P<month_number>\d{1,2})[./-]|\s+(?P<month_word>" + "|".join(_FOOTER_MONTHS) + r")\s+)(?P<year>20\d{2})\.?")


def _verona_labelled_margin_dates(text):
    """Strict complete line only: no naked dates, filename, row or metadata."""
    if len(text) > 250_000:
        raise ValueError("PDF margin text bounds")
    dates = set()
    for line in text.splitlines():
        match = _VERONA_UPDATE_LINE.fullmatch(" ".join(line.casefold().split()))
        if not match:
            continue
        try:
            month = int(match["month_number"]) if match["month_number"] else _FOOTER_MONTHS.index(match["month_word"]) + 1
            dates.add(date(int(match["year"]), month, int(match["day"])).isoformat())
        except ValueError:
            continue
    return dates


def verona_independent_pdf_clues(raw, role):
    return _bounded_identifier_pdf_clues(raw, role, "verona")


def teramo_independent_pdf_clues(raw, role):
    return _bounded_identifier_pdf_clues(raw, role, "teramo")


def treviso_independent_pdf_clues(raw, role):
    return _bounded_identifier_pdf_clues(raw, role, "treviso")


def _savona_position_comparison(page, rendered, textpage, role, counts):
    """Compare candidate rows using a separate text engine in the same cell geometry."""
    from white_list_archive.acquisition import late_november_pdf_preflight as preflight

    if (not 0 < page.width <= 5000 or not 0 < page.height <= 5000
            or not 0 <= textpage.count_chars() <= 250_000):
        raise ValueError("Savona comparison bounds")
    width, height = rendered.get_size()
    aligned = (getattr(page, "rotation", None) == 0 and rendered.get_rotation() == 0
               and tuple(page.bbox) == (0, 0, page.width, page.height)
               and abs(width - page.width) <= .25 and abs(height - page.height) <= .25)
    counts["pages"] += 1
    for table in page.find_tables():
        rows = [[" ".join(str(cell or "").split()) for cell in row]
                for row in (table.extract() or [])]
        counts["physical_rows"] += len(rows)
        counts["physical_cells"] += sum(map(len, rows))
        if (counts["physical_rows"] > preflight.MAX_ROWS
                or counts["physical_cells"] > preflight.MAX_CELLS):
            raise ValueError("Savona comparison census bounds")
        headers = [(i, slots) for i, row in enumerate(rows)
                   if (slots := preflight._savona_header_slots(row, role)) is not None]
        if len(headers) != 1:
            counts["tables_without_unique_header"] += 1
            continue
        header_index, slots = headers[0]
        geometry = getattr(table, "rows", ())
        for index in range(header_index + 1, len(rows)):
            cells = rows[index]
            if (len(cells) != len(rows[header_index])
                    or not re.fullmatch(r"[1-9][0-9]{0,4}", cells[slots["ordinal"]])
                    or not cells[slots["name"]]):
                continue
            counts["candidate_rows"] += 1
            layout = getattr(geometry[index], "cells", ()) if index < len(geometry) else ()
            row_states = []
            for j, value in enumerate(cells):
                if len(value) > 10_000:
                    raise ValueError("Savona comparison cell bounds")
                field = next((key for key, slot in slots.items() if slot == j), "other")
                bbox = layout[j] if len(layout) == len(cells) else None
                state = "unavailable"
                if aligned and bbox is not None:
                    x0, top, x1, bottom = bbox
                    if 0 <= x0 < x1 <= width and 0 <= top < bottom <= height:
                        other = " ".join(textpage.get_text_bounded(
                            x0, height - bottom, x1, height - top, errors="strict").split())
                        state = "exact" if other == value else "different"
                counts["cells_" + state] += 1
                counts[field + "_cells_" + state] += 1
                row_states.append(state)
            state = ("different" if "different" in row_states else
                     "unavailable" if "unavailable" in row_states else "exact")
            counts["rows_" + state] += 1


def savona_independent_position_clues(raw, role, expected_candidates):
    """Diagnostic only: no row approval and no individual values or locators."""
    import pdfplumber
    import pypdfium2

    pins = [p for p in PINS["savona"][3] if p[0] == role]
    if (len(pins) != 1 or not isinstance(raw, bytes) or not raw.startswith(b"%PDF-")
            or len(raw) != pins[0][6] or sha256(raw).hexdigest() != pins[0][5]):
        raise ValueError("Savona independent reader pin mismatch")
    counts = Counter(dict.fromkeys(("pages", "physical_rows", "physical_cells",
                                    "candidate_rows", "rows_exact", "rows_different",
                                    "rows_unavailable", "cells_exact", "cells_different",
                                    "cells_unavailable"), 0))
    # Verona has no filename-derived edition date: collect only explicitly
    # labelled update lines independently in the header/footer margins.
    margin_reader_dates = {"plumber": set(), "pdfium": set()}
    date_comparison_unavailable = 0
    with pdfplumber.open(BytesIO(raw)) as pdf, closing(pypdfium2.PdfDocument(raw)) as document:
        if not 1 <= len(pdf.pages) == len(document) <= 300:
            raise ValueError("Savona reader page-count mismatch")
        for index, page in enumerate(pdf.pages):
            with closing(document[index]) as rendered, closing(rendered.get_textpage()) as textpage:
                _savona_position_comparison(page, rendered, textpage, role, counts)
            page.close()
    if (counts["candidate_rows"] != expected_candidates or counts["candidate_rows"] !=
            sum(counts["rows_" + state] for state in ("exact", "different", "unavailable"))):
        raise ValueError("Savona comparison not reconciled")
    return {"state": "compared", "counts": dict(counts),
            "logical_record_count_approved": False,
            "identifier_disposition_approved": False, "privacy_approved": False}


def savona_successor_clues(raw, role):
    """Reuse the bounded header-local census and labelled margins, not prior dispositions."""
    import pdfplumber
    from white_list_archive.acquisition import late_november_pdf_preflight as preflight

    pins = [p for p in PINS["savona"][3] if p[0] == role]
    if (len(pins) != 1 or not isinstance(raw, bytes) or not raw.startswith(b"%PDF-")
            or len(raw) != pins[0][6] or len(raw) > preflight.MAX_BYTES
            or sha256(raw).hexdigest() != pins[0][5]):
        raise ValueError("Savona successor pin mismatch")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        margins = preflight.savona_margin_pages(
            pdf.pages, role, latest_date=date(2026, 12, 18), try_first_preheader=True)
    with pdfplumber.open(BytesIO(raw)) as pdf:
        profile = preflight.savona_logical_candidate_pages(pdf.pages, role)
    # The historic helper's expiry-relation buckets are relative to 30 November.
    # Do not expose them as facts about this undated successor.
    profile.pop("listed_expiry_relation_by_explicit_outcome", None)
    try:
        independent = savona_independent_position_clues(
            raw, role, profile["counts"].get("ordinal_name_candidate_rows", 0))
    except Exception:
        independent = {"state": "unverified"}
    return {"state": "diagnostic", "margins": margins, "candidate_profile": profile,
            "independent_position_comparison": independent,
            "logical_record_count_approved": False, "official_edition_date_approved": False,
            "identifier_disposition_approved": False, "privacy_approved": False}


def document_clues(raw, path, role, day):
    if path.endswith(".xlsx"):
        profile = worksheet_titles.titles(raw)
        return dict(workbook_headers=profile["headers"],
                    matching_caption_role=role in profile["caption_hints"],
                    conflicting_caption_role=any(r != role for r in profile["caption_hints"]),
                    matching_tab_role=role in profile["sheet_hints"])
    if path.endswith(".doc"):
        # Reuse the bounded binary Word main-story reader, not Rovigo's authority
        # or edition-specific gates. The cross-reader census is diagnostic only.
        from white_list_archive.acquisition import rovigo_intake as doc
        rows, paras = doc._native(raw)
        census, native, _ = doc._reconcile(rows, paras, role)
        titles = [doc._normal(p).casefold() for p in paras if doc._normal(p)][:10]
        hints = [_population_label(p) for p in titles]
        result = dict(doc_physical_rows=census["physical_rows"],
                      doc_candidate_rows=census["candidate_rows"],
                      doc_unresolved_rows=census["unresolved_rows"],
                      doc_header_rows=census["header_rows"],
                      matching_heading_role=role in hints,
                      conflicting_heading_role=any(h not in (None, role) for h in hints),
                      explicit_heading_date=False,
                      doc_independent_reader_verified=False)
        try:
            other, outside = doc._docbook(raw)
            left = [tuple(map(doc._normal, row)) for row in rows]
            right = [tuple(map(doc._normal, row)) for row in other]
            result["doc_independent_reader_verified"] = True
            result["doc_independent_rows"] = len(right)
            result["doc_exact_geometry_and_values"] = bool(left) and left == right
            if (role == "applicant" and path == SIENA_PINS[1][4]
                    and (sha256(raw).hexdigest(), len(raw)) == SIENA_PINS[1][5:]):
                from white_list_archive.acquisition.paired_intake import _dated_word_intersection
                converted, secondary, _ = doc._reconcile(other, outside, role)
                result["doc_independent_candidates"] = converted["candidate_rows"]
                if all(c["role_cue"] and not c["explicit_empty_cue"]
                       and c["header_rows"] == 1 for c in (census, converted)):
                    result["dated_intersection"] = _dated_word_intersection(native, secondary, role)
        except Exception:
            pass
        return result
    if not path.endswith(".pdf") or not raw.startswith(b"%PDF-"):
        raise ValueError("Unexpected document type")
    import pdfplumber
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 1 <= len(pdf.pages) <= 300:
            raise ValueError("Unexpected page count")
        # Only a heading-region clue, not a document-wide role or date.
        first = pdf.pages[0]
        heading = " ".join((first.crop((0, 0, first.width, first.height / 4))
                            .extract_text() or "").casefold().split())
        hint = _population_label(heading)
        result = dict(pdf_pages=len(pdf.pages), matching_heading_role=hint == role,
                      conflicting_heading_role=hint not in (None, role),
                      explicit_heading_date=day is not None and _date_label(heading, day))
        if path in {pin[4] for pin in PINS["teramo"][3]}:
            result["footer_date_clues"] = teramo_footer_clues(pdf.pages)
        return result


def _read(report, store, start, url, role, digest, size, *, expected_mime=None):
    entry = rotation._entry(report, url, role, start)
    if (not entry or report["resources"][url].get("resolved_url") != url
            or entry["state"]["sha256"] != digest or entry["state"]["byte_size"] != size):
        raise ValueError("Pinned check differs")
    if expected_mime is not None and any(
            str(meta.get("content_type", "")).split(";")[0].strip().lower() != expected_mime
            for meta in (entry["state"], report["resources"][url])):
        raise ValueError("Pinned MIME differs")
    raw, proof = rotation._verify(store, entry)
    if (len(raw) != size or sha256(raw).hexdigest() != digest or proof["sha256"] != digest
            or expected_mime is not None and proof.get("byte_size") != size):
        raise ValueError("Pinned original differs")
    return raw, proof


def _visible_hub_node(node):
    """Static archived markup only: reject explicit hidden or collapsed context."""
    hidden_classes = {"hidden", "hide", "d-none", "visually-hidden", "sr-only",
                      "screen-reader-only", "element-invisible", "element-hidden",
                      "visuallyhidden", "is-hidden", "u-hidden", "js-hide"}
    for ancestor in [node, *node.iterancestors()]:
        if not isinstance(ancestor.tag, str):
            return False
        tag = ancestor.tag.casefold()
        attrib = ancestor.attrib
        if (tag in {"template", "script", "style", "noscript"}
                or tag in {"details", "dialog"} and "open" not in attrib
                or any(k in attrib for k in ("hidden", "inert"))
                or attrib.get("aria-hidden", "false").strip().casefold() != "false"):
            return False
        classes = set(attrib.get("class", "").casefold().split())
        # Also refuse responsive "d-md-none" etc.; this is not browser
        # rendering and an indeterminate visibility must not confirm a role.
        if (classes & hidden_classes
                or "collapse" in classes and "show" not in classes
                or any(re.fullmatch(r"d-(?:[a-z]+-)?none|(?:hidden|hide)-(?:xs|sm|md|lg|xl|xxl|mobile|desktop)", cls)
                       for cls in classes)):
            return False
        style = re.sub(r"/\*.*?\*/", "", attrib.get("style", "").casefold(), flags=re.S)
        style = re.sub(r"\s+", "", style)
        if re.search(r"(?:^|;)(?:display:none|visibility:(?:hidden|collapse)|opacity:(?:0(?:\.0+)?|\.0+))(?:!important)?(?:;|$)", style):
            return False
    return True


def verona_hub_link_review(raw, page, target, role):
    """Strictly bounded H1+direct attachment check for the exact Verona hub.

    Never use a filename to establish a role, and never emit labels or HTML.
    A static markup result is not a browser visibility or document approval.
    """
    from urllib.parse import unquote, urljoin, urlsplit
    from lxml import html
    from coverage_census import classify
    if role not in {"listed", "applicant"} or len(raw) > rotation.MAX_HTML:
        raise ValueError("Hub bounds")
    tree = html.fromstring(raw.decode("utf-8", errors="strict"),
                           parser=html.HTMLParser(no_network=True))
    headings = tree.xpath("//h1")
    anchors = tree.xpath("//a[@href]")
    if len(anchors) > 10_000 or tree.xpath("//base[@href]"):
        raise ValueError("Hub link bounds")
    historical = re.compile(r"\b(?:archivio|storic[oaie]|precedent[ei]|sostituit[oaie]|"
                            r"superat[oaie]|modul[oi]|facsimile)\b")
    def text(node):
        # Do not let a hidden descendant supply the role or label.
        for child in node.iterdescendants():
            if (isinstance(child.tag, str) and not _visible_hub_node(child)
                    and child.text_content().strip()):
                raise ValueError("Hidden role text")
        value = " ".join(node.text_content().casefold().split())
        if len(value) > 2_000:
            raise ValueError("Hub label bound")
        return value

    title_matches = False
    if len(headings) == 1 and _visible_hub_node(headings[0]):
        title = text(headings[0])
        title_matches = (classify(title, "verona") == role
                         and bool(re.search(r"\belenc(?:o|hi)\b", title))
                         and bool(re.search(r"\bwhite[\s-]*list\b", title))
                         and not historical.search(title))

    attachment_anchors, exact_anchors = [], []
    for anchor in anchors:
        href = anchor.get("href")
        if not isinstance(href, str) or len(href) > 2_000:
            raise ValueError("Hub link bound")
        resolved = urljoin(page, href)
        if resolved == target:
            exact_anchors.append(anchor)
        # Extra documents, even hidden, older or off-host, veto the proof.
        if re.search(r"\.(?:pdf|docx?|xlsx?|ods|zip)$",
                     unquote(urlsplit(resolved).path), re.IGNORECASE):
            attachment_anchors.append(anchor)
    visible_exact = len(exact_anchors) == 1 and _visible_hub_node(exact_anchors[0])
    conflict = False
    if visible_exact:
        anchor = exact_anchors[0]
        # File-like text never supplies a positive role. An opposite role
        # token or historical/form wording is merely a conservative veto.
        label = text(anchor)
        visible_exact = bool(label)
        # Reject explicit archived sections around this anchor, without
        # treating an unrelated navigation menu as its document title.
        for ancestor in [anchor, *anchor.iterancestors()]:
            for attr in ("id", "class", "aria-label"):
                context = re.sub(r"[-_.]+", " ", ancestor.get(attr, "").casefold())
                conflict |= bool(historical.search(context))
        for sibling in anchor.itersiblings(preceding=True):
            if isinstance(sibling.tag, str) and sibling.tag in {"h2", "h3", "h4"}:
                conflict |= bool(historical.search(text(sibling)))
                break
        for value in (label, anchor.get("title", ""), anchor.get("aria-label", "")):
            value = " ".join(value.casefold().split())
            if len(value) > 2_000:
                raise ValueError("Hub label bound")
            veto = re.sub(r"[-_.]+", " ", value)
            hint = _population_label(veto)
            conflict |= (hint not in (None, role) or bool(historical.search(veto))
                         or bool(re.search(r"\b(?:domanda di iscrizione|come iscriversi)\b", veto)))
    return dict(unique_role_heading=title_matches, exact_links=len(exact_anchors),
                visible_exact_link=visible_exact, document_links=len(attachment_anchors),
                conflicting_role_or_history=conflict,
                accepted=bool(title_matches and visible_exact and not conflict
                              and attachment_anchors == exact_anchors))


def inspect_verona_hubs(report, store, proofs):
    """Only the fixed December 22 pair, same successful frozen robot check.

    Retain the December 4 review separately. A later check is allowed only if
    every exact original still matches, the two discoveries remain current,
    and the current immutable capture receipts are re-read. Nothing here
    binds a series, feeds a trial or changes the existing delivery route.
    """
    result = dict(state="not_current", populations=[], candidate_date_clue=None,
                  edition_approved=False, parser_binding_approved=False,
                  privacy_approved=False, distribution=False, publications=0)
    checked = report.get("checked_at")
    start = rotation.transform._capture_timestamp_utc(checked)
    pinned_start = rotation.transform._capture_timestamp_utc(VERONA_HUB_WHEN)
    if (report.get("authority_key") != "verona" or start is None or pinned_start is None
            or start < pinned_start or report.get("last_successful_check_at") != checked
            or report.get("status") not in ("baseline", "changed", "unchanged")):
        return result
    expected = {HOST + pin[4] for pin in VERONA_HUB_PINS}
    if (len(report.get("discovered_documents", [])) != 2
            or set(report["discovered_documents"]) != expected
            or not expected.issubset(report.get("captured_urls", []))):
        return result
    result["state"] = "incomplete_review"
    for role, page, page_hash, page_size, path, digest, size in VERONA_HUB_PINS:
        item = dict(population=role, sha256=digest, bytes=size,
                    original_verified=False, landing_verified=False)
        result["populations"].append(item)
        try:
            page_url, target = HOST + page, HOST + path
            obs = report["document_observations"][target]
            if (obs.get("landing_page") != page_url
                    or obs.get("first_seen_at") != VERONA_HUB_WHEN
                    or obs.get("last_seen_at") != checked):
                continue
            meta = report["resources"][target]
            if str(meta.get("content_type", "")).split(";")[0].strip().lower() != "application/pdf":
                continue
            # A subsequent successful check can change the HTML wrapper while
            # retaining the two exact pinned PDF originals. Re-read the current
            # immutable landing capture and validate the role/link from scratch;
            # never transfer a prior approval or accept a changed attachment.
            current_landing = report["resources"][page_url]
            item["pinned_landing_matches"] = (current_landing.get("sha256"),
                                              current_landing.get("byte_size")) == (page_hash, page_size)
            if start > pinned_start:
                page_hash, page_size = current_landing.get("sha256"), current_landing.get("byte_size")
            if (not isinstance(page_hash, str) or not rotation.transform._HEX64.fullmatch(page_hash)
                    or type(page_size) is not int or not 0 < page_size <= rotation.MAX_HTML):
                continue
            raw, proof = _read(report, store, start, page_url, "landing", page_hash, page_size,
                               expected_mime="text/html")
            proofs["dec22_"+role+"_landing"] = proof
            item["landing_verified"] = True
            item["links"] = verona_hub_link_review(raw, page_url, target, role)
            if not item["links"]["accepted"]:
                continue
            documents, _, _ = rotation.robots.discover_links(raw, page_url,
                                                              ["prefettura.interno.gov.it"], "verona")
            if set(documents) != {target}:
                continue
            raw, proof = _read(report, store, start, target, "candidate", digest, size,
                               expected_mime="application/pdf")
            if not raw.startswith(b"%PDF-"):
                continue
            proofs["dec22_"+role+"_original"] = proof
            item["original_verified"] = True
            # Reuse the ordinary bounded PDF heading profile. This is not a
            # verified edition date or full logical/table census.
            item["document"] = document_clues(raw, path, role, None)
            try:
                item["independent_pdf_comparison"] = verona_independent_pdf_clues(raw, role)
            except Exception:
                item["independent_pdf_comparison"] = {"state": "unverified"}
        except Exception:
            # Closed outcome only: do not log any source values.
            continue
    if (len(result["populations"]) == 2 and all(
            item["original_verified"] and item["landing_verified"]
            and item.get("links", {}).get("accepted")
            and item.get("document", {}).get("matching_heading_role")
            and not item["document"].get("conflicting_heading_role", True)
            for item in result["populations"])):
        result["state"] = "diagnostic_role_hubs_verified"
    else:
        for item in result["populations"]:
            item.get("independent_pdf_comparison", {}).pop("application_review", None)
            item.get("independent_pdf_comparison", {}).pop("continuation_review", None)
    return result


def treviso_current_listed_profile(report, raw):
    """Count only independently aligned dated rows, with exact current role receipts."""
    first, day, purpose, pins = PINS["treviso"]
    if day is not None or purpose != "expansion":
        raise ValueError("Unexpected Treviso scope")
    checked = report.get("checked_at")
    urls = {HOST + pin[4] for pin in pins}
    links = report.get("discovered_documents")
    captures = report.get("captured_urls")
    if (report.get("authority_key") != "treviso"
            or report.get("last_successful_check_at") != checked
            or report.get("errors") != [] or report.get("pending_urls") != []
            or not isinstance(links, list) or set(links) != urls or len(links) != 2
            or not isinstance(captures, list) or not urls <= set(captures)):
        raise ValueError("Unbound current Treviso pair")
    for role, page, _page_hash, _page_size, path, digest, size in pins:
        url = HOST + path
        observation = report.get("document_observations", {}).get(url, {})
        meta = report.get("resources", {}).get(url, {})
        if (observation.get("landing_page") != HOST + page
                or observation.get("last_seen_at") != checked
                or (role == "listed" and observation.get("first_seen_at") != first)
                or meta.get("resolved_url") != url or meta.get("sha256") != digest
                or meta.get("byte_size") != size or meta.get("content_type") != "application/pdf"):
            raise ValueError("Unbound current Treviso source")
        receipts = meta.get("reviewed_capture_history", [])
        matching = [r for r in receipts if r.get("checked_at") == checked
                    and r.get("population_scope") == role
                    and r.get("source_key") == ("treviso-listed" if role == "listed" else "treviso-applicants")
                    and r.get("sha256") == digest and r.get("byte_size") == size
                    and r.get("content_type") == "application/pdf"
                    and r.get("http_status") == 200 and r.get("reference_date") is None]
        if len(matching) != 1:
            raise ValueError("Missing or repeated current Treviso receipt")
    listed = next(pin for pin in pins if pin[0] == "listed")
    from white_list_archive.acquisition.single_pdf_intake import profile_pinned
    return profile_pinned("listed", raw, listed[5], listed[6], first, strict_headers=True)


def inspect(ledger, state, store):
    rows = {r["authority_key"]: r["selected_public_sources"] for r in ledger["prefectures"]}
    private, results = {}, []
    for key, (when, day, purpose, pins) in PINS.items():
        result = dict(authority=key, purpose=purpose, candidate_date_clue=day,
                      state="not_current", populations=[])
        results.append(result)
        report = state["robots"].get(key, {})
        pinned_start = rotation.transform._capture_timestamp_utc(when)
        checked = report.get("checked_at")
        start = rotation.transform._capture_timestamp_utc(checked)
        selected = rows.get(key, [])
        if (key not in rows or bool(selected) != (purpose == "refresh")
                or report.get("authority_key") != key or start is None or pinned_start is None
                or start < pinned_start or report.get("last_successful_check_at") != checked
                or report.get("status") not in ("baseline", "changed", "unchanged")):
            continue
        current_siena = key == "siena" and start >= rotation.transform._capture_timestamp_utc(SIENA_WHEN)
        if current_siena:
            when, pins = SIENA_WHEN, SIENA_PINS
            pinned_start = rotation.transform._capture_timestamp_utc(when)
            targets = [HOST + p[4] for p in pins]
            links, captures = report.get("discovered_documents"), report.get("captured_urls")
            observations = report.get("document_observations")
            if (not isinstance(links, list) or not isinstance(captures, list)
                    or len(links) != len(targets) or not isinstance(observations, dict)
                    or any(url not in links or url not in captures for url in targets)
                    or any(not isinstance(observations.get(url), dict) for url in targets)
                    or any(observations[HOST+p[4]].get("landing_page") != HOST+p[1]
                           or observations[HOST+p[4]].get("last_seen_at") != checked for p in pins)):
                continue
        result["checked_at"] = checked
        result["pin_checked_at"] = when
        if selected and (any(s["sha256"] in {p[5] for p in pins} for s in selected)
                         or (day is not None and any(date.fromisoformat(s["reference_date"]) >= date.fromisoformat(day)
                                for s in selected))):
            result["state"] = "already_selected_or_superseded"
            continue
        proofs, cache = {}, {}
        private[key] = proofs
        result["state"] = "incomplete_review"
        if key == "verona" and start >= rotation.transform._capture_timestamp_utc(VERONA_HUB_WHEN):
            # Do not let the December 4 review (or its date clue) silently
            # transfer to the December 22 pair. The nested diagnostic cannot
            # produce linked_originals_for_review or an intake packet.
            result["state"] = "not_current"
            result["current_role_hubs"] = inspect_verona_hubs(report, store, proofs)
            continue
        for role, page, page_hash, page_size, path, digest, size in pins:
            item = dict(population=role, sha256=digest, bytes=size,
                        original_verified=False, landing_verified=False)
            result["populations"].append(item)
            try:
                # The original document pin never changes. A later successful
                # sweep may carry a new HTML wrapper. Verify that exact current
                # page and its link independently; never transfer old approval.
                current_hash, current_size = page_hash, page_size
                if start > pinned_start:
                    entry = report.get("resources", {}).get(HOST+page, {})
                    current_hash, current_size = entry.get("sha256"), entry.get("byte_size")
                    if not isinstance(current_hash, str) or type(current_size) is not int:
                        raise ValueError("Current landing identity unavailable")
                page_identity = (page, current_hash, current_size)
                if page_identity not in cache:
                    cache[page_identity] = _read(report, store, start, HOST+page, "landing",
                                                 current_hash, current_size,
                                                 **({"expected_mime": "text/html"} if current_siena else {}))
                raw, proof = cache[page_identity]
                proofs[role+"_landing"] = proof
                item["landing_verified"] = True
                item["pinned_landing_matches"] = (current_hash, current_size) == (page_hash, page_size)
                role_day = ({"listed": "2026-12-17", "applicant": "2026-12-16"}[role]
                            if key == "foggia" else day)
                item["links"] = link_clues(raw, HOST+page, HOST+path, role, role_day, key)
                mime = "application/pdf" if role == "listed" else "application/msword"
                raw, proof = _read(report, store, start, HOST+path, "candidate", digest, size,
                                   **({"expected_mime": mime} if current_siena else {}))
                proofs[role+"_original"] = proof
                item["original_verified"] = True
                item["document"] = document_clues(raw, path, role, role_day)
                if (current_siena and item["links"]["exact_links"] == 1
                        and not item["links"]["conflicting_role_labels"]
                        and not item["document"].get("conflicting_heading_role", False)):
                    from white_list_archive.acquisition.siena_presence_audit import direct_comparison
                    item["direct_original_review"] = direct_comparison(role, raw)
                if current_siena and role == "listed" and (
                        item["links"]["exact_links"] == item["links"]["matching_role_labels"] == 1
                        and not item["links"]["conflicting_role_labels"]
                        and not item["document"].get("conflicting_heading_role", False)
                        and observations[HOST+path].get("first_seen_at") == SIENA_LISTED_FIRST
                        and not report.get("errors") and not report.get("pending_urls")):
                    from white_list_archive.acquisition.single_pdf_intake import profile_pinned
                    try:
                        item["listed_observation_review"] = profile_pinned(
                            role, raw, digest, size, SIENA_LISTED_FIRST, strict_headers=True)
                    except Exception:
                        item["listed_observation_review"] = {"status": "unverified"}
                    if item["listed_observation_review"].get("threshold_met") is True:
                        from white_list_archive.acquisition.siena_presence_audit import audit
                        item["listed_image_review"] = audit(raw)
                if key == "savona" and item["links"]["exact_links"] == 1 and (
                        item["links"]["matching_role_labels"] == 1
                        and not item["links"]["conflicting_role_labels"]
                        and not item["document"]["conflicting_heading_role"]):
                    try:
                        item["savona_successor_profile"] = savona_successor_clues(raw, role)
                    except Exception:
                        item["savona_successor_profile"] = {"state": "unverified"}
                if key == "fermo":
                    from white_list_archive.acquisition.fermo_successor_profile import profile
                    try:
                        item["physical_profile"] = profile(raw, role)
                    except Exception:
                        item["physical_profile"] = {"state": "unverified"}
                if key in {"foggia", "genova", "teramo", "treviso"} and item["links"]["exact_links"] == 1 and (
                        item["links"]["matching_role_labels"] == 1
                        and not item["links"]["conflicting_role_labels"]
                        and not item["document"]["conflicting_heading_role"]):
                    # Only the rehashed current exact pair reaches the bounded
                    # scanner; this never inherits the older parser's approval.
                    from white_list_archive.acquisition.late_november_pdf_preflight import scan_pdf
                    try:
                        profile = scan_pdf(raw, key, role)
                        # The reusable scanner’s date counters target 3 December.
                        # Only the physical evidence carries over to this candidate.
                        profile["counts"].pop("candidate_date_margin_clue_pages", None)
                        profile["counts"].pop("labelled_candidate_date_clue_pages", None)
                        # Do not expose the dated partition if either source date check fails.
                        if (key == "foggia" and role == "applicant"
                                and not (item["links"].get("explicit_date_labels") == 1
                                         and item["document"].get("explicit_heading_date"))):
                            profile.pop("foggia_applicant_partition_not_record_dispositions", None)
                        item["physical_profile"] = profile
                    except Exception:
                        item["physical_profile"] = {"state": "unverified"}
                    if key in {"teramo", "treviso"} and item["physical_profile"].get("state") != "unverified":
                        try:
                            reader = (teramo_independent_pdf_clues if key == "teramo"
                                      else treviso_independent_pdf_clues)
                            item["independent_identifier_comparison"] = reader(raw, role)
                        except Exception:
                            # No source values or exception text may leave the worker.
                            item["independent_identifier_comparison"] = {"state": "unverified"}
                    if (key == "treviso" and role == "listed"
                            and item.get("independent_identifier_comparison", {}).get("state") == "compared"):
                        try:
                            item["listed_observation_review"] = treviso_current_listed_profile(report, raw)
                        except Exception:
                            item["listed_observation_review"] = {"status": "unverified"}
            except Exception:
                # Do not log exceptions that might contain source values.
                continue
        if all(i.get("original_verified") and i.get("landing_verified")
               and i.get("links", {}).get("exact_links", 0) > 0
               and not i["links"]["conflicting_role_labels"] and "document" in i
               and (not current_siena or (
                   i["links"]["exact_links"] == i["links"]["matching_role_labels"] == 1
                   and i["document"].get("matching_heading_role") is True))
               and (key not in {"foggia", "latina", "treviso", "teramo", "savona"} or (
                   i["links"]["exact_links"] == i["links"]["matching_role_labels"] == 1
                   and not i["document"].get("conflicting_heading_role", False)
                   and (key != "savona" or not i.get("savona_successor_profile", {})
                        .get("margins", {}).get("margin_counts", {}).get("opposite_title_pages", 0))))
               for i in result["populations"]):
            result["state"] = "linked_originals_for_review"
    if "vibo-valentia" in rows and not rows["vibo-valentia"]:
        from vibo_successor_review import inspect as inspect_vibo
        vibo_proofs, vibo_result = inspect_vibo(state["robots"].get("vibo-valentia", {}), store)
        private["vibo-valentia"] = vibo_proofs
        results.append(vibo_result)
    return private, dict(results=results, approvals=0, publications=0)
