"""Finite exact current Rovigo Word pair; private source-only comparison."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urljoin

import depth_rovigo as legacy
from white_list_archive.acquisition import rovigo_intake as word


HOST = "https://prefettura.interno.gov.it"
SOURCE = "rovigo-robot-discovery"
# Exact successful robot-state 82bd96a6e05a731057e0704d8095c5672abf5c04, 28 December.
LANDING = (HOST + "/it/prefetture/rovigo/evidenza/white-list",
           "56a8f545-3b7b-44b8-b148-fe48fdf75dae",
           "6831ebb915c775e30e2b05e41c56b62199e0a91fada44a38afe10d00fb6ef6f4",
           145352, "2026-12-28T13:33:38.612759+00:00", "text/html")
PINS = {
    "listed": (HOST + "/sites/default/files/0/2026-12/elenco-ditte-iscritte-wl_2.doc",
               "4b6b036e-d820-4e1d-9356-ea9b3b20f1d7",
               "3205d581a7621a8e5d565e7536dbc036be73127da8d02587ca970db868159ba9",
               491008, "2026-12-28T13:33:43.114823+00:00", "application/msword"),
    "applicant": (HOST + "/sites/default/files/0/2026-12/elenco-ditte-richiedenti-iscrizione-wl_2.doc",
                  "86ff138c-00be-4877-9235-5d305577fb75",
                  "512ed4ab08806d4abc669305d5614c2e6c08a71d0f04d410a11b494bd0c51ef9",
                  98304, "2026-12-28T13:33:40.800918+00:00", "application/msword"),
}
PREVIOUS = {
    # The exact prior pair already used for documentary 285/42 publication.
    "listed": (HOST + "/sites/default/files/0/2026-12/elenco-ditte-iscritte-wl_1.doc",
               "412c97a1-1fc9-44b5-b79f-e79100bd10b5",
               "35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e",
               490496, "2026-12-26T00:32:05.213027+00:00", "application/msword"),
    "applicant": (HOST + "/sites/default/files/0/2026-12/elenco-ditte-richiedenti-iscrizione-wl_1.doc",
                  "ba1009cd-0154-454c-b5c1-824a06fada91",
                  "0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa",
                  97280, "2026-12-26T00:32:00.278848+00:00", "application/msword"),
}
OBSERVED = "2026-12-28"


def require(ok):
    if not ok:
        raise ValueError("Current Rovigo source check incomplete")


def checked(raw, pin):
    require(type(raw) is bytes and 0 < len(raw) == pin[3] <= 1_000_000
            and sha256(raw).hexdigest() == pin[2])
    return raw


def load(store, pin):
    from white_list_archive.storage.capture_catalogue import CaptureCatalogue
    from white_list_archive.storage.catalogue_recovery import load_catalogued_capture
    url, cid, digest, size, captured, mime = pin
    manifest, receipt = load_catalogued_capture(CaptureCatalogue(store), source_key=SOURCE, capture_id=cid)
    require(manifest["resource_url"] == manifest["resolved_url"] == url
            and manifest["sha256"] == digest and manifest["byte_size"] == size
            and manifest["captured_at"] == captured and manifest["http_status"] == 200
            and manifest["content_type"].split(";")[0].strip().lower() == mime
            and manifest.get("reference_date") is None)
    return checked(store.read_verified(manifest), pin), receipt["catalogue_record_sha256"]


def role_evidence(raw):
    from lxml import html
    from coverage_census import classify
    from successor_review import link_clues, _visible_hub_node
    raw.decode("utf-8", errors="strict")
    root = html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8", no_network=True,
                                                       collect_ids=False, recover=False))
    require(not root.xpath("//base[@href]") and len(root.xpath("//a[@href]")) <= 10_000)
    verified = {}
    for role, pin in PINS.items():
        url = pin[0]
        clue = link_clues(raw, LANDING[0], url, role, None, "rovigo")
        nodes = [a for a in root.xpath("//a[@href]") if urljoin(LANDING[0], a.get("href")) == url]
        def visible_label(node):
            return (_visible_hub_node(node) and not any(
                isinstance(child.tag, str) and not _visible_hub_node(child)
                and child.text_content().strip() for child in node.iterdescendants()))
        verified[role] = bool(clue["exact_links"] == clue["matching_role_labels"] == 1
            and not clue["conflicting_role_labels"] and len(nodes) == 1 and visible_label(nodes[0])
            and classify(" ".join(" ".join(nodes[0].itertext()).split()).casefold(), "rovigo") == role)
    return verified


def day(cell):
    values = list(word._dates(cell))
    return bool(word._DATE.fullmatch(cell) and len(values) == 1 and values[0][0]
                and "2012-01-01" <= values[0][0] <= OBSERVED)


def source_dates(report):
    result = report.get("labelled_document_dates", [])
    require(all(re.fullmatch(r"20\d\d-\d\d-\d\d", d) and date.fromisoformat(d) <= date.fromisoformat(OBSERVED)
                for d in result) and len(result) <= 3)
    return result


def listed_review(native, docbook, landing_role=False):
    physical, readings, report = {}, {}, {}
    veto = []
    summary = {}
    for engine, (rows, paras) in (("native",native),("docbook",docbook)):
        require(0 < len(rows) <= 2000 and sum(map(len,rows)) <= 20000)
        census, candidates, _ = word._reconcile(rows, paras, "listed")
        physical[engine] = [tuple(map(word._normal,row)) for row in rows]
        readings[engine] = candidates
        report[engine] = census
        veto.extend(legacy._token(" ".join(row)) for row in rows)
        veto.extend(map(legacy._token,paras))
        summary[engine] = dict(physical_rows=len(rows), candidate_rows=census["candidate_rows"],
                               explicit_role=bool(census["role_cue"] and not census["explicit_empty_cue"]),
                               document_authority_cue=bool(census["authority_cue"]),
                               labelled_dates=source_dates(census))
    comparison = word._listed_reviews(physical, readings, report, OBSERVED)
    strict = comparison.get("rovigo_listing_review", {})
    ordered = comparison.get("rovigo_ordered_review", {})
    summary.update(header_verified=bool(strict.get("header_verified")),
                   strict_aligned_rows=strict.get("aligned_rows",0),
                   shared_candidates=ordered.get("shared_candidates",0),
                   ordered_gap_verified=bool(ordered.get("order_verified") and not ordered.get("ambiguous_gap")),
                   ordered_aligned_rows=ordered.get("aligned_rows",0),
                   current_candidate_keys=0)
    # Choose only a full exact positional match or the existing unique single-gap
    # rule. Neither is approval of the role/edition or any row dissemination.
    # The independently verified official Rovigo landing is the authority
    # attribution; do not require a fictitious authority name inside a DOC.
    # Both DOC readers still need explicit population cues and exact header.
    if landing_role is True and all(summary[e]["explicit_role"] for e in ("native","docbook")) and strict.get("header_verified"):
        a,b = (report[e]["candidate_rows"] for e in ("native","docbook"))
        if a == b == strict.get("aligned_rows") and ordered.get("contiguous") and strict.get("threshold_met"):
            summary["current_candidate_keys"] = strict["candidate_keys"]
        elif (summary["ordered_gap_verified"] and ordered.get("contiguous")
              and ordered.get("threshold_met") and a == b + 1 and ordered.get("aligned_rows") == b
              and ordered.get("shared_candidates") == b):
            summary["current_candidate_keys"] = ordered["candidate_keys"]
    return summary, veto


def application_review(native, writer, veto):
    from white_list_archive.publishing import companies, source_positions
    summary = {"native_rows":len(native[0]),"writer_rows":len(writer[0]),"body_rows":0,
               "agreed_rows":0,"header_and_role_agree":False,"all_context_matches":False,
               "documentary_candidate_positions":0}
    require(all(0 < len(r) <= 2000 and sum(map(len,r)) <= 20000 for r,_ in (native,writer)))
    a,b = legacy._layout(*native),legacy._layout(*writer)
    if not a or not b:
        return summary
    ca,left,okay_a=a
    cb,right,okay_b=b
    if ca!=cb or left[0]!=right[0] or len(left)!=len(right) or not okay_a or not okay_b:
        return summary
    require(all(len(row)==7 for row in left+right))
    summary["header_and_role_agree"]=True
    left,right=left[1:],right[1:]
    summary["body_rows"]=len(left)
    summary["agreed_rows"]=sum(x==y for x,y in zip(left,right,strict=True))
    if left!=right or len(left)<10:
        return summary
    names=Counter(legacy._token(r[ca["name"]]) for r in left)
    codes=Counter()
    for r in left:
        codes.update({v.lstrip("0") for v in re.findall(r"[0-9]{8,}", legacy._token(r[ca["identifier"]]))})
    def context(row):
        name=legacy._token(row[ca["name"]])
        code=row[ca["identifier"]]
        seat=legacy._token(row[ca["address"]])
        if (not name or names[name]!=1 or source_positions.literal(row[ca["name"]],companies) is None
                or sum(c.isalpha() for c in seat)<2 or not day(row[ca["application_date"]])
                or row[ca["status"]] or any(legacy._HOLD.search(legacy._token(c)) for c in row)
                or any(word._DATE.search(c) for j,c in enumerate(row) if j!=ca["application_date"])
                or any(name in text for text in veto)):
            return False
        # Irregular identifiers are not repaired. Their name/context can
        # support a documentary total only, never an identity. A literal
        # valid identifier must also be unique and absent from listed text.
        possible_codes={v.lstrip("0") for v in re.findall(r"[0-9]{8,}", legacy._token(code)) if v.lstrip("0")}
        if any(codes[key]!=1 or any(key in text for text in veto) for key in possible_codes):
            return False
        return True
    summary["all_context_matches"]=all(context(row) for row in left)
    if summary["all_context_matches"]:
        summary["documentary_candidate_positions"]=len(left)
    return summary


def continuity(previous, current, role):
    """Compare exact body row multisets across already pinned captures."""
    def bound(read):
        rows, paras = read
        if role=="applicant":
            layout=legacy._layout(rows,paras)
            require(layout is not None and layout[2])
            col, table, _=layout
            return tuple(sorted(col.items())), Counter(table[1:])
        report, candidates, _=word._reconcile(rows,paras,"listed")
        require(report["role_cue"] and report["header_rows"]==1)
        result=Counter((tuple((k,tuple(v)) for k,v in sorted(columns.items())),
                        tuple(map(word._normal,row))) for _,row,columns in candidates)
        return tuple(sorted((k,tuple(v)) for k,v in report["header_columns"][0].items())), result
    try:
        a,left=bound(previous)
        b,right=bound(current)
        require(a==b and left and right)
        shared=left & right
        return dict(previous_rows=sum(left.values()),current_rows=sum(right.values()),
                    shared_exact_rows=sum(shared.values()),
                    identical=left==right)
    except Exception:
        return {"comparison_verified":False}


def screen(folder,progress=None):
    if progress is None: progress={}
    progress["stage"]="verify_child_pins"
    landing=checked((folder/"landing.bin").read_bytes(),LANDING)
    originals={role:checked((folder/(role+".bin")).read_bytes(),pin) for role,pin in PINS.items()}
    previous={role:checked((folder/("old-"+role+".bin")).read_bytes(),pin) for role,pin in PREVIOUS.items()}
    roles={"listed":False,"applicant":False}
    try:
        roles=role_evidence(landing)
    except Exception:
        pass
    progress["stage"]="listed_review"
    native_l,other_l=word._native(originals["listed"]),word._docbook(originals["listed"])
    listed,veto=listed_review(native_l,other_l,roles["listed"])
    progress["stage"]="applicant_review"
    native_a,other_a=word._native(originals["applicant"]),legacy._writer(originals["applicant"])
    applicants=application_review(native_a,other_a,veto)
    progress["stage"]="continuity_review"
    history={
        "listed_native":continuity(word._native(previous["listed"]),native_l,"listed"),
        "listed_docbook":continuity(word._docbook(previous["listed"]),other_l,"listed"),
        "applicant_native":continuity(word._native(previous["applicant"]),native_a,"applicant"),
        "applicant_writer":continuity(legacy._writer(previous["applicant"]),other_a,"applicant"),
    }
    return dict(authority="rovigo",diagnostic_only=True,role_links=roles,listed=listed,applicant=applicants,
                continuity=history,
                edition_approved=False,population_binding_approved=False,privacy_approved=False,publications=0)


def validate(result):
    # A child parser cannot return arbitrary strings/private position details.
    allowed={"authority","diagnostic_only","role_links","listed","applicant","edition_approved",
             "population_binding_approved","privacy_approved","publications","continuity"}
    require(type(result) is dict and set(result)==allowed and result["authority"]=="rovigo"
            and result["diagnostic_only"] is True and type(result["publications"]) is int and result["publications"]==0
            and all(result[k] is False for k in ("edition_approved","population_binding_approved","privacy_approved")))
    require(set(result["role_links"])==set(PINS) and all(type(v) is bool for v in result["role_links"].values()))
    l=result["listed"]; a=result["applicant"]
    require(set(l)=={"native","docbook","header_verified","strict_aligned_rows","shared_candidates",
                    "ordered_gap_verified","ordered_aligned_rows","current_candidate_keys"})
    require(set(a)=={"native_rows","writer_rows","body_rows","agreed_rows","header_and_role_agree",
                    "all_context_matches","documentary_candidate_positions"})
    for e in ("native","docbook"):
        require(set(l[e])=={"physical_rows","candidate_rows","explicit_role","document_authority_cue","labelled_dates"})
        source_dates({"labelled_document_dates":l[e]["labelled_dates"]})
        require(type(l[e]["explicit_role"]) is bool and type(l[e]["document_authority_cue"]) is bool)
        require(all(type(l[e][k]) is int and 0<=l[e][k]<=2000 for k in ("physical_rows","candidate_rows")))
    for group,bools,skip in ((l,{"header_verified","ordered_gap_verified"},{"native","docbook"}),
                             (a,{"header_and_role_agree","all_context_matches"},set())):
        for k,v in group.items():
            if k not in skip:
                require(type(v) is bool if k in bools else type(v) is int and 0<=v<=2000)
    continuity_result=result["continuity"]
    require(set(continuity_result)=={"listed_native","listed_docbook","applicant_native","applicant_writer"})
    for c in continuity_result.values():
        if c=={"comparison_verified":False}:
            continue
        require(set(c)=={"previous_rows","current_rows","shared_exact_rows","identical"}
                and type(c["identical"]) is bool
                and all(type(c[k]) is int and 0<=c[k]<=2000 for k in ("previous_rows","current_rows","shared_exact_rows"))
                and c["shared_exact_rows"]<=min(c["previous_rows"],c["current_rows"])
                and c["identical"] == (c["shared_exact_rows"]==c["previous_rows"]==c["current_rows"]))
    return result


def run(loader,progress=None):
    if progress is None: progress={}
    with TemporaryDirectory() as root:
        folder=Path(root)
        receipts={}
        for name,pin in (("landing",LANDING),*PINS.items(),*((f"old-{r}",pin) for r,pin in PREVIOUS.items())):
            progress["stage"]=name+"_receipt"
            raw,receipt=loader(pin)
            with (folder/(name+".bin")).open("xb") as target:
                target.write(checked(raw,pin))
            receipts[name]={"source_sha256":pin[2],"catalogue_sha256":receipt,"observed_at":pin[4]}
        # All three exact receipts first, then native/Word converters with no
        # inherited storage credentials, restricted output and bounded timeout.
        progress["stage"]="offline"
        child=subprocess.run([sys.executable,__file__,root],env={"PYTHONUTF8":"1"},
                             capture_output=True,timeout=300,check=False)
        require(len(child.stdout)<100_000)
        result=json.loads(child.stdout)
        if child.returncode:
            if (type(result) is dict and result.get("status")=="blocked"
                    and result.get("stage") in {"verify_child_pins","listed_review","applicant_review","continuity_review"}):
                progress["stage"]=result["stage"]
            raise ValueError("Current Rovigo source check incomplete")
        result=validate(result)
    result["receipts"]=receipts
    return result


def main(args):
    progress={"stage":"offline" if args else "catalogue"}
    try:
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            if args:
                require(len(args)==1)
                result=validate(screen(Path(args[0]),progress))
            else:
                from white_list_archive.storage.evidence import EvidenceStore,StoreConfig,client_for
                cfg=StoreConfig.from_env()
                store=EvidenceStore(client_for(cfg),cfg)
                result=run(lambda p:load(store,p),progress)
    except Exception:
        print(json.dumps({"authority":"rovigo","status":"blocked","stage":progress["stage"],"diagnostic_only":True,"publications":0}))
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
