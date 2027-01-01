
import json,re,csv,urllib.parse,urllib.request,time,os,glob,collections
D='/workspace/whitelist-scouting/cycle-09'
S='/cursor/stores/store-b6104b9c-0f12-4b40-bc2f-1be01e3d5c81/whitelist-scouting'
A6='alessandria aosta barletta-andria-trani biella bolzano-bozen brindisi cagliari chieti como cremona crotone cuneo enna forli-cesena gorizia grosseto imperia laquila lecco lucca messina modena napoli palermo perugia piacenza potenza prato ravenna roma torino trapani trento'.split()
known=set()
for f in glob.glob(S+'/cycle-*/*.csv'):
    try:
        for r in csv.DictReader(open(f,encoding='utf8')):
            for k in ('direct_url','final_url'):
                u=r.get(k) or ''
                if u: known.add(re.sub(r'^https?://','',urllib.parse.unquote(u)).replace(':80/','/'))
    except Exception: pass
folders=collections.defaultdict(set)
for r in csv.DictReader(open(S+'/cycle-08/sources_cumulative.csv',encoding='utf8')):
    m=re.search(r'prefettura\.interno\.gov\.it/sites/default/files/(\d+)/',r['direct_url'])
    if m and r['authority_key'] in A6: folders[r['authority_key']].add(m.group(1))
print({a:sorted(v) for a,v in folders.items()}, [a for a in A6 if a not in folders])
UA={'User-Agent':'whitelist-archive-research/1.0 (contact via github colazeta)'}
out=json.load(open(D+'/cdx_cycle6.json'))
for a in ['cremona']:
    for n in sorted(folders.get(a,[])):
        if n=='0' or ('error' not in out.get(a+'/'+n,{'error':1})): continue
        q='https://web.archive.org/cdx/search/cdx?url=prefettura.interno.gov.it/sites/default/files/%s/&matchType=prefix&output=json&fl=timestamp,original,mimetype,statuscode,digest,length&filter=statuscode:200&collapse=digest&limit=5000'%n
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(q,headers=UA),timeout=60) as r: data=json.loads(r.read() or b'[]'); break
            except Exception as e:
                data=None; err=str(e); time.sleep(10*(attempt+1))
        if data is None: out[a+'/'+n]={'error':err}; print('ERR',a,n,err[:80]); continue
        rows=data[1:] if data else []
        cand=[]
        for ts,orig,mt,sc,dg,ln in rows:
            fn=urllib.parse.unquote(orig.rsplit('/',1)[-1]).lower()
            if not re.search(r'\.(pdf|xlsx?|docx?|ods|zip|csv)$',fn): continue
            if not re.search(r'elenc|iscritt|richied|white|wl|ditte|impres|fornitor',fn): continue
            if re.search(r'modell|modul|mod[-_.]|istanza|schema|circ|decreto|dpcm|normativ|allegato_?[a-e]\b|manuale|interesse|vademecum|art[-_.]?85|informativa',fn): continue
            key=re.sub(r'^https?://','',urllib.parse.unquote(orig)).replace(':80/','/')
            cand.append({'ts':ts,'orig':orig,'mt':mt,'digest':dg,'len':ln,'known':key in known})
        out[a+'/'+n]={'total':len(rows),'cand':cand}
        print(a,n,'cdx',len(rows),'wl',len(cand),'unknown',sum(1 for c in cand if not c['known']))
        time.sleep(4)
        json.dump(out,open(D+'/cdx_cycle6.json','w'),indent=1)
json.dump(out,open(D+'/cdx_cycle6.json','w'),indent=1)
