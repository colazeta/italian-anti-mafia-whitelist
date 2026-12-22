/* Lazy, local search over the separate approved company projection. */
window.createCompanyIndex=function(data){
  const statuses={
    listed:'Iscritta',
    renewal_update_in_progress:'Rinnovo o aggiornamento',
    renewal_requested:'Rinnovo richiesto',
    pending:'Domanda di iscrizione'
  };
  const pageSize=25;
  const labels=new Map();
  const entries=[];
  const fold=value=>value.normalize('NFKD').replace(/\p{M}/gu,'').toLocaleLowerCase('it');
  const compare=new Intl.Collator('it',{sensitivity:'base',numeric:true}).compare;
  const text=value=>typeof value==='string';
  const date=value=>text(value)&&calendarDate(value).iso===value;
  const official=value=>{
    const location=new URL(value);
    return location.protocol==='https:'&&!location.port&&!location.username&&!location.password&&!location.hash&&!location.search&&
      (location.hostname==='prefettura.interno.gov.it'||location.hostname==='www.regione.vda.it');
  };
  if(data.schema_version!==1||!Array.isArray(data.series)||!data.series.length)throw Error();
  for(const series of data.series){
    if(![series.key,series.label,series.authority,series.register,series.population,series.url].every(v=>text(v)&&v)||
      !official(series.url)||!date(series.date)||!Array.isArray(series.rows)||
      !Number.isSafeInteger(series.total)||series.total<series.rows.length)throw Error();
    labels.set(series.authority,series.label);
    for(const row of series.rows){
      if(!text(row.name)||!text(row.form)||!text(row.status)||!Object.hasOwn(statuses,row.status)||
        !text(row.identifier)||!/^[0-9]{11}$/.test(row.identifier)||
        ![row.listed,row.expiry,row.application].every(value=>value===''||date(value))||
        !Array.isArray(row.sections)||!row.sections.every(text))throw Error();
      entries.push({series,row,query:fold([row.name,row.identifier,row.form].join(' '))});
    }
  }
  entries.sort((a,b)=>Number(!a.row.name)-Number(!b.row.name)||compare(a.row.name,b.row.name)||
    compare(a.series.label,b.series.label)||compare(a.row.identifier,b.row.identifier));
  const represented=new Set(data.series.filter(s=>s.rows.length).map(s=>s.authority)).size;
  const authorities=[...labels].sort((a,b)=>compare(a[1],b[1]));
  const state={authority:labels.has('taranto')?'taranto':'all',series:'all',status:'all',query:'',page:1};
  const source=(series,label)=>`<a href="${esc(series.url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`;

  // Use quoted CSV fields and disarm spreadsheet formula initiators,
  // including Unicode variants after leading whitespace and control codes.
  function csvField(value){
    const cleaned=value.replace(/[\u0000-\u001f\u007f]/g,' ');
    const prefix=/^[\s\p{Cf}]*[=+@-]/u.test(cleaned.normalize('NFKC'))?"'":'';
    return '"'+prefix+cleaned.replace(/"/g,'""')+'"';
  }
  function download(rows){
    const columns=['prefettura','registro','serie','data_fonte','denominazione','forma','identificativo',
      'stato','data_iscrizione','scadenza','data_domanda','sezioni','fonte'];
    const lines=[columns.join(',')];
    for(const {series:s,row:r} of rows){
      lines.push([s.label,s.register,s.key,s.date,r.name,r.form,r.identifier,r.status,
        r.listed,r.expiry,r.application,r.sections.join(' | '),s.url].map(csvField).join(','));
    }
    const url=URL.createObjectURL(new Blob([lines.join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));
    const a=document.createElement('a');
    a.href=url;
    a.download='societa-white-list.csv';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  // Mutable sources for which the reviewed date is the observation day.
  const observed=new Set(['potenza-combined','milano-combined','lodi-listed','lodi-applicants']);
  const datePrefix=s=>s.documentary||observed.has(s.key)?'Osservata il ':'';
  const headers=['Denominazione','Identificativo','Stato nella fonte','Sezioni','Date riportate','Fonte e data'];
  const registerLabel=key=>{
    const names={'ordinary':'Ordinaria','provincial':'Provinciale','post-sisma':'Post-sisma','reconstruction':'Ricostruzione','white-list':'White List'};
    const suffix=Object.keys(names).find(s=>key.endsWith('-'+s));
    return suffix?names[suffix]:key;
  };
  function tableRow({row:r,series:s}){
    const dates=[['Iscrizione',r.listed],['Scadenza',r.expiry],['Domanda',r.application]]
      .filter(([,day])=>day).map(([label,day])=>`<div>${label} ${esc(displayDate(day))}</div>`).join('');
    const tone=r.status==='listed'?'ok':r.status==='pending'?'warn':'';
    const cells=[
      `<strong>${r.name?esc(r.name):'Denominazione omessa'}</strong><div class="small">${esc(r.form)}</div>`,
      `<span class="mono">${esc(r.identifier||'—')}</span>`,
      `<span class="badge ${tone}">${statuses[r.status]}</span>`,
      esc(r.sections.join(' · ')||'—'),
      dates||'—',
      `${source(s,s.label)}<div class="small">${datePrefix(s)}${esc(displayDate(s.date))} · ${esc(registerLabel(s.register))}</div>`
    ];
    return '<tr>'+cells.map((html,i)=>`<td data-label="${headers[i]}">${html}</td>`).join('')+'</tr>';
  }
  const populations=new Map([
    ['listed','Iscritte'],['applicant','Richiedenti'],
    ['listed_and_applicant','Iscritte e richiedenti'],['operational_mixed','Elenco misto']
  ]);
  const seriesLabel=s=>`${populations.get(s.population)||s.population} · ${registerLabel(s.register)}`;
  function show(view,selection){
    if(selection)Object.assign(state,{authority:selection,series:'all',status:'all',query:'',page:1});
    const options=authorities.map(([key,label])=>option(key,label,state.authority)).join('');
    const unknown=labels.has(state.authority)||state.authority==='all'?'':option(state.authority,'Fonte non disponibile',state.authority);
    const filters=Object.entries(statuses).map(([key,label])=>option(key,label,state.status)).join('');
    const pager=position=>{
      const suffix=position==='top'?'':'-bottom';
      return `<nav class="pager" aria-label="Pagine delle società ${position==='top'?'prima':'dopo'} la tabella">
        <button class="btn" id="company-prev${suffix}" data-move="-1">◀ Precedente</button>
        <span data-page></span><button class="btn" id="company-next${suffix}" data-move="1">Successiva ▶</button></nav>`;
    };
    view.innerHTML=`
      <section class="section">
        <h1 class="section-title" id="company-title" tabindex="-1">Società nelle White List</h1>
        <div class="section-body">
          <div class="toolbar company-filters" role="search" aria-label="Cerca tra le società">
            <label>Prefettura<select id="company-authority">${option('all','Tutte',state.authority)}${options}${unknown}</select></label>
            <label>Stato<select id="company-status">${option('all','Tutti gli stati',state.status)}${filters}</select></label>
            <label>Cerca<input id="company-q" type="search" autocomplete="off" spellcheck="false" placeholder="Denominazione o identificativo"></label>
            <button class="btn" id="company-reset">Azzera filtri</button>
          </div>
          <div id="company-coverage" class="company-coverage"></div>
          <label id="company-series-filter" hidden>Serie <select id="company-series"></select></label>
          <details class="coverage"><summary>Quali società compaiono nell’indice?</summary>
            <p>La selezione è parziale. Contiamo le presenze negli elenchi, anche ripetute. Una domanda non equivale a un’iscrizione. Un risultato mancante non dimostra l’assenza di un’impresa.</p>
            <p>Il filtro è progettato per escludere i dati personali dall’indice societario. Se la denominazione richiede ulteriori verifiche, la riga conserva gli altri dati pubblicabili. L’identificativo supera un controllo formale. Il filtro non certifica l’identità della società né la validità fiscale del codice.</p>
            <p>Un trattino indica un dato non disponibile in questa vista. Le sezioni seguono la numerazione della fonte. Le ricerche si svolgono nel browser.</p>
            <p>Il <a href="#registry">registro nazionale</a> e lo <a href="#history">storico</a> restano consultabili separatamente, con campi e date che possono differire. Per la posizione attuale verifica sempre la pagina della Prefettura.</p>
            <p>Il CSV contiene tutti i risultati dei filtri, anche nelle pagine successive. Per Lodi, Milano e Potenza <code>data_fonte</code> indica quando l’archivio ha osservato la pagina. La data di pubblicazione ufficiale è sconosciuta. Importa l’identificativo come testo per conservare gli zeri iniziali. Il JSON comprende tutte le serie societarie pubblicate.</p>
          </details>
          <div class="company-actions">
            <button class="btn" id="company-csv">Scarica risultati CSV</button>
            <a class="btn linkbtn" id="company-json" href="data/companies.json" download>JSON nazionale</a>
            <a href="#privacy">Riuso, privacy e rettifiche</a>
          </div>
        </div>
      </section>
      <section class="section">
        <h2 class="section-title" id="company-results" tabindex="-1"><span id="company-total"></span> <span id="company-unit">risultati</span></h2>
        <div class="section-body">
          ${pager('top')}
          <div class="gridwrap company-grid"><table class="grid" id="company-table" aria-labelledby="company-results">
            <thead><tr>${headers.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody></tbody>
          </table></div>
          ${pager('bottom')}
        </div>
      </section>`;
    let matches=[];
    const selected=s=>(state.authority==='all'||s.authority===state.authority)&&(state.series==='all'||s.key===state.series);
    function drawCoverage(){
      const local=data.series.filter(s=>s.authority===state.authority);
      $('#company-series-filter').hidden=local.length<2;
      $('#company-series').innerHTML=option('all','Tutte le serie',state.series)+
        local.map(s=>option(s.key,seriesLabel(s),state.series)).join('');
      const series=state.authority==='all'?data.series:local;
      const n=series.reduce((sum,s)=>sum+s.rows.length,0);
      const total=series.reduce((sum,s)=>sum+s.total,0);
      const dates=[...new Set(series.map(s=>s.date))].sort();
      const captured=series.every(s=>observed.has(s.key));
      const when=!dates.length?'':dates.length===1?
        (captured?'Data di osservazione ':'Data di riferimento ')+displayDate(dates[0]):
        (captured?'Osservazioni dal ':'Date dal ')+displayDate(dates[0])+' al '+displayDate(dates.at(-1));
      $('#company-coverage').innerHTML=series.length?
        `<b>${fmt(n)} presenze societarie</b> su ${fmt(total)} righe delle fonti · ${esc(when)}`+
        (state.authority==='all'?` · ${fmt(represented)} autorità con righe societarie su ${fmt(labels.size)} esaminate`:'')+
        (state.authority==='oristano'&&local.some(s=>s.date==='2026-12-09')?
          '<p>Selezione parziale del 9 dicembre. Una società può comparire in più sezioni. Sono escluse le 70 posizioni del foglio senza intestazioni certe.</p>':'')+
        (state.authority==='savona'&&local.length===2&&local.every(s=>['2026-12-03','2026-12-18'].includes(s.date))&&
          local.some(s=>s.population==='applicant'&&s.rows.length===0)?
          `<p>Selezione parziale. Sono escluse le posizioni scadute o dubbie e tutte le ${fmt(local.find(s=>s.population==='applicant').total)} richieste con esito da verificare.</p>`:'')+
        (state.authority==='taranto'?' · <a href="#taranto">Confronta le edizioni</a>':'')+
        (local.length?` · <a id="company-permalink" href="#societa/${esc(state.authority)}">Link a questa vista per Prefettura</a>
          <div class="company-editions"><b>Fonti dell’indice societario</b> · Il registro nazionale può avere date diverse.
          <ul>${local.map(s=>`<li>${source(s,seriesLabel(s))} · ${datePrefix(s)}<time datetime="${esc(s.date)}">${esc(displayDate(s.date))}</time> · ${fmt(s.rows.length)} presenze su ${fmt(s.total)} righe</li>`).join('')}</ul></div>`:''):
        'Nessuna serie societaria disponibile per questa Prefettura.';
    }
    function draw(){
      const terms=fold(state.query).trim().split(/\s+/).filter(Boolean);
      matches=entries.filter(e=>selected(e.series)&&(state.status==='all'||state.status===e.row.status)&&terms.every(t=>e.query.includes(t)));
      const pages=Math.max(1,Math.ceil(matches.length/pageSize));
      state.page=Math.max(1,Math.min(state.page,pages));
      const first=(state.page-1)*pageSize;
      $('#company-total').textContent=fmt(matches.length);
      $('#company-unit').textContent=matches.length===1?'risultato':'risultati';
      $('#rowstatus').textContent=`${fmt(matches.length)} risultati · pagina ${state.page} di ${pages}`;
      $('#company-csv').disabled=!matches.length;
      $('#company-table tbody').innerHTML=matches.slice(first,first+pageSize).map(tableRow).join('')||
        '<tr><td colspan="6">Nessun risultato. Prova a modificare i filtri.</td></tr>';
      view.querySelectorAll('[data-move]').forEach(b=>b.disabled=b.dataset.move==='-1'?state.page===1:state.page===pages);
      view.querySelectorAll('[data-page]').forEach(p=>p.textContent=`Pagina ${state.page} / ${pages}`);
    }
    $('#company-q').value=state.query;
    for(const [id,key] of [['q','query'],['authority','authority'],['status','status'],['series','series']]){
      $('#company-'+id).addEventListener(id==='q'?'input':'change',event=>{
        state[key]=event.target.value;
        if(key==='authority'){
          state.series='all';
          drawCoverage();
          if(location.hash.startsWith('#societa/'))history.replaceState(null,'',state.authority==='all'?'#societa':'#societa/'+state.authority);
        }
        state.page=1;
        draw();
      });
    }
    $('#company-reset').addEventListener('click',()=>{
      Object.assign(state,{authority:'all',series:'all',status:'all',query:'',page:1});
      if(location.hash.startsWith('#societa/'))history.replaceState(null,'','#societa');
      $('#company-authority').value='all';
      $('#company-status').value='all';
      $('#company-q').value='';
      drawCoverage();
      draw();
      $('#company-q').focus();
    });
    $('#company-csv').addEventListener('click',()=>download(matches));
    view.querySelectorAll('[data-move]').forEach(b=>b.addEventListener('click',()=>{
      state.page+=Number(b.dataset.move);
      draw();
      $('#company-results').focus({preventScroll:true});
      $('#company-results').scrollIntoView({block:'start'});
    }));
    drawCoverage();
    draw();
    $('#company-title').focus({preventScroll:true});
    window.scrollTo(0,0);
  }
  function positions(view,national,authority,minimal){
    const selected=new Map(national.series.filter(s=>authority==='all'||s.authority_key===authority)
      .map(s=>[s.source_key,s]));
    const allowed=new Set();
    const seen=new Set();
    for(const s of data.series){
      if(seen.has(s.key))throw Error('Serie duplicata');
      seen.add(s.key);
      const n=selected.get(s.key);
      if(n&&n.authority_key===s.authority&&n.register_key===s.register&&n.population_scope===s.population&&
         n.reference_date===s.date&&n.presences===(n.coverage==='corporate_only'?s.rows.length:s.total))allowed.add(s.key);
    }
    const documents=[];
    for(const n of selected.values())if(n.coverage==='documentary_only'){
      if(seen.has(n.source_key)||!official(n.source_url)||n.date_basis!=='observation'||n.presences<10)throw Error();
      const status=n.population_scope==='listed'?'documented_listing':'documented_request';
      const cells=minimal.series[n.source_key].cells;
      if(cells[status]!==n.presences||Object.keys(cells).length!==1)throw Error();
      allowed.add(n.source_key);
      documents.push({key:n.source_key,label:n.authority_name,date:n.reference_date,documentary:true,
        total:n.presences,rows:[],url:n.source_url,population:n.population_scope,register:n.register_key});
    }
    const available=entries.filter(e=>allowed.has(e.series.key));
    if(minimal.schema_version!==1||allowed.size!==selected.size)throw Error();
    const anonymous=[];
    const labelsByStatus={...statuses,withheld:'Stato non esposto',documented_request:'Domanda documentata',documented_listing:'Iscrizione riportata'};
    for(const s of [...data.series,...documents]){
      if(!allowed.has(s.key))continue;
      const item=minimal.series[s.key];
      if(item.date!==s.date)throw Error();
      const before=anonymous.length;
      for(const [status,n] of Object.entries(item.cells)){
        if(!Object.hasOwn(labelsByStatus,status)||!Number.isSafeInteger(n)||n<1||n>s.total||
          (status!=='withheld'&&n<10))throw Error();
        const card={series:s,row:{status},anonymous:true,n};
        for(let i=0;i<n;i++)anonymous.push(card);
      }
      if(anonymous.length-before+s.rows.length!==selected.get(s.key).presences)throw Error();
    }
    const total=[...selected.values()].reduce((sum,s)=>sum+s.presences,0);
    const pager=(bottom=false)=>`<nav class="pos-pager" aria-label="Paginazione ${bottom?'finale':'iniziale'}">
      <b ${bottom?'id="pos-range-bottom"':'id="pos-count" role="status"'}></b>
      <div class="pos-page-actions"><button class="btn" id="pos-prev${bottom?'-bottom':''}" type="button">Precedente</button>
      ${bottom?'':'<label for="pos-page">Pagina</label><input id="pos-page" type="number" min="1" value="1" inputmode="numeric"><button class="btn" id="pos-go" type="button">Vai</button>'}
      <button class="btn" id="pos-next${bottom?'-bottom':''}" type="button">Successiva</button></div></nav>`;
    view.innerHTML=`<div class="toolbar pos-filters">
      <label for="pos-query">Cerca società</label><input id="pos-query" type="search" autocomplete="off" placeholder="Denominazione o codice societario">
      <label for="pos-kind">Schede</label><select id="pos-kind"><option value="all">Tutte</option><option value="company">Societarie</option><option value="minimal">Minimizzate</option><option value="grouped">Minimizzate raggruppate</option></select>
      <label for="pos-state">Stato</label><select id="pos-state"><option value="">Tutti</option>${Object.entries(labelsByStatus).map(([v,l])=>option(v,l,'')).join('')}</select>
      <label for="pos-size">Righe</label><select id="pos-size"><option value="25">25</option><option value="50">50</option><option value="100">100</option></select>
      <button class="btn" id="pos-clear" type="button">Azzera</button></div>
      <p id="pos-coverage">${fmt(available.length)} schede societarie · ${fmt(anonymous.length)} minimizzate · ${fmt(total)} presenze. La ricerca per nome o codice riguarda solo le società. Le schede minimizzate con gli stessi dati sono indistinguibili e non seguono l’ordine della fonte.</p>
      <p class="small">Le domande non attestano un’iscrizione. Un risultato assente non indica esclusione o revoca.</p>
      <h3 id="pos-results-title" tabindex="-1">Posizioni consultabili</h3>${pager()}
      <div class="pos-table-head" aria-hidden="true"><span>Società / posizione</span><span>Prefettura</span><span>Stato riportato</span><span>Data della fonte</span></div>
      <div id="pos-list"></div>${pager(true)}`;
    const el=id=>view.querySelector('#pos-'+id);
    let page=0, pages=1;
    function drawPositions(){
      const q=fold(el('query').value.trim()),status=el('state').value;
      const kind=el('kind').value, selectedSize=Number(el('size').value);
      const limit=[25,50,100].includes(selectedSize)?selectedSize:pageSize;
      const matches=kind==='minimal'||kind==='grouped'?[]:available.filter(e=>(!q||e.query.includes(q))&&(!status||e.row.status===status));
      if(!q&&kind!=='company')for(const e of (kind==='grouped'?new Set(anonymous):anonymous))if(!status||e.row.status===status)matches.push(e);
      pages=Math.max(1,Math.ceil(matches.length/limit));page=Math.max(0,Math.min(page,pages-1));
      const range=matches.length?` · Righe ${fmt(page*limit+1)}–${fmt(Math.min((page+1)*limit,matches.length))}`:'';
      el('count').textContent=fmt(matches.length)+(kind==='grouped'?' gruppi · ':' risultati · ')+'Pagina '+fmt(page+1)+' / '+fmt(pages)+range;
      el('range-bottom').textContent=el('count').textContent;
      el('page').value=page+1;el('page').max=pages;
      for(const suffix of ['', '-bottom']){
        el('prev'+suffix).disabled=page===0;el('next'+suffix).disabled=page>=pages-1;
      }
      const head=(name,s,status)=>{
        const dateLabel=datePrefix(s)+displayDate(s.date);
        return `<summary class="pos-row-summary" aria-label="${esc(name+' · Prefettura: '+s.label+' · Stato: '+status+' · Data della fonte: '+dateLabel)}">
        <strong class="pos-name">${esc(name)}</strong><span class="pos-authority">${esc(s.label)}</span>
        <span class="pos-status">${esc(status)}</span><span class="pos-date">${esc(dateLabel)}</span></summary>`};

      el('list').innerHTML=matches.slice(page*limit,(page+1)*limit).map(({series:s,row:r,anonymous,n})=>{
        if(anonymous)return `<details class="minimal-card">${head(kind==='grouped'?fmt(n)+' presenze':'Presenza minimizzata',s,labelsByStatus[r.status])}
          <div class="pos-fields"><span>${esc(s.documentary?"Copertura parziale · stato attuale non verificato":seriesLabel(s))}</span><span>${esc(s.key)}</span>
          <span>${fmt(n)} presenze con questi stessi campi. Nessun identificativo individuale.</span>
          <span>${source(s,s.documentary?'Documento ufficiale':'Pagina della Prefettura')}</span></div></details>`;
        const dates=[['Iscrizione',r.listed],['Scadenza',r.expiry],['Domanda',r.application]].filter(([,d])=>d)
          .map(([label,d])=>`<span>${label} <b>${esc(displayDate(d))}</b></span>`).join('');
        return `<details>${head(r.name||r.form+' · '+r.identifier,s,statuses[r.status])}
          <div class="pos-fields"><span>Codice societario <b>${esc(r.identifier)}</b></span>
          <span>${esc(seriesLabel(s))}</span>${dates}
          ${r.sections.length?'<span>Sezioni '+esc(r.sections.join(' · '))+'</span>':''}
          <span>${source(s,'Fonte ufficiale')} · ${esc(datePrefix(s)+displayDate(s.date))}</span></div></details>`;
      }).join('')||'<p>Nessuna posizione consultabile con questi filtri.</p>';
    }
    el('query').oninput=el('kind').onchange=el('state').onchange=el('size').onchange=()=>{page=0;drawPositions()};
    el('clear').onclick=()=>{el('kind').value='all';el('query').value=el('state').value='';el('size').value='25';page=0;drawPositions();el('query').focus()};
    function jump(to){page=to;drawPositions();el('results-title').focus({preventScroll:true});el('results-title').scrollIntoView({block:'start'})}
    el('go').onclick=()=>{const n=el('page').valueAsNumber;if(Number.isInteger(n)&&n>=1&&n<=pages)jump(n-1);else el('page').reportValidity()};
    el('page').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();el('go').click()}};
    for(const suffix of ['', '-bottom']){
      el('prev'+suffix).onclick=()=>jump(page-1);el('next'+suffix).onclick=()=>jump(page+1);
    }
    drawPositions();
  }
  return {show,positions};
};
