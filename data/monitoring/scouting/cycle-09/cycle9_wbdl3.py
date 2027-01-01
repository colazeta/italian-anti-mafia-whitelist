
import json,re,urllib.parse,urllib.request,time,os,hashlib,subprocess,datetime
D='/workspace/whitelist-scouting/cycle-09'
out=json.load(open(D+'/cdx_cycle6.json'))
UA={'User-Agent':'whitelist-archive-research/1.0 (contact via github colazeta)'}
INC=re.compile(r'white|(^|[^a-z])wl([^a-z]|$)|w\.l|iscritt|richied|elenco[-_ ]?(delle[-_ ]?)?(imprese|ditte)|non[-_ ]soggett|aggiornament',re.I)
EXC=re.compile(r'veicol|depositer|custod|autocertific|modul|istanza|domanda|dichiaraz|lingue|215|faq|circolar|allegato_[a-z]_-_|impresa_individuale|informativa|privacy|fac-?simile|schema|bando|avviso|decreto|nomina|commission|scrutator|presidenti|albo|elettor|giudic|art-?85|elenco-art',re.I)
todo=[]; seen=set()
for k,v in out.items():
    a=k.split('/')[0]
    for c in v.get('cand',[]):
        if c['known']: continue
        _f=c['orig'].rsplit('/',1)[-1]
        if not INC.search(_f) or EXC.search(_f): continue
        key=(c['orig'].replace(':80/','/'),c['digest'])
        if key in seen: continue
        seen.add(key); todo.append(dict(c,a=a))
print('todo',len(todo),flush=True)
res=[]
if os.path.exists(D+'/wb_downloads.json'): res=json.load(open(D+'/wb_downloads.json'))
done=set((r['orig'],r['digest']) for r in res)
for c in todo:
    if (c['orig'],c['digest']) in done: continue
    u='https://web.archive.org/web/%sid_/%s'%(c['ts'],c['orig'])
    b=None
    for att in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=90) as r: b=r.read(); st=r.status; fu=r.geturl(); break
        except Exception as e:
            err=str(e)
            if '429' in err: time.sleep(60)
            elif '404' in err: break
            else: time.sleep(10)
    if b is None: res.append(dict(c,error=err[:80])); continue
    fn=urllib.parse.unquote(c['orig'].rsplit('/',1)[-1])
    od='/workspace/whitelist-scouting/originals/%s/historical'%c['a']; os.makedirs(od,exist_ok=True)
    sha=hashlib.sha256(b).hexdigest(); lp=od+'/wayback_%s_%s'%(c['ts'][:8],fn)
    open(lp,'wb').write(b)
    pg=''; head=''
    if b[:4]==b'%PDF':
        info=subprocess.run(['pdfinfo',lp],capture_output=True,text=True).stdout
        m=re.search(r'Pages:\s+(\d+)',info); pg=(m.group(1)+' pages') if m else ''
        head=re.sub(r'\s+',' ',subprocess.run(['pdftotext','-l','1','-layout',lp,'-'],capture_output=True,text=True).stdout)[:300]
    res.append(dict(c,final=fu,size=len(b),sha256=sha,magic=b[:5].decode('latin1'),pages=pg,head=head,local_path=lp,acq=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')))
    json.dump(res,open(D+'/wb_downloads.json','w'),indent=1)
    print(len(res),c['a'],fn[:60],len(b),b[:4],flush=True)
    time.sleep(2)
print('DONE',flush=True)
