
import json,csv,re,glob,shutil,collections,os
B='/workspace/whitelist-scouting'; D=B+'/cycle-10'; P8=B+'/cycle-08'
S='/cursor/stores/store-b6104b9c-0f12-4b40-bc2f-1be01e3d5c81/whitelist-scouting'
IDM=collections.defaultdict(collections.Counter)
for f in glob.glob(B+'/cycle-0[1-9]/*.csv'):
    for r in csv.DictReader(open(f,encoding='utf8')):
        m=re.search(r'prefettura\.interno\.gov\.it/sites/default/files/(\d+)/',r.get('direct_url','') or '')
        if m and r.get('authority_key'): IDM[m.group(1)][r['authority_key']]+=1
IDM={k:v.most_common(1)[0][0] for k,v in IDM.items()}
NF=open(P8+'/negative_results_cycle_08.csv',encoding='utf8').readline().strip().split(',')
neg=[]
for a,cat,u,e in json.load(open(D+'/neg_wb.json')):
    m=re.search(r'/files/(\d+)/',u); a=IDM.get(m.group(1),a) if m else a
    neg.append(dict(authority_key=a,population_missing='',error_category='archivio_wayback_404',strategies_attempted='Wayback CDX url=sites/default/files/<id>/* + download id_',observed_evidence='%s -> %s'%(u,e),next_alternative='cattura indicizzata in CDX ma non servita; riprovare con timestamp alternativo o collapse diverso'))
neg+= [dict(authority_key='latina;rieti;altri id a una cifra',population_missing='',error_category='limite_strumento',strategies_attempted='CDX limit=5000',observed_evidence='risposta a 5000 righe (probabile troncamento, prefisso che mescola cartelle); righe filtrate per /files/<id>/',next_alternative='CDX paginato (showNumPages/page)'),
 dict(authority_key='isernia;nuoro;rimini;vercelli',population_missing='applicant',error_category='non_trovato_archivio',strategies_attempted='CDX cartelle portale (isernia 11, rimini 73, nuoro/vercelli se mappate) filtrato white/iscritt/richied',observed_evidence='solo elenchi iscritte (isernia 16/12/2025, rimini settembre 2025) o provvedimenti; nessun elenco richiedenti archiviato',next_alternative='lacuna resta documentata (decisione owner ciclo 7)')]
w=csv.DictWriter(open(D+'/negative_results_cycle_09.csv','w',encoding='utf8',newline=''),fieldnames=NF); w.writeheader(); w.writerows(neg)
SF=open(P8+'/sources_cycle_08.csv',encoding='utf8').readline()
open(D+'/sources_cycle_09.csv','w',encoding='utf8').write(SF)
shutil.copy(B+'/cycle-09/sources_cumulative.csv',D+'/sources_cumulative.csv')
for f in ['cycle10_run.py','cycle10_finalize.py','cycle10_assemble.py']:
    if os.path.exists(B+'/scripts/'+f): shutil.copy(B+'/scripts/'+f,D+'/'+f)
print('neg',len(neg))
