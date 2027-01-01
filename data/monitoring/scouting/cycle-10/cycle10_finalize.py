
import json,re,csv,glob,os,subprocess,hashlib,datetime,urllib.request,zipfile,collections
B='/workspace/whitelist-scouting'; D=B+'/cycle-10'; P8=B+'/cycle-08'
S='/cursor/stores/store-b6104b9c-0f12-4b40-bc2f-1be01e3d5c81/whitelist-scouting'
M={m:i+1 for i,m in enumerate('gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split())}
MA={'gen':1,'feb':2,'mar':3,'apr':4,'mag':5,'giu':6,'lug':7,'ago':8,'set':9,'ott':10,'nov':11,'dic':12}
def pdate(s):
    m=re.search(r'\b(\d{1,2})(?:°|º)?[\s_.-]+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)[\s_.-]+(\d{4})',s,re.I)
    if m: return '%s-%02d-%02d'%(m.group(3),M[m.group(2).lower()],int(m.group(1)))
    m=re.search(r'\b(\d{1,2})[./_-](\d{1,2})[./_-](20\d{2})\b',s)
    if m and 1<=int(m.group(2))<=12 and 1<=int(m.group(1))<=31: return '%s-%02d-%02d'%(m.group(3),int(m.group(2)),int(m.group(1)))
    return ''
NORM={'2013-04-18','2012-11-06','2011-09-06','2012-11-15','2014-06-24','2014-08-11','2013-10-24','2012-12-06','2016-04-18','2017-10-17'}
DP=re.compile(r'\b(\d{1,2})(?:°|º)?[\s_.-]+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)[\s_.-]+(\d{4})|\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b',re.I)
def alld(s):
    o=[]
    for m in DP.finditer(s):
        if m.group(1): d='%s-%02d-%02d'%(m.group(3),M[m.group(2).lower()],int(m.group(1)))
        elif 1<=int(m.group(5))<=12 and 1<=int(m.group(4))<=31: d='%s-%02d-%02d'%(m.group(6),int(m.group(5)),int(m.group(4)))
        else: continue
        o.append((m.start(),d))
    return o
def idate_of(t):
    t=re.sub(r'\s+',' ',t[:3000])
    for m in re.finditer(r'(aggiornat\w*|aggiornamento|alla data|situazione|iscritte|richiedenti|al)\s+(del\s+|al\s+|alla\s+data\s+del\s+)?',t,re.I):
        for p,d in alld(t[m.end():m.end()+25]):
            if p==0 and d not in NORM and '2012'<=d[:4]<='2027': return d
    return ''
known=set()
for f in glob.glob(B+'/cycle-0*/sources_cumulative.csv')+glob.glob(B+'/cycle-0*/historical_editions_cycle_*.csv')+glob.glob(B+'/cycle-0*/sources_cycle_*.csv'):
    for r in csv.DictReader(open(f,encoding='utf8')):
        if r.get('sha256') and '/cycle-10/' not in f: known.add(r['sha256'])
print('known sha',len(known))
IDM=collections.defaultdict(collections.Counter)
for f in glob.glob(B+'/cycle-0[1-9]/*.csv'):
    for r in csv.DictReader(open(f,encoding='utf8')):
        for u in (r.get('direct_url',''),r.get('final_url','')):
            m=re.search(r'prefettura\.interno\.gov\.it/sites/default/files/(\d+)/',u or '')
            if m and r.get('authority_key'): IDM[m.group(1)][r['authority_key']]+=1
IDM={k:v.most_common(1)[0][0] for k,v in IDM.items()}
print('id map',len(IDM))
INC=re.compile(r'white|(^|[^a-z])wl([^a-z]|$)|w\.l|iscritt|richied|elenco[-_ ]?(delle[-_ ]?)?(imprese|ditte)|non[-_ ]soggett|aggiornament',re.I)
EXC=re.compile(r'carta-identit|enti[-_]iscritti|registro|persone[-_]giur|asilo|quesito|mod\._|bdna|registro-persone|veicol|depositer|custod|autocertific|modul|istanza|domanda|dichiaraz|lingue|215|faq|circolar|allegato_[a-z]_-_|impresa_individuale|informativa|privacy|fac-?simile|schema|bando|avviso|decreto|nomina|commission|scrutator|presidenti|albo|elettor|giudic|art-?85|elenco-art',re.I)
wb=json.load(open(D+'/wb_downloads.json'))
def itext(p):
    if not os.path.exists(p): return ''
    b=open(p,'rb').read(8)
    if b[:4]==b'%PDF': return subprocess.run(['pdftotext','-l','2','-layout',p,'-'],capture_output=True,text=True).stdout[:4000]
    if b[:2]==b'PK':
        try:
            z=zipfile.ZipFile(p); t=''
            for n in z.namelist():
                if n.endswith(('sharedStrings.xml','document.xml')) or re.search(r'header\d*\.xml$',n): t+=z.read(n).decode('utf8','ignore')[:200000]
            return re.sub(r'<[^>]+>',' ',t)[:6000]
        except Exception: return ''
    return ''
hist=[]; neg=[]; seen=set(); st=collections.Counter()
HF=open(P8+'/historical_editions_cycle_08.csv',encoding='utf8').readline().strip().split(',')
for c in wb:
    fn=c['orig'].rsplit('/',1)[-1]
    if 'error' in c: st['err']+=1; neg.append((c['a'],'archivio_wayback_errore',c['orig'],c['error'])); continue
    if not INC.search(fn) or EXC.search(fn): st['nonpert_name']+=1; continue
    t=itext(c['local_path']); tl=t.lower()
    m=re.search(r'/sites/default/files/(\d+)/',c['orig'])
    if m and m.group(1) in IDM: c['a']=IDM[m.group(1)]
    elif m: st['noid']+=1; neg.append((c['a'],'attribuzione_incerta',c['orig'],'id sito %s non mappato'%m.group(1))); continue
    if not re.search(r'white|infiltrazion|190/2012|fornitori|data di iscrizione',tl): st['nonpert_text']+=1; continue
    if c['sha256'] in known: st['dup_known']+=1; continue
    if c['sha256'] in seen: st['dup_batch']+=1; continue
    seen.add(c['sha256'])
    pop='applicant' if re.search(r'richied|richiest|chiesto|attesa|evadere|istanz|aggiornament',fn+' '+tl[:250],re.I) else 'listed'
    if re.search(r'richied|richiest|chiesto|attesa|evadere',fn,re.I): pop='applicant'
    elif re.search(r'iscritt',fn,re.I): pop='listed'
    idate=idate_of(t); fdate=pdate(fn.replace('-',' '))  
    fmt='PDF' if c['magic'].startswith('%PDF') else ('XLSX' if fn.lower().endswith('xlsx') else ('DOCX' if fn.lower().endswith('docx') else fn.rsplit('.',1)[-1].upper()))
    ts=c['ts']; cap='%s-%s-%sT%s:%s:%sZ'%(ts[:4],ts[4:6],ts[6:8],ts[8:10],ts[10:12],ts[12:14])
    if idate and (idate>cap[:10] or idate[:4]<str(int(cap[:4])-1)): idate=''
    pages=c.get('pages','')
    if fmt=='PDF' and not pages: pages=''
    trunc = (fmt=='PDF' and c['size']==1048576)
    notes=['copia Wayback Machine (id_) della URL ufficiale prefettura.interno.gov.it; titolo interno: %s'%re.sub(r'\s+',' ',t[:160]).strip().replace('"',"'")]
    if fdate: notes.append('data nel nome file %s (solo indizio, non attribuita)'%fdate)
    if idate: notes.append('data rilevata nel testo interno %s'%idate)
    if trunc: notes.append('ATTENZIONE: dimensione esattamente 1048576 B, possibile cattura troncata')
    key='%s-%s-%s'%(c['a'],idate or 'nodate',c['sha256'][:8])
    hist.append(dict(edition_key=key,authority_key=c['a'],regime_code='WL-REGIME-L190-2012',population_scope=pop,classification='D',title=fn,parent_page_url='https://prefettura.interno.gov.it/it/prefetture/%s/evidenza/white-list'%c['a'],direct_url=c['orig'],final_url=c.get('final',''),format=fmt,size_bytes=c['size'],sha256=c['sha256'],pages_or_sheets=pages,document_date=idate,declared_update_date='',publication_date='',capture_date_utc=cap,first_observation_date='2027-01-01',acquisition_date_utc=c['acq'],source_origin='public_web_archive',authenticity_level='archived_copy_of_official_url' + ('_possibly_truncated' if trunc else ''),archive_capture_url='https://web.archive.org/web/%sid_/%s'%(ts,c['orig']),archive_capture_timestamp=ts,local_path=c['local_path'],notes='; '.join(notes)))
    st['hist']+=1
print(dict(st))
for h in hist: print(h['authority_key'],h['population_scope'],h['document_date'],h['capture_date_utc'][:10],h['title'][:55],h['size_bytes'],h['notes'][95:200])
w=csv.DictWriter(open(D+'/historical_editions_cycle_10.csv','w',encoding='utf8',newline=''),fieldnames=HF); w.writeheader(); w.writerows(hist)
byA=collections.defaultdict(list)
for h in hist: byA[h['authority_key']].append(h['document_date'] or h['capture_date_utc'][:10])
json.dump({a:[len(v),min(v),max(v)] for a,v in byA.items()},open(D+'/hist_stats.json','w'),indent=1)
for a,v in sorted(byA.items()): print(a,len(v),min(v),max(v))
json.dump(neg,open(D+'/neg_wb.json','w'))
print('neg',len(neg))
