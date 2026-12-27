"""Reconcile unnamed rows only within one pinned series and edition."""
from collections import Counter, defaultdict
import gzip
import json
import re
from observation_history import retain, encoded, snapshot
from white_list_archive.publishing import companies
from white_list_archive.publishing.source_positions import literal, edition_form, MIXED, BLOCK

BASE = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
INDEX = "4d2b1e00121dbec326298862a31763c0218d915e5608064a268142ce313a87e2"
LIVE = "24b0f5ab38d375764fc6c810f0397435b2d52cde66b74f52332111e51d89d38d"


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
    if edition_form(name,companies) is not None:
        return name,"inside_form"
    # Separate explicit terminal field labels only after a complete company form.
    head = re.split(r"\s+(?:[-–,;]\s*)?(?:PEC|TEL[.]?|FAX|EMAIL|SEDE LEGALE|LEGALE RAPPRESENTANTE|CODICE FISCALE|PARTITA IVA|P[.]?\s*IVA|C[.]?\s*F[.]?)\s*[:=]\s*",name,maxsplit=1,flags=re.I)[0].strip(" ,-")
    if len(head)<len(name) and literal(head,companies):
        return head,"separate"
    return "",("blocked" if BLOCK.search(name) else "mixed" if MIXED.search(companies._fold(name)) else "syntax")


def variants(items, candidates):
    pool = Counter(candidates)
    blanks = []
    for item in items:
        if item["name"]:
            label = item.get("source_name",item["name"])
            if not pool[label]:
                return []
            pool[label] -= 1
        else:
            blanks.append(item)
    if not blanks or sum(pool.values()) != len(blanks):
        return []
    if len({companies.encode(item) for item in blanks}) != 1:
        return []
    names = sorted(pool.elements())
    for name in names:
        form = companies.corporate_name(name)
        if not form or form[0] != blanks[0]["form"] or not checked(name)[0]:
            return []
    return names


def signature(item):
    return (item["identifier"],item["status"],item["listed"],item["expiry"],item["application"],tuple(item["sections"]))


def reconcile(groups, records, reggio):
    lookup = defaultdict(list)
    for r in records:
        ident = companies._identifier(r)
        if ident:
            lookup[(r["source_key"],r["reference_date"],ident,r["source_status"],
                    companies._date(r.get("observed_listing_date")),companies._date(r.get("observed_expiry_date")),
                    companies._date(r.get("application_date")),tuple(companies._sections(r.get("requested_activities",[]))))].append(r["name"])
    out = []
    stats = Counter()
    for g in groups:
        buckets = defaultdict(list)
        for row in g["rows"]:
            if "position" not in row:
                buckets[signature(row)].append(row)
        plans = {}
        for item in g["rows"]:
            if item["name"]:
                continue
            if "position" in item:
                name = reggio.get(item["position"],"")
                reason = "independent_read" if name else "position_review"
            else:
                matches = lookup[(g["key"],g["date"],item["identifier"],item["status"],item["listed"],
                                  item["expiry"],item["application"],tuple(item["sections"]))]
                sig = signature(item)
                if len(set(matches))==1:
                    name,reason = checked(next(iter(matches)))
                elif matches:
                    if sig not in plans:
                        plans[sig] = variants(buckets[sig],matches)
                    if plans[sig]:
                        name,reason = checked(plans[sig].pop())[0],"variant"
                    else:
                        same_form = {v for v in matches if (companies.corporate_name(v) or [None])[0] == item["form"]}
                        if len(same_form)==1 and len(buckets[sig])==1:
                            name,reason = checked(next(iter(same_form)))
                        else:
                            reason = "multiplicity" if len(buckets[sig]) != len(matches) else "different_fields"
                            name = ""
                else:
                    name,reason = "", "ambiguous" if matches else "unmatched"
            if reason == "mixed":
                marker = MIXED.search(companies._fold(next(iter(matches))))
                if marker:
                    reason = "mixed_" + marker[0].replace(" ","_") + ("_digits" if re.search(r"\d", next(iter(matches))) else "_text")
            stats[reason]+=1
            if name:
                out.append([g["key"],g["date"],companies.digest(companies.encode(item)),name])
    return sorted(out),dict(stats)


def run(reggio, stage):
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config),config)
    stage["step"]="release"
    body = snapshot.download(snapshot.PAGES_URL+"data/companies.json",50_000_000)
    if companies.digest(body)!=LIVE:
        return dict(previous_release_retired=True)
    stage["step"]="registry"
    rows = read(store,"registry",BASE)["records"]
    stage["step"]="editions"
    for entry in read(store,"selection",INDEX).values():
        rows.extend(read(store,"observations",entry["digest"])["records"])
    stage["step"]="matching"
    out,stats = reconcile(json.loads(body)["series"], rows, reggio)
    if sum(stats.values())!=7:
        raise ValueError()
    previous = read(store,"observations","1d25c53887e4511c0cbd8cf2a183e7847aff658c63618fe56aa2d225f2a0335d")
    raw = encoded(sorted(previous+out))
    return dict(recovered=len(out), reasons=stats, size=len(raw), digest=retain(store,"observations",raw))
