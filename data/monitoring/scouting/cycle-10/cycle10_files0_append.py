
import json,csv,re,collections,subprocess,datetime
B='/workspace/whitelist-scouting'; D=B+'/cycle-10'
H=D+'/historical_editions_cycle_10.csv'
F=open(H,encoding='utf8').readline().strip().split(',')
old=list(csv.DictReader(open(H,encoding='utf8')))
print('cls',collections.Counter(r['classification'] for r in old),collections.Counter(r['regime_code'] for r in old))
cum=list(csv.DictReader(open(D+'/sources_cumulative.csv',encoding='utf8')))
par={}; reg={}
for r in cum:
  par.setdefault(r['authority_key'],r['parent_page_url'])
  if r['authority_key']=='modena': reg[r['direct_url'].rsplit('/',1)[1]]=r['regime_code']
print('modena regimes',reg)
M={m:i+1 for i,m in enumerate('gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split())}
def idate(t):
  t=re.sub(r'\s+',' ',t)
  m=re.search(r'(aggiornat\w*|alla data del|al)\s+(?:al\s+|il\s+)?(\d{1,2})[./-](\d{1,2})[./-](20\d{2})',t,re.I)
  if m: return '%s-%02d-%02d'%(m.group(4),int(m.group(3)),int(m.group(2)))
  m=re.search(r'(aggiornat\w*|alla data del|al)\s+(?:al\s+)?(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(20\d{2})',t,re.I)
  if m: return '%s-%02d-%02d'%(m.group(4),M[m.group(3).lower()],int(m.group(2)))
  return ''
J=json.load(open(D+'/files0_results.json'))
now=datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')
new=[]
for r in J['out']:
  if not r.get('auth'): continue
  a=r['auth']; fn=r['fn']; lp=r['local_path']; ext=fn.rsplit('.',1)[1].upper()
  txt=subprocess.run(['pdftotext','-l','2',lp,'-'],capture_output=True,text=True).stdout if ext=='PDF' else r['head']
  low=(fn+' '+txt[:600]).lower()
  pop='listed_and_applicant' if ('iscritte e' in low and 'richiedenti' in low) else ('applicant' if re.search('richied|richiest',fn.lower()) or 'richiedenti l' in txt[:300].lower() else 'listed')
  dd=idate(txt[:3000])
  regime='WL-REGIME-L190-2012'
  if 'post-sisma' in fn: regime=next((v for k,v in reg.items() if 'post-sisma' in k),regime)
  wb='https://web.archive.org/web/%sid_/%s'%(r['ts'],r['orig'])
  ts=r['ts']; cap='%s-%s-%sT%s:%s:%sZ'%(ts[:4],ts[4:6],ts[6:8],ts[8:10],ts[10:12],ts[12:14])
  title=re.sub(r'\s+',' ',txt[:160]).strip()
  new.append(dict(edition_key='%s-%s-%s'%(a,dd or 'nodate',r['sha'][:8]),authority_key=a,regime_code=regime,population_scope=pop,classification='D',title=fn,parent_page_url=par.get(a,''),direct_url=r['orig'],final_url=wb,format=ext,size_bytes=r['size'],sha256=r['sha'],pages_or_sheets=r.get('pages',''),document_date=dd,declared_update_date='',publication_date='',capture_date_utc=cap,first_observation_date='2027-01-01',acquisition_date_utc=now,source_origin='public_web_archive',authenticity_level='archived_copy_of_official_url',archive_capture_url=wb,archive_capture_timestamp=ts,local_path=lp,notes='copia Wayback (id_) di URL ufficiale nella cartella condivisa files/0; autorità attribuita dall\'intestazione interna: '+title[:140]+('; data nel nome file non attribuita' if re.search(r'\d{2}[.-]?\d{2}[.-]?\d{2,4}|dicembre|novembre',fn) else '')))
w=csv.DictWriter(open(H,'a',encoding='utf8',newline=''),fieldnames=F); w.writerows(new)
for n in new: print(n['authority_key'],n['population_scope'],n['document_date'],n['regime_code'],n['title'][:50])
print('added',len(new))
