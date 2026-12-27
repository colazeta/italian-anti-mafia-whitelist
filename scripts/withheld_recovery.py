"""Reconcile unnamed rows only within one pinned series and edition."""
from collections import Counter, defaultdict
import gzip
import json
import re
from observation_history import retain, encoded, snapshot
from white_list_archive.publishing import companies
from white_list_archive.publishing.source_positions import literal, MIXED, BLOCK

BASE = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
INDEX = "4d2b1e00121dbec326298862a31763c0218d915e5608064a268142ce313a87e2"
LIVE = "b0904c6b28885c15f056c4e658c4c19a8dcba34c63dc48db43cd1731c2542404"


def read(store, kind, sha):
    if not re.fullmatch("[a-f0-9]{64}",sha):
        raise ValueError()
    stream = store.client.get_object(Bucket=store.config.bucket, Key=f"history/v1/{kind}/{sha}.json.gz")["Body"]
    try:
        with gzip.GzipFile(fileobj=stream) as f:
            raw = f.read(250_000_001)
    finally:
        stream.close()
    if len(raw)>250_000_000 or companies.digest(raw)!=sha:
        raise ValueError()
    return json.loads(raw)


def checked(name):
    name = " ".join(name.split())
    if literal(name,companies) is not None:
        return name,"literal"
    # Separate explicit terminal field labels only after a complete company form.
    head = re.split(r"\s+(?:[-–,;]\s*)?(?:PEC|TEL[.]?|FAX|EMAIL|SEDE LEGALE|LEGALE RAPPRESENTANTE|CODICE FISCALE|PARTITA IVA|P[.]?\s*IVA|C[.]?\s*F[.]?)\s*[:=]\s*",name,maxsplit=1,flags=re.I)[0].strip(" ,-")
    if len(head)<len(name) and literal(head,companies):
        return head,"separate"
    return "",("blocked" if BLOCK.search(name) else "mixed" if MIXED.search(companies._fold(name)) else "syntax")


def reconcile(groups, records, reggio):
    lookup = defaultdict(set)
    for r in records:
        ident = companies._identifier(r)
        if ident:
            lookup[(r["source_key"],r["reference_date"],ident,r["source_status"],
                    companies._date(r.get("observed_listing_date")),companies._date(r.get("observed_expiry_date")),
                    companies._date(r.get("application_date")),tuple(companies._sections(r.get("requested_activities",[]))))].add(r["name"])
    out = []
    stats = Counter()
    for g in groups:
        for item in g["rows"]:
            if item["name"]:
                continue
            if "position" in item:
                name = reggio.get(item["position"],"")
                reason = "independent_read" if name else "position_review"
            else:
                matches = lookup[(g["key"],g["date"],item["identifier"],item["status"],item["listed"],
                                  item["expiry"],item["application"],tuple(item["sections"]))]
                if len(matches)==1:
                    name,reason = checked(next(iter(matches)))
                else:
                    name,reason = "", "ambiguous" if matches else "unmatched"
            stats[reason]+=1
            if name:
                out.append([g["key"],g["date"],companies.digest(companies.encode(item)),name])
    return sorted(out),dict(stats)


def run(reggio, stage):
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config),config)
    stage["step"]="release"
    body = snapshot.download(snapshot.PAGES_URL+"data/companies.json",21733859)
    if companies.digest(body)!=LIVE:
        return dict(previous_release_retired=True)
    stage["step"]="registry"
    rows = read(store,"registry",BASE)["records"]
    stage["step"]="editions"
    for entry in read(store,"selection",INDEX).values():
        rows.extend(read(store,"observations",entry["digest"])["records"])
    stage["step"]="matching"
    out,stats = reconcile(json.loads(body)["series"], rows, reggio)
    if sum(stats.values())!=176:
        raise ValueError()
    raw = encoded(out)
    return dict(recovered=len(out), reasons=stats, size=len(raw), digest=retain(store,"observations",raw))
