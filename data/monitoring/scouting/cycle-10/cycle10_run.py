
import json,re,csv,urllib.parse,urllib.request,time,os,glob,collections,hashlib,subprocess,datetime
B='/workspace/whitelist-scouting'; D=B+'/cycle-10'; os.makedirs(D,exist_ok=True)
UA={'User-Agent':'whitelist-archive-research/1.0 (contact via github colazeta)'}
IDM=collections.defaultdict(collections.Counter); known=set()
for f in glob.glob(B+'/cycle-0*/*.csv'):
    for r in csv.DictReader(open(f,encoding='utf8')):
        for k in ('direct_url','final_url'):
            u=r.get(k) or ''
            if u: known.add(re.sub(r'^https?://','',urllib.parse.unquote(u)).replace(':80/','/'))
        m=re.search(r'prefettura\.interno\.gov\.it/sites/default/files/(\d+)/',r.get('direct_url','') or '')
        if m and r.get('authority_key') and '/cycle-09/' not in f: IDM[m.group(1)][r['authority_key']]+=1
IDM={k:v.most_common(1)[0][0] for k,v in IDM.items() if k!='0'}
done9=set(k.split('/')[1] for k in json.load(open(B+'/cycle-09/cdx_cycle6.json')))
ids=sorted([i for i in IDM if i not in done9],key=int)
print('ids',len(ids),flush=True)
INC=re.compile(r'white|(^|[^a-z])wl([^a-z]|$)|w\.l|iscritt|richied|elenco[-_ ]?(delle[-_ ]?)?(imprese|ditte)|non[-_ ]soggett|aggiornament',re.I)
EXC=re.compile(r'bdna|registro-persone|veicol|depositer|custod|autocertific|modul|istanza|domanda|dichiaraz|lingue|215|faq|circolar|allegato_[a-z]_-_|impresa_individuale|informativa|privacy|fac-?simile|schema|bando|avviso|decreto|nomina|commission|scrutator|presidenti|albo|elettor|giudic|art-?85|elenco-art|protocollo|dpcm|normativ|manuale|vademecum|interesse',re.I)
CF=D+'/cdx.json'; out=json.load(open(CF)) if os.path.exists(CF) else {}
def get(u,t=90):
    with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=t) as r: return r.read(),r.geturl()
for n in ids:
    if n in out and 'error' not in out[n]: continue
    q='https://web.archive.org/cdx/search/cdx?url=prefettura.interno.gov.it/sites/default/files/%s/*&output=json&fl=timestamp,original,mimetype,statuscode,digest,length&filter=statuscode:200&collapse=digest&limit=5000'%n
    data=None
    for att in range(3):
        try: data=json.loads(get(q,120)[0] or b'[]'); break
        except Exception as e:
            err=str(e); time.sleep(60 if '429' in err else 10*(att+1))
    if data is None: out[n]={'a':IDM[n],'error':err[:80]}; print('ERR',n,err[:60],flush=True); continue
    cand=[]
    for ts,orig,mt,sc,dg,ln in data[1:]:
        if not re.search(r'/sites/default/files/%s/'%n,orig): continue
        fn=urllib.parse.unquote(orig.rsplit('/',1)[-1])
        if not re.search(r'\.(pdf|xlsx?|docx?|ods|csv)$',fn,re.I): continue
        if not INC.search(fn) or EXC.search(fn): continue
        key=re.sub(r'^https?://','',urllib.parse.unquote(orig)).replace(':80/','/')
        if key in known: continue
        cand.append({'ts':ts,'orig':orig.replace(':80/','/'),'digest':dg,'len':ln})
    out[n]={'a':IDM[n],'total':len(data)-1 if data else 0,'cand':cand}
    print('cdx',n,IDM[n],out[n]['total'],len(cand),flush=True)
    json.dump(out,open(CF,'w'),indent=1); time.sleep(4)
WF=D+'/wb_downloads.json'; res=json.load(open(WF)) if os.path.exists(WF) else []
dn=set((r['orig'],r['digest']) for r in res)
for n,v in out.items():
    for c in v.get('cand',[]):
        if (c['orig'],c['digest']) in dn: continue
        u='https://web.archive.org/web/%sid_/%s'%(c['ts'],c['orig']); b=None
        for att in range(3):
            try: b,fu=get(u); break
            except Exception as e:
                err=str(e)
                if '429' in err: time.sleep(60)
                elif '404' in err: break
                else: time.sleep(10)
        a=v['a']
        if b is None: res.append(dict(c,a=a,error=err[:80])); json.dump(res,open(WF,'w'),indent=1); continue
        fn=urllib.parse.unquote(c['orig'].rsplit('/',1)[-1])
        od=B+'/originals/%s/historical'%a; os.makedirs(od,exist_ok=True)
        lp=od+'/wayback_%s_%s'%(c['ts'][:8],fn); open(lp,'wb').write(b)
        pg=''
        if b[:4]==b'%PDF':
            m=re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',lp],capture_output=True,text=True).stdout); pg=(m.group(1)+' pages') if m else ''
        res.append(dict(c,a=a,final=fu,size=len(b),sha256=hashlib.sha256(b).hexdigest(),magic=b[:5].decode('latin1'),pages=pg,local_path=lp,acq=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')))
        json.dump(res,open(WF,'w'),indent=1); print('dl',len(res),a,fn[:60],len(b),flush=True); time.sleep(2)
print('DONE',flush=True)
