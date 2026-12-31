const $=s=>document.querySelector(s);
const $$=s=>[...document.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[m]));
const numberFormat=new Intl.NumberFormat('it-IT');
const fmt=n=>numberFormat.format(Number(n||0));
const pct=n=>`${Number(n).toFixed(2).replace('.',',')}%`;
const section=(title,body,id='')=>`<div class="section"><div class="section-title" role="heading" aria-level="2"${id?` id="${esc(id)}" tabindex="-1"`:''}>${esc(title)}</div><div class="section-body">${body}</div></div>`;
const metric=(label,value)=>`<div class="metricline"><span>${esc(label)}</span><span class="value">${esc(value)}</span></div>`;
const STATUS={
  listed:'Iscritta',
  pending:'In istruttoria',
  renewal_update_in_progress:'Aggiornamento in corso',
  renewal_requested:'Rinnovo richiesto',
  expired_observed:'Scadenza osservata',
  rejected_or_denied:'Diniego / rigetto',
  cancellation_related:'Cancellazione / cessazione',
  other_or_unknown:'Altro / non classificato'
};
const MAP_STATUS={partial:'Copertura parziale',published:'Dati pubblicati',source_mapped:'Fonte individuata',discovered:'Elenchi da verificare'};
let statisticsAuthority='all';
let statisticsPeriod=null;
const registryState={query:'',status:'listed',authority:'all',register:'all',page:1,size:50,latestOnly:false};
const prefectureState={region:'',query:'',status:'all',mapping:'all',page:1,size:0}; // 0 = all authorities, not a row limit
let SITE=null;
let REGISTRY=null, PRESENCES=null, STATISTICS=null;
let PREFECTURES=null;
let sourceDirectory=new Map();
let HISTORY=null;
let HISTORY_UI=null;
const loadingData=new Map();
const loadedData=new Set();
let navigationVersion=0;
let companyIndex=null;

function loadData(key){
  if(!loadingData.has(key))loadingData.set(key,(key==='statistics'?fetchStatistics():fetchJson(`./data/${key}.json`)).then(data=>{
    if(key==='site')SITE=data;
    if(key==='registry')REGISTRY=data;
    if(key==='statistics')STATISTICS=data;
    if(key==='presenze')PRESENCES=data;
    if(key==='prefectures')PREFECTURES=data;
    if(key==='history')HISTORY=data;
    if(key==='robots')sourceDirectory=new Map(data.robots.map(r=>[r.authority_key,r]));
    loadedData.add(key);
    return data;
  }).catch(error=>{loadingData.delete(key);throw error}));
  return loadingData.get(key);
}

const positionPath=/^(registry|societa)(?:\/([a-z0-9-]+))?$/;
let requestedCompanies=null;
function requestCompanyFiles(){
  // Keep the first response, even an early failure evicted by loadData,
  // until the requesting view consumes it or navigation leaves the rows.
  if(requestedCompanies)return;
  requestedCompanies=loadData('companies');
  requestedCompanies.catch(()=>{});
  import('./companies.js').catch(()=>{});
}

// Update a section in place. Nodes that do not change stay in the page, so the
// field in use keeps its focus, caret and on-screen keyboard while results move.
function patch(root,html){
  const next=document.createElement('template');
  next.innerHTML=html;
  syncChildren(root,next.content);
  enhanceTables();
}
function syncChildren(from,to){
  let node=from.firstChild;
  for(const wanted of [...to.childNodes]){
    const following=node?.nextSibling||null;
    if(node&&node.nodeType===wanted.nodeType&&node.nodeName===wanted.nodeName&&(node.id||'')===(wanted.id||''))syncNode(node,wanted);
    else if(node)from.replaceChild(wanted,node);
    else from.append(wanted);
    node=following;
  }
  while(node){const following=node.nextSibling;node.remove();node=following}
}
function syncNode(node,wanted){
  if(node.nodeType!==1){if(node.data!==wanted.data)node.data=wanted.data;return}
  for(const {name,value} of wanted.attributes)if(node.getAttribute(name)!==value)node.setAttribute(name,value);
  for(const {name} of [...node.attributes])
    if(!wanted.hasAttribute(name)&&!(name==='open'&&node.nodeName==='DETAILS'))node.removeAttribute(name);
  syncChildren(node,wanted);
  if(node.nodeName==='INPUT'&&node.checked!==wanted.checked)node.checked=wanted.checked;
  if(/^(INPUT|SELECT)$/.test(node.nodeName)&&node.value!==wanted.value)node.value=wanted.value;
}
const loadingRows=(label='Caricamento…')=>`<div class="loading" role="status"><span>${label}</span></div>`;

// Each section keeps its place, as the tabs of an app do.
const SECTIONS=['overview','registry','prefectures','statistics','history','robots','electoral','method','privacy'];
const scrollMemory=new Map();
let currentSection='';
let currentRoute='';
const historyDownloadRoutes=new Set(['history','archive','statistics']);
let pendingDownloadConfirmation=null;
let routeIntent=0;
function restoreScroll(){
  const y=scrollMemory.get(currentSection);
  if(y)window.scrollTo(0,y);
  updateBar();
}
function updateBar(){
  const title=$('.view.active h1');
  const compact=$('#view-prefectures.active, #view-registry.active #national-panel:has(.public-banner)');
  const passed=Boolean(title)&&title.getBoundingClientRect().bottom<$('.titlebar').getBoundingClientRect().bottom+4;
  if(title&&(passed||compact)&&$('#bar-title').textContent!==title.textContent)$('#bar-title').textContent=title.textContent;
  document.body.classList.toggle('title-passed',passed||Boolean(compact));
}
function setPageName(name){
  document.title=name+' · '+$('#app-title').textContent;
  $('#main-content').setAttribute('aria-label',name);
}

async function activate(name,{replace=false,askArchive=false,confirmedArchive=false,statistic=null}={}){
  // Defer the heavy-download prompt until we know the small aggregate is unavailable.
  // A slow response must not reopen an abandoned view.
  const intent=++routeIntent;
  const origin=document.activeElement;
  const summary=name==='statistics'&&!askArchive&&!confirmedArchive&&!loadingData.has('registry');
  if(summary){
    if(pendingDownloadConfirmation)return false;
    if(!STATISTICS&&typeof fetchStatistics==='function'){
      try{await loadData('statistics')}catch{/* Older releases still have the explicit archive path. */}
      if(intent!==routeIntent)return false;
    }
  }
  const compact=summary&&STATISTICS&&!loadingData.has('registry');
  // Every route which needs the nominative file shares the same preflight.
  // An explicit Archive button still offers its existing confirmation even
  // if the file is in memory; direct tabs / links need it before transfer.
  if(historyDownloadRoutes.has(name)&&!compact&&!confirmedArchive&&(askArchive||!loadingData.has('registry'))){
    if(pendingDownloadConfirmation)return false;
    const request={};
    pendingDownloadConfirmation=request;
    const initial=!currentRoute;
    if(initial){
      await activate('overview',{replace:true});
      if(currentRoute!=='overview'){
        if(pendingDownloadConfirmation===request)pendingDownloadConfirmation=null;
        return false;
      }
    }
    const from=currentRoute;
    if(location.hash==='#'+name&&from!==name)history.replaceState(null,'','#'+from);
    const copy={
      archive:['Archivio storico','Il registro storico richiede un file di 113 MB. Vuoi aprirlo?','Apri archivio'],
      history:['Confronto storico','La consultazione delle edizioni storiche richiede il file nominativo di 113 MB. Vuoi proseguire?','Apri confronto'],
      statistics:['Statistiche','Riepilogo non disponibile. Per calcolare le statistiche serve il file nominativo storico di 113 MB. Vuoi proseguire?','Apri statistiche']
    }[name];
    const accepted=await new Promise(resolve=>{
      registerNotice(copy[0],'<p>'+esc(copy[1])+'</p>',copy[2],()=>resolve(true),()=>resolve(false));
    });
    if(pendingDownloadConfirmation===request)pendingDownloadConfirmation=null;
    if(!accepted||currentRoute!==from)return false;
    await activate(name,{replace:initial||replace,confirmedArchive:true,statistic});
    return true;
  }
  // Keep the focus on an unconfirmed action. Once navigation is accepted,
  // keyboard users can continue straight into the new view, even on phones
  // where its heading is visually hidden. A late response must not steal focus.
  const keyboard=origin===document.activeElement&&origin.matches(':focus-visible');
  closeMore();
  $('.dossier[open]')?.close();
  $('#pos-picker[open]')?.close();
  $('#global-dialog').close();
  const region=/^prefectures\/([a-z]+)$/.exec(name);
  const selectedRegion=region&&Object.keys(regionCells).find(key=>regionId(key)===region[1]);
  if(region)name='prefectures';
  const match=positionPath.exec(name);
  if(!match)requestedCompanies=null;
  // An unrecognized fragment is not a request for the company projection.
  if(!match&&name!=='quality'&&name!=='archive'&&name!=='taranto'&&!$$('.tab').some(tab=>tab.dataset.view===name)){name='overview';replace=true}
  const openQuality=name==='quality';
  if(openQuality)name='method';
  const route=openQuality?'quality':selectedRegion?'prefectures/'+region[1]:name;
  if(name==='prefectures'&&prefectureState.region!==(selectedRegion||'')){
    Object.assign(prefectureState,{region:selectedRegion||'',query:'',page:1,status:'all',mapping:'all'});
    scrollMemory.delete('prefectures');
  }
  const companiesOnly=match?.[1]==='societa';
  showArchive=name==='archive';
  if(match||showArchive)name='registry';
  if(currentSection)scrollMemory.set(currentSection,window.scrollY);
  const section=showArchive||name==='taranto'?route:name;
  let samePositions=false;
  if(name==='registry'&&!showArchive){
    samePositions=positionRoute===route&&Boolean($('#national-panel[data-ready]'));
    if(positionRoute!==route){
      positionFilters=positionDefaults();
      presenceAuthority=match?.[2]||'all';
      positionRoute=route;
      scrollMemory.delete(section);
    }
  }
  const sectionName=name==='taranto'?'prefectures':name;
  const previousTab=$('.tab.active')?.dataset.view;
  if(section!==currentSection)$('.content').dataset.move=
    SECTIONS.indexOf(sectionName)<SECTIONS.indexOf(previousTab)?'back':'next';
  currentSection=section;
  currentRoute=route;
  const version=++navigationVersion;
  if(location.hash!==`#${route}`)history[replace||!location.hash?'replaceState':'pushState'](null,'',`#${route}`);
  closeDetail();
  const tabName=$$('.tab').find(t=>t.dataset.view===sectionName)?.textContent.trim()||'Registro';
  const pageName=companiesOnly?'Società':showArchive?'Archivio storico':name==='taranto'?'Taranto':tabName;
  setPageName(pageName);
  window.scrollTo(0,0);
  $$('.tab').forEach(x=>x.classList.toggle('active',x.dataset.view===sectionName));
  $$('.tab').forEach(x=>x.setAttribute('aria-current',x.dataset.view===sectionName?'page':'false'));
  $$('.view').forEach(x=>x.classList.toggle('active',x.id===`view-${name}`));
  $('#rowstatus').textContent='';
  $('#status').textContent='Caricamento della sezione…';
  const view=$(`#view-${name}`);
  updateBar();
  if(keyboard&&!openQuality&&!companiesOnly&&name!=='privacy'&&name!=='taranto')$('#main-content').focus({preventScroll:true});
  if(name==='taranto'){
    const panel=robotDocumentaryPanel(DOCUMENTARY_CHECKS);
    view.innerHTML=(panel||'<p class="note bad">Confronto non disponibile.</p>')+
      '<p class="comparison-nav"><a id="taranto-companies" href="#societa/taranto">Società di Taranto</a> · <a href="#prefectures">Indice delle Prefetture</a> · <a href="#privacy">Privacy</a> · <a href="#robots">Monitoraggio nazionale</a></p>';
    $('#status').textContent=panel?'Taranto · confronto delle fonti':'Confronto non disponibile';
    $('#asof').textContent='';
    const title=$('#taranto-title')||$('#main-content');
    title.focus({preventScroll:true});
    window.scrollTo(0,0);
    return;
  }
  if(name==='privacy'){
    $('#status').textContent='Privacy, rettifiche e riuso';
    const title=$('#privacy-title');
    title.focus({preventScroll:true});
    window.scrollTo(0,0);
    $('#asof').textContent='';
    return;
  }
  // The register stays as the reader left it: same page, same open rows.
  if(samePositions){
    $('#status').textContent=companiesOnly?'Indice delle società':'Registro caricato';
    $('#asof').textContent='';
    if(companiesOnly)$('#company-title').focus({preventScroll:true});
    restoreScroll();
    return;
  }
  const dependencies={overview:['presenze','prefectures','minime'],prefectures:['prefectures','presenze'],registry:showArchive?['site','registry','prefectures']:['presenze'],statistics:[compact?'statistics':'registry'],history:['site','registry','history'],method:['site','presenze','prefectures']}[name]||[];
  const drawn=view.querySelector('h1')&&name!=='registry'&&dependencies.every(key=>loadedData.has(key));
  if(!drawn)view.innerHTML=loadingRows();
  try{
    if(companiesOnly){
      showPositions(true);
      $('#status').textContent='Indice delle società';
      $('#asof').textContent='';
      return;
    }
    // Start the row files together with the manifest. Errors surface in openPositions.
    if(name==='registry'&&!showArchive){
      requestCompanyFiles();
      loadData('minime').catch(()=>{});
    }
    if(name==='electoral')await renderElectoral();
    else if(name==='robots')await renderRobots();
    else{
      const requests=dependencies.map(loadData);
      // The public source map is small. Never fetch the operational report for the directory.
      if(name==='prefectures'||name==='overview')requests.push(loadData('robots').catch(()=>{sourceDirectory=new Map()}));
      const results=await Promise.all(requests);
      if(version!==navigationVersion)return;
      if(statistic&&showArchive){
        const previous={...registryState};
        Object.assign(registryState,statistic.filters);
        if(statistic.compact&&(!sameStatisticsEditions(REGISTRY,STATISTICS)||archiveSelection().all.length!==statistic.count)){
          Object.assign(registryState,previous);
          statisticsAuthority='all';
          statisticsPeriod=null;
          await activate('statistics',{replace:true});
          if(currentRoute==='statistics')registerNotice('Archivio aggiornato','<p>Le edizioni o i conteggi sono cambiati. Seleziona una barra nel riepilogo aggiornato.</p>');
          return false;
        }
      }
      ({overview:()=>drawOverview(results[2]),registry:drawRegistry,prefectures:drawPrefectures,statistics:renderStatistics,history:()=>renderHistory(SITE),method:()=>renderMethod(SITE)})[name]();
      if(openQuality){
        $('#method-quality').open=true;
        $('#method-quality > summary').focus({preventScroll:true});
        $('#method-quality').scrollIntoView({block:'start'});
      }
    }
    if(version!==navigationVersion)return;
    if(!openQuality)restoreScroll();
    $('#status').textContent=name==='registry'?'Registro caricato':'Sezione caricata';
    const archive=compact?STATISTICS:REGISTRY;
    $('#asof').textContent=archive&&(showArchive||['history','statistics'].includes(name))?`${fmt(archive.meta.authority_count)} Prefetture · ${fmt(archive.meta.register_count)} registri`:'';
  }catch(error){
    if(version!==navigationVersion)return;
    $('#status').textContent='Sezione non disponibile';
    $('#asof').textContent='';
    if(name==='overview'){
      view.innerHTML=`<h1 id="overview-title">Panoramica</h1>
        <p role="alert">Riepilogo non disponibile. I dati non sono stati verificati.</p>
        <p><a href="#registry">Registro nazionale</a> · <a href="#prefectures">Prefetture</a></p>
        <button type="button" class="btn">Riprova</button>`;
      for(const key of dependencies){loadingData.delete(key);loadedData.delete(key)}
      view.querySelector('button').onclick=()=>activate('overview');
      return;
    }
    if(statistic&&showArchive){
      // The visitor requested a historical bar. Do not fetch national rows
      // merely because an earlier overview left its counts in memory.
      await activate('statistics',{replace:true});
      if(currentRoute==='statistics')registerNotice('Archivio non disponibile','<p>Le righe storiche non sono disponibili. Riprova dalla barra del grafico.</p>');
      return false;
    }
    if(name==='registry'&&PRESENCES&&showArchive){
      showArchive=false;
      currentSection='registry';
      currentRoute=positionRoute||'registry';
      history.replaceState(null,'','#'+currentRoute);
      const previousCompanies=currentRoute.startsWith('societa');
      setPageName(previousCompanies?'Società':'Registro');
      showPositions(previousCompanies);
      $('#open-archive').dataset.retry='archive';
      $('#open-archive').removeAttribute('aria-label');
      $('#open-archive').textContent='Archivio storico non disponibile · Riprova';
      $('#status').textContent=previousCompanies?'Indice delle società':'Registro nazionale disponibile';
      updateBar();
      if(keyboard&&document.activeElement===$('#main-content'))$('#open-archive').focus();
      return;
    }
    const scope=presenceAuthority==='all'?'':'/'+esc(presenceAuthority);
    view.innerHTML=`<h1>${esc(pageName)}</h1>
      <div class="note bad" role="alert">Sezione non disponibile: ${esc(error instanceof TypeError?'la connessione non risponde':error.message)}. Le altre sezioni restano accessibili. <button class="btn" data-retry>Riprova</button>${name==='registry'&&!companiesOnly?` <a href="#societa${scope}">Consulta solo le società</a>`:''}</div>`;
    updateBar();
    view.querySelector('[data-retry]').addEventListener('click',()=>activate(route));
  }
}
function listText(values){
  if(!Array.isArray(values))return '';
  return values.map(v=>{
    if(typeof v==='string')return v;
    if(!v||typeof v!=='object')return String(v??'');
    return v.raw_value||v.value||v.label||v.date||v.code||'';
  }).filter(Boolean).join(' · ');
}
function badge(status){
  const cls=status==='listed'?'ok':status==='pending'?'warn':status==='rejected_or_denied'?'bad':'';
  return `<span class="badge ${cls}">${esc(STATUS[status]||status)}</span>`;
}
function mapBadge(status){
  const cls=status==='published'?'ok':status==='source_mapped'?'warn':'';
  return `<span class="badge ${cls}">${esc(MAP_STATUS[status]||status)}</span>`;
}
function uniqueOptions(rows,key,labelKey){
  const m=new Map();
  rows.forEach(r=>{if(r[key])m.set(r[key],r[labelKey]||r[key])});
  return [...m.entries()].sort((a,b)=>String(a[1]).localeCompare(String(b[1]),'it'));
}
function option(value,label,current){return `<option value="${esc(value)}" ${current===value?'selected':''}>${esc(label)}</option>`}
function redrawFilter(draw,input){
  const id=input.id;
  draw();
  const replacement=document.getElementById(id);
  if(replacement!==document.activeElement)replacement?.focus({preventScroll:true});
  return replacement;
}
function redrawSearch(selector,draw,input){
  const start=input.selectionStart,end=input.selectionEnd;
  const replacement=redrawFilter(draw,input);
  // Leave the live field alone: resetting the caret interrupts phone keyboards.
  if(replacement!==input)replacement.setSelectionRange(start,end);
}
// Phones show the essentials of a wide row; this control opens the other fields.
const rowToggle=name=>`<button type="button" class="row-toggle" aria-expanded="false" aria-label="Dettagli di ${esc(name)}"></button>`;
function pagination(prefix,state,pages,position){
  if(pages===1&&prefix==='pref-')return '';
  const suffix=position==='top'?'-top':'';
  return `<nav class="pager" aria-label="${prefix?'Prefetture':'Registro'}: paginazione ${position==='top'?'iniziale':'finale'}"><button class="btn" id="${prefix}prev${suffix}" data-page-step="-1" ${state.page<=1?'disabled':''}>Precedente</button><span>Pagina ${state.page} / ${pages}</span><button class="btn" id="${prefix}next${suffix}" data-page-step="1" ${state.page>=pages?'disabled':''}>Successiva</button></nav>`;
}
function bindPagination(view,state,draw,title){
  view.querySelectorAll('[data-page-step]').forEach(button=>button.onclick=()=>{
    state.page+=Number(button.dataset.pageStep);
    draw();
    const heading=document.getElementById(title);
    heading.focus({preventScroll:true});
    heading.scrollIntoView({block:'start'});
  });
}

// Keep only the last filter result per immutable release. Never build or persist
// a second index of names, addresses or identifiers in the browser.
const archiveFilters=new WeakMap();
function archiveSelection(){
  let cache=archiveFilters.get(REGISTRY);
  if(!cache){
    cache={authorities:uniqueOptions(REGISTRY.records,'authority_key','authority_name')};
    archiveFilters.set(REGISTRY,cache);
  }
  const {authority,latestOnly,status}=registryState;
  if(cache.authority!==authority){
    cache.registers=registerOptions(authority==='all'?REGISTRY.records:
      REGISTRY.records.filter(r=>r.authority_key===authority));
    cache.authority=authority;
  }
  if(registryState.register!=='all'&&!cache.registers.some(([key])=>key===registryState.register))registryState.register='all';
  const register=registryState.register;
  const scope=JSON.stringify([authority,register,latestOnly]);
  if(cache.scope!==scope){
    const records=latestOnly?latestPublishedRows(REGISTRY.records):REGISTRY.records;
    cache.base=records.filter(r=>(authority==='all'||r.authority_key===authority)&&
      (register==='all'||r.register_key===register));
    cache.counts=cache.base.reduce((acc,r)=>(acc[r.source_status]=(acc[r.source_status]||0)+1,acc),{});
    cache.scope=scope;
    cache.previous=null;
  }
  const q=registryState.query.trim().toLocaleLowerCase('it');
  const previous=cache.previous;
  // Extending a substring search can only remove matches. Backspace, replacement,
  // changes to the status or scope must search the whole applicable set again.
  const refine=previous&&previous.status===status&&q.startsWith(previous.q);
  if(!refine||previous.q!==q){
    const rows=registryRows(refine?previous.rows:cache.base,q,refine);
    cache.previous={q,status,rows};
  }
  return {authorities:cache.authorities,availableRegisters:cache.registers,
    base:cache.base,counts:cache.counts,all:cache.previous.rows};
}
function registryRows(base,q,sorted){
  const matches=base.filter(r=>{
    if(registryState.status!=='all'&&r.source_status!==registryState.status)return false;
    if(!q)return true;
    const hay=[
      r.name,r.registered_office,r.secondary_office,r.identifier_field_raw,
      listText(r.identifiers),listText(r.requested_activities),r.requested_activities_raw,
      r.outcome_raw,r.authority_name,r.register_name,r.record_locator,
      r.primary_date,r.application_date,r.observed_listing_date,r.decision_date,
      r.registration_date,r.observed_expiry_date,
      ...[r.primary_date,r.application_date,r.observed_listing_date,r.decision_date,r.registration_date,r.observed_expiry_date].filter(Boolean).map(v=>displayDate(v))
    ].join(' ').toLocaleLowerCase('it');
    return hay.includes(q);
  });
  return sorted?matches:matches.sort((a,b)=>Number(!a.name)-Number(!b.name)||String(a.name).localeCompare(String(b.name),'it')||String(a.authority_name).localeCompare(String(b.authority_name),'it'));
}
function sourceDate(r){
  const value=r.primary_date||r.observed_listing_date||r.application_date||r.decision_date||r.registration_date||'';
  const label=r.primary_date_label||'';
  return value?`<span class="nowrap">${esc(displayDate(value))}</span>${label?`<div class="muted small">${esc(label)}</div>`:''}`:'—';
}
let showArchive=false;
let presenceAuthority='all';
const positionDefaults=()=>({states:[],from:'',to:'',year:'',query:'',state:'',series:'all',kind:'compact',form:'',section:'',sort:'name',size:25,page:0});
let positionFilters=positionDefaults();
let positionRoute='';

// Shared, transient register notices. Closing or pressing Escape leaves the selection intact.
function registerNotice(title,content,confirmLabel='',onConfirm=null,onDismiss=null){
  const dialog=document.createElement('dialog');
  dialog.className='register-notice';
  dialog.setAttribute('aria-labelledby','notice-title');
  dialog.innerHTML=`<form method="dialog"><h2 id="notice-title">${esc(title)}</h2>
    <div>${content}</div><footer><button class="btn" autofocus>${onConfirm?'Annulla':'Chiudi'}</button>
    ${onConfirm?'<button class="btn" value="confirm">'+esc(confirmLabel)+'</button>':''}</footer></form>`;
  document.body.append(dialog);
  dialog.onclose=()=>{
    dialog.remove();
    if(dialog.returnValue==='confirm')onConfirm?.();
    else onDismiss?.();
  };
  dialog.showModal();
}

// Only these editions can link to the separately reviewed documentary pages.
// The pins identify sources, never individuals. The ledger contains no names.
function consultationCounts(national,minimal){
  if(!Object.hasOwn(minimal,'consultation'))return new Map();
  const proof=minimal.consultation;
  if(!proof||Object.keys(proof).length!==2||proof.sha256!=='af699cc79114e1f8d509f7eed8962c2a03c62866e37af626a668edc5f8cd4966'||
     !proof.counts||typeof proof.counts!=='object'||Array.isArray(proof.counts))throw Error('consultation');
  const editions=new Map([
    ['isernia-observed-20261226',[42,'5f4272d304079c9cb81dce645aa8e0ff95e564f08c31a11fe476ccb8612dd57b','listed','isernia','raw']],
    ['la-spezia-listed-observed-20261226',[65,'ba0726931dd0d5d1bb7ad8b0ebcca021bb08c01646aa93a7eea8158401143d98','listed','la-spezia','raw']],
    ['la-spezia-observed-20261226',[13,'c1b8b81d88f283e74ddde34735a4753938aff464d9de40afb98472f1baa07bb7','applicant','la-spezia','raw']],
    ['latina-listed-observed-20261226',[41,'d9adc0f12df6ae0426b59768548bba1d7a7c9be976472393dfe9d94eee957d64','listed','latina','raw']],
    ['latina-observed-20261225',[202,'46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764','applicant','latina','raw']],
    ['mantova-listed-observed-20261226',[222,'a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826','listed','mantova','raw']],
    ['mantova-observed-20261226',[44,'a4ec20ad71160805c705adaa8d7eeee849d90df83c58cc37cb365f7a7c555826','applicant','mantova','raw']],
    ['monza-e-della-brianza-listed-observed-20261226',[116,'6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090','listed','monza-e-della-brianza','raw']],
    ['monza-e-della-brianza-observed-20261226',[49,'6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090','applicant','monza-e-della-brianza','raw']],
    ['novara-listed-observed-20261226',[10,'db8376d3a4fc4994e77f1f6261b482753eba7d2325b66513df6b04e0cd09c6e4','listed','novara','raw']],
    ['novara-observed-20261221',[244,'7374d30bc6d5b7391bc19782b1c0890cfd9cd5a26176bda4739b335b04709edc','applicant','novara','raw']],
    ['ragusa-listed-observed-20261226',[209,'82dae9514e4315dc72e7fdf4e136ee1fda480fae55885d08acd88e65dff9089a','listed','ragusa','bundle']],
    ['ragusa-observed-20261221',[42,'f51cb53be28188402e66bb7c8e6a4a71679af32e2e4e70f83e1ef65057cfe8e5','applicant','ragusa','raw']],
    ['rovigo-applicant-observed-20261226',[42,'0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa','applicant','rovigo','raw']],
    ['rovigo-observed-20261226',[285,'35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e','listed','rovigo','raw']],
    ['siena-observed-20261226',[14,'219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7','listed','siena','raw']],
    ['sondrio-listed-observed-20261226',[132,'2536401fdb6a8991060dd62fa34988d616a9ed50f5fa4530fca61d35aaf25532','listed','sondrio','raw']],
    ['sondrio-observed-20261226',[27,'ffe38a0973a4a2842a9cdd1d625d197cb76e65bbd74f7a23cb3afdb7784a9325','applicant','sondrio','raw']],
    ['terni-observed-20261221',[383,'968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494','listed','terni','raw']],
    ['trieste-observed-20261226',[39,'a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb','listed','trieste','raw']],
    ['varese-listed-observed-20261226',[199,'887fc1b34da457f43db23409250e9e3c4e228e5e3065435eac119b572886a2b0','listed','varese','semantic']],
    ['verbano-cusio-ossola-observed-20261226',[73,'b4b778d73dc4c9fe785af68b48317b3a18397302b02020f0d52abe642a1890e5','applicant','verbano-cusio-ossola','raw']],
    ['vercelli-observed-20261226',[85,'33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43','listed','vercelli','raw']],
    ['verona-observed-20261226',[214,'774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c','applicant','verona','raw']],
    ['vibo-valentia-listed-observed-20261228',[116,'c67974a32b01912eec72d13b76e0cfa50f51ea6b9476848b91d105611f4017fc','listed','vibo-valentia','raw']],
    ['vibo-valentia-observed-20261226',[218,'b394df6b6bb28e6268cfa5678741605e3189b9b04010b1a9884fc2debfdb8361','applicant','vibo-valentia','raw']],
    ['vicenza-listed-observed-20261228',[265,'f30cb448c69fcb78c083230584136c28cb135fe74404703da3925d88b6bdf0f5','listed','vicenza','raw']]
  ]);
  const counts=new Map(Object.entries(proof.counts));
  let total=0;
  for(const [key,count] of counts){
    const pin=editions.get(key),source=national.series.find(s=>s.source_key===key);
    if(!pin||!source||!Number.isSafeInteger(count)||count<10||count>pin[0])throw Error('consultation scope');
    const role=pin[2];
    const status=role==='listed'?'documented_listing':'documented_request';
    const group=minimal.series[key],remaining=pin[0]-count;
    if(source.coverage!=='documentary_only'||source.date_basis!=='observation'||source.presences!==pin[0]||
       source.sha256!==pin[1]||source.population_scope!==role||source.register_key!==source.authority_key+'-white-list'||
       source.authority_key!==pin[3]||
       source.reference_date!==group.date||source.reference_date!=='2026-12-'+key.slice(-2)||
       source.digest_basis!==pin[4]||
       !/^https:\/\/prefettura\.interno\.gov\.it\/[^?#]+$/.test(source.source_url)||
       !group.cells||typeof group.cells!=='object'||Array.isArray(group.cells)||
       Object.keys(group.cells).length!==(remaining?1:0)||
       remaining&&(remaining<10||group.cells[status]!==remaining))throw Error('consultation balance');
    total+=count;
  }
  if(total!==413)throw Error('consultation total');
  return counts;
}

function consultationLink(source,count){
  if(!count)return '';
  const role=source.population_scope==='listed'?'Elenco iscritte':'Domande';
  return `<a class="consultation-link" href="data/consultazione/${esc(source.source_key)}.html">Consulta ${fmt(count)} schede · ${role} · Osservazione del ${esc(displayDate(source.reference_date))}</a>`;
}

function nationalHeader(){
  const data=PRESENCES;
  return `<div class="public-banner">
    <button type="button" id="national-coverage" aria-haspopup="dialog">${fmt(data.authorities)} Prefetture${data.partial_authorities?` · ${fmt(data.partial_authorities)} parziali`:''}</button>
  </div>`;
}

function documentaryNote(rows){
  const row=rows[0];
  if(!row||!rows.every(r=>r.coverage==='documentary_only'&&r.authority_key===row.authority_key))return '';
  if(row.authority_key==='la-spezia'&&rows.length===2)return '65 posizioni datate e concordanti nell’elenco delle iscritte e 13 domande in un elenco separato. Osservazione del 26 dicembre; contenuto riconfermato il 28 dicembre. Copertura parziale, stato attuale non verificato.';
  if(row.authority_key==='vicenza'&&rows.length===2)return '265 posizioni verificate nell’elenco delle iscritte e 95 domande datate in un elenco separato. Osservazione del 28 dicembre: sostituisce la precedente; copertura parziale, non attesta lo stato attuale.';
  if(row.authority_key==='vibo-valentia'&&rows.length===2)return '116 posizioni datate e concordanti nell’elenco generale delle iscritte e 218 domande documentate in una fonte separata. Copertura parziale; non sono imprese distinte né iscrizioni o domande oggi valide.';
  const scope={
    'latina':'Iscrizioni e domande provengono da due elenchi distinti. Le iscrizioni ripetute in più settori contano una volta.',
    'monza-e-della-brianza':'Lo stesso PDF distingue iscrizioni riportate e prime domande con le celle di permanenza e iscrizione vuote. Sono escluse le righe ambigue; lo stato attuale non è verificato.',
    'mantova':'Lo stesso foglio riporta iscrizioni e prime domande. Sono escluse le scadenze calcolate con formule.',
    'novara':'Le iscrizioni ripetute in più settori contano una volta. Le domande provengono da un foglio separato.',
    'ragusa':'Dieci sezioni consultate. Le iscrizioni ripetute contano una volta.',
    'rovigo':'285 iscrizioni verificate e 42 domande documentate in due elenchi separati. Copertura parziale, stato attuale non verificato.',
    'oristano':'283 posizioni nelle sezioni con intestazione verificata e 19 domande del 9 dicembre. Escluse 70 righe senza intestazione affidabile. Le ripetizioni per settore restano distinte; lo stato attuale non è verificato.',
    'venezia':'1.499 posizioni nell’elenco delle iscritte e 251 domande del 18 dicembre con struttura e doppia lettura concordanti. Esclusi 172 gruppi dubbi; le ripetizioni per attività restano distinte. Lo stato attuale non è verificato.',
    'savona':'437 posizioni nell’elenco delle iscritte e 29 nell’elenco delle richiedenti, datati 23 dicembre. Sono incluse diciture di scadenza e rinnovo; i conteggi non attestano iscrizioni attive o domande pendenti.',
    'salerno':'Ogni iscrizione verificata nelle dieci sezioni conta una volta. Per le prime domande la colonna «Stato attuale» è vuota.',
    'sondrio':'Due fogli distinti per iscrizioni e domande. Le iscrizioni ripetute in più settori contano una volta.',
    'varese':'Iscrizioni distinte nelle dieci sezioni. Domande escluse.',
  };
  if(Object.hasOwn(scope,row.authority_key))return scope[row.authority_key];
  if(rows.length!==1)return '';
  const notes={
    'siena-observed-20261226':'Per Siena contiamo 14 iscrizioni riportate nel PDF, anche con scadenza trascorsa. Le domande restano escluse.',
    'verona-observed-20261226':'Per Verona contiamo 214 domande con data e identificativo verificati.',
    'verbano-cusio-ossola-observed-20261226':'73 domande nell’elenco del 12 agosto 2025. Lo stato attuale può essere cambiato.',
    'trieste-observed-20261226':'Per Trieste contiamo 39 iscrizioni nella sola sezione I (terra e materiali inerti).',
    'vercelli-observed-20261226':'Per Vercelli contiamo 85 iscrizioni con date e identificativi concordanti. Sono escluse le righe in aggiornamento, scadute o dubbie. Le prime domande restano da verificare.',
    'isernia-observed-20261226':'Per Isernia contiamo solo le iscrizioni datate nelle tabelle con intestazione verificata. La fonte delle prime domande resta da individuare.',
    'la-spezia-listed-observed-20261226':'Per La Spezia contiamo 65 posizioni datate e concordanti. Le ripetizioni identiche tra settori e le righe dubbie restano distinte dal conteggio. Copertura parziale, stato attuale non verificato.',
    'la-spezia-observed-20261226':'Per La Spezia contiamo le 13 domande datate nella tabella della Prefettura.',
    'vicenza-listed-observed-20261228':'265 posizioni concordanti selezionate nelle dieci sezioni; le ripetizioni o righe dubbie restano escluse. Copertura parziale, non attesta iscrizioni oggi valide.',
    'vicenza-observed-20261228':'95 domande datate concordanti tra le letture. Nessuna scheda individuale o indicazione di stato attuale.',
    'vibo-valentia-listed-observed-20261228':'Per Vibo Valentia contiamo 116 posizioni datate e concordanti dell’elenco generale delle iscritte. Le ripetizioni o righe dubbie restano escluse; non attesta iscrizioni oggi valide né imprese distinte. Copertura parziale.',
    'vibo-valentia-observed-20261226':'Per Vibo Valentia questo gruppo conta 218 domande datate e concordanti tra le due letture. Le iscrizioni sono documentate in un elenco separato; nessun dato individuale è consultabile.',
  };
  if(['livorno','pavia'].includes(row.authority_key))return 'Per Livorno e Pavia contiamo le sole righe con stato «iscritta» e data di scadenza leggibile.';
  if(row.source_key==='reggio-emilia-observed-20261221'&&row.sha256==='38ed86dec9852fb1d70fd59a57a36da140515af894b4433f1ecb0cd075bb58a2')return 'Il documento di Reggio Emilia richiama la disciplina ordinaria e quella post-sisma. Le 1.000 iscrizioni documentate non sono ancora distinte per regime.';
  return Object.hasOwn(notes,row.source_key)?notes[row.source_key]:'';
}

// Reviewed count-only marker evidence, never assigned to individual positions.
const VENEZIA_MARKER = {"authority":"venezia","day":"2026-12-18","eligible_cohort":798,"observed_update_marker":479,"official_policy":"https://prefettura.interno.gov.it/it/prefetture/venezia/evidenza/white-list","other_or_unclassified":319,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52287557783/job/161702913551","selected_presences":1499,"source_key":"venezia-listed","source_sha256":"c27afbd0209b87e69158c39c8119fecb5222e20083d86e29b14c2184ada9e87d"}; // evidence-bound marker aggregate
function veneziaMarkerPanel(rows,authority){
  const r=VENEZIA_MARKER;
  if(authority!==r.authority||!rows.length||!rows.every(s=>s.authority_key===r.authority)||!rows.some(s=>
    s.source_key===r.source_key&&s.population_scope==='listed'&&s.coverage==='documentary_only'&&
    s.date_basis==='source_reference'&&s.digest_basis==='raw'&&s.source_url===r.official_policy&&
    s.reference_date===r.day&&s.sha256===r.source_sha256&&s.presences===r.selected_presences))return '';
  const csv=['prefettura,data_fonte,coorte_sospesa,dicitura_aggiornamento,altre_o_non_classificate,verifica,fonte',
    ['Venezia',r.day,r.eligible_cohort,r.observed_update_marker,r.other_or_unclassified,r.proof,r.official_policy].join(',')].join('\n')+'\n';
  return `<section id="venezia-marker-evidence" class="documentary-marker-note"><p><strong>${fmt(r.observed_update_marker)} diciture di aggiornamento</strong> su ${fmt(r.eligible_cohort)} posizioni sospese per date nell’intero elenco del ${esc(displayDate(r.day))}. Sono già comprese nelle ${fmt(r.selected_presences)} presenze dell’elenco delle iscritte; non indicano imprese distinte o iscrizioni oggi valide.</p>
    <p>Conteggio documentale separato dalle schede. <a href="${esc(r.proof)}" target="_blank" rel="noopener noreferrer">Verifica della doppia lettura</a> · <a href="${esc(r.official_policy)}" target="_blank" rel="noopener noreferrer">Fonte e significato della dicitura</a> · <a download="venezia-diciture-2026-12-18.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(csv)}">CSV conteggio</a></p></section>`;
}

const VICENZA_HISTORY = [{"applicant":86,"day":"2026-12-04","listed":265,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52774738691/job/163348260089"},{"applicant":90,"day":"2026-12-10","listed":263,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52774738691/job/163348260089"},{"applicant":92,"day":"2026-12-14","listed":269,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52774738691/job/163348260089"},{"applicant":91,"day":"2026-12-21","listed":266,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51959544116/job/160649426035"},{"applicant":95,"day":"2026-12-28","listed":265,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52319803334/job/161811343497","sha":{"applicant":"20fa6c78c683dc39d89005c944e99e60cb7b579500cbb485cd7538c714c68327","listed":"f30cb448c69fcb78c083230584136c28cb135fe74404703da3925d88b6bdf0f5"}}]; // observed pairs
function vicenzaHistory(rows){
  const last=VICENZA_HISTORY.at(-1);
  if(rows.length!==2||!['listed','applicant'].every(role=>rows.some(r=>
    r.authority_key==='vicenza'&&r.population_scope===role&&r.date_basis==='observation'&&
    r.reference_date===last.day&&r.presences===last[role]&&r.sha256===last.sha[role])))return '';
  const csv=['data_osservazione,presenze_elenco_iscritte,domande,verifica',
    ...VICENZA_HISTORY.map(r=>[r.day,r.listed,r.applicant,r.proof].join(','))].join('\n')+'\n';
  return `<section id="vicenza-history">
    <h3>Vicenza · Cinque osservazioni di dicembre 2026</h3>
    <p>Ogni data indica quando abbiamo consultato i due elenchi. La copertura è parziale.
    Una presenza può ripetersi in più date. Le differenze non dimostrano ingressi o cancellazioni.</p>
    <div class="table-scroll"><table><thead><tr><th scope="col">Osservazione</th>
    <th scope="col">Elenco iscritte</th><th scope="col">Domande</th></tr></thead>
    <tbody>${VICENZA_HISTORY.map(r=>`<tr><th scope="row"><a href="${esc(r.proof)}" target="_blank"
      rel="noopener noreferrer" aria-label="Verifica del ${esc(displayDate(r.day))}">${esc(displayDate(r.day))}</a></th>
      <td>${fmt(r.listed)}</td><td>${fmt(r.applicant)}</td></tr>`).join('')}</tbody></table></div>
    <p>Nel registro nazionale conta solo il 28 dicembre. Seleziona una data per verificare la lettura.</p>
    <a class="btn linkbtn" download="vicenza-osservazioni.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(csv)}">Scarica il confronto CSV</a>
  </section>`;
}

function newerPresenceEdition(rows){
  if(!rows.length||presenceAuthority==='all')return '';
  const latest=STATUS_TOTALS.find(r=>r.authority===presenceAuthority&&r.basis==='edizione');
  if(!latest||!rows.every(r=>r.reference_date<latest.day&&r.coverage!=='corporate_only'&&r.coverage!=='documentary_only'))return '';
  const roles=rows.map(r=>r.population_scope).sort().join(',');
  if(roles!=='applicant,listed'&&roles!=='listed_and_applicant')return '';
  const before=rows.reduce((n,r)=>n+r.presences,0);
  const delta=latest.total-before;
  const stamp=esc(displayDate(latest.day));
  const dates=[...new Set(rows.map(r=>r.reference_date))].sort().map(d=>esc(displayDate(d))).join(' e ');
  const csv=['prefettura,data_edizione,iscritte,aggiornamenti,domande,totale,prova',
    [latest.authority,latest.day,latest.listed,latest.renewal_update_in_progress,latest.pending,latest.total,latest.proof].join(',')].join('\n')+'\n';
  return `<section class="documentary-note" id="newer-presence-edition" aria-label="Edizione successiva">
    <strong>Edizione del ${stamp} · ${fmt(latest.total)} presenze</strong>
    <p>${fmt(latest.listed)} iscritte · ${fmt(latest.renewal_update_in_progress)} aggiornamenti in corso · ${fmt(latest.pending)} domande</p>
    <p>${delta===0?'Totale invariato':fmt(Math.abs(delta))+' presenze '+(delta>0?'in più':'in meno')} rispetto alle ${fmt(before)} del ${dates}.
    Le schede e il totale nazionale restano riferiti alla selezione precedente.</p>
    <a href="${esc(latest.proof)}" target="_blank" rel="noopener noreferrer">Verifica della fonte</a> ·
    <a download="${esc(latest.authority)}-${latest.day}.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(csv)}">CSV del ${stamp}</a>
  </section>`;
}

function presencePanel(seriesKey='all',companies=null,consultations=null){
  const data=PRESENCES;
  const roles={listed:'Iscritte e rinnovi',applicant:'Domande',listed_and_applicant:'Elenco congiunto',operational_mixed:'Elenco misto'};
  const rows=data.series.filter(r=>(presenceAuthority==='all'||r.authority_key===presenceAuthority)&&(seriesKey==='all'||r.source_key===seriesKey))
    .sort((a,b)=>b.reference_date.localeCompare(a.reference_date)||a.authority_name.localeCompare(b.authority_name,'it'));
  const total=rows.reduce((n,r)=>n+r.presences,0);
  const detail=seriesKey==='all'&&[...STATUS_TOTALS,BRESCIA_REGISTER_STATUS].find(r=>r.authority===presenceAuthority&&r.total===total&&rows.every(x=>x.reference_date===(r.dates?.[x.population_scope]||r.day)));
  const note=documentaryNote(rows);
  const historyPanel=presenceAuthority==='vicenza'?vicenzaHistory(rows):'';
  const html=rows.map(r=>{
    const observed=r.date_basis==='observation';
    const label=r.coverage==='documentary_only'&&r.population_scope==='listed'?(['savona','oristano','venezia','vibo-valentia','vicenza'].includes(r.authority_key)?'Posizioni nell’elenco iscritte':'Iscrizioni riportate'):roles[r.population_scope]||r.population_scope;
    const url=prefecturePage({verified_primary_page:r.source_url});
    const corporate=companies?.get(r.source_key);
    const digest={raw:'File originale',bundle:'Insieme di file',semantic:'Contenuto normalizzato'}[r.digest_basis];
    return `<li><span><b>${esc(r.authority_name)}</b> · ${esc(label)} · ${r.coverage==='corporate_only'?'Solo società · ':r.coverage==='documentary_only'?'Parziale · ':''}${observed?'Consultazione del ':''}${esc(displayDate(r.reference_date))}
      ${url?` · <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Fonte ufficiale</a>`:''}
      ${corporate?` · ${fmt(corporate.rows.length)} schede societarie su ${fmt(corporate.total)} righe`:''}
      ${consultationLink(r,consultations?.get(r.source_key))}
      <br><small>${esc(r.source_key)}${r.sha256&&digest?` · ${esc(digest)} · SHA-256 <code>${esc(r.sha256)}</code>`:''}</small></span><strong>${fmt(r.presences)}</strong></li>`;
  }).join('');
  return `<details class="national-sources"><summary>Fonti${historyPanel?' e storico':''}</summary>
    ${companies?`<div class="mobile-source-tools"><button class="btn" data-coverage type="button">${fmt(data.authorities)} Prefetture · ${fmt(data.partial_authorities)} parziali</button>
      <button class="btn" data-archive type="button">Archivio</button></div>`:''}
    <p>Ultima edizione nazionale ${esc(displayDate(data.latest))}</p>
    <strong id="national-count">${fmt(total)} presenze · ${rows.length} ${rows.length===1?'elenco':'elenchi'}</strong>
    ${detail?`<p>${fmt(detail.listed)} iscritte · ${fmt(detail.renewal_update_in_progress)} aggiornamenti in corso · ${fmt(detail.pending)} domande</p>`:''}
    ${rows.some(r=>r.coverage==='corporate_only')?'<p>Copertura societaria parziale. Sono conteggiate solo le posizioni societarie verificate. Zero schede pubblicabili non significa nessuna domanda.</p>':''}
    ${!note&&rows.some(r=>r.coverage==='documentary_only')?'<p>Negli elenchi parziali la data di osservazione indica la consultazione della fonte.</p>':''}
    ${note?`<p class="documentary-note">${esc(note)}</p>`:''}
    ${historyPanel}
    ${presenceAuthority==='terni'&&rows.length===1&&rows[0].source_key==='terni-observed-20261221'&&
      rows[0].reference_date==='2026-12-21'&&rows[0].population_scope==='listed'&&rows[0].presences===383&&
      rows[0].sha256==='968ea88fe9c5f0e0d011fdb14982d703be2f2075ce21bda1162b33b72f58f494'?sourceBalance('terni'):''}
    ${presenceAuthority==='rieti'&&rows.length===1&&rows[0].source_key==='rieti-observed-20261221'&&
      rows[0].reference_date==='2026-12-21'&&rows[0].population_scope==='applicant'&&rows[0].presences===277&&
      rows[0].sha256==='1258324a94a5f81750da4683c1fff3284c925f839cabd23b877910c46e8d996d'?sourceBalance('rieti'):''}
    ${veneziaMarkerPanel(rows,presenceAuthority)}
    <p>La Prefettura può avere pubblicato edizioni successive. <a href="https://github.com/colazeta/italian-anti-mafia-whitelist/issues/225" target="_blank" rel="noopener">Stato dell’aggiornamento</a></p>
    <div id="company-information"></div>
    <ul class="national-series" tabindex="0" aria-label="Elenchi per data">${html}</ul>
    <p>Totali nazionali per elenco · <a download href="data/presenze.csv">CSV</a> · <a download href="data/presenze.json">JSON</a></p></details>`;
}

async function openPositions(companiesOnly=false){
  const view=$('#national-positions');
  const version=navigationVersion;
  view.innerHTML=loadingRows('Caricamento delle posizioni pubbliche…');
  try{
    // The small national manifest supplies date semantics for both routes.
    // The corporate projection stays usable if that manifest is unavailable.
    const hints=companiesOnly?loadData('presenze').catch(()=>null):null;
    const companies=requestedCompanies||loadData('companies');
    requestedCompanies=null;
    const [data,minimal]=await Promise.all([
      companies,companiesOnly?null:loadData('minime'),import('./companies.js')
    ]);
    // Keep an outstanding request available for a later national navigation.
    let metadata=PRESENCES;
    if(companiesOnly&&!metadata){
      let timer;
      try{
        metadata=await Promise.race([hints,new Promise(resolve=>{timer=setTimeout(()=>resolve(null),1800)})]);
      }finally{clearTimeout(timer)}
    }
    if(version!==navigationVersion||!view.isConnected)return;
    if(!companyIndex)companyIndex=window.createCompanyIndex(data);
    const index=await companyIndex;
    if(version!==navigationVersion||!view.isConnected)return;
    index.positions(view,companiesOnly?null:PRESENCES,minimal,metadata);
    if(!$('#open-archive').dataset.retry)$('#national-panel').dataset.ready='';
    if(!companiesOnly)restoreScroll();
  }catch{
    if(version!==navigationVersion||!view.isConnected)return;
    companyIndex=null;
    for(const key of ['companies','minime','presenze'])loadingData.delete(key);
    view.innerHTML=`<p class="note bad" role="alert">Posizioni non disponibili. ${companiesOnly?'':'I conteggi restano consultabili.'}</p>
      <button class="btn" type="button">Riprova</button> <a href="${companiesOnly?'#registry':'#societa'}${presenceAuthority==='all'?'':'/'+esc(presenceAuthority)}">${companiesOnly?'Registro nazionale':'Consulta solo le società'}</a>`;
    view.querySelector('button').onclick=()=>activate(location.hash.slice(1),{replace:true});
  }
}

function showPositions(companiesOnly=false){
  $('#view-registry').innerHTML=
    `<section class="section" id="national-panel">
      <div class="registry-tools">
        <h1 id="company-title" tabindex="-1">${companiesOnly?'Società nelle White List':'Registro nazionale'}</h1>
        <button class="btn" type="button" id="open-archive" aria-label="Apri archivio nominativo storico (113 MB)">Archivio</button>
      </div>
      ${companiesOnly?'':nationalHeader()}
      <div class="section-body">
        ${companiesOnly?'':newerPresenceEdition(PRESENCES.series.filter(r=>r.authority_key===presenceAuthority))}
        <div id="national-sources">${companiesOnly?'':presencePanel()}</div>
        <div id="national-positions"></div>
      </div>
    </section>`;
  if(!companiesOnly)$('#national-coverage').onclick=()=>{
    registerNotice('Copertura nazionale',`<strong>${esc($('#national-coverage').textContent)}</strong>
      <p>${$('#national-coverage').dataset.totals||fmt(PRESENCES.total)+' presenze'}</p>
      <p>La vista compatta raggruppa le presenze minimizzate identiche.</p>
      <p>Archivio indipendente · consulta sempre la fonte ufficiale.</p>`,
      'Vai alle Prefetture',()=>activate('prefectures'));
  };
  $('#open-archive').onclick=()=>activate('archive',{askArchive:true}).then(opened=>{
    if(opened!==false)$('#reg-q')?.focus();
  });
  openPositions(companiesOnly);
}

// The historical release is immutable for the lifetime of the loaded object.
// Avoid recomputing the full national summary on every keystroke or page turn.
const archiveSummaries=new WeakMap();
function drawRegistry(){
  if(!showArchive)return showPositions();
  if(!REGISTRY){
    $('#view-registry').innerHTML='<div class="note bad"><b>Registro non disponibile.</b> I dati non sono disponibili. Riprova più tardi.</div>';
    return;
  }
  const {authorities,availableRegisters,base,counts,all}=archiveSelection();
  const pages=Math.max(1,Math.ceil(all.length/registryState.size));
  registryState.page=Math.min(registryState.page,pages);
  const start=(registryState.page-1)*registryState.size;
  const shown=all.slice(start,start+registryState.size);
  $('#rowstatus').textContent=`${fmt(all.length)} righe filtrate`;
  const rows=shown.map(r=>`<tr class="clickrow" data-record="${esc(r.record_locator)}" tabindex="0" aria-haspopup="dialog" aria-controls="detail">
    <td><b>${esc(r.name||'Denominazione non disponibile')}</b></td>
    <td class="mono">${esc(listText(r.identifiers)||r.identifier_field_raw)}</td>
    <td>${badge(r.source_status)}</td>
    <td>${esc(r.authority_name)}</td>
    <td>${esc(r.register_name)}</td>
    <td>${esc(listText(r.requested_activities)||r.requested_activities_raw)}</td>
    <td>${esc(r.registered_office)}</td>
    <td>${sourceDate(r)}</td>
    <td class="nowrap">${esc(displayDate(r.observed_expiry_date))}</td>
  </tr>`).join('');
  const statusOptions=[
    ['listed','Iscritte'],['pending','In istruttoria'],
    ['renewal_update_in_progress','Aggiornamento in corso'],['renewal_requested','Rinnovo richiesto'],
    ['expired_observed','Scadenza osservata'],['rejected_or_denied','Diniego / rigetto'],
    ['cancellation_related','Cancellazione / cessazione'],['other_or_unknown','Altro / non classificato']
  ].map(([key,label])=>option(key,`${label} (${fmt(counts[key])})`,registryState.status)).join('');
  if(!archiveSummaries.has(REGISTRY))archiveSummaries.set(REGISTRY,archiveSummary(REGISTRY,PREFECTURES));
  const summary=archiveSummaries.get(REGISTRY);
  patch($('#view-registry'),
    `<div class="registry-tools archive-tools"><h1>Archivio nominativo storico</h1><span class="public-banner">${fmt(REGISTRY.records.length)} presenze</span><a href="#${esc(positionRoute||'registry')}">Torna al registro</a></div>`+
    `<details class="coverage"><summary>${authorities.length} Prefetture · edizioni fino al ${esc(displayDate(summary.latest))}</summary><p>${authorities.map(([,name])=>esc(name)).join(' · ')}.</p></details>`+
    section('Filtri dell’archivio',`<div class="toolbar registry-filters">
      <div class="filter-field filter-query"><label for="reg-q">Cerca</label><input id="reg-q" type="search" value="${esc(registryState.query)}" placeholder="Nome, CF/P. IVA, sede, attività"></div>
      <div class="filter-field"><label for="reg-authority">Prefettura</label><select id="reg-authority">${option('all','Tutte',registryState.authority)}${authorities.map(([k,v])=>option(k,v,registryState.authority)).join('')}</select></div>
      <div class="filter-field"><label for="reg-status">Stato</label><select id="reg-status">${statusOptions}${option('all',`Tutti gli stati (${fmt(base.length)})`,registryState.status)}</select></div>
      <div class="filter-field"><label for="reg-register">Registro</label><select id="reg-register">${option('all','Tutti',registryState.register)}${availableRegisters.map(([k,v])=>option(k,v,registryState.register)).join('')}</select></div>
      <div class="filter-field"><label for="reg-size">Righe per pagina</label><select id="reg-size">${[25,50,100].map(n=>option(String(n),String(n),String(registryState.size))).join('')}</select></div>
      <label class="filter-latest" for="reg-latest"><input id="reg-latest" type="checkbox" ${registryState.latestOnly?'checked':''}> Solo ultime edizioni storiche</label>
      <div class="filter-actions"><button class="btn" id="reg-reset">Azzera filtri</button><a id="registry-companies" href="#societa${registryState.authority==='all'?'':'/'+esc(registryState.authority)}">Società</a><a id="registry-reuse" href="#privacy">Privacy e riuso</a><span>Storico <a class="btn linkbtn" href="data/registry.csv" download>CSV</a> <a class="btn linkbtn" href="data/registry.json" download>JSON</a></span></div>
    </div><details class="coverage"><summary>Come leggere i risultati</summary><p><b>Il filtro iniziale mostra le iscritte.</b> Scegli un altro stato per vedere le domande e gli altri esiti. La stessa impresa può comparire in più registri: il totale non indica imprese distinte in Italia. Le date di riferimento sono nella scheda; il portale non certifica lo stato attuale dell’impresa.</p></details>`)+
    section(`Risultati · ${fmt(all.length)}`,`${pagination('',registryState,pages,'top')}<div class="gridwrap registry-grid"><table class="grid archive-grid"><thead><tr><th>Ragione sociale</th><th>CF / P.IVA</th><th>Stato</th><th>Prefettura</th><th>Registro</th><th>Attività / settori</th><th>Sede pubblicata</th><th>Data riportata per l’impresa</th><th>Scadenza osservata</th></tr></thead><tbody>${rows||'<tr><td colspan="9">Nessun risultato.</td></tr>'}</tbody></table></div>${!all.length?'<p class="note">Nessuna presenza corrisponde ai filtri selezionati. Prova un altro stato o usa “Azzera filtri”. Questo risultato non dimostra l’assenza dell’impresa dagli elenchi ufficiali.</p>':''}${pagination('',registryState,pages,'bottom')}`,'registry-results'));
  $('#reg-q').oninput=e=>{registryState.query=e.target.value;registryState.page=1;redrawSearch('#reg-q',drawRegistry,e.target)};
  $('#reg-authority').onchange=e=>{registryState.authority=e.target.value;registryState.register='all';registryState.page=1;redrawFilter(drawRegistry,e.target)};
  $('#reg-register').onchange=e=>{registryState.register=e.target.value;registryState.page=1;redrawFilter(drawRegistry,e.target)};
  $('#reg-status').onchange=e=>{registryState.status=e.target.value;registryState.page=1;redrawFilter(drawRegistry,e.target)};
  $('#reg-latest').onchange=e=>{registryState.latestOnly=e.target.checked;registryState.page=1;redrawFilter(drawRegistry,e.target)};
  $('#reg-size').onchange=e=>{registryState.size=Number(e.target.value);registryState.page=1;redrawFilter(drawRegistry,e.target)};
  $('#reg-reset').onclick=()=>{
    Object.assign(registryState,{query:'',authority:'all',register:'all',status:'listed',page:1,latestOnly:false});
    drawRegistry();$('#reg-q').focus();
  };
  bindPagination($('#view-registry'),registryState,drawRegistry,'registry-results');
  $$('.clickrow').forEach(row=>{
    const open=()=>openDetail(row.dataset.record);
    row.onclick=open;
    row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open()}};
  });
}
function dateDetail(label,value){return value?`<div>${esc(label)}</div><div>${esc(displayDate(value))}${calendarDate(value).iso===value?'':`<div class="muted small">Valore originale: ${esc(value)}</div>`}</div>`:''}
function openDetail(locator){
  const r=REGISTRY?.records.find(x=>x.record_locator===locator);
  if(!r)return;
  $('#detail-title').textContent=r.name||'Dettaglio osservazione';
  const id=listText(r.identifiers)||r.identifier_field_raw||'—';
  const acts=listText(r.requested_activities)||r.requested_activities_raw||'—';
  $('#detail-body').innerHTML=`<div class="note">La stessa impresa può comparire anche in altri elenchi. <a id="detail-rights" href="#privacy">Chiedi una rettifica o esercita i tuoi diritti</a></div>
    <div class="kv"><div>Stato</div><div>${badge(r.source_status)}</div><div>Prefettura</div><div>${esc(r.authority_name)}</div><div>Registro</div><div>${esc(r.register_name)}</div><div>Edizione / riferimento</div><div>${esc(displayDate(r.reference_date))}</div><div>Riferimento della scheda</div><div class="mono">${esc(r.record_locator)}</div><div>Riga nell’elenco</div><div class="mono">${esc(r.source_row_ordinal)}</div><div>Sede pubblicata</div><div>${esc(r.registered_office||'—')}</div><div>Sede secondaria</div><div>${esc(r.secondary_office||'—')}</div><div>CF / P.IVA</div><div class="mono">${esc(id)}</div><div>Attività / settori</div><div>${esc(acts)}</div>${dateDetail('Data presentazione istanza',r.application_date)}${dateDetail('Data inserimento osservata',r.observed_listing_date)}${dateDetail('Data provvedimento',r.decision_date)}${dateDetail('Data registrazione',r.registration_date)}${dateDetail('Scadenza osservata',r.observed_expiry_date)}</div>
    ${section('ESITO / ANNOTAZIONE COME PUBBLICATA',`<div class="raw">${esc(r.outcome_raw||'—')}</div>`)}
    ${r.source_fields&&Object.keys(r.source_fields).length?section('CAMPI SPECIFICI DELLA FONTE',`<div class="raw">${esc(JSON.stringify(r.source_fields,null,2))}</div>`):''}
    ${section('FONTE E RIFERIMENTI',`<table class="summary" aria-label="Fonte e riferimenti"><tr><th>Pagina ufficiale</th><td><a href="${esc(r.source_page_url)}" target="_blank" rel="noopener">Consulta la pagina ufficiale</a></td></tr><tr><th>Risorsa ufficiale</th><td><a href="${esc(r.resource_url)}" target="_blank" rel="noopener">Consulta l’elenco ufficiale</a></td></tr><tr><th>Impronta del documento (SHA-256)</th><td class="mono">${esc(r.capture_sha256)}</td></tr><tr><th>Parser</th><td class="mono">${esc(r.parser_name)} ${esc(r.parser_version||'')}</td></tr><tr><th>Audit tecnico</th><td><a href="${esc(SITE.audit.repository_url)}" target="_blank" rel="noopener">Repository</a> · <a href="${esc(SITE.audit.parser_url)}" target="_blank" rel="noopener">Parser</a></td></tr></table>`)}`;
  $('#detail').classList.add('open');
  $('#detail').inert=false;
  watchClose(closeDetail);
  $('#detail-body').scrollTop=0;
  $('#detail').setAttribute('aria-hidden','false');
  detailPreviousFocus=document.activeElement;
  $('.window').inert=true;
  $('#detail-close').focus();
}
let detailPreviousFocus=null;
// On Android the back gesture closes the open panel instead of leaving the page.
let closeWatcher=null;
function watchClose(close){
  unwatchClose();
  if(!('CloseWatcher' in window))return;
  closeWatcher=new CloseWatcher();
  closeWatcher.onclose=()=>{closeWatcher=null;close()};
}
function unwatchClose(){
  const watcher=closeWatcher;
  closeWatcher=null;
  watcher?.destroy();
}
// Dragging the panel header down closes it, like any other phone panel.
function bindDetailDrag(){
  const panel=$('#detail'),handle=panel.querySelector('.detail-title');
  let start=null;
  handle.addEventListener('pointerdown',e=>{
    if(!phone.matches||e.target.closest('button'))return;
    start={y:e.clientY,at:e.timeStamp};
    handle.setPointerCapture(e.pointerId);
    panel.style.transition='none';
  });
  handle.addEventListener('pointermove',e=>{
    if(start)panel.style.transform=`translateY(${Math.max(0,e.clientY-start.y)}px)`;
  });
  const release=e=>{
    if(!start)return;
    const distance=e.clientY-start.y,speed=distance/Math.max(1,e.timeStamp-start.at);
    start=null;
    panel.style.transition='';
    panel.style.transform='';
    if(e.type==='pointerup'&&(distance>120||(distance>30&&speed>.5)))closeDetail();
  };
  handle.addEventListener('pointerup',release);
  handle.addEventListener('pointercancel',release);
}
function closeDetail(){
  if(!$('#detail').classList.contains('open'))return;
  $('#detail').classList.remove('open');
  $('#detail').style.transform='';
  unwatchClose();
  $('.window').inert=false;
  detailPreviousFocus?.focus();
  $('#detail').inert=true;
  $('#detail').setAttribute('aria-hidden','true');
  detailPreviousFocus=null;
}

function cycleDetail(event){
  if(event.key!=='Tab')return;
  const title=$('#detail-title');
  // A long title scrolls independently on narrow phones.
  title.tabIndex=title.scrollHeight>title.clientHeight?0:-1;
  const first=title.tabIndex===0?title:$('#detail-close');
  const last=$$('#detail-body a[href]').at(-1);
  if(event.target!==(event.shiftKey?first:last))return;
  event.preventDefault();
  (event.shiftKey?last:first).focus();
}

function scopeComplete(s){return Boolean(s.listed.length&&s.applicant.length)}
function authorityComplete(r){
  return r.scopes?.length?r.scopes.every(scopeComplete):Boolean(r.mapped);
}
function sourceLink(raw){
  if(raw==='https://www.utgpotenza.it/_whitelist.php')return raw;
  return prefecturePage({verified_primary_page:raw});
}
function scopeName(code){
  return ({'WL-REGIME-L190-2012':'Ordinario','WL-REGIME-ER-SISMA-2012':'Ricostruzione post-sisma'})[code]||code;
}
function officialLinks(row){
  const main=prefecturePage(row);
  const links=new Map();
  function add(url,text){
    const href=sourceLink(url);
    if(!href)return;
    if(!links.has(href))links.set(href,new Set());
    links.get(href).add(text);
  }
  if(main)add(main,'');
  for(const s of row.scopes){
    const suffix=row.scopes.length>1?' · '+scopeName(s.regime_code):'';
    for(const url of s.listed)add(url,'Iscritte'+suffix);
    for(const url of s.applicant)add(url,'Richiedenti'+suffix);
    if(s.document)add(s.document,'Allegato del controllo');
  }
  return [...links].map(([href,labels])=>{
    const text=[...labels].filter(Boolean).join(' / ')||'Pagina ufficiale';
    return `<div><a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a></div>`;
  }).join('')||'—';
}
function roleSummary(row){
  if(!row.scopes.length)return 'Dettagli non disponibili';
  return row.scopes.map(s=>{
    const label=row.scopes.length>1?`<b>${esc(scopeName(s.regime_code))}</b><br>`:'';
    const roles=[s.listed.length?'Iscritte':'Iscritte da verificare',s.applicant.length?'Richiedenti':'Richiedenti da verificare'];
    const note=s.review?`<div class="small pref-review">${esc(s.review)}</div>`:'';
    return `<div class="pref-scope">${label}${roles.join(' · ')}${s.combined?' (elenco unico)':''}${note}</div>`;
  }).join('');
}
function sourceMapCsv(directory){
  const cells=[['prefettura','codice','regione','regime','copertura_registro_territorio','pagina_ufficiale','iscritte','richiedenti','serie_congiunta','fonti_iscritte','fonti_richiedenti','controllo_fonti','allegato_osservato','sha256_allegato','da_verificare']];
  for(const row of directory){
    const availability=row.mapping_status==='published'?'in archivio':row.mapping_status!=='partial'?'senza dati':row.documentary?'documentale':'solo società';
    for(const s of row.scopes){
      const status=urls=>urls.length?'individuata':'da verificare';
      cells.push([row.jurisdiction_name,row.authority_key,row.region,s.regime_code,availability,prefecturePage(row),
        status(s.listed),status(s.applicant),s.combined?'sì':'no',s.listed.map(sourceLink).join(' | '),
        s.applicant.map(sourceLink).join(' | '),s.checked_on,sourceLink(s.document),s.sha256,s.review]);
    }
  }
  const quote=value=>{
    const clean=String(value??'').replace(/[\r\n\t]/g,' ').replace(/"/g,'""');
    return '"'+(/^\s*[=+@-]/.test(clean)?"'":'')+clean+'"';
  };
  return '\uFEFF'+cells.map(row=>row.map(quote).join(';')).join('\r\n')+'\r\n';
}
// Fixed cells encode relative geography, never counts. Names come from the public directory.
const regionCells={
  "Valle d'Aosta/Vallée d'Aoste":['VdA',1,2],Piemonte:['PIE',1,3],Liguria:['LIG',2,3],
  Lombardia:['LOM',2,2],'Trentino-Alto Adige/Südtirol':['TAA',3,1],Veneto:['VEN',3,2],
  'Friuli-Venezia Giulia':['FVG',4,1],'Emilia-Romagna':['EMR',3,3],Toscana:['TOS',3,4],
  Umbria:['UMB',4,4],Marche:['MAR',5,4],Lazio:['LAZ',4,5],Abruzzo:['ABR',5,5],
  Molise:['MOL',6,5],Campania:['CAM',5,6],Puglia:['PUG',7,6],Basilicata:['BAS',6,6],
  Calabria:['CAL',6,7],Sicilia:['SIC',5,8],Sardegna:['SAR',2,6]
};
const regionId=name=>regionCells[name]?.[0].toLowerCase();
function regionLink(name){
  const key=regionId(name);
  return key?'#prefectures/'+key:'#prefectures';
}
function regionalAccess(rows){
  const areas=new Map();
  for(const entry of rows){
    const region=sourceDirectory.get(entry.key)?.region;
    if(!region||!regionCells[region])return [];
    if(!areas.has(region))areas.set(region,{name:region,places:0,published:0,total:0,hidden:0});
    const area=areas.get(region);
    area.places++;
    if(entry.series.length)area.published++;
    area.total+=entry.total;
    area.hidden+=entry.hidden;
  }
  return [...areas.values()].sort((a,b)=>b.total-a.total||a.name.localeCompare(b.name,'it'));
}
function regionMap(areas){
  if(!areas.length)return '<p class="note">Mappa non disponibile. <a href="#prefectures">Consulta le Prefetture</a></p>';
  const labels=areas.map(a=>{
    const [code,x,y]=regionCells[a.name],available=a.total-a.hidden;
    const rate=a.total?100*available/a.total:null;
    const desc=a.name+' · '+(a.total?fmt(available)+' schede su '+fmt(a.total)+' presenze':'Quota non calcolabile');
    const shade=rate===null?'na':rate===100?'full':rate>=90?'high':'low';
    return `<a href="${regionLink(a.name)}" style="grid-area:${y}/${x}" data-share="${shade}"
      aria-label="${esc(desc)}" title="${esc(desc)}"><span>${code}</span>
      <b>${rate===null?'—':rate===100?'100%':Math.floor(rate)+'%'}</b></a>`;
  }).join('');
  return `<div class="geo-grid" role="group" aria-label="Regioni, quota di presenze con scheda individuale">${labels}</div>
    <p class="geo-key"><span data-share="low">Sotto il 90%</span><span data-share="high">90–99%</span><span data-share="full">100%</span></p>
    <p class="data-caption">Schema regionale · percentuali per difetto. Il trattino indica una quota non calcolabile.</p>`;
}
function drawOverview(minimal){
  const fmt=new Intl.NumberFormat('it-IT',{useGrouping:'always'}).format;
  const rows=accessBalance(PRESENCES,minimal,PREFECTURES.prefectures);
  const areas=regionalAccess(rows);
  const available=rows.filter(r=>r.series.length);
  const partial=available.filter(r=>r.series.some(({source})=>(source.coverage??'national')!=='national')).length;
  if(partial!==PRESENCES.partial_authorities)throw Error('coverage totals');
  const integral=available.length-partial;
  const observed=PRESENCES.series.filter(s=>s.date_basis==='observation').map(s=>s.reference_date).sort().at(-1);
  const editions=PRESENCES.series.filter(s=>s.date_basis==='source_reference').sort((a,b)=>b.reference_date.localeCompare(a.reference_date));
  const places=new Map(rows.map(r=>[r.key,r.name]));
  const recent=[...new Set(editions.map(s=>s.authority_key))].slice(0,5);
  const when=day=>day?esc(displayDate(day)):'Non disponibile';
  const measure=(label,value,url)=>`<div><dt>${label}</dt><dd><a href="${url}">${value}</a></dd></div>`;
  const table=areas.map(a=>`<tr><th scope="row"><a href="${regionLink(a.name)}">${esc(a.name)}</a></th>
    <td>${fmt(a.published)}/${fmt(a.places)}</td><td>${a.published?fmt(a.total):'—'}</td>
    <td>${a.published?fmt(a.total-a.hidden):'—'}</td></tr>`).join('');
  $('#view-overview').innerHTML=`
    <div class="overview-heading"><h1 id="overview-title">Panoramica nazionale</h1>
      <a href="#registry">Registro nazionale →</a></div>
    <form class="global-form" role="search" aria-label="Ricerca nazionale" autocomplete="off">
      <input type="search" aria-label="Impresa, codice o Prefettura" placeholder="Impresa o codice" maxlength="160" spellcheck="false">
      <button type="submit">Cerca</button></form>
    <dl class="overview-facts">
      ${measure('Presenze negli elenchi',fmt(PRESENCES.total),'#registry')}
      ${measure('Schede individuali',fmt(minimal.corporate),minimal.consultation?'#quality':'#societa')}
      ${measure('Presenze minimizzate',fmt(minimal.minimal),'#quality')}
      ${measure('Autorità con dati / censite',fmt(available.length)+' / '+fmt(rows.length),'#prefectures')}
    </dl>
    <p class="overview-note">Imprese distinte non calcolate. Una stessa impresa può comparire più volte.
      ${minimal.consultation?'Il totale comprende 413 schede consultabili <a href="#quality">per elenco</a>, escluse dalla ricerca per nome e dai file dell’indice.':''}
    </p>
    <p class="overview-note" id="overview-coverage">Copertura del registro selezionato: <strong>${fmt(integral)} integrali</strong> · <strong>${fmt(partial)} parziali</strong>.
      Non attesta la completezza o l’attualità delle fonti ufficiali. <a href="#quality">Verifiche di copertura</a></p>
    <div class="atlas"><section><h2>Consultabilità per regione</h2>
      <p>Schede individuali sul totale delle presenze pubblicate.</p>${regionMap(areas)}
      <details class="coverage"><summary>Edizioni e consultazioni</summary>
      <p>Ultima data di edizione riportata · ${when(editions[0]?.reference_date)}<br>
      Ultima osservazione per fonti prive di data · ${when(observed)}</p>
      <p>Le fonti hanno date diverse. Una consultazione non dimostra l’aggiornamento dell’elenco.
      <a href="#method">Metodo e fonti</a></p></details></section>
      <section><h2>Presenze per territorio</h2>
      ${table?`<table class="area-table"><caption>Regione dell’autorità · dati pubblicati, incluse le domande</caption>
        <thead><tr><th scope="col">Regione</th><th scope="col">Autorità<br>con dati</th><th scope="col">Presenze</th><th scope="col">Schede</th></tr></thead>
        <tbody>${table}</tbody></table>`:'<a href="#prefectures">Indice nazionale</a>'}
      </section>
      <section class="editions"><h2>Edizioni più recenti</h2><p>Per data della fonte</p>
        <ul>${recent.map(id=>`<li><a href="#registry/${esc(id)}">${esc(places.get(id))}</a>
          <time>${when(editions.find(s=>s.authority_key===id).reference_date)}</time></li>`).join('')||'<li>Data non disponibile</li>'}</ul>
        <button type="button" class="btn" id="overview-history" aria-haspopup="dialog">Confronta le edizioni storiche →</button>
        <p>Le domande sono distinte dalle iscrizioni. Per la situazione attuale consulta la <a href="#prefectures">fonte ufficiale</a>.</p>
      </section></div>`;
  $('#view-overview form').onsubmit=submitGlobal;
  $('#overview-history').onclick=()=>activate('history',{askArchive:true});
}
function submitGlobal(event){
  event.preventDefault();
  const field=event.currentTarget.querySelector('input');
  const query=field.value.trim();
  field.value='';
  $('#global-dialog').close();
  // Keep the new query in page memory only. Do not mix it with an earlier local filter.
  positionFilters=positionDefaults();
  positionFilters.query=query;
  presenceAuthority='all';
  positionRoute='registry';
  if(location.hash==='#registry')history.pushState(null,'','#registry');
  $('#national-panel')?.removeAttribute('data-ready');
  scrollMemory.delete('registry');
  activate('registry');
}

function nationalDirectory(){
  const series=new Map();
  for(const s of PRESENCES?.series||[]){
    if(!series.has(s.authority_key))series.set(s.authority_key,[]);
    series.get(s.authority_key).push(s);
  }
  return PREFECTURES.prefectures.map(entry=>{
    const info=sourceDirectory.get(entry.authority_key);
    const r={...entry,region:info?.region||'',scopes:info?.source_map||[]};
    const local=series.get(r.authority_key);
    if(!local)return {...r,mapping_status:authorityComplete(r)?'source_mapped':'discovered'};
    const documentary=local.some(s=>s.coverage==='documentary_only');
    const partial=documentary||local.some(s=>s.coverage==='corporate_only');
    const dates=local.filter(s=>s.date_basis!=='observation').map(s=>s.reference_date).sort();
    const observations=local.filter(s=>s.date_basis==='observation').map(s=>s.reference_date).sort();
    const population_labels=partial?['listed','applicant'].map(role=>{
      const n=local.reduce((sum,s)=>sum+(s.population_scope===role?s.presences:0),0);
      const label=documentary?(role==='listed'?' iscrizioni':' domande'):
        (role==='listed'?' nell’elenco iscritte':' nell’elenco richiedenti');
      return n?fmt(n)+label:'';
    }).filter(Boolean).join(' · '):'';
    return {...r,population_labels,presences:local.reduce((n,s)=>n+s.presences,0),mapping_status:partial?'partial':'published',documentary,
      last_source_update:dates.at(-1),first_reference:dates[0],
      first_observation:observations[0],last_observation:observations.at(-1),
      published_registers:partial?['Copertura parziale']:r.published_registers};
  });
}
function directoryDates(row){
  const first=row.first_reference,last=row.last_source_update;
  const dates=first&&first!==last?[first,last]:last?[last]:[];
  const edition=dates.map(d=>esc(displayDate(d))).join(' – ');
  const observed=row.last_observation?`<div class="small">${row.first_observation!==row.last_observation?
    'Consultazioni dal '+esc(displayDate(row.first_observation))+' al ':'Consultazione del '}${esc(displayDate(row.last_observation))}</div>`:'';
  return (edition+observed)||'Non disponibile';
}
function normalizePrefectureSearch(value){
  return String(value||'').normalize('NFD').replace(/\p{Diacritic}/gu,'')
    .toLocaleLowerCase('it').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
}
function prefectureRows(directory){
  if(!PREFECTURES)return [];
  const q=normalizePrefectureSearch(prefectureState.query);
  return directory.filter(r=>{
    if(prefectureState.region&&prefectureState.region!==r.region)return false;
    if(prefectureState.mapping!=='all'&&authorityComplete(r)!==(prefectureState.mapping==='mapped'))return false;
    if(prefectureState.status==='missing'){
      if(['published','partial'].includes(r.mapping_status))return false;
    }else if(prefectureState.status==='documentary'){
      if(r.mapping_status!=='partial'||!r.documentary)return false;
    }else if(prefectureState.status==='corporate'){
      if(r.mapping_status!=='partial'||r.documentary)return false;
    }else if(prefectureState.status!=='all'&&r.mapping_status!==prefectureState.status)return false;
    if(!q)return true;
    return normalizePrefectureSearch([r.jurisdiction_name,r.authority_key,r.region,...r.scopes.map(s=>scopeName(s.regime_code)),(r.publication_models||[]).join(' '),(r.published_registers||[]).join(' ')].join(' ')).includes(q);
  });
}
function prefecturePage(row){
  const stable=row.scopes?.find(s=>s.review)?.listed[0];
  return [row.verified_primary_page,stable,...(row.official_white_list_urls||[])].find(value=>{
    try{
      const url=new URL(value);
      return url.protocol==='https:'&&!url.username&&!url.password&&!url.port&&
        ['prefettura.interno.gov.it','www.regione.vda.it'].includes(url.hostname);
    }catch{return false}
  })||'';
}
function nationalCoverage(directory){
  const total=directory.length;
  const missing=directory.filter(r=>!['published','partial'].includes(r.mapping_status));
  const published=total-missing.length;
  const linked=directory.filter(prefecturePage).length;
  const complete=directory.filter(authorityComplete).length;
  const scopes=directory.flatMap(r=>r.scopes);
  const available=directory.length&&directory.every(r=>r.scopes.length);
  const percent=total?new Intl.NumberFormat('it-IT',{maximumFractionDigits:1}).format(100*published/total)+'%':'—';
  return `<div class="public-banner" id="pref-coverage">
      <div>Autorità con dati <span id="pref-ratio">${fmt(published)}/${fmt(total)} (${percent})</span></div>
      <progress aria-label="Autorità con dati pubblicati" value="${published}" max="${total||1}"></progress>
      <div>Pagina ufficiale <span id="pref-linked">${fmt(linked)}/${fmt(total)}</span></div>
      ${available?`<div>Fonti per entrambi gli elenchi <span id="pref-roles">${fmt(complete)}/${fmt(total)}</span> autorità · <span id="pref-scopes">${fmt(scopes.filter(scopeComplete).length)}/${fmt(scopes.length)}</span> registri</div>`:'<div>Dettaglio delle fonti temporaneamente non disponibile.</div>'}
    </div>`;
}
function missingAuthorities(directory){
  const missing=directory.filter(r=>!['published','partial'].includes(r.mapping_status));
  const mapped=missing.filter(authorityComplete);
  const pending=missing.filter(r=>!authorityComplete(r));
  function group(rows,key,title){
    if(!rows.length)return '';
    return `<section class="pref-gap-group" data-group="${key}"><h3>${title} · ${fmt(rows.length)}</h3><ul>${rows.map(row=>{
      const url=prefecturePage(row);
      return `<li>${url?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(row.jurisdiction_name)}</a>`:esc(row.jurisdiction_name)}</li>`;
    }).join('')}</ul></section>`;
  }
  return missing.length?`<details class="pref-gaps" id="pref-gaps">
        <summary>${fmt(missing.length)} autorità senza dati nel registro</summary>
        ${group(mapped,'mapped','Fonti individuate, dati da pubblicare')}
        ${group(pending,'pending','Elenchi da verificare')}
      </details>`:'';
}
// Generated with scripts/verify_documentary_publication.py --refresh-totals.
const BRESCIA_REGISTER_STATUS = {"authority":"brescia","basis":"edizione","day":"2026-12-15","listed":2011,"pending":996,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50800509268/job/156773142108","renewal_update_in_progress":180,"total":3187}; // selected register edition
const STATUS_TOTALS = [{"authority":"biella","basis":"edizione","day":"2026-12-21","listed":206,"pending":20,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51965307510/job/160667589610","renewal_update_in_progress":22,"total":248},{"authority":"brescia","basis":"edizione","day":"2026-12-22","listed":2048,"pending":970,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52704899044/job/163112888713","renewal_update_in_progress":156,"total":3174},{"authority":"brindisi","basis":"edizione","day":"2026-12-23","listed":328,"pending":32,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52338980422/job/161879960220","renewal_update_in_progress":90,"total":450},{"authority":"cagliari","basis":"edizione","day":"2026-12-13","listed":750,"pending":31,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50874622713/job/157030133744","renewal_update_in_progress":56,"total":837},{"authority":"como","basis":"edizione","day":"2026-12-24","listed":358,"pending":19,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51965307510/job/160667589610","renewal_update_in_progress":41,"total":418},{"authority":"lucca","basis":"edizione","day":"2026-12-15","listed":218,"pending":107,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50874622713/job/157030133744","renewal_update_in_progress":138,"total":463},{"authority":"potenza","basis":"osservazione","day":"2026-12-25","listed":276,"pending":385,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51965307510/job/160667589610","renewal_update_in_progress":407,"total":1068},{"authority":"taranto","basis":"edizione","day":"2026-12-23","listed":229,"pending":224,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51965307510/job/160667589610","renewal_update_in_progress":176,"total":629}]; // documentary counts
const DOCUMENT_COUNTS = {"rows":[{"applicant":19,"basis":"sezione","day":"2026-12-09","groups":[["Sezione I",73],["Sezione II",36],["Sezione III",57],["Sezione IV",22],["Sezione V",68],["Sezione VI",32],["Sezione VII",5],["Sezione VIII",5],["Sezione IX",10],["Sezione X",45]],"historical":false,"listed":353,"name":"Oristano","note":"La stessa impresa può comparire in più sezioni. Alcune intestazioni restano da verificare.","proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50356901244/job/155348513688"},{"applicant":29,"basis":null,"day":"2026-12-23","groups":[],"historical":false,"listed":437,"name":"Savona","note":"Totali documentali dell’edizione del 23 dicembre; nessun dettaglio per stato delle posizioni sospese.","proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52260478768/job/161613044860","source_shas":{"applicant":"8aa6a54cf13ace64ae60a4a1376b966a8e8acd7500c8a04942fba824bfe21008","listed":"9c836659bdb172982f6f53225de69fd9c356890d1a31687241753af7ed095bfc"}},{"applicant":28,"basis":"esito riportato","day":"2026-12-18","groups":[["Nulla osta",36],["Rinnovo",130],["In fase di rinnovo",68],["Nulla osta scaduto",128],["Rinnovo scaduto",76]],"historical":true,"listed":438,"name":"Savona","note":"Edizione storica del 18 dicembre; gli esiti non descrivono quella del 23 dicembre. Un identificativo resta incerto.","proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50356901244/job/155348513688"}]}; // document occurrences
function documentCounts(){
  const lines=['prefettura,data_fonte,occorrenze_elenco_iscritte,occorrenze_elenco_richiedenti,unita,nota,fonte,verifica'];
  const details=['prefettura,data_fonte,elenco,criterio,voce,occorrenze,fonte,verifica'];
  const cards=DOCUMENT_COUNTS.rows.map(row=>{
    const key=row.name.toLowerCase();
    const url='https://prefettura.interno.gov.it/it/prefetture/'+key+'/evidenza/white-list';
    const matched=PRESENCES.series.filter(s=>s.authority_key===key&&s.reference_date===row.day&&s.coverage==='documentary_only');
    const exactPair=!row.source_shas||matched.length===2&&['listed','applicant'].every(role=>
      matched.some(s=>s.population_scope===role&&s.sha256===row.source_shas[role]&&s.presences===row[role]));
    const selected=exactPair?matched:[];
    const admitted=selected.reduce((sum,s)=>sum+s.presences,0);
    lines.push([row.name,row.day,row.listed,row.applicant,'occorrenze documentali',row.note,url,row.proof].join(','));
    const breakdown=row.groups.map(([label,count])=>{
      details.push([row.name,row.day,'iscritte',row.basis,label,count,url,row.proof].join(','));
      return `<div><dt>${esc(label)}</dt><dd>${fmt(count)}</dd></div>`;
    });
    return `<article>
      <h3>${esc(row.name)} <span>${esc(displayDate(row.day))}${row.historical||!selected.length?' · storico':''}</span></h3>
      <dl><div><dt>Elenco delle iscritte</dt><dd>${fmt(row.listed)}</dd></div>
          <div><dt>Elenco delle richiedenti</dt><dd>${fmt(row.applicant)}</dd></div></dl>
      ${row.groups.length?`<h4>Elenco delle iscritte per ${esc(row.basis)}</h4>
      <dl class="document-groups">${breakdown.join('')}</dl>`:''}
      <p>${esc(row.note)}</p>
      ${selected.length?`<p class="document-admitted">${fmt(admitted)} presenze documentali nel registro</p>`:''}
      <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Fonte ufficiale di ${esc(row.name)}</a> · <a href="${esc(row.proof)}" target="_blank" rel="noopener noreferrer">Verifica dei conteggi</a>
    </article>`;
  });
  return `<details class="pref-gaps" id="document-counts">
    <summary>Oristano e Savona · righe nei documenti · CSV</summary>
    <p>Qui contiamo le righe dei documenti, incluse le ripetizioni. Il registro nazionale include solo le posizioni documentali ammesse; le schede societarie ne rappresentano una parte. I conteggi dei documenti non indicano imprese distinte, iscrizioni attive o domande pendenti. Le edizioni storiche non vanno sommate a quelle selezionate.</p>
    <div class="source-cards">${cards.join('')}</div>
    <p><a class="btn linkbtn" download="occorrenze-documentali.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(lines.join('\n')+'\n')}">Scarica i conteggi CSV</a></p>
    <p><a class="btn linkbtn" download="dettaglio-elenchi.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(details.join('\n')+'\n')}">Scarica sezioni ed esiti CSV</a></p>
  </details>`;
}

const POTENZA_HISTORY = [{"authority":"potenza","basis":"osservazione","day":"2026-12-13","listed":272,"pending":376,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/49120304516/job/151099850375","renewal_update_in_progress":410,"total":1058},{"authority":"potenza","basis":"osservazione","day":"2026-12-16","listed":271,"pending":381,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50041753211/job/154265424534","renewal_update_in_progress":411,"total":1063},{"authority":"potenza","basis":"osservazione","day":"2026-12-20","listed":271,"pending":381,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50615579148/job/156181492219","renewal_update_in_progress":411,"total":1063},{"authority":"potenza","basis":"osservazione","day":"2026-12-25","listed":276,"pending":385,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/51965307510/job/160667589610","renewal_update_in_progress":407,"total":1068}]; // observed history
function potenzaHistory(){
  const columns=[['Iscritte','listed'],['Rinnovo o aggiornamento','renewal_update_in_progress'],['Domande in attesa','pending'],['Totale','total']];
  const a=POTENZA_HISTORY[0], b=POTENZA_HISTORY.at(-1);
  const lines=['data_osservazione,iscritte,rinnovo_aggiornamento,in_attesa,totale,verifica',
    ...POTENZA_HISTORY.map(row=>[row.day,...columns.map(([,key])=>row[key]),row.proof].join(','))];
  return `<section id="potenza-history"><h3>Potenza · confronto tra rilevazioni</h3>
    <p>Le date indicano quando abbiamo osservato l’elenco. La variazione del totale è un saldo tra presenze documentali. Non indica quante imprese siano entrate o uscite.</p>
    <div class="table-scroll"><table style="width:100%;min-width:36rem"><thead><tr><th scope="col">Stato</th>
    ${POTENZA_HISTORY.map(r=>`<th scope="col"><a href="${esc(r.proof)}" target="_blank" rel="noopener noreferrer">${esc(displayDate(r.day))}</a></th>`).join('')}
    <th scope="col">Saldo tra prima e ultima</th></tr></thead><tbody>${columns.map(([label,key])=>{
      const delta=b[key]-a[key];
      return `<tr><th scope="row">${label}</th>${POTENZA_HISTORY.map(r=>`<td>${fmt(r[key])}</td>`).join('')}<td>${delta>0?'+':''}${delta}</td></tr>`;
    }).join('')}</tbody></table></div>
    <p><a class="btn linkbtn" download="potenza-osservazioni.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(lines.join('\n')+'\n')}">Scarica il confronto di Potenza</a></p></section>`;
}
const PARTIAL_SOURCE_REVIEW = [{"place":"Brindisi","role":"Iscritte","edition":"2026-12-18","checked":"2026-12-21","slots":856,"read":845,"other":11,"pending":0,"pages":0,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50869912362/job/157013758227"},{"place":"Brindisi","role":"Richiedenti","edition":"2026-12-18","checked":"2026-12-21","slots":62,"read":30,"other":32,"pending":0,"pages":0,"proof":"https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/50869912362/job/157013758227"},{"place":"Ragusa","role":"Iscritte","edition":null,"checked":"2026-12-21","slots":789,"read":657,"other":132,"pending":0,"pages":0,"files":10,"scanned":81,"proof":"https://prefettura.interno.gov.it/it/prefetture/ragusa/white-list-elenco-imprese-iscritte"},{"place":"Ragusa","role":"Richiedenti","edition":null,"checked":"2026-12-21","slots":56,"read":42,"other":14,"pending":0,"pages":0,"files":1,"scanned":10,"proof":"https://prefettura.interno.gov.it/it/prefetture/ragusa/elenco-imprese-hanno-chiesto-liscrizione-white-list"}];
function partialSourceReview(){
  const data=PARTIAL_SOURCE_REVIEW;
  const lines=['prefettura,elenco,data_edizione,verifica,unita,totale,righe_lette,righe_sospese,altre_posizioni,pagine_sospese,pdf,pagine_esaminate,prova'];
  const cards=data.map(row=>{
    const measured=row.read!==null;
    const label=measured?'righe di tabella':'posizioni nella griglia';
    lines.push([row.place,row.role,row.edition||'',row.checked,label,row.slots,row.read,row.pending,
      row.other,row.pages,row.files,row.scanned,row.proof].join(','));
    const items=measured?[['Righe documentali',row.read],['Righe sospese',row.pending],
      ['Altre posizioni',row.other],['Pagine sospese fuori griglia',row.pages]]:
      [['PDF controllati',row.files],['Pagine esaminate',row.scanned],['Posizioni nella griglia',row.slots]];
    return `<article><h3>${esc(row.place)} <span>${esc(row.role)}</span></h3>
      <div class="small">${row.edition?'Edizione del '+displayDate(row.edition):'Data di edizione non accertata'}</div>
      <dl>${items.map(([name,n])=>`<div><dt>${esc(name)}</dt><dd>${fmt(n)}</dd></div>`).join('')}</dl>
      <a href="${esc(row.proof)}" target="_blank" rel="noopener noreferrer">${row.edition?'Verifica':'Fonte consultata'} del ${displayDate(row.checked)}</a></article>`;
  });
  return `<details class="pref-gaps" id="partial-source-review">
    <summary>Brindisi e Ragusa · Righe verificate nei PDF</summary>
    <p>Questi numeri descrivono i documenti. Non indicano quante imprese sono iscritte e non modificano il registro.</p>
    <div class="source-cards">${cards.join('')}</div>
    <p>A Brindisi una stessa impresa può comparire in più settori. Le 845 righe settoriali corrispondono a 418 posizioni dopo il raggruppamento. A Ragusa le 657 righe delle dieci sezioni possono includere ripetizioni. Le 42 domande sono distinte dalle iscrizioni. La verifica del 21 dicembre non data gli elenchi.</p>
    <a class="btn linkbtn" download="verifiche-parziali.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(lines.join('\n')+'\n')}">Scarica le verifiche CSV</a>
  </details>`;
}

function sourceTotals(){
  const lines=['prefettura,data,tipo_data,iscritte,rinnovo_o_aggiornamento,domande_pendenti,osservazioni,verifica,data_elenco_iscritte,data_elenco_richiedenti'];
  const cards=STATUS_TOTALS.map(row=>{
    const name=row.authority[0].toUpperCase()+row.authority.slice(1);
    const groups=[['Iscritte',row.listed],['Rinnovo o aggiornamento',row.renewal_update_in_progress],['Domande pendenti',row.pending]];
    const when=row.dates?
      `Iscritte ${displayDate(row.dates.listed)} · Richiedenti ${displayDate(row.dates.applicant)}`:
      `${displayDate(row.day)} · ${row.basis}`;
    const common=row.basis==='edizione'?row.day:'';
    lines.push([name,row.day||'',row.basis,...groups.map(g=>g[1]),row.total,row.proof,
      row.dates?.listed||common,row.dates?.applicant||common].join(','));
    return `<article data-authority="${esc(row.authority)}">
      <h3>${esc(name)} <span>${fmt(row.total)}</span></h3>
      <div class="small">${esc(when)}</div>
      <div aria-hidden="true">${groups.map(([,n])=>`<i style="width:${100*n/row.total}%"></i>`).join('')}</div>
      <dl>${groups.map(([label,n])=>`<div><dt>${label}</dt><dd>${fmt(n)}</dd></div>`).join('')}</dl>
      <a href="${esc(row.proof)}" aria-label="Verifica dei conteggi di ${esc(name)}" target="_blank" rel="noopener noreferrer">Verifica dei conteggi</a>
    </article>`;
  });
  return `<details class="pref-gaps" id="source-totals">
    <summary>Osservazioni per stato · ${fmt(cards.length)} Prefetture · CSV</summary>
    <p>La stessa impresa può comparire più volte. A Biella le domande con esito sono conteggiate secondo lo stato riportato. A Brescia una presenza ripetuta in più settori viene contata una sola volta a parità di dati. A Como le tabelle contengono 418 osservazioni, mentre i contatori della fonte ne indicano 408. A Taranto otto righe riportano date anomale. Le date indicano l’aggiornamento delle pagine ufficiali o, per Potenza, il giorno della rilevazione.</p>
    <div class="source-cards">${cards.join('')}</div>
    ${potenzaHistory()}
    <p>Le date del registro e il perimetro dell’indice societario possono differire. Una domanda non attesta un’iscrizione.</p>
    <p><a class="btn linkbtn" download="stati-documentali.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(lines.join('\n')+'\n')}">Scarica i conteggi CSV</a></p>
  </details>`;
}

function drawPrefectures(){
  if(!PREFECTURES){$('#view-prefectures').innerHTML='<div class="note bad">Indice Prefetture non disponibile.</div>';return}
  const directory=nationalDirectory();
  const all=prefectureRows(directory);
  const regions=[...new Set(directory.map(row=>row.region).filter(regionId))].sort((a,b)=>a.localeCompare(b,'it'));
  const regionalFilter=regions.length?`<label for="pref-region">Regione</label><select id="pref-region">${option('','Tutte',prefectureState.region)}${regions.map(name=>option(name,name,prefectureState.region)).join('')}</select>`:'';
  const nFilters=Number(prefectureState.mapping!=='all')+Number(Boolean(prefectureState.region));
  const size=prefectureState.size||Math.max(1,all.length);
  const pages=Math.max(1,Math.ceil(all.length/size));
  prefectureState.page=Math.min(prefectureState.page,pages);
  const start=(prefectureState.page-1)*size;
  const shown=all.slice(start,start+size);
  const hasCheck=typeof robotDocumentaryPanel==='function'&&Boolean(DOCUMENTARY_CHECKS?.checks?.length);
  $('#rowstatus').textContent=`${fmt(all.length)} autorità nell’indice`;
  const rows=shown.map(r=>{
    const available=['published','partial'].includes(r.mapping_status);
    const companies=available?`<span class="pref-total">${fmt(r.presences)} presenze</span>`:'';
    const action=available?`<a class="pref-open" href="#registry/${esc(r.authority_key)}">Apri registro ›</a>`:'';
    const availability=r.mapping_status==='partial'?'<span class="badge warn">'+(r.documentary?'Evidenza documentale':'Parziale · solo società')+'</span>':mapBadge(r.mapping_status);
    return `<tr${authorityComplete(r)?'':' class="incomplete"'}><td data-label="Prefettura">${rowToggle(r.jurisdiction_name)}<b>${esc(r.jurisdiction_name)}</b><span class="small">${esc(r.region)}</span>${companies}<div class="pref-actions">${action}${hasCheck&&r.authority_key==='taranto'?'<div class="small"><a id="taranto-verifica" href="#taranto">Verifica documentale</a></div>':''}</div></td><td data-label="Disponibilità">${availability}${r.mapping_status==='partial'?`<div class="small">${esc(r.population_labels)}</div>`: ''}</td><td data-label="Fonti censite">${roleSummary(r)}</td><td data-label="Date delle fonti">${directoryDates(r)}</td><td data-label="Controllo fonti">${esc(displayDate(r.scopes.map(s=>s.checked_on).sort().at(-1)||r.last_project_check,'Non registrato'))}</td><td data-label="Consultazione"><span class="desk-total">${available?fmt(r.presences):'—'}</span><div class="pref-official">${officialLinks(r)}</div></td></tr>`;
  }).join('');
  const counts=directory.reduce((a,r)=>(a[r.mapping_status]=(a[r.mapping_status]||0)+1,a),{});
  const documentary=directory.filter(r=>r.mapping_status==='partial'&&r.documentary).length;
  const corporate=(counts.partial||0)-documentary;
  const missing=directory.length-(counts.published||0)-(counts.partial||0);
  const coverageFilters=[['all','Tutte',directory.length],['published','Archivio',counts.published||0],['corporate','Solo società',corporate],['documentary','Documentale',documentary]];
  if(missing)coverageFilters.push(['missing','Senza dati',missing]);
  const coverageButtons=coverageFilters.map(([k,label,n])=>`<button class="pref-quick-filter" data-pref-filter="${k}" aria-pressed="${prefectureState.status===k}"><strong>${fmt(n)}</strong><span>${label}</span></button>`).join('');
  const mapped=directory.filter(authorityComplete).length;
  const options=[['all','Tutte'],['mapped',`Iscritte e richiedenti (${mapped})`],['unmapped',`Da verificare (${directory.length-mapped})`]];
  patch($('#view-prefectures'),'<h1>Prefetture</h1>'+missingAuthorities(directory)+
    section('Disponibilità dei dati',`<div class="pref-filters"><input id="pref-q" type="search" aria-label="Cerca per nome o regione" value="${esc(prefectureState.query)}" placeholder="Nome o regione">
      <details class="pref-settings"><summary>Filtri${nFilters?' ('+nFilters+')':''}</summary><div>${regionalFilter}<label for="pref-status">Fonti</label><select id="pref-status">${options.map(([k,label])=>option(k,label,prefectureState.mapping)).join('')}</select>
      <label for="pref-size">Righe</label><select id="pref-size">${[[0,'Tutte'],[25,'25'],[50,'50']].map(([n,label])=>option(String(n),label,String(prefectureState.size))).join('')}</select>
      </div></details><button class="btn" id="pref-reset" title="Azzera filtri" aria-label="Azzera filtri">Azzera</button>
      ${all.length&&directory.every(r=>r.scopes.length)?`<a class="btn linkbtn" download="mappatura-fonti.csv" id="pref-mapping-csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(sourceMapCsv(all))}" aria-label="CSV fonti (${fmt(all.length)})" title="Scarica CSV fonti (${fmt(all.length)})">CSV</a>`:''}</div><div class="pref-quick-filters" role="group" aria-label="Filtra per copertura">${coverageButtons}</div>`)+
    section('Risultati',`<div class="pref-visible-count${all.length===directory.length&&pages===1?' complete':''}" role="status">${prefectureState.region?esc(prefectureState.region)+' · ':''}${pages>1?`${fmt(start+1)}–${fmt(start+shown.length)} di ${fmt(all.length)}`:all.length===1?'1 Prefettura':all.length?`${fmt(all.length)} Prefetture`:'Nessuna Prefettura'}</div>
      ${pagination('pref-',prefectureState,pages,'top')}<div class="gridwrap prefecture-wrap"><table class="grid prefecture-grid fold"><thead><tr><th scope="col">Prefettura / territorio</th><th scope="col">Disponibilità</th><th scope="col">Fonti censite</th><th scope="col">Date delle fonti</th><th scope="col">Controllo fonti</th><th scope="col">Presenze</th></tr></thead><tbody>${rows||'<tr><td colspan="6">Nessuna Prefettura corrisponde ai filtri selezionati.</td></tr>'}</tbody></table></div>${pagination('pref-',prefectureState,pages,'bottom')}`,'prefecture-results')+
    section('Fonti e note',`<div class="pref-downloads"><a class="btn linkbtn" href="data/prefectures.csv" download>CSV storico</a> <a class="btn linkbtn" href="data/prefectures.json" download>JSON storico</a> <a class="btn linkbtn" href="data/presenze.csv" download>Registro attuale</a></div>`+nationalCoverage(directory)+`<details class="coverage"><summary>Come leggere fonti e date</summary>
      <p>Una fonte individuata può non avere ancora dati nell’archivio. Se manca la fonte delle domande, il loro numero resta ignoto.</p>
      <p>Le date indicano l’edizione dell’elenco o, se manca, il giorno in cui lo abbiamo osservato. Il controllo fonti è l’ultima verifica delle pagine ufficiali. Nessuna data certifica lo stato attuale di un’impresa.</p></details>`)+sourceTotals()+partialSourceReview()+documentCounts());
  if(!phone.matches)$('.pref-settings').open=true;
  const regionSelect=$('#pref-region');
  if(regionSelect)regionSelect.onchange=()=>{
    prefectureState.region=regionSelect.value;
    prefectureState.page=1;
    history.pushState(null,'',regionLink(regionSelect.value));
    redrawFilter(drawPrefectures,regionSelect);
  };
  $('#pref-size').onchange=e=>{prefectureState.size=Number(e.target.value);prefectureState.page=1;redrawFilter(drawPrefectures,e.target)};
  $('#pref-reset').onclick=()=>{
    if(prefectureState.region)history.pushState(null,'','#prefectures');
    Object.assign(prefectureState,{region:'',query:'',status:'all',mapping:'all',page:1,size:0});drawPrefectures();$('#pref-q').focus({preventScroll:true})};
  $('#view-prefectures').querySelectorAll('[data-pref-filter]').forEach(button=>button.onclick=()=>{
    const value=button.dataset.prefFilter;
    prefectureState.status=value;prefectureState.page=1;drawPrefectures();
    $('#view-prefectures').querySelector(`[data-pref-filter="${value}"]`)?.focus({preventScroll:true});
  });
  $('#pref-q').oninput=e=>{prefectureState.query=e.target.value;prefectureState.page=1;redrawSearch('#pref-q',drawPrefectures,e.target)};
  $('#pref-status').onchange=e=>{prefectureState.mapping=e.target.value;prefectureState.page=1;redrawFilter(drawPrefectures,e.target)};
  bindPagination($('#view-prefectures'),prefectureState,drawPrefectures,'prefecture-results');
}
function publishedEditions(){
  const editions=new Map();
  REGISTRY.records.forEach(r=>{const key=JSON.stringify([r.source_key,r.reference_date,r.capture_sha256]);if(!editions.has(key))editions.set(key,r)});
  return [...editions.values()].sort((a,b)=>b.reference_date.localeCompare(a.reference_date)||a.authority_name.localeCompare(b.authority_name,'it'));
}
function editionTable(){
  return `<div class="gridwrap"><table class="grid"><thead><tr><th>Prefettura</th><th>Registro</th><th>Data dell’elenco</th><th>Contenuto</th><th>Fonte</th></tr></thead><tbody>${publishedEditions().map(r=>`<tr><td>${esc(r.authority_name)}</td><td>${esc(r.register_name)}</td><td>${esc(displayDate(r.reference_date))}</td><td>${esc(({listed:'Imprese iscritte',applicant:'Domande di iscrizione',listed_and_applicant:'Iscrizioni e domande',operational_mixed:'Iscrizioni, domande e altri esiti'})[r.population_scope]||'Elenco')}</td><td><a href="${esc(r.resource_url)}" target="_blank" rel="noopener">Consulta l’elenco ufficiale</a></td></tr>`).join('')}</tbody></table></div>`;
}
function historyController(){
  if(!HISTORY_UI&&HISTORY)HISTORY_UI=WhiteListHistory.createController({
    history:HISTORY,registry:REGISTRY,site:SITE,
    historyRoot:'#view-history',onRecord:openDetail,onHistory:()=>activate('history')
  });
  return HISTORY_UI;
}
function renderHistory(D){
  const controller=historyController();
  if(controller)controller.renderHistory();
  else $('#view-history').innerHTML='<div class="note bad">Storico non disponibile. Il registro e le statistiche correnti restano consultabili.</div>';
}
// The access ledger is small. Never load the company index, archival rows
// or full robot history just to open the quality view.
function accessBalance(national, minimal, directory){
  const valid=n=>Number.isSafeInteger(n)&&n>=0;
  const rows=new Map(), seen=new Set();
  const consultations=consultationCounts(national,minimal);
  for(const item of directory){
    const key=item.authority_key;
    if(!/^[a-z0-9-]+$/.test(key)||rows.has(key))throw Error('directory');
    rows.set(key,{key,name:item.jurisdiction_name,total:0,hidden:0,series:[]});
  }
  if(national.schema_version!==1||minimal.schema_version!==1||!valid(national.total)||
    !valid(minimal.corporate)||!valid(minimal.minimal))throw Error('contract');
  for(const s of national.series){
    const key=s.source_key, row=rows.get(s.authority_key);
    if(!row||seen.has(key)||!Object.hasOwn(minimal.series,key))throw Error('series');
    seen.add(key);
    const group=minimal.series[key], cells=Object.values(group.cells);
    if(s.reference_date!==group.date||!valid(s.presences)||!cells.every(n=>valid(n)&&n>0))throw Error('date');
    const hidden=cells.reduce((a,b)=>a+b,0);
    if(hidden>s.presences||!['source_reference','observation'].includes(s.date_basis))throw Error('balance');
    row.total+=s.presences;
    row.hidden+=hidden;
    row.series.push({source:s,hidden,consultation:consultations.get(key)});
  }
  const all=[...rows.values()], sum=k=>all.reduce((a,r)=>a+r[k],0);
  if(seen.size!==Object.keys(minimal.series).length||sum('hidden')!==minimal.minimal||
      sum('total')!==national.total||minimal.corporate+minimal.minimal!==national.total||
      all.filter(r=>r.series.length).length!==national.authorities)throw Error('totals');
  return all.sort((a,b)=>Number(!a.hidden)-Number(!b.hidden)||a.hidden-b.hidden||a.name.localeCompare(b.name,'it'));
}

async function qualityEvidence(rows){
  const read=async file=>{
    const response=await fetch(ROBOT_REPORT.replace(/state\.json$/,file),{cache:'no-store',signal:AbortSignal.timeout(8000)});
    if(!response.ok)throw Error('offline');
    return response.text();
  };
  const [stamp,raw]=await Promise.all([read('qualita-stato.txt'),read('qualita.json')]);
  const data=JSON.parse(raw);
  if(data.schema_version!==1||!/^\d+-\d+$/.test(data.run)||stamp.trim()!=='Verificato nel ciclo '+data.run||
     !Number.isFinite(Date.parse(data.checked_at))||data.authorities.length!==rows.length)throw Error('unverified');
  const audit=new Map(data.authorities.map(a=>[a.authority,a]));
  for(const row of rows){
    const a=audit.get(row.key);
    if(!a||a.series.length!==row.series.length||a.presences!==row.total||a.minimal!==row.hidden||
       !['parziale','assente','non verificabile','integrale'].includes(a.coverage))throw Error('coverage');
    for(const {source:s,hidden} of row.series){
      const match=a.series.find(d=>d.source===s.source_key);
      if(!match||match.sha256!==s.sha256||match.presences!==s.presences||match.minimal!==hidden||
         match.role!==s.population_scope||s.reference_date!==(s.date_basis==='observation'?match.observation:match.edition))
        throw Error('different release');
    }
  }
  return {audit,data};
}

function evidenceSummary(a){
  if(!a)return '';
  return `<p><b>Copertura ${esc(a.coverage)}</b> · ${esc(a.missing_names)} schede senza denominazione · ${esc(a.history_editions)} edizioni storiche</p>
    <p>Controllo del ${esc(robotDate(a.checked_at))} · ${esc(a.pending)} URL in attesa · ${esc(a.errors)} errori</p>`;
}

function captureSummary(d){
  if(!d)return '';
  const t=d.timing;
  if(d.original!=='capture')return d.original==='unmatched'?' · Impronta non abbinata':' · Impronta composita o derivata';
  return `<br>Prima acquisizione riscontrata il ${esc(robotDate(t.first_capture))}`+
    (Number.isFinite(t.hours)?` · ${esc(t.hours.toFixed(1).replace('.',','))} ore dal rilevamento del link`:'');
}

// These are published aggregate measurements for one immutable selection.
// No request for an original, an individual record or a private report.
async function fiscalCoverage(national){
  if(!globalThis.crypto?.subtle||national.total!==85088)return '';
  const bytes=new TextEncoder().encode(JSON.stringify(national));
  const digest=await crypto.subtle.digest('SHA-256',bytes).catch(()=>null);
  if(!digest||Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('')!==
    '3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09')return '';
  return `<details id="q-fiscal">
    <summary>Codici fiscali e partite IVA · ${fmt(82620)} presenze con almeno un codice formalmente valido</summary>
    <p>Misura nazionale del 31 dicembre 2026 su ${fmt(national.total)} presenze. Il controllo riguarda il formato e la cifra o lettera di controllo. L’attribuzione del codice all’impresa richiede una verifica distinta.</p>
    <div class="q-facts">
      <div>Con codice fiscale valido<b>${fmt(7478)}</b></div>
      <div>Con partita IVA valida<b>${fmt(2039)}</b></div>
      <div>Con numero valido di tipo incerto<b>${fmt(76094)}</b></div>
      <div>Con entrambi i tipi validi<b>${fmt(270)}</b></div>
    </div>
    <p>Le categorie si sovrappongono. Un numero di undici cifre può essere un codice fiscale o una partita IVA. Le presenze possono riferirsi alla stessa impresa.</p>
    <p><b>Partite IVA con il riscontro di Rieti · ${fmt(2250)} presenze</b><br>
      La misura nazionale di base comprende ${fmt(2039)} presenze con partita IVA valida e nessuna di queste è di Rieti.
      La verifica separata delle colonne di Rieti ne identifica altre 211. Alcune domande avevano già un codice valido.
      Il totale delle presenze con almeno un codice valido resta riferito alla misura di base.</p>
    <p>${fmt(82749)} presenze hanno identificativi strutturati. A Ragusa sono stati strutturati altri 9 campi con due codici già validi. Restano 259 presenze con almeno un codice valido da strutturare nel campo originale. La struttura del campo è indipendente dalla validità del codice. Ci sono inoltre ${fmt(1852)} campi senza codice riconoscibile e 209 presenze senza campo fiscale.</p>
    <p><a href="https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52937396997/job/163894838688" rel="noopener noreferrer" target="_blank">Riscontro nazionale su 188 serie</a></p>
  </details>`;
}

function sourceBalance(key){
  if(key==='rieti')return `<p class="q-source-balance"><b>Domande e campi fiscali</b><br>
    Nelle 277 domande osservate il 21 dicembre 2026, 211 hanno una partita IVA formalmente valida e 67 un codice fiscale formalmente valido.
    Le due colonne sono state verificate separatamente. Una domanda può figurare in entrambi i conteggi e non attesta un’iscrizione.
    <a href="https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52489916426/job/162385195371" rel="noopener noreferrer" target="_blank">Riscontro delle colonne di Rieti</a></p>`;
  if(key==='ragusa')return `<p class="q-source-balance"><b>Campi fiscali</b><br>
    Tutte le 251 presenze hanno identificativi strutturati. Per 9 campi sono stati conservati entrambi i codici validi senza assegnare un tipo al numero di undici cifre.</p>`;
  if(key==='monza-e-della-brianza')return `<p class="q-source-balance"><b>Confronto fra edizioni</b><br>
    Le schede riguardano il PDF del 27 ottobre osservato il 26 dicembre 2026. Le sette celle di ogni riga sono state riscontrate anche nel PDF del 29 dicembre.
    La colonna dei numeri è senza intestazione in entrambi i documenti. Il numero serve solo per verificare la concordanza e rilevare possibili duplicati.</p>`;
  if(key==='vibo-valentia')return `<p class="q-source-balance"><b>Campi fiscali</b><br>
    Su 334 presenze, 331 hanno un identificativo strutturato e formalmente valido.
    Il totale comprende sia le domande sia le iscrizioni. I 13 campi recuperati erano già conteggiati tra i codici validi.</p>`;
  if(key==='terni')return `<p class="q-source-balance"><b>Come si contano le iscrizioni</b><br>
    Le 716 righe selezionate nelle dieci sezioni del 18 dicembre 2026 corrispondono a 383 presenze osservate il 21 dicembre.
    Una presenza può comparire in più sezioni. Le pratiche in istruttoria senza data di iscrizione sono escluse.</p>
    <p>358 presenze hanno almeno un codice formalmente valido e 311 hanno il campo strutturato.
    Restano sospesi 12 gruppi con valori discordanti e 4 con formule. La validità formale del codice da sola non consente di pubblicare una scheda.</p>
    <p><a href="https://prefettura.interno.gov.it/it/prefetture/terni/evidenza/white-list" rel="noreferrer">White List della Prefettura di Terni</a> · La pagina può riportare un elenco successivo.
    <a href="https://github.com/colazeta/italian-anti-mafia-whitelist/blob/88053046b59f10b8067da6cabdea49eaba046ce0/docs/sources/terni-directory-2026-12-26.md" rel="noreferrer">Metodo e originali di dicembre</a></p>`;
  return '';
}

function coverageCSV(rows){
  const header='autorita,serie,ruolo,base_data,data,presenze,schede,schede_indice,schede_per_elenco,minimizzate,base_impronta,sha256';
  const lines=[header];
  for(const row of rows)for(const {source:s,hidden,consultation=0} of row.series){
    const cards=s.presences-hidden;
    const values=[row.key,s.source_key,s.population_scope,s.date_basis,s.reference_date,s.presences,
      cards,cards-consultation,consultation,hidden,s.digest_basis||'',s.sha256||''];
    if(cards<consultation||!values.every(v=>/^(?:[a-z0-9][a-z0-9._-]*)?$/.test(String(v))))return '';
    lines.push(values.join(','));
  }
  return lines.length>1?lines.join('\r\n')+'\r\n':'';
}

async function showAccessBalance(host){
  if(host.dataset.started)return;
  host.dataset.started='1';
  const base='https://github.com/colazeta/italian-anti-mafia-whitelist/blob/robot-state/';
  try{
    const minimal=await loadData('minime');
    const rows=accessBalance(PRESENCES,minimal,PREFECTURES.prefectures);
    if(!host.isConnected)return;
    const total=PRESENCES.total, cards=minimal.corporate;
    const rate=total?pct(100*cards/total):'—';
    const residual=rows.filter(r=>r.hidden).length;
    const fiscal=await fiscalCoverage(PRESENCES);
    if(!host.isConnected)return;
    host.innerHTML=`<div class="q-facts">
      <div>Presenze<b>${fmt(total)}</b></div>
      <div>Schede consultabili<b>${fmt(cards)}</b></div>
      <div>Minimizzate<b>${fmt(minimal.minimal)}</b></div>
      <div>Consultabilità<b>${rate}</b></div></div>
      <p>${rows.filter(r=>r.total>r.hidden).length} autorità su ${rows.length} hanno schede individuali. In ${residual} restano posizioni minimizzate.</p>
      ${minimal.consultation?'<p>413 schede si consultano per elenco. Le denominazioni restano fuori dalla ricerca nazionale e dai file dell’indice.</p>':''}
      ${fiscal}
      <div class="toolbar q-find"><label for="q-place">Autorità</label>
      <input type="search" id="q-place" autocomplete="off" placeholder="Cerca per nome">
      <label for="q-access">Schede individuali</label>
      <select id="q-access"><option value="all">Tutte le autorità</option><option value="none">Nessuna scheda</option><option value="some">Solo parte delle presenze</option><option value="full">Tutte le presenze</option></select>
      <label><input id="q-residual" type="checkbox"> Solo con posizioni minimizzate</label>
      ${minimal.consultation?'<label><input id="q-consultation" type="checkbox"> Solo con schede per elenco</label>':''}</div>
      <div class="q-links"><p id="q-status" role="status"></p>
        <a class="btn linkbtn" id="q-export" download="copertura-serie.csv" hidden>Scarica copertura per serie (CSV)</a></div>
      <div class="q-list">
      <div class="q-head" aria-hidden="true"><b>Autorità</b><span>Presenze</span><span>Schede</span><span>Minime</span></div>
      <div id="q-results"></div></div>
      <p>Le schede misurano la consultabilità delle presenze pubblicate. La copertura delle fonti richiede anche il confronto con gli originali e la verifica di eventuali elenchi successivi.</p>
      <p class="q-links"><a href="#robots">Monitoraggio delle fonti</a>
      <button id="q-verify" type="button">Verifica controlli e originali</button></p>
      <p role="status" id="q-evidence"></p>`;
    let evidence=new Map();
    const access=host.querySelector('#q-access'),download=host.querySelector('#q-export');
    const q=host.querySelector('#q-place'), only=host.querySelector('#q-residual'), pages=host.querySelector('#q-consultation');
    const role={listed:'Iscritte',applicant:'Domande',listed_and_applicant:'Congiunto',operational_mixed:'Misto'};
    const draw=()=>{
      const query=normalizePrefectureSearch(q.value);
      const subset=rows.filter(r=>(access.value==='all'||(r.total>0&&access.value===(r.total===r.hidden?'none':r.hidden?'some':'full')))&&
        (!only.checked||r.hidden)&&(!pages?.checked||r.series.some(s=>s.consultation))&&
        normalizePrefectureSearch(r.name+' '+r.key.replaceAll('-',' ')).includes(query));
      const presences=subset.reduce((n,r)=>n+r.total,0), hidden=subset.reduce((n,r)=>n+r.hidden,0);
      host.querySelector('#q-status').textContent=subset.length?`${subset.length} autorità · ${fmt(presences)} presenze · ${fmt(presences-hidden)} schede · ${fmt(hidden)} presenze minimizzate`:'Nessuna autorità corrisponde ai filtri.';
      const csv=coverageCSV(subset);
      download.hidden=!csv;
      if(csv)download.href='data:text/csv;charset=utf-8,'+encodeURIComponent(csv);
      else download.removeAttribute('href');
      host.querySelector('#q-results').innerHTML=subset.map(r=>`<details class="q-detail" data-place="${esc(r.key)}" ${pages?.checked?'open':''}>
        <summary><b>${esc(r.name)}</b><span><i>Presenze </i>${r.series.length?fmt(r.total):'—'}</span>
        <span><i>Schede </i>${r.series.length?fmt(r.total-r.hidden):'—'}</span>
        <span><i>Minime </i>${r.series.length?fmt(r.hidden):'—'}</span></summary>
        <div>${evidenceSummary(evidence.get(r.key))}${r.series.map(({source:s,hidden,consultation})=>`<p><b>${esc(role[s.population_scope]||'Elenco')} · ${esc(s.register_key)}</b><br>
          ${s.date_basis==='observation'?'Osservazione':'Riferimento della fonte'} del ${esc(displayDate(s.reference_date))} ·
          ${fmt(s.presences-hidden)} schede su ${fmt(s.presences)} presenze${consultationLink(s,consultation)}${captureSummary(evidence.get(r.key)?.series.find(d=>d.source===s.source_key))}${s.source_key==='la-spezia-observed-20261226' && s.population_scope==='applicant' ? '<br><a href="https://prefettura.interno.gov.it/it/prefetture/spezia/elenco-ditte-hanno-richiesto-iscrizione-alla-white-list" rel="noreferrer">Consulta le domande sul sito della Prefettura</a> · L’elenco può essere più recente.' : ''}</p>`).join('')}
        ${fiscal?sourceBalance(r.key):''}
        ${r.series.length?`<a href="#registry/${esc(r.key)}">Apri il registro di ${esc(r.name)}</a>`:'Nessuna serie pubblicata'}</div></details>`).join('');
    };
    const verify=host.querySelector('#q-verify'),note=host.querySelector('#q-evidence');
    verify.addEventListener('click',async()=>{
      verify.disabled=true;
      note.textContent='Verifica della corrispondenza con gli elenchi pubblicati…';
      try{
        const {audit,data}=await qualityEvidence(rows);
        const t=data.totals;
        const open=[...host.querySelectorAll('details[open]')].map(d=>d.dataset.place);
        evidence=audit;
        draw();
        for(const d of host.querySelectorAll('details'))d.open=open.includes(d.dataset.place);
        note.innerHTML=`Confronto del ${esc(robotDate(data.checked_at))} · ${esc(t.complete_checks)} controlli completi su ${rows.length}.
          ${esc(t.capture)} serie su ${esc(t.series)} abbinate per impronta. ${esc(t.missing_names)} schede senza denominazione.
          Acquisizione entro 24 ore dal rilevamento del link in ${esc(t.within_24h)} dei ${esc(t.links_timed)} casi misurabili.
          Ritardo di pubblicazione non misurabile. Apri un’autorità per i dettagli.
          <a href="${base}qualita.md" target="_blank" rel="noopener">Rapporto</a> ·
          <a href="${base}indicatori.csv" target="_blank" rel="noopener">Serie storica</a>`;
        verify.hidden=true;
      }catch{
        note.textContent='Confronto indisponibile o relativo a un’altra versione. I conteggi del registro restano consultabili.';
        verify.disabled=false;
      }
    });
    q.addEventListener('input',draw);
    access.addEventListener('change',draw);
    only.addEventListener('change',draw);
    pages?.addEventListener('change',draw);
    draw();
  }catch{
    loadingData.delete('minime');
    host.innerHTML='<p role="alert">Il saldo delle schede non è verificabile. Ricarica la pagina per riprovare.</p>';
  }
}


function qualityContent(D){
  return section('CONTROLLI E LIMITI',`<p>I controlli verificano che i documenti corrispondano alle copie approvate, che le righe siano lette senza omissioni note e che i dati pubblici rispettino i campi autorizzati.</p><p>La stessa impresa può essere presente in più elenchi. Il numero delle presenze non misura il numero di imprese distinte. Una scadenza riportata o l’assenza da una successiva edizione non dimostrano da sole la perdita dell’iscrizione.</p><p>Le verifiche sulla posizione geografica degli indirizzi sono separate. I risultati del caso Cosenza non dimostrano la qualità dell’intero archivio.</p>`)+section('DOCUMENTAZIONE TECNICA',`<ul><li><a href="${esc(D.audit.validation_url)}" target="_blank" rel="noopener">Verifiche sugli indirizzi di Cosenza: campioni, risultati e limiti</a></li><li><a href="${esc(D.audit.architecture_url)}" target="_blank" rel="noopener">Modello dei dati e conservazione delle fonti</a></li><li><a href="${esc(D.audit.repository_url)}" target="_blank" rel="noopener">Codice e cronologia delle modifiche</a></li></ul>`);
}
function renderMethod(D){
  const directory=new Map(PREFECTURES.prefectures.map(row=>[row.authority_key,row]));
  const sources=new Map();
  const regimes={'post-sisma':'post-sisma',provincial:'provinciale',reconstruction:'ricostruzione'};
  const roles={applicant:'richiedenti',listed:'iscritte',listed_and_applicant:'elenco congiunto',operational_mixed:'elenco misto'};
  for(const s of PRESENCES.series){
    const url=prefecturePage({verified_primary_page:s.source_url})||prefecturePage(directory.get(s.authority_key)||{});
    if(!url)continue;
    if(!sources.has(url))sources.set(url,{name:s.authority_name,labels:new Set()});
    const register=regimes[s.register_key.slice(s.authority_key.length+1)];
    const role=roles[s.population_scope]||'elenco';
    sources.get(url).labels.add(register?role+' ('+register+')':role);
  }
  const links=[...sources].sort((a,b)=>a[1].name.localeCompare(b[1].name,'it'))
    .map(([url,s])=>`<li><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)} — ${esc([...s.labels].join(' e '))}</a></li>`).join('');
  $('#view-method').innerHTML=`<h1 class="section-title">Metodo e fonti</h1>
    <p class="intro">${esc(D.meta.disclaimer)}</p>
    <details class="coverage"><summary>Come leggere il registro</summary>
      <p>Le presenze si contano per elenco. Nei gruppi documentali che riuniscono più settori, la stessa iscrizione conta una volta. Un’impresa può comparire in elenchi diversi. La vista compatta raggruppa le schede minimizzate con gli stessi dati.</p>
      <p>Una domanda in istruttoria non attesta un’iscrizione. Lo stato si riferisce alla fonte consultata. Un campo vuoto indica un dato non disponibile.</p>
      <p>Le date complete seguono il formato giorno/mese/anno. I file scaricabili conservano i valori della fonte. Per i dati storici apri la scheda nell’<a href="#archive">archivio nominativo (113 MB)</a>.</p>
    </details>
    <details class="coverage" id="method-quality"><summary>Qualità dei dati</summary>
      <p>Conserviamo il riferimento al documento e la data, verifichiamo la trascrizione e pubblichiamo i campi autorizzati. Riuniamo attività ripetute solo se gli altri dati coincidono secondo le regole della fonte.</p>
      <div id="q-balance">Verifica delle presenze in corso…</div>
      ${qualityContent(D)}
    </details>`+
    section('Fonti ufficiali',`<div class="toolbar source-search"><label for="method-query">Cerca fonte</label>
      <input id="method-query" type="search" placeholder="Prefettura, elenco o registro" autocomplete="off">
      <span role="status" id="method-count"></span>
      <a href="${esc(PREFECTURES.meta.national_index_url)}" target="_blank" rel="noopener">Indice del Ministero dell’Interno</a>
      <a href="#prefectures">Copertura per Prefettura</a><a href="#quality">Qualità del registro</a></div>
      <ul id="method-sources">${links}</ul>`);
  const quality=$('#method-quality');
  quality.addEventListener('toggle',()=>{
    if(quality.open)showAccessBalance(quality.querySelector('#q-balance'));
  });
  const query=$('#method-query');
  const items=$$('#method-sources li').map(el=>[el,normalizePrefectureSearch(el.textContent)]);
  // The official source directory remains usable without the access ledger.
  loadData('minime').then(minimal=>{
    if(!minimal.consultation||!query.isConnected)return;
    const rows=accessBalance(PRESENCES,minimal,PREFECTURES.prefectures);
    const links=new Map(items.map(([li])=>[li.querySelector('a').getAttribute('href'),li]));
    for(const row of rows)for(const {source,consultation} of row.series){
      if(consultation)links.get(source.source_url)?.insertAdjacentHTML('beforeend',consultationLink(source,consultation));
    }
  }).catch(()=>{});
  function filterSources(){
    const term=normalizePrefectureSearch(query.value);
    let count=0;
    for(const [el,label] of items){
      el.hidden=!label.includes(term);
      if(!el.hidden)count++;
    }
    $('#method-count').textContent=count?`${fmt(count)} di ${fmt(items.length)}`:'Nessuna fonte trovata';
  }
  query.addEventListener('input',filterSources);
  filterSources();
}

// Ask the server every time, but reuse the copy when it answers "unchanged".
// The historical archive names individuals: it is never kept on the device.
async function fetchJson(path){
  const response=await fetch(path,{cache:path.endsWith('/registry.json')?'no-store':'no-cache'});
  if(!response.ok)throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}
function closeMore(){
  const button=$('#more-toggle');
  if(button.getAttribute('aria-expanded')!=='true')return;
  if($('#more-tabs').contains(document.activeElement))button.focus({preventScroll:true});
  button.setAttribute('aria-expanded','false');
  unwatchClose();
}
const phone=matchMedia('(max-width: 760px)');
function bindNavigation(){
  const button=$('#more-toggle');
  const bar=$('.menubar');
  button.addEventListener('click',()=>{
    if(button.getAttribute('aria-expanded')==='true')return closeMore();
    button.setAttribute('aria-expanded','true');
    watchClose(closeMore);
    $('#more-tabs .tab').focus({preventScroll:true});
  });
  for(const event of ['click','focusin']){
    document.addEventListener(event,e=>{if(!bar.contains(e.target))closeMore()});
  }
  phone.addEventListener('change',()=>{
    closeMore();
    const settings=$('.pref-settings');
    if(settings)settings.open=!phone.matches;
  });
  $$('.tab').forEach(tab=>tab.addEventListener('click',()=>{
    // Keep an in-progress register search in memory while consulting other sections.
    let route=tab.dataset.view;
    if(route==='prefectures'&&prefectureState.region)route=regionLink(prefectureState.region).slice(1);
    if(route==='registry'&&positionRoute.startsWith('registry'))route=positionRoute;
    if(location.hash==='#'+route&&tab.classList.contains('active')){
      routeIntent++;
      closeMore();
      window.scrollTo({top:0,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
      $('#main-content').focus({preventScroll:true});
      return;
    }
    activate(route);
  }));
}
// On phones the whole row opens the other fields. Links and buttons keep their job.
function bindRows(){
  $('.content').addEventListener('click',e=>{
    const row=e.target.closest('.fold tbody tr');
    const toggle=row?.querySelector('.row-toggle');
    if(!toggle||(!phone.matches&&!row.closest('.prefecture-grid'))||e.target.closest('a,.btn'))return;
    const open=row.classList.toggle('open');
    toggle.setAttribute('aria-expanded',String(open));
  });
}
function bindInstall(){
  const button=$('#install-app'),label=button.querySelector('span');
  let prompt=null;
  window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();prompt=e;button.hidden=false});
  window.addEventListener('appinstalled',()=>{button.hidden=true});
  // Safari has no install prompt: name the two steps instead.
  if(navigator.standalone===false)button.hidden=false;
  button.addEventListener('click',async()=>{
    if(!prompt){label.textContent='Tocca Condividi, poi «Aggiungi alla schermata Home»';return}
    closeMore();
    await prompt.prompt();
    prompt=null;
    button.hidden=true;
  });
}
async function main(){
  history.scrollRestoration='manual';
  let frame=0;
  window.addEventListener('scroll',()=>{frame||=requestAnimationFrame(()=>{frame=0;updateBar()})},{passive:true});
  if(!tableSizes){
    window.addEventListener('resize',enhanceTables);
    document.addEventListener('toggle',enhanceTables,true);
  }
  new MutationObserver(()=>enhanceTables()).observe($('.content'),{childList:true,subtree:true});
  bindNavigation();
  const globalDialog=$('#global-dialog');
  const homeTab=$('.tab[data-view=overview]');
  function placeHome(){
    if(phone.matches)$('#more-tabs').insertBefore(homeTab,$('#install-app'));
    else $('.menubar').prepend(homeTab);
  }
  phone.addEventListener('change',placeHome);
  placeHome();
  $('#global-open').onclick=()=>globalDialog.showModal();
  globalDialog.querySelector('form').onsubmit=submitGlobal;
  globalDialog.querySelector('button').onclick=()=>globalDialog.close();
  globalDialog.onclose=()=>globalDialog.querySelector('input').value='';
  bindRows();
  bindInstall();
  bindDetailDrag();
  $('#scrim').addEventListener('click',closeDetail);
  $('#detail-close').addEventListener('click',closeDetail);
  $('#detail').addEventListener('keydown',cycleDetail);
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeMore();closeDetail()}});
  document.addEventListener('click',e=>{
    const link=e.target.closest('a[href^="#"]');
    const route=link?.getAttribute('href')?.slice(1);
    // Keep the current history entry and focus intact if an in-page link is
    // cancelled; ordinary modified clicks and external links are unchanged.
    if(!link||e.defaultPrevented||e.button!==0||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||link.hasAttribute('download')||link.target)return;
    if(route==='main-content'){
      // The URL fragment identifies the current section, including on reload.
      e.preventDefault();
      window.scrollTo(0,0);
      $('#main-content').focus({preventScroll:true});
      return;
    }
    if(!historyDownloadRoutes.has(route))return;
    e.preventDefault();
    activate(route);
  });
  window.addEventListener('hashchange',()=>{if(location.hash==='#main-content'){$('#main-content').focus();return}activate(location.hash.slice(1),{replace:true})});
  await activate(location.hash.slice(1)||'overview',{replace:true});
}
// Keep an extra keyboard stop only for tables that can actually be scrolled.
// Both the viewport and the table can resize after opening a disclosure.
function tableRegion(wrap){
  const table=wrap.querySelector(':scope > table');
  if(!table)return;
  if(wrap.scrollWidth>wrap.clientWidth||wrap.scrollHeight>wrap.clientHeight){
    const name=table.caption?.textContent||table.getAttribute('aria-label');
    wrap.tabIndex=0;
    wrap.setAttribute('role','region');
    wrap.setAttribute('aria-label',`${name||'Tabella'} · scorri per vedere tutte le colonne`);
  }else{
    for(const key of ['tabindex','role','aria-label'])wrap.removeAttribute(key);
  }
}
const tableSizes=typeof ResizeObserver==='undefined'?null:new ResizeObserver((entries,observer)=>{
  const wrappers=new Set();
  for(const {target} of entries){
    if(!target.isConnected){observer.unobserve(target);continue}
    wrappers.add(target.matches('table')?target.parentElement:target);
  }
  wrappers.forEach(tableRegion);
});
function enhanceTables(){
  $$('.view.active table').forEach(table=>{
    if(!table.caption&&!table.hasAttribute('aria-label')&&!table.hasAttribute('aria-labelledby')){
      const heading=table.closest('section,.section')?.querySelector(':scope > :is(.section-title,h1,h2,h3)');
      if(heading)table.setAttribute('aria-label',heading.textContent.trim());
    }
    const wrap=table.parentElement;
    if(!wrap.matches('.gridwrap,.table-scroll'))return;
    if(!tableSizes)return tableRegion(wrap);
    // patch() can reset attributes without changing width. Request a fresh
    // observation instead of forcing synchronous layout on every keystroke.
    tableSizes.unobserve(wrap);
    tableSizes.observe(wrap);
    tableSizes.observe(table);
  });
  $$('.view.active .gridwrap .grid:not(.prefecture-grid)').forEach(table=>{
    const labels=[...table.querySelectorAll('thead th')].map(th=>th.textContent.trim());
    table.querySelectorAll('tbody tr').forEach(row=> {
      let column=0;
      for(const cell of row.cells){
        if(!cell.hasAttribute('data-label'))cell.dataset.label=cell.colSpan>1?'':labels[column]||'';
        column+=cell.colSpan;
      }
    });
  });
}
// Only explicit display choices survive a reload. Blocked storage is harmless.
function saveDisplay(key,value){
  try{localStorage.setItem('wl.display.'+key,value)}catch{}
}
function readDisplay(key){
  try{return localStorage.getItem('wl.display.'+key)}catch{return null}
}
const scheme=matchMedia('(prefers-color-scheme: dark)');
function setTheme(dark){
  document.documentElement.dataset.theme=dark?'dark':'light';
  $('#wl-theme').setAttribute('aria-pressed',String(dark));
}
const savedTheme=readDisplay('theme');
setTheme(savedTheme==='dark'||(savedTheme!=='light'&&scheme.matches));
document.documentElement.dataset.density=readDisplay('density')==='roomy'?'roomy':'compact';
$('#wl-theme').onclick=()=>{
  setTheme(document.documentElement.dataset.theme!=='dark');
  saveDisplay('theme',document.documentElement.dataset.theme);
};
// The shell is parsed. Only an explicit direct link starts the row transfer
// while the other scripts load. Re-read the route in main once they have run.
if(document.readyState==='loading'){
  if(positionPath.test(location.hash.slice(1)))requestCompanyFiles();
  document.addEventListener('DOMContentLoaded',main,{once:true});
}else main();

function dateDistributionPanel(d,period,scale){
  const pending=d.key==='pending';
  const title=pending?'In istruttoria · data di invio':'Aggiornamento in corso · scadenza';
  const axis=pending?'Data di invio dell’istanza':'Data di scadenza riportata';
  const id=`stats-${d.key}`;
  const label=bin=>period.interval==='month'?bin.period.split('-').reverse().join('/'):bin.period;
  const dated=d.total-d.missing-d.uninterpretable;
  const count=(key,value)=>`<span data-date-count="${key}">${fmt(value)}</span>`;
  const length=d.bins.length;
  const major=new Set([0,length-1]);
  if(period.interval==='year'||length===12)major.add(Math.floor((length-1)/2));
  const ticks=d.bins.map((bin,i)=>{
    const annual=period.interval==='month'&&i%12===0&&i>4&&i<length-5;
    if(!major.has(i)&&!annual&&!(period.interval==='year'&&length<=18))return '';
    return `<span class="timeline-tick ${length===1?'':i===0?'first':i===length-1?'last':''} ${!major.has(i)&&!annual?'secondary-tick':''}" style="left:${100*(i+.5)/length}%">${esc(label(bin))}</span>`;
  }).join('');
  const chart=d.inPeriod?`<figure class="date-distribution" aria-labelledby="${id}-caption">
      <figcaption id="${id}-caption"><strong>${axis}</strong> · ${period.interval==='month'?'mesi':'anni'} · ${period.fromYear}–${period.toYear}</figcaption>
      <div class="timeline-scroll" tabindex="0" role="region" aria-label="Distribuzione temporale: scorri orizzontalmente se necessario">
        <div class="timeline-chart" style="min-width:${52+length*(period.interval==='month'?12:6)}px" role="img" aria-label="${esc(axis)}: ${fmt(d.inPeriod)} presenze nel periodo. Asse verticale da zero a ${fmt(scale)} presenze. Valori esatti nella tabella seguente.">
          <div class="timeline-y" aria-hidden="true">${[0,1,2,3,4].map(i=>`<span style="bottom:${i*25}%">${fmt(scale*i/4)}</span>`).join('')}</div>
          <div class="timeline-plot" style="grid-template-columns:repeat(${length},minmax(0,1fr))" aria-hidden="true">
            ${[1,2,3,4].map(i=>`<span class="timeline-guide" style="bottom:${i*25}%"></span>`).join('')}
            ${d.bins.map(bin=>`<span class="timeline-column" title="${esc(label(bin))}: ${fmt(bin.count)} presenze"><span class="timeline-bar ${pending?'stat-pending':''}" style="height:${100*bin.count/scale}%"></span></span>`).join('')}
          </div>
          <div class="timeline-ticks" aria-hidden="true">${ticks}</div>
        </div>
      </div>
    </figure>`:`<p class="note" data-date-empty>${d.total?'Nessuna presenza con una data interpretabile nel periodo selezionato. Controlla i conteggi e modifica il periodo.':'Nessuna presenza con questo stato nella Prefettura selezionata.'}</p>`;
  return `<div data-date-distribution="${d.key}">${section(title,`
    <p>${count('inPeriod',d.inPeriod)} nel periodo su ${count('total',d.total)} presenze.</p>
    ${chart}
    ${pending&&d.afterReference?`<p class="note">${fmt(d.afterReference)} date di invio successive all’elenco. Valori da verificare, inclusi come riportati.</p>`:''}
    ${!pending?'<p class="small">La scadenza non implica revoca o rigetto.</p>':''}
    <details class="date-values"><summary>Valori per ${period.interval==='month'?'mese':'anno'}, date mancanti e fuori periodo</summary>
    <div class="date-coverage" aria-label="Disponibilità delle date">
      ${metric('Data mancante',fmt(d.missing))}${metric('Data non interpretabile',fmt(d.uninterpretable))}
      ${metric('Prima del '+period.fromYear,fmt(d.before))}${metric('Dopo il '+period.toYear,fmt(d.after))}
    </div>
    <p class="small">${fmt(dated)} date complete interpretabili${dated?`, dal ${esc(displayDate(d.min))} al ${esc(displayDate(d.max))}`:''}. Le altre non entrano nelle barre.${pending?'':' Sono esclusi i rinnovi richiesti.'}</p>
      <table class="grid stat-table" data-date-values><caption>Presenze nel periodo selezionato</caption><thead><tr><th scope="col">${period.interval==='month'?'Mese':'Anno'}</th><th scope="col">Presenze</th></tr></thead><tbody>${d.bins.map(bin=>`<tr><th scope="row">${esc(label(bin))}</th><td class="num" data-date-bin="${bin.period}">${fmt(bin.count)}</td></tr>`).join('')}</tbody><tfoot><tr><th scope="row">Totale nel periodo</th><td class="num">${fmt(d.inPeriod)}</td></tr></tfoot></table>
      ${d.outsideYears.length?`<table class="grid stat-table"><caption>Date fuori periodo, conservate senza correzioni</caption><thead><tr><th scope="col">Anno riportato</th><th scope="col">Presenze</th></tr></thead><tbody>${d.outsideYears.map(x=>`<tr><th scope="row">${x.year}</th><td class="num">${fmt(x.count)}</td></tr>`).join('')}</tbody></table>`:'<p>Nessuna data interpretabile fuori periodo.</p>'}
    </details>`,id+'-title')}</div>`;
}
function renderDateDistributions(selected,period=statisticsPeriod){
  const target=$('#stats-dates');
  try {
    const distributions=publicDateDistributions(selected,period);
    const maximum=distributions.reduce((max,d)=>d.bins.reduce((m,b)=>Math.max(m,b.count),max),0);
    const unit=10**Math.max(0,Math.floor(Math.log10(Math.max(1,maximum/4))));
    const scale=Math.max(1,Math.ceil(maximum/4/unit))*unit*4;
    target.innerHTML=distributions.map(d=>dateDistributionPanel(d,period,scale)).join('');
    $('#stats-date-status').textContent=`${period.fromYear}–${period.toYear} · ${fmt(distributions[0].inPeriod)} in istruttoria con data di invio · ${fmt(distributions[1].inPeriod)} in aggiornamento con scadenza.`;
    $('#stats-period-error').textContent='';
    statisticsPeriod=period;
  } catch(error) {
    target.innerHTML='';
    $('#stats-date-status').textContent='';
    $('#stats-period-error').textContent=error.message;
  }
}
function sameStatisticsEditions(registry,data){
  const editions=new Map();
  for(const s of registry.meta.sources){
    const key=JSON.stringify([s.authority_key,s.register_key,s.source_key]);
    if(!editions.has(key)||s.reference_date>editions.get(key).reference_date)editions.set(key,s);
  }
  const identity=(row,sha)=>JSON.stringify([row.authority_key,row.source_key,row.reference_date,sha]);
  const published=new Set([...editions.values()].map(s=>identity(s,s.sha256)));
  return published.size===data.editions.length&&data.editions.every(e=>published.has(identity(e,e.capture_sha256)));
}
function renderStatistics(){
  if(!REGISTRY&&!STATISTICS)return;
  const view=$('#view-statistics');
  try {
    const compact=!REGISTRY;
    const s=compact?compactStatistics(STATISTICS,statisticsAuthority):publicStatistics(REGISTRY.records,statisticsAuthority);
    if(!statisticsPeriod)statisticsPeriod=defaultStatisticsPeriod(s.latest);
    const authorityOptions=uniqueOptions(s.latest,'authority_key','authority_name');
    const statuses=[...s.statuses].sort((a,b)=>Object.keys(STATUS).indexOf(a.status)-Object.keys(STATUS).indexOf(b.status));
    const bar=(count,max,status,authority,label)=>`<button class="stat-bar" data-stat-status="${esc(status)}" data-stat-authority="${esc(authority)}" aria-label="${esc(label)}: ${fmt(count)} presenze. Consulta il registro"><span class="stat-fill ${status==='pending'?'stat-pending':''}" style="width:${max?100*count/max:0}%" aria-hidden="true"></span><span class="stat-number">${fmt(count)}</span></button>`;
    const maximum=Math.max(0,...s.prefectures.flatMap(p=>[p.listed,p.pending]));
    const editions=new Map();
    for(const r of s.latest)editions.set(JSON.stringify([r.source_key,r.reference_date,r.capture_sha256]),r);
    const scopes={listed:'Imprese iscritte',applicant:'Domande di iscrizione',listed_and_applicant:'Iscrizioni e domande',operational_mixed:'Iscrizioni, domande e altri esiti'};
    patch(view,`<h1>Statistiche dell’archivio storico</h1>
      <p class="intro">Ultima edizione di ogni elenco. Un’impresa può comparire più volte.</p>`+
      `<div class="toolbar"><label for="stats-authority">Prefettura</label><select id="stats-authority">${option('all','Tutte',statisticsAuthority)}${authorityOptions.map(([k,n])=>option(k,n,statisticsAuthority)).join('')}</select></div>`+
      section('Date di invio e scadenza',`<p class="small">Le date non misurano i tempi di lavorazione.</p>
        <form id="stats-period" class="toolbar date-filters"><label for="stats-from-year">Dall’anno</label><input id="stats-from-year" type="number" min="1" max="9999" required value="${statisticsPeriod.fromYear}"><label for="stats-to-year">All’anno</label><input id="stats-to-year" type="number" min="1" max="9999" required value="${statisticsPeriod.toYear}"><label for="stats-interval">Raggruppa per</label><select id="stats-interval">${option('year','Anno',statisticsPeriod.interval)}${option('month','Mese',statisticsPeriod.interval)}</select><button class="btn" type="submit">Applica periodo</button><button class="btn" type="button" id="stats-period-reset">Periodo iniziale</button></form>
        <p id="stats-period-error" class="bad" role="alert"></p><p id="stats-date-status" role="status"></p>`)+
      '<div id="stats-dates"></div>'+
      section('Presenze per stato',`<p>Su ${fmt(s.total)} presenze. Apri una barra per vedere le righe.</p><table class="grid stat-table"><thead><tr><th>Stato riportato</th><th>Presenze</th><th>Percentuale</th></tr></thead><tbody>${statuses.map(x=>`<tr><th scope="row">${esc(STATUS[x.status]||x.status)}</th><td>${bar(x.count,Math.max(0,...statuses.map(x=>x.count)),x.status,statisticsAuthority,STATUS[x.status]||x.status)}</td><td>${pct(x.percentage)}</td></tr>`).join('')||'<tr><td colspan="3">Nessuna presenza disponibile.</td></tr>'}</tbody></table>`)+
      section('Presenze per Prefettura e stato',`<p>La Prefettura è quella che pubblica l’elenco.</p><table class="grid stat-table"><thead><tr><th>Prefettura</th><th>Iscritte</th><th>In istruttoria</th></tr></thead><tbody>${s.prefectures.map(p=>`<tr><th scope="row">${esc(p.name)}</th><td>${bar(p.listed,maximum,'listed',p.key,p.name+' — Iscritte')}</td><td>${bar(p.pending,maximum,'pending',p.key,p.name+' — In istruttoria')}</td></tr>`).join('')}</tbody></table>`)+
      section('Edizioni utilizzate',`<div class="gridwrap"><table class="grid"><thead><tr><th>Prefettura</th><th>Registro</th><th>Contenuto</th><th>Data dell’elenco</th><th>Fonte</th></tr></thead><tbody>${[...editions.values()].sort((a,b)=>a.authority_name.localeCompare(b.authority_name,'it')||a.source_key.localeCompare(b.source_key)).map(r=>`<tr><td>${esc(r.authority_name)}</td><td>${esc(r.register_name)}</td><td>${esc(scopes[r.population_scope]||r.population_scope)}</td><td>${esc(displayDate(r.reference_date))}</td><td><a href="${esc(r.resource_url)}" target="_blank" rel="noopener">Consulta l’elenco ufficiale</a></td></tr>`).join('')}</tbody></table></div>`));
    renderDateDistributions(s.selected);
    $('#stats-authority').onchange=e=>{statisticsAuthority=e.target.value;redrawFilter(renderStatistics,e.target)};
    $('#stats-period').onsubmit=e=>{
      e.preventDefault();
      const period={fromYear:$('#stats-from-year').valueAsNumber,toYear:$('#stats-to-year').valueAsNumber,interval:$('#stats-interval').value};
      renderDateDistributions(s.selected,period);
    };
    $('#stats-period-reset').onclick=()=>{
      statisticsPeriod=defaultStatisticsPeriod(s.latest);
      redrawFilter(renderStatistics,$('#stats-period-reset'));
    };
    view.querySelectorAll('[data-stat-status]').forEach(button=>button.onclick=()=>{
      const filters={authority:button.dataset.statAuthority,status:button.dataset.statStatus,register:'all',query:'',page:1,latestOnly:true};
      const count=compact?compactStatistics(STATISTICS,filters.authority).statuses.find(r=>r.status===filters.status)?.count||0:null;
      activate('archive',{statistic:{filters,count,compact}}).then(opened=>{
        if(opened!==false&&currentRoute==='archive')$('#reg-q')?.focus();
      });
    });
  } catch(error) {view.innerHTML=`<div class="note bad">Statistiche non disponibili: ${esc(error.message)}. Il registro resta consultabile.</div>`;}
}
