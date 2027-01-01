
import json,csv,re,glob,shutil,collections,os
B='/workspace/whitelist-scouting'; D=B+'/cycle-09'; P8=B+'/cycle-08'
S='/cursor/stores/store-b6104b9c-0f12-4b40-bc2f-1be01e3d5c81/whitelist-scouting'
IDM=collections.defaultdict(collections.Counter)
for f in glob.glob(B+'/cycle-0[1-8]/*.csv'):
    for r in csv.DictReader(open(f,encoding='utf8')):
        m=re.search(r'prefettura\.interno\.gov\.it/sites/default/files/(\d+)/',r.get('direct_url','') or '')
        if m and r.get('authority_key'): IDM[m.group(1)][r['authority_key']]+=1
IDM={k:v.most_common(1)[0][0] for k,v in IDM.items()}
NF=open(P8+'/negative_results_cycle_08.csv',encoding='utf8').readline().strip().split(',')
neg=[]
for a,cat,u,e in json.load(open(D+'/neg_wb.json')):
    m=re.search(r'/files/(\d+)/',u); a=IDM.get(m.group(1),a) if m else a
    neg.append(dict(authority_key=a,population_missing='',error_category='archivio_wayback_404',strategies_attempted='Wayback CDX prefisso sites/default/files/<id>/ + download id_',observed_evidence='%s -> %s'%(u,e),next_alternative='cattura indicizzata in CDX ma non servita; riprovare con timestamp alternativo o collapse diverso'))
neg+= [dict(authority_key='cremona',population_missing='',error_category='non_pertinente',strategies_attempted='Wayback id_ white_list_0.zip',observed_evidence='ZIP di 12 file .doc: allegati/dichiarazioni sostitutive (modulistica, classe F), nessun elenco',next_alternative='nessuna'),
 dict(authority_key='bolzano-bozen;enna;gorizia;laquila;lucca;messina;modena;perugia;trapani',population_missing='',error_category='limite_metodo',strategies_attempted='CDX per cartella numerica del portale',observed_evidence='i file correnti sono nella cartella condivisa sites/default/files/0/: prefisso non attribuibile a una sola autorità',next_alternative='CDX delle pagine madri evidenza/white-list (snapshot HTML) ed estrazione dei link storici'),
 dict(authority_key='aosta;biella;como;potenza',population_missing='',error_category='limite_metodo',strategies_attempted='CDX portale prefettura.interno.gov.it',observed_evidence='fonti correnti su domini propri, fuori dal portale',next_alternative='CDX sui domini propri (matchType=domain) filtrato per white/iscritt/richied'),
 dict(authority_key='cagliari',population_missing='',error_category='limite_strumento',strategies_attempted='CDX prefisso files/1/ limit=5000',observed_evidence='risposta troncata a 5000 righe e mescolata con cartelle 10x/1xx (attribuzione corretta tramite mappa id->autorità)',next_alternative='CDX con paginazione (page=/showNumPages) per files/1/'),
 dict(authority_key='verbano-cusio-ossola',population_missing='',error_category='gia_noto',strategies_attempted='freshness: download white-list-9-feb-2026.pdf dalla pagina madre',observed_evidence='HTTP 200, 812767 B, 30 pp., SHA 195f31e3… già presente (ciclo 1); richiedenti ancora fermi al 12/08/2025',next_alternative='resta in update-debt'),
 dict(authority_key='brescia;torino;matera',population_missing='',error_category='falso_positivo_freshness',strategies_attempted='confronto data massima ancore vs cumulativo',observed_evidence='brescia 22/12/2026 e torino 23/12/2026 già nel cumulativo (data dichiarata assente nella riga); matera: link art.85 (2011) non è un elenco WL',next_alternative='valorizzare declared_update_date nelle righe brescia/torino del cumulativo')]
w=csv.DictWriter(open(D+'/negative_results_cycle_09.csv','w',encoding='utf8',newline=''),fieldnames=NF); w.writeheader(); w.writerows(neg)
SF=open(P8+'/sources_cycle_08.csv',encoding='utf8').readline()
open(D+'/sources_cycle_09.csv','w',encoding='utf8').write(SF)
shutil.copy(P8+'/sources_cumulative.csv',D+'/sources_cumulative.csv')
for f in ['cycle9_fresh.py','cycle9_cdx.py','cycle9_cdx_cremona.py','cycle9_wbdl.py','cycle9_wbdl3.py','cycle9_finalize.py','cycle9_assemble.py']:
    if os.path.exists(B+'/scripts/'+f): shutil.copy(B+'/scripts/'+f,D+'/'+f)
print('neg',len(neg))
