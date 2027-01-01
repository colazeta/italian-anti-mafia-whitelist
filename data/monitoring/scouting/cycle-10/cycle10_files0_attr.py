
import json,csv,os,re,time,hashlib,subprocess,urllib.request
B='/workspace/whitelist-scouting'; D=B+'/cycle-10'
keys=sorted(set(r['authority_key'] for r in csv.DictReader(open(D+'/sources_cumulative.csv',encoding='utf8'))))
print([k for k in keys if re.search('catanz|ferrar|massa|croton|parma|ancona|modena|genova|reggio',k)])
J=json.load(open(D+'/files0_results.json'))
HDR={'catanzaro':r'prefettura\W+(?:u\.?t\.?g\.?\W+)?di catanzaro|ufficio territoriale del governo di catanzaro','ferrara':r'prefettura di ferrara','massa-carrara':r'prefettura di massa\W+carrara','crotone':r'governo di crotone|prefettura di crotone','parma':r'prefettura di parma','ancona':r'utg di ancona|prefettura di ancona','modena':r'prefettura di modena','genova':r'prefettura di genova','reggio-calabria':r'prefettura di reggio calabria'}
have=shutil_which=lambda c: subprocess.run(['which',c],capture_output=True).returncode==0
print('antiword',have('antiword'),'catdoc',have('catdoc'))
for r in J['out']:
  if r.get('auth') or r['known']: continue
  txt=r['head']
  # re-download to re-check full header for attribution
  hits=[a for a,p in HDR.items() if re.search(p,txt,re.I)]
  if r['fn'].startswith('iscritti-elenchi-wl-ricostruzione-post-sisma'): hits=['modena']
  if len(hits)!=1: r['unattributed_reason']='nessuna intestazione univoca nel testo interno'; continue
  a=hits[0]
  if a not in keys: print('KEY?',a); continue
  data=urllib.request.urlopen(urllib.request.Request('https://web.archive.org/web/%sid_/%s'%(r['ts'],r['orig']),headers={'User-Agent':'whitelist-archive-research/1.0'}),timeout=90).read()
  time.sleep(2.5)
  h=hashlib.sha256(data).hexdigest()
  if h!=r['sha']: print('SHA CHANGED',r['fn']); continue
  dd=B+'/originals/%s/historical'%a; os.makedirs(dd,exist_ok=True)
  lp=dd+'/wayback_%s_%s'%(r['ts'][:8],r['fn']); open(lp,'wb').write(data); r['local_path']=lp; r['auth']=a; r['attrib']='intestazione interna'
  print('OK',a,r['fn'])
json.dump(J,open(D+'/files0_results.json','w'),ensure_ascii=False,indent=1)
