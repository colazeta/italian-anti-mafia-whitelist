
import json,csv,glob,os,re,time,hashlib,subprocess,urllib.request,datetime,zipfile
B='/workspace/whitelist-scouting'; D=B+'/cycle-10'
rows=json.load(open(D+'/cdx_files0.json'))[1:]
known={}
for f in glob.glob(B+'/cycle-*/*.csv'):
  if f.endswith('cycle-10/sources_cumulative.csv'): pass
  for r in csv.DictReader(open(f,encoding='utf8')):
    if r.get('sha256'): known[r['sha256']]=r.get('authority_key','')
AUT={'bolzano-bozen':r'bolzano|bozen','enna':r'\benna\b','gorizia':r'gorizia','laquila':r"l.aquila",'lucca':r'\blucca\b','messina':r'messina','modena':r'modena','perugia':r'perugia','trapani':r'trapani'}
EXC=re.compile(r'mod-|autocert|modul|istanza|domanda|dichiar',re.I)
out=[]; neg=[]
for ts,orig,dig,st in rows:
  fn=orig.rsplit('/',1)[1]
  if EXC.search(fn): continue
  url='https://web.archive.org/web/%sid_/%s'%(ts,orig)
  tmp=D+'/tmp_'+fn
  try:
    req=urllib.request.Request(url,headers={'User-Agent':'whitelist-archive-research/1.0'})
    data=urllib.request.urlopen(req,timeout=90).read()
  except Exception as e:
    if '429' in str(e): time.sleep(60)
    neg.append((orig,ts,str(e)[:120])); time.sleep(3); continue
  time.sleep(2.5)
  h=hashlib.sha256(data).hexdigest()
  ext=fn.rsplit('.',1)[-1].lower()
  magic={'pdf':data[:4]==b'%PDF','xlsx':data[:2]==b'PK','docx':data[:2]==b'PK','xls':data[:4]==b'\xd0\xcf\x11\xe0','doc':data[:4]==b'\xd0\xcf\x11\xe0'}.get(ext,False)
  open(tmp,'wb').write(data)
  txt=''; pages=''
  try:
    if ext=='pdf':
      txt=subprocess.run(['pdftotext','-l','3',tmp,'-'],capture_output=True,text=True,timeout=60).stdout
      m=re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',tmp],capture_output=True,text=True).stdout); pages=m.group(1) if m else ''
    elif ext in('xlsx','docx'):
      z=zipfile.ZipFile(tmp); txt=' '.join(z.read(n).decode('utf8','ignore') for n in z.namelist() if n.endswith('.xml') and ('sharedStrings' in n or 'document.xml' in n or 'sheet1' in n))[:200000]; txt=re.sub(r'<[^>]+>',' ',txt)
  except Exception as e: pass
  head=txt[:4000]
  hits=[a for a,p in AUT.items() if re.search(p,head,re.I)]
  rel=bool(re.search(r'white|iscritt|richied|elenco',head,re.I))
  rec=dict(ts=ts,orig=orig,fn=fn,sha=h,size=len(data),magic=magic,hits=hits,rel=rel,known=known.get(h),pages=pages,head=re.sub(r'\s+',' ',head[:300]))
  if len(hits)==1 and magic and rel and not rec['known']:
    a=hits[0]; dd=B+'/originals/%s/historical'%a; os.makedirs(dd,exist_ok=True)
    lp=dd+'/wayback_%s_%s'%(ts[:8],fn); os.replace(tmp,lp); rec['local_path']=lp; rec['auth']=a
  else: os.remove(tmp)
  out.append(rec)
json.dump({'out':out,'neg':neg},open(D+'/files0_results.json','w'),ensure_ascii=False,indent=1)
for r in out: print(r['ts'][:8],r['fn'][:60],r['hits'],'known' if r['known'] else 'NEW' ,r['magic'],r.get('auth',''))
print('neg',neg)
