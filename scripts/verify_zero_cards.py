"""Private original checks for the reviewed zero-card selection."""
from collections import Counter, defaultdict
import json


def require(ok):
    if not ok:
        raise ValueError("Unverified original or projection")


def safe_groups(targets, candidates, prior, label):
    seen = Counter(label(r["name"]) for rows in candidates.values() for r in rows)
    previous = {label(r["name"]) for r in prior}
    out = {}
    for key, rows in candidates.items():
        total = targets[key]["presences"]
        require(len(rows) <= total)
        clean = [r for r in rows if label(r["name"]) not in previous and seen[label(r["name"])] == 1]
        if len(clean) >= 10 and (len(clean) == total or total - len(clean) >= 10):
            out[key] = clean
    return out


def _rieti(raw, source, review):
    import depth_rieti as r
    grid = r._grid(raw, "applicant")
    keys, _, _ = r._applications(grid)
    rows, shapes, hidden, formulas, errors, _ = grid
    header, cols = r._header(rows, shapes, "applicant")
    require(len(keys) == source["presences"] and source["population_scope"] == "applicant")
    for i, row in enumerate(rows):
        loc = source["sha256"], 1, i + 1
        review.observe(loc, row)
        if i < 15 or i <= header or i in errors or any(k == i for k, _ in set(hidden) | set(formulas)):
            continue
        if not hasattr(row[7], "date") or (r.prior.clean(row[0]), r.prior.clean(row[1]), row[7].date()) not in keys:
            continue
        for field in ("tax_code", "vat_number"):
            j = cols[field]
            if review.wanted(source["source_key"], row[j]):
                review.add(source["source_key"], loc, row, (cols["name"], j, 7), True,
                           not row[cols["status"]] and cols["name"] == 0)


def _dates(store, source, dates):
    import fiscal_receipt_details as receipts
    area = source["authority_key"]
    data = receipts._read(store, area)
    receipts._rows(area, source, data)
    listed = source["population_scope"] == "listed"
    for row in data["iscrizioni" if listed else "domande"]:
        pair = source["source_key"], row["denominazione"], row["campo_originale"]
        dates[pair].append(row["data_iscrizione" if listed else "data_domanda"])


def field_candidates(payload, current, *, classify, literal, expected=514):
    """Prepare exact literal-span candidates from the frozen receipt, never new IDs."""
    counts = Counter()
    candidates = []
    seen = set()
    for batch in payload["cohorts"]:
        source = batch["source"]
        key = source["source_key"]
        rows = batch["rows"]
        require(key not in seen and source in current and source["digest_basis"] == "raw"
                and source["population_scope"] in ("listed", "applicant")
                and batch["expected"] == batch["isolated"] == source["presences"] == len(rows)
                and batch["pending"] == 0)
        seen.add(key)
        ordinals = set()
        for item in rows:
            ordinal = item["ordinal"]
            require(type(ordinal) is int and 1 <= ordinal <= len(rows)
                    and ordinal not in ordinals and item["state"] == "residual")
            ordinals.add(ordinal)
            if item["documentary_check"] != "field_review":
                continue
            row = item["evidence"]
            if row.get("reader_review") or row.get("fiscal_hold"):
                counts["source_hold"] += 1
                continue
            reason = classify(row)
            # Never override conflicts, missing fields, multiple values or alpha cases.
            projection = literal(row) if reason in (
                "format_review", "signal_review", "recoverable") else None
            if projection is None:
                counts[reason] += 1
                continue
            _, spans, shape = projection
            # Keep only references to the original receipt, not names or numbers.
            candidates.append((key, source["sha256"], source["population_scope"],
                               ordinal, tuple(spans), shape))
            counts["literal_candidate"] += 1
    require(counts.total() == expected)
    return candidates, counts


def verify(store, current):
    from recover_five_cells import _read
    from white_list_archive.publishing import consultation, companies
    digest = "cc577cf23ddd752823791f4aa88d74a14cb32bc3a9c7084c35e0e78d95339e4a"
    raw = _read(store, digest)
    payload = json.loads(raw)
    require(companies.digest(raw) == digest and payload["method"] == "zero_card_occurrences_v1"
            and payload["publication_approved"] is False and payload["national"] == consultation.NATIONAL
            and payload["index"] == consultation.INDEX and payload["consultation"] == "af699cc79114e1f8d509f7eed8962c2a03c62866e37af626a668edc5f8cd4966"
            and consultation.authorised() and companies.digest(companies.encode(current)) ==
            "ba0337244d8b65d559976baca9eb9d65d50fb27375eab7ad1002220a297c5061")
    result = _verify(store, payload, current)
    import fiscal_documentary_fields as fields
    import fiscal_documentary_literals as literals
    import fiscal_documentary_routes as routes
    _, counts = field_candidates(payload, current, classify=fields._field, literal=literals._literal)
    # One national partition only; do not disclose the positions or small cells.
    result["field_review"] = routes._safe(counts)
    require(sum(result["field_review"].values()) == 514)
    if consultation.RECEIPT != payload["consultation"]:
        require(result.get("sha256") == consultation.RECEIPT)
        result["status"] = "verified_current"
    return result


def _verify(store, payload, current):
    import depth_la_spezia as spezia
    import depth_workbooks
    import fiscal_access_dossier as d
    import fiscal_access_eligibility as proof
    import fiscal_documentary_recovery as recovery
    import fiscal_terni_literals as terni
    from recover_five_cells import _read, _retain
    from white_list_archive.publishing import consultation, companies

    targets = {}
    rows = []
    for batch in payload["cohorts"]:
        s = batch["source"]
        key = s["source_key"]
        require(key not in targets and s in current and s["digest_basis"] == "raw")
        targets[key] = s
        for item in batch["rows"]:
            if item["documentary_check"] != "physical_review":
                continue
            row = item["evidence"]
            code, = recovery._numbers(row)
            queue = "dossier_review" if d.fiscal.receipt(s)[0] else "source_review"
            rows.append((key, row["name"], code, queue))
    require(len(rows) == 87 and len(targets) == 10)
    review = d._Review(targets, rows)
    require(len(review.pairs) == len(rows))
    dates = defaultdict(list)
    html = {}
    for key, s in targets.items():
        area = s["authority_key"]
        if area in ("rieti", "la-spezia"):
            pin, = (p for p in depth_workbooks.pins(area) if p["sha256"] == s["sha256"])
        else:
            pin, = d._pins(s)
        require(pin["url"] == s["source_url"] and pin["sha256"] == s["sha256"])
        raw = d._original(store, pin)
        if d.fiscal.receipt(s)[0]:
            _dates(store, s, dates)
        if area == "rieti":
            _rieti(raw, s, review)
        elif area in ("terni", "novara"):
            d._workbook(raw, s, review)
        elif area == "la-spezia":
            html[s["population_scope"]] = raw
            if s["population_scope"] == "applicant":
                d._html(raw, s, review)
        else:
            d._pdf(raw, pin, s, review)
    listed = []
    report = spezia.diagnostics(html["listed"], html["applicant"], fiscal=listed)
    spezia.review_metrics(report)
    membership = json.loads(_read(store, terni.MEMBERSHIP))
    require(membership["source"] == terni.members.SOURCE and membership["publication_approved"] is False)
    prior = json.loads(_read(store, payload["consultation"]))["observations"]
    require(len(prior) == 413)
    candidates = defaultdict(list)
    origins = Counter(companies.encode(consultation._origin(s)) for s in current)
    for key, name, code, _ in rows:
        s = targets[key]
        card = dict(consultation._origin(s), name=name)
        if s["authority_key"] == "la-spezia" and s["population_scope"] == "listed":
            if listed.count((name, code)) != 1 or review.places[code] or code in review.veto:
                continue
        elif review.reason(code, dates) != "privacy_review":
            continue
        if key == terni.members.SOURCE and card not in membership["private_review"]:
            continue
        if (d._privacy(name) and not proof._RESTRICTION.search(companies._fold(name))
                and origins[companies.encode(consultation._origin(s))] == 1
                and s["source_url"].startswith("https://prefettura.interno.gov.it/")):
            candidates[key].append(card)
    accepted = safe_groups(targets, candidates, prior, d._stem)
    if not accepted:
        return dict(status="held", new_cards=0, approved=False)
    cards = prior + [r for group in accepted.values() for r in group]
    product = dict(schema_version=1, observations=sorted(cards, key=companies.encode))
    body = companies.encode(product)
    require(len(body) <= consultation.LIMIT and len(set(map(companies.encode, cards))) == len(cards))
    digest, reused = _retain(store, product)
    require(digest == companies.digest(body))
    return dict(status="private", groups={k:len(v) for k,v in accepted.items()},
                count=len(cards), size=len(body), sha256=digest, reused=reused, new_cards=0, approved=False)
