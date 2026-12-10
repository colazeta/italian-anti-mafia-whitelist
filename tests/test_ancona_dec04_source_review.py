from hashlib import sha256

from white_list_archive.acquisition.ancona_dec04_source_review import audit


def _fixture(label):
    base = "https://prefettura.interno.gov.it/"
    html = f'<a href="register.pdf">{label}</a>'.encode()
    pdf = b"%PDF- synthetic"
    landing = (base, sha256(html).hexdigest(), len(html))
    document = ("ambiguous_combined", base + "register.pdf", sha256(pdf).hexdigest(),
                len(pdf), "2026-12-04")
    payloads = {landing[1]: html, document[2]: pdf}

    class Store:
        def read_digest_verified(self, key):
            return payloads[key]

    return Store(), landing, document, payloads


def test_combined_official_link_counts_but_never_approves():
    store, landing, document, _ = _fixture(
        "WL Elenco delle imprese iscritte e di quelle richiedenti l’iscrizione"
    )
    report = audit(store, landing=landing, document=document, scan_pdf=lambda *args: {
        "pages": 25, "candidate_date_in_prefecture_title": True, "private_text": "private",
    })
    assert report["landing_bytes_verified"] and report["attachment_bytes_verified"]
    assert report["role_link_verified"] and not report["candidate_date_in_exact_role_link"]
    assert report["candidate_date_in_prefecture_title"]
    assert not report["official_edition_date_approved"]
    assert not report["population_complete"]
    assert not report["privacy_approved"]
    assert not report["public_release_eligible"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "private_text" not in repr(report)


def test_wrong_population_and_tampered_bytes_fail_independently():
    store, landing, document, data = _fixture("Elenco imprese iscritte aggiornato al 04/12/2026")
    data[document[2]] = b"?" * document[3]
    report = audit(store, landing=landing, document=document, scan_pdf=lambda *args: None)
    assert report["landing_bytes_verified"] and not report["attachment_bytes_verified"]
    assert not report["role_link_verified"]
    assert not report["candidate_date_in_exact_role_link"]
    assert "pdf_pages" not in report


def _pdf(lines):
    content = "BT /F1 14 Tf 50 760 Td " + " 0 -18 Td ".join(
        f"({line}) Tj" for line in lines
    ) + " ET"
    objects = (
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources "
        "<< /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
    )
    raw = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f"{i} 0 obj\n{body}\nendobj\n".encode())
    xref = len(raw)
    raw.extend(b"xref\n0 6\n0000000000 65535 f \n")
    raw.extend("".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode())
    raw.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(raw)


def test_pdf_title_accepts_explicit_edition_not_row_date_or_filename():
    from white_list_archive.acquisition.ancona_dec04_source_review import _pdf_headings

    title = ["Prefettura di Ancona", "White List"]
    check = lambda lines: _pdf_headings(_pdf(title + lines), "2026-12-04")
    assert check(["Aggiornamento al 4 dicembre 2026"]) == {
        "pages": 1, "candidate_date_in_prefecture_title": True
    }
    assert check(["Edizione del", "04/12/2026"])["candidate_date_in_prefecture_title"]
    assert not check(["elenco-04-12-2026.pdf", "Impresa 1 del 04/12/2026"])[
        "candidate_date_in_prefecture_title"
    ]
    assert not check(["Aggiornamento al 03/12/2026", "Impresa 1 del 04/12/2026"])[
        "candidate_date_in_prefecture_title"
    ]


def test_pdf_title_rejects_conflicting_explicit_dates_regardless_of_order():
    from white_list_archive.acquisition.ancona_dec04_source_review import _pdf_headings

    title = ["Prefettura di Ancona", "White List"]
    matching = "Aggiornamento al 4 dicembre 2026"
    conflicting = "Edizione del 03/12/2026"
    for lines in ([matching, conflicting], [conflicting, matching]):
        report = _pdf_headings(_pdf(title + lines), "2026-12-04")
        assert not report["candidate_date_in_prefecture_title"]


def test_pdf_title_allows_repeated_matching_dates_in_different_formats():
    from white_list_archive.acquisition.ancona_dec04_source_review import _pdf_headings

    title = ["Prefettura di Ancona", "White List"]
    lines = ["Edizione del 04/12/2026", "Aggiornamento al 4 dicembre 2026"]
    report = _pdf_headings(_pdf(title + lines), "2026-12-04")
    assert report["candidate_date_in_prefecture_title"]
