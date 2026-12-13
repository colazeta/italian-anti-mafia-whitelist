"""Look for documentary titles where archived links supply only filenames."""
from __future__ import annotations

from io import BytesIO
import re
from zipfile import ZipFile

from . import rotating_coverage as rotation
from .capture_bindings import _role

# Select by original identity only. Neither ordering nor path establishes a role.
ORIGINALS = {
    "terni": {"4f17418efbfb97d0f962118ecd3178804099d7c88f586bc972c39355dfa1ae2a": 68774},
    "novara": {"15a8f758981156b42202eb5824fffdfb6e52d2948b642a95942eac68326bc358": 37028,
               "252381e2561634ff37d47953b5ffc6c88faff777761bffa8a53bbe3a7b624904": 32499},
    "rieti": {"0e1d6ea01ae0e9d2e5daeaac0d74f870675692a46d05ba7c3ea937e4bf125443": 46469,
              "ac66f4ef718f630bf4467714845d94c32d4f5bdbb39027b64ac6395ad2553105": 50427},
}


def _hint(text):
    if not isinstance(text, str) or len(text) > 1024 or text.startswith("="):
        return None
    normal = " ".join(text.casefold().split())
    if re.search(r"\.(?:xlsx?|pdf|docx?)\b", normal):
        return None
    role = _role(normal)
    if re.search(r"\brichieste da evadere\b|\bhanno (?:chiesto|presentato domanda di) (?:l['’])?iscrizione\b", normal):
        return "applicant" if role in (None, "applicant") else "ambiguous_combined"
    return role


def _settings(member):
    # A print configuration is outside the workbook title vocabulary.
    # Only the standard, numbered OOXML print settings path is recognised.
    return bool(re.fullmatch(r"xl/printerSettings/printerSettings[1-9][0-9]{0,2}\.bin", member.filename))


def titles(raw):
    """Report sheet tab hints separately from captions preceding a recognised column header."""
    from openpyxl import load_workbook
    from .new_authority_archive_probe import header_clues

    if not 0 < len(raw) <= 100_000:
        raise ValueError("Unexpected original size")
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if (len(members) > 150 or len({m.filename for m in members}) != len(members)
                or sum(m.file_size for m in members) > 8_000_000
                or any(m.flag_bits & 1 or (m.filename.casefold().endswith(".bin") and not _settings(m))
                       for m in members)):
            raise ValueError("Unsupported workbook")
        # Do not let any binary member reach the XML reader. The original, its
        # digest and its catalogue receipt remain unchanged in the archive.
        settings = sum(_settings(m) for m in members)
        stream = BytesIO(raw)
        if settings:
            stream = BytesIO()
            with ZipFile(stream, "w") as xml_parts:
                for m in members:
                    if not _settings(m):
                        xml_parts.writestr(m.filename, archive.read(m))
            stream.seek(0)
    workbook = load_workbook(stream, read_only=True, data_only=False, keep_links=False)
    try:
        if not 1 <= len(workbook.worksheets) <= 12:
            raise ValueError("Unexpected workbook dimensions")
        tab, captions, headers = set(), set(), 0
        for ws in workbook.worksheets:
            if ws.sheet_state != "visible":
                continue
            tab.add(_hint(ws.title))
            pending = set()
            for row in ws.iter_rows(min_row=1, max_row=12, max_col=64, values_only=True):
                if len(header_clues(row)) >= 2:
                    headers += 1
                    captions.update(pending)
                    break
                values = [v for v in row if v is not None and str(v).strip()]
                if len(values) == 1 and isinstance(values[0], str):
                    pending.add(_hint(values[0]))
                elif values:
                    # Do not scan later lines as possible titles after an unknown grid starts.
                    break
        return dict(sheet_hints=sorted(tab-{None}), caption_hints=sorted(captions-{None}),
                    headers=headers, excluded_printer_settings=settings)
    finally:
        workbook.close()


def inspect_titles(robot, report, store, proofs):
    key = robot["authority_key"]
    if key not in ORIGINALS:
        return None
    stage = "check"
    try:
        if (report.get("authority_key") != key or report.get("status") not in {"baseline", "changed", "unchanged"}
                or report.get("checked_at") != report.get("last_successful_check_at")):
            raise ValueError("Incomplete territorial check")
        start = rotation.transform._capture_timestamp_utc(report["checked_at"])
        results = {}
        stage = "index"
        for url, resource in report["resources"].items():
            digest = resource.get("sha256")
            if digest not in ORIGINALS[key] or resource.get("last_checked_at") != report["checked_at"]:
                continue
            if (not rotation.robots.allowed(url, robot["allowed_hosts"]) or resource.get("resolved_url") != url
                    or digest in results or resource["byte_size"] != ORIGINALS[key][digest]):
                raise ValueError("Ambiguous input")
            entry = rotation._entry(report, url, "candidate", start)
            if not entry:
                raise ValueError("Missing discovery receipt")
            results[digest] = entry
        if set(results) != set(ORIGINALS[key]):
            raise ValueError("Incomplete comparison")
    except Exception:
        return {"status": "unverified", "stage": stage}

    # Keep one unreadable workbook from hiding independent checks. The keys
    # are the pinned file digests, never cells or workbook-supplied values.
    outputs = {}
    failed = False
    for digest, entry in results.items():
        stage = "receipt"
        try:
            raw, proofs["workbook_"+digest] = rotation._verify(store, entry)
            stage = "workbook"
            outputs[digest] = titles(raw)
        except Exception:
            failed = True
            outputs[digest] = {"unverified": stage}
    return {"status": "unverified" if failed else "diagnostic_only", "originals": outputs}
