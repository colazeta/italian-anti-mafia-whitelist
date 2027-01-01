
import json,re,csv,urllib.parse,urllib.request,collections,html,time,os
D='/workspace/whitelist-scouting/cycle-09'; os.makedirs(D,exist_ok=True)
S='/cursor/stores/store-b6104b9c-0f12-4b40-bc2f-1be01e3d5c81/whitelist-scouting'
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) Chrome/124 Safari/537.36'}
def get(u,t=60):
    req=urllib.request.Request(u,headers=UA)
    with urllib.request.urlopen(req,timeout=t) as r: return r.status, r.geturl(), r.headers.get('Content-Type',''), r.read()
M={m:i+1 for i,m in enumerate('gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split())}
def pdate(s):
    m=re.search(r'\b(\d{1,2})(?:°|º)?[\s_-]+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)[\s_-]+(\d{4})',s,re.I)
    if m: return '%s-%02d-%02d'%(m.group(3),M[m.group(2).lower()],int(m.group(1)))
    m=re.search(r'\b(\d{1,2})[./_-](\d{1,2})[./_-](20\d{2})\b',s)
    if m and 1<=int(m.group(2))<=12 and 1<=int(m.group(1))<=31: return '%s-%02d-%02d'%(m.group(3),int(m.group(2)),int(m.group(1)))
    return ''
AR=re.compile(r'<a\s[^>]*?href\s*=\s*(?:"([^"]+)"|\'([^\']+)\'|([^\s>"\']+))[^>]*>(.*?)</a>',re.I|re.S)
cum=list(csv.DictReader(open(S+'/cycle-08/sources_cumulative.csv',encoding='utf8')))
par=collections.defaultdict(set); curmax={}; curl=collections.defaultdict(set)
for r in cum:
    a=r['authority_key']; d=r['declared_update_date'] or r['document_date']
    if d: curmax[a]=max(curmax.get(a,''),d)
    if r['parent_page_url'].startswith('http') and 'web.archive' not in r['parent_page_url']: par[a].add(r['parent_page_url'])
    curl[a].add(r['direct_url']); curl[a].add(urllib.parse.unquote(r['direct_url']))
res=[]
for a in sorted(par):
    links=[]
    for p in sorted(par[a]):
        try: st,fu,ct,b=get(p)
        except Exception as e: res.append({'a':a,'err':str(e)[:80],'page':p}); continue
        h=b.decode('utf8','ignore')
        for m in AR.finditer(h):
            raw=(m.group(1) or m.group(2) or m.group(3)).replace('&amp;','&')
            u=urllib.parse.urljoin(fu,raw); t=html.unescape(re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',m.group(4)))).strip()
            if not re.search(r'\.(pdf|xlsx?|docx?|ods|zip|csv)(\?|$)',u,re.I): continue
            k=u+' '+t
            if not re.search(r'elenc|iscritt|richied|white|ditte|impres|fornitor',k,re.I): continue
            if re.search(r'modell|modul|mod[-_.]|istanza|schema|circ|decreto|dpcm|normativ|allegato_?[a-e]\b|manuale|interesse|vademecum',k,re.I): continue
            da=pdate(t); df=pdate(urllib.parse.unquote(u.rsplit('/',1)[-1]))
            links.append({'u':u,'t':t[:120],'da':da,'df':df,'page':p})
        time.sleep(0.8)
    dated=[l for l in links if l['da']]
    mx=max([l['da'] for l in dated],default='')
    mxf=max([l['df'] for l in links if l['df']],default='')
    res.append({'a':a,'links':links,'cur':curmax.get(a,''),'max_anchor':mx,'max_file':mxf,'n':len(links),
      'newer':[l for l in links if (l['da'] and l['da']>curmax.get(a,'')) or (not l['da'] and l['df'] and l['df']>curmax.get(a,''))]})
json.dump(res,open(D+'/freshness_check.json','w'),ensure_ascii=False,indent=1)
for r in res:
    if r.get('err'): print('ERR',r['a'],r['err']); continue
    if r['newer']: print('NEWER',r['a'],'cur',r['cur'],'|',[(l['da'] or 'f:'+l['df'],l['u'].rsplit('/',1)[-1][:60]) for l in r['newer']][:4])
print('nocur',[r['a'] for r in res if not r.get('err') and not r['cur']])
print('---TOP-NOT-CURRENT---')
for r in res:
    if r.get('err'): continue
    L=[dict(l,d=l['da'] or l['df']) for l in r['links'] if l['da'] or l['df']]
    if not L: continue
    top=max(l['d'] for l in L)
    tops=[l for l in L if l['d']==top]
    curdates=[l['d'] for l in L if urllib.parse.unquote(l['u']) in curl[r['a']] or l['u'] in curl[r['a']]]
    cd=max(curdates,default='')
    if not any((urllib.parse.unquote(l['u']) in curl[r['a']] or l['u'] in curl[r['a']]) for l in tops):
        print(r['a'],'top',top,'curlinkdate',cd or '?','cum',r['cur'] or '-','|',[l['u'].rsplit('/',1)[-1][:55] for l in tops][:3])
