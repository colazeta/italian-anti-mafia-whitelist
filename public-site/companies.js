/* Lazy, local search over the separate approved company projection. */
window.createCompanyIndex=async function(data){
  // Give the page a turn between batches, so taps and scrolling stay responsive.
  const pause=()=>globalThis.scheduler?.yield?scheduler.yield():new Promise(resolve=>setTimeout(resolve));
  const BATCH=2500;
  const statuses={
    documented_request:'Domanda documentata',documented_listing:'Iscrizione riportata',
    listed:'Iscritta',
    renewal_update_in_progress:'Rinnovo o aggiornamento',
    renewal_requested:'Rinnovo richiesto',
    pending:'Domanda di iscrizione',
    cancellation_related:'Riferimento a cancellazione',
    expired_observed:'Scadenza riportata',
    rejected_or_denied:'Rigetto o diniego nella fonte',
    other_or_unknown:'Altro o non determinato'
  };
  const sourceCode=c=>c.kind+' '+c.value+(c.valid?'':' · controllo formale fallito');
  const sourceCodes=r=>!r.source_codes?'':Array.isArray(r.source_codes)&&r.source_codes.length===1?
    sourceCode(r.source_codes[0]):r.source_codes.map(sourceCode).join(' | ');
  const keys=new Set();
  let entries=[];
  const sectionBits=new Map(['I','II','III','IV','V','VI','VII','VIII','IX','X'].map((value,i)=>[value,1<<i]));
  // ASCII already has no combining marks or locale-specific Italian casing.
  const fold=value=>/[^\x00-\x7f]/.test(value)?
    value.normalize('NFKD').replace(/\p{M}/gu,'').toLocaleLowerCase('it'):value.toLowerCase();
  const compactName=name=>fold(name).replace(/[^a-z0-9]+/g,'');
  const foldedForms=new Map();
  let allSections=0;
  const compare=new Intl.Collator('it',{sensitivity:'base',numeric:true}).compare;
  const text=value=>typeof value==='string';
  const checkedDates=new Map();
  const date=value=>{
    let ok=checkedDates.get(value);
    if(ok===undefined){ok=text(value)&&calendarDate(value).iso===value;checkedDates.set(value,ok)}
    return ok;
  };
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
    if(keys.has(series.key))throw Error('Serie duplicata');
    keys.add(series.key);
    for(const row of series.rows){
      if(row.position){
        if(!text(row.position)||!row.position.startsWith(series.key+'/'+series.date+'/')||
           !Array.isArray(row.source_codes)||row.source_codes.some(c=>!/^\d{11}$/.test(c.value)||typeof c.valid!=='boolean'||!['CF','PIVA','fonte'].includes(c.kind))||
           !text(row.status_text)||!text(row.status)||!/^[a-z][a-z_]{0,60}$/.test(row.status))throw Error();

      }
      if(!text(row.name)||!text(row.form)||!text(row.status)||!Object.hasOwn(statuses,row.status)||
        !text(row.identifier)||(!(row.position&&row.identifier==='')&&!/^[0-9]{11}$/.test(row.identifier))||
        (row.listed!==''&&!date(row.listed))||(row.expiry!==''&&!date(row.expiry))||
        (row.application!==''&&!date(row.application))||
        !Array.isArray(row.sections)||!row.sections.every(text))throw Error();
      // Only the in-memory search strings can omit an exact repetition.
      // Terms never cross field separators. Keep the original row for display and CSV.
      const alternate=row.source_name===row.name?'':row.source_name;
      let form=foldedForms.get(row.form);
      if(form===undefined){form=fold(row.form);foldedForms.set(row.form,form)}
      let words,aliases;
      if(alternate||row.abbreviation||row.previous_name||row.annotation||row.annotation_type||row.annotation_date){
        aliases=[row.name,alternate,row.abbreviation,row.previous_name].filter(Boolean).map(compactName).join(' ');
        words=fold([row.name,alternate||'',row.abbreviation||'',row.annotation||'',row.previous_name||'',
          row.annotation_type||'',row.annotation_date||'',row.identifier,row.position||'',sourceCodes(row),row.form,
          row.single_member?'unipersonale':''].join(' '));
      }else{
        const name=fold(row.name);
        aliases=name.replace(/[^a-z0-9]+/g,'');
        words=name+' '+row.identifier+' '+form;
        if(row.position||row.source_codes)words+=' '+fold((row.position||'')+' '+sourceCodes(row));
        if(row.single_member)words+=' unipersonale';
      }
      let sectionMask=0;
      for(const value of row.sections)sectionMask|=sectionBits.get(value)||0;
      allSections|=sectionMask;
      entries.push({series,row,ordinal:entries.length,sectionMask,query:[words,aliases].join(' '),aliasStart:words.length+1});
      if(entries.length%BATCH===0)await pause();
    }
  }
  const original=entries;
  entries=await sortNames(entries,(a,b)=>Number(!a.row.name)-Number(!b.row.name)||compare(a.row.name,b.row.name)||
    compare(a.series.label,b.series.label)||compare(a.row.identifier,b.row.identifier));
  async function sortNames(items,order){
    if(items.length<=BATCH)return items.sort(order);
    // A six-character prefix narrows the runs needing full comparison. Each
    // character fits five bits, including a common slot for all numeric runs.
    // The low part preserves source order for ties. Never round the sort key.
    const n=items.length;
    if(!Number.isSafeInteger(n*2**30))return sortInBatches(items,order);
    const letters=new Uint8Array(128),codes=new Float64Array(n);
    [..." .&-0abcdefghijklmnopqrstuvwxyz"].sort(compare).forEach((letter,i)=>{
      letters[letter.charCodeAt(0)]=letters[letter.toUpperCase().charCodeAt(0)]=i+1;
    });
    letters.fill(letters[48],49,58);
    for(let i=0;i<n;i++){
      const name=items[i].row.name;
      let prefix=0,shift=30;
      for(let j=0;j<6&&j<name.length;j++){
        const c=name.charCodeAt(j);
        if(!letters[c]){prefix=0;break}
        shift-=5;
        prefix|=letters[c]<<shift;
        if(c>=48&&c<=57)break;
      }
      codes[i]=prefix*n+i;
      if((i+1)%(BATCH*2)===0)await pause();
    }
    codes.sort();
    const ordered=[],other=[];
    let processed=0,i=0;
    while(i<n){
      const prefix=Math.floor(codes[i]/n);
      const end=(prefix+1)*n;
      const item=items[codes[i++]%n];
      if(!prefix){other.push(item);continue}
      const start=ordered.length;
      if(codes[i]<end){
        const run=[item];
        while(codes[i]<end)run.push(items[codes[i++]%n]);
        const part=run.length>BATCH?await sortInBatches(run,order):run.sort(order);
        for(const entry of part)ordered.push(entry);
      }else ordered.push(item);
      // The collator must certify the order even for unfamiliar punctuation.
      if(start&&order(ordered[start-1],ordered[start])>=0)return sortInBatches(items,order);
      processed+=ordered.length-start;
      if(processed>=BATCH){processed=0;await pause()}
    }
    if(!other.length)return ordered;
    const rest=await sortInBatches(other,order),out=[];
    i=0;
    for(const entry of rest){
      let low=i,high=ordered.length;
      while(low<high){
        const mid=Math.floor((high+low)/2);
        if((order(ordered[mid],entry)||ordered[mid].ordinal-entry.ordinal)<0)low=mid+1;
        else high=mid;
      }
      while(i<low){
        out.push(ordered[i++]);
        if(out.length%(BATCH*2)===0)await pause();
      }
      out.push(entry);
      if(out.length%(BATCH*2)===0)await pause();
    }
    return out.concat(ordered.slice(i));
  }
  // A stable merge sort with pauses. Same order as a single sort of the array.
  async function sortInBatches(items,order){
    let runs=[];
    for(let i=0;i<items.length;i+=BATCH){runs.push(items.slice(i,i+BATCH).sort(order));await pause()}
    while(runs.length>1){
      const merged=[];
      for(let i=0;i<runs.length;i+=2){
        const [left,right=[]]=[runs[i],runs[i+1]],out=[];
        let l=0,r=0;
        while(l<left.length||r<right.length){
          out.push(r>=right.length||(l<left.length&&order(left[l],right[r])<=0)?left[l++]:right[r++]);
          if(out.length%(BATCH*2)===0)await pause();
        }
        merged.push(out);
      }
      runs=merged;
    }
    return runs[0]||[];
  }
  const source=(series,label)=>`<a href="${esc(series.url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`;

  // Use quoted CSV fields and disarm spreadsheet formula initiators,
  // including Unicode variants after leading whitespace and control codes.
  function csvField(value){
    const cleaned=value.replace(/[\u0000-\u001f\u007f]/g,' ');
    const prefix=/^[\s\p{Cf}]*[=+@-]/u.test(cleaned.normalize('NFKC'))?"'":'';
    return '"'+prefix+cleaned.replace(/"/g,'""')+'"';
  }
  const avellinoMixed=new Set([4, 5, 7, 8, 9, 10, 14, 15, 16, 18, 20, 29, 30, 33, 37, 38, 41, 42, 44, 50, 51, 53, 55, 56, 60, 61, 62, 63, 64, 65, 66, 68, 69, 71, 72, 73, 75, 77, 78, 79, 82, 85, 86, 88, 90, 91, 92, 96, 97, 108, 109, 112, 120, 126, 128, 129, 131, 133, 135, 136, 137, 138, 139, 148, 149, 155, 161, 165, 169, 180, 184, 189, 192, 193, 194, 196, 197, 202, 206, 207, 213, 214, 215, 216, 217, 222, 223, 241, 242, 256, 268, 269, 275, 277, 282, 284, 288, 300, 301, 302, 304, 306, 307, 308, 309, 320, 322, 326, 327, 328, 329, 330, 334, 337, 339, 340, 341, 344, 345, 348, 349, 354, 357, 360, 362, 365, 376]);
  function mixedRow(r){
    return r.position?.startsWith('avellino-listed/2026-09-01/') &&
      avellinoMixed.has(Number(r.position.split('/').pop()));
  }
  function reviewNote(r){
    if(mixedRow(r))return 'Riga con più identificativi. Nomi e scadenza non sono attribuibili con certezza a una singola impresa.';
    return nameNote(r);
  }
  function nameNote(r){
    const p=r.position||'';
    if(p==='catania-applicants/2026-11-06/1')
      return 'Nome ricostruito dalla riga 949 degli iscritti della stessa edizione. Coincidono codice e sede. La domanda resta distinta.';
    if(p==='catania-listed/2026-11-06/1826')
      return 'Testo compatibile con un indirizzo. Denominazione da verificare.';
    if(p.startsWith('avellino-listed/2026-09-01/')){
      const page=({19:1,80:3,87:3})[p.split('/').pop()];
      if(page)return 'Nome e scadenza verificati sulla stessa riga del PDF, pagina '+page+'. Le attività della riga aggregata sono escluse.';
    }
    if(p==='avellino-applicants/2026-09-01/51')
      return 'Denominazione abbreviata indicata esplicitamente nella fonte.';
    if(!r.name && /^avellino-(listed|applicants)\/2026-09-01\/(37|198|150|183)$/.test(p))
      return 'La riga contiene solo un frammento della denominazione.';
    if(p==='roma-applicants/2026-09-14/2073')
      return 'Denominazione ricomposta separando le parole della sede.';
    if(p.startsWith('macerata-listed/2026-08-21/') &&
      [146,147,343,494,535,536,537,538,952,1005,1007,1182].includes(Number(p.split('/').pop())))
      return 'Denominazione ricostruita da altre righe della stessa edizione con codice e sede coincidenti. Le date restano quelle della singola riga.';
    if(!r.name && (p==='bari-applicants/2026-08-31/1'||p.startsWith('macerata-listed/2026-08-21/')))
      return 'Denominazione non recuperata dalla riga. Date conservate come riportate.';
    if(!r.name && r.position?.startsWith('cagliari-listed/2026-12-13/'))
      return 'Denominazione da verificare. La grafia differisce tra le due edizioni. Le date provengono dall’elenco del 13 dicembre 2026.';
    if(r.position==='pordenone-provincial-applicants/2026-09-01/27')
      return 'Nome ricostruito dall’elenco degli iscritti della stessa edizione, riga 288. Coincidono codice e sede.';
    if(r.position==='chieti-listed/2026-09-18/417')
      return 'Denominazione assente nella fonte. Attività riportata nella sezione Fornitura di ferro lavorato.';
    return '';
  }
  function download(rows){
    const columns=['prefettura','registro','serie','data_fonte','denominazione','forma','identificativo',
      'stato','data_iscrizione','scadenza','data_domanda','sezioni','fonte','denominazione_originale','annotazione_societaria','abbreviazione','unipersonale_esplicita','denominazione_precedente','tipo_annotazione','data_annotazione','id_presenza','codici_fonte','stato_fonte'];
    const lines=[columns.join(',')];
    for(const {series:s,row:r} of rows){
      lines.push([s.label,s.register,s.key,s.date,r.name,r.form,r.identifier,r.status,
        r.listed,r.expiry,r.application,r.sections.join(' | '),s.url,nameNote(r)?'':r.source_name||r.name,reviewNote(r)||r.annotation||'',r.abbreviation||'',r.single_member?'sì':'',r.previous_name||'',r.annotation_type||'',r.annotation_date||'',r.position||'',sourceCodes(r),r.status_text||r.status].map(csvField).join(','));
    }
    const url=URL.createObjectURL(new Blob([lines.join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));
    const a=document.createElement('a');
    a.href=url;
    a.download='societa-white-list.csv';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  const registerLabel=key=>{
    const names={'ordinary':'Ordinaria','provincial':'Provinciale','post-sisma':'Post-sisma','reconstruction':'Ricostruzione','white-list':'White List'};
    const suffix=Object.keys(names).find(s=>key.endsWith('-'+s));
    return suffix?names[suffix]:key;
  };
  const populations=new Map([
    ['listed','Iscritte'],['applicant','Richiedenti'],
    ['listed_and_applicant','Iscritte e richiedenti'],['operational_mixed','Elenco misto']
  ]);
  const observedPositions=new Map([["reggio-emilia-observed-20261221",["reggio-emilia","listed",1000]],
    ["reggio-calabria-observed-20261221",["reggio-calabria","applicant",669]],
    ["livorno-observed-20261221",["livorno","listed",155]],
    ["nuoro-observed-20261221",["nuoro","listed",285]],
    ["pavia-observed-20261221",["pavia","listed",219]],
    ["massa-carrara-observed-20261221",["massa-carrara","listed",130]],
    ["rimini-observed-20261221",["rimini","listed",426]],
    ["treviso-observed-20261221",["treviso","applicant",57]],
    ["teramo-observed-20261221",["teramo","applicant",282]]]);
  // Exact dated pair: this is a documentary total plus a separately checked corporate subset.
  const savonaDated=new Map([
    ['savona-listed',['listed',437,134,'9c836659bdb172982f6f53225de69fd9c356890d1a31687241753af7ed095bfc']],
    ['savona-applicants',['applicant',29,0,'8aa6a54cf13ace64ae60a4a1376b966a8e8acd7500c8a04942fba824bfe21008']]
  ]);
  const oristanoDated=new Map([
    ['oristano-listed',['listed',283,353,117,'ba2ff1df3201e92d3785a6d85815af4bacfe20fead56bd80ffb0c368a3e46880','https://prefettura.interno.gov.it/it/prefetture/oristano/white-list-elenco-imprese-iscritte']],
    ['oristano-applicants',['applicant',19,19,8,'ae36c6de4d7aff793955996d1ccec36444c285373be787d42ea11edada9d0e36','https://prefettura.interno.gov.it/it/prefetture/oristano/white-list-elenco-imprese-richiedenti-iscrizione']]
  ]);
  const veneziaDated=new Map([
    ['venezia-listed',['listed',1499,1615,496,'c27afbd0209b87e69158c39c8119fecb5222e20083d86e29b14c2184ada9e87d']],
    ['venezia-applicants',['applicant',251,307,166,'900b3aad8cca3ad4b3efa919f3d5a72b2bd9ac5bb8997763b1c07af4c25c6194']]
  ]);
  const seriesLabel=s=>s.documentary?(s.population==='listed'?'Iscrizioni':'Domande'):
    `${populations.get(s.population)||s.population} · ${registerLabel(s.register)}`;
  // Keep each residual cohort as one counted group. Expand only the requested
  // page, never reconstruct a document order or give residual rows an ID.
  function reconcile(national,minimal){
    if(national.schema_version!==1||minimal.schema_version!==1)throw Error();
    const consultations=consultationCounts(national,minimal);
    const byKey=new Map(data.series.map(s=>[s.key,s]));
    const groupKeys=new Set(), sources=[], groups=[];
    let corporate=0,residual=0;
    for(const n of national.series){
      const key=n.source_key;
      if(groupKeys.has(key)||!Number.isSafeInteger(n.presences)||n.presences<0)throw Error();
      groupKeys.add(key);
      const item=minimal.series[key];
      if(!item||item.date!==n.reference_date||!date(item.date))throw Error();
      const cells=Object.entries(item.cells);
      let s=byKey.get(key);
      const separate=consultations.get(key)||0;
      if(separate&&s)throw Error('Serie già presente nell’indice');
      if(n.authority_key==='savona'&&n.coverage==='documentary_only'){
        const pin=savonaDated.get(key);
        if(!pin||!s||n.date_basis!=='source_reference'||n.reference_date!=='2026-12-23'||
          n.source_url!=='https://prefettura.interno.gov.it/it/prefetture/savona/evidenza/white-list'||
          n.population_scope!==pin[0]||n.presences!==pin[1]||n.sha256!==pin[3]||
          n.digest_basis!=='raw'||s.rows.length>pin[2]||s.total!==n.presences||
          s.authority!==n.authority_key||s.register!==n.register_key||s.population!==pin[0]||
          s.date!==n.reference_date||s.url!==n.source_url||
          s.rows.some(row=>!['listed','renewal_update_in_progress'].includes(row.status))||
          cells.length!==1||item.cells[pin[0]==='applicant'?'documented_request':'withheld']!==n.presences-s.rows.length)throw Error();
      }else if(n.authority_key==='oristano'&&n.coverage==='documentary_only'){
        const pin=oristanoDated.get(key);
        if(!pin||!s||n.date_basis!=='source_reference'||n.reference_date!=='2026-12-09'||
          n.source_url!==pin[5]||n.population_scope!==pin[0]||n.presences!==pin[1]||n.sha256!==pin[4]||
          n.digest_basis!=='raw'||s.rows.length>pin[3]||s.total!==pin[2]||
          s.authority!==n.authority_key||s.register!==n.register_key||s.population!==pin[0]||
          s.date!==n.reference_date||s.url!==n.source_url||
          s.rows.some(row=>row.status!==(pin[0]==='listed'?'listed':'pending'))||
          cells.length!==1||item.cells[pin[0]==='applicant'?'documented_request':'withheld']!==n.presences-s.rows.length)throw Error();
      }else if(n.authority_key==='venezia'&&n.coverage==='documentary_only'){
        const pin=veneziaDated.get(key);
        if(!pin||!s||n.date_basis!=='source_reference'||n.reference_date!=='2026-12-18'||
          n.source_url!=='https://prefettura.interno.gov.it/it/prefetture/venezia/evidenza/white-list'||
          n.population_scope!==pin[0]||n.presences!==pin[1]||n.sha256!==pin[4]||
          n.digest_basis!=='raw'||s.rows.length>pin[3]||s.total!==pin[2]||
          s.authority!==n.authority_key||s.register!==n.register_key||s.population!==pin[0]||
          s.date!==n.reference_date||s.url!==n.source_url||
          s.rows.some(row=>row.status!==(pin[0]==='listed'?'listed':'pending'))||
          cells.length!==1||item.cells[pin[0]==='applicant'?'documented_request':'withheld']!==n.presences-s.rows.length)throw Error();
      }else if(n.coverage==='documentary_only'&&s){
        const label={listed:'documented_listing',applicant:'documented_request'}[n.population_scope];
        const pinned=observedPositions.get(key);
        const matches=pinned&&pinned[0]===n.authority_key&&pinned[1]===n.population_scope&&pinned[2]===n.presences;
        if(n.date_basis!=='observation'||(pinned?(!matches||n.reference_date!=='2026-12-21'||s.rows.length!==n.presences):
           n.authority_key!=='salerno'||n.reference_date!=='2026-12-26')||
           s.authority!==n.authority_key||s.register!==n.register_key||s.population!==n.population_scope||
           s.date!==n.reference_date||s.total!==n.presences||s.url!==n.source_url||!label||
           s.rows.some(row=>row.status!==label))throw Error();
      }else if(n.coverage==='documentary_only'){
        const status={listed:'documented_listing',applicant:'documented_request'}[n.population_scope];
        const remaining=n.presences-separate;
        if(s||!status||!official(n.source_url)||n.date_basis!=='observation'||n.presences<10||
           cells.length!==(remaining?1:0)||(remaining&&item.cells[status]!==remaining))throw Error();
        s={key,label:n.authority_name,authority:n.authority_key,date:n.reference_date,documentary:true,
          total:n.presences,rows:[],url:n.source_url,population:n.population_scope,register:n.register_key};
        if(separate)groups.push({series:s,consultation:true,n:separate});
      }else if(!s||s.authority!==n.authority_key||s.register!==n.register_key||s.population!==n.population_scope||
          s.date!==n.reference_date||n.presences!==(n.coverage==='corporate_only'?s.rows.length:s.total))throw Error();
      let count=s.rows.length+separate;
      corporate+=count;
      for(const [status,size] of cells){
        if(!Number.isSafeInteger(size)||size<1||size>n.presences||(status!=='withheld'&&size<10)||
          (status==='withheld'&&cells.length!==1)||(!s.documentary&&status!=='withheld'&&!Object.hasOwn(statuses,status)))throw Error();
        groups.push({series:s,row:{status},anonymous:true,n:size});
        residual+=size;
        count+=size;
      }
      if(count!==n.presences)throw Error();
      sources.push(s);
    }
    if(groupKeys.size!==Object.keys(minimal.series).length||corporate!==minimal.corporate||
      residual!==minimal.minimal||corporate+residual!==national.total)throw Error();
    return {sources,groups,consultations};
  }

  function positions(view,national,minimal,metadata=national){
    const {sources,groups,consultations}=national?reconcile(national,minimal):{sources:data.series,groups:[]};
    const hasPages=Boolean(consultations?.size);
    if(national){
      const coverageButton=$('#national-coverage');
      coverageButton.dataset.totals=`${fmt(minimal.corporate)} schede consultabili · ${fmt(minimal.minimal)} minimizzate · ${fmt(national.total)} presenze`;
    }
    const selected=new Set(sources.map(s=>s.key));
    const pool=[...keys].every(key=>selected.has(key))?entries:entries.filter(e=>selected.has(e.series.key));
    // Never carry date semantics or partial coverage over to another edition.
    const dates=new Map();
    if(metadata?.schema_version===1&&Array.isArray(metadata.series)){
      const byKey=new Map(sources.map(s=>[s.key,s]));
      for(const row of metadata.series){
        const s=byKey.get(row?.source_key);
        if(s&&s.authority===row.authority_key&&s.register===row.register_key&&
           s.population===row.population_scope&&s.date===row.reference_date)dates.set(s.key,row);
      }
    }
    const isObserved=s=>dates.get(s.key)?.date_basis==='observation'||observedPositions.has(s.key)&&s.date==='2026-12-21'||s.key.startsWith('salerno-')&&s.date==='2026-12-26';
    const datePrefix=s=>isObserved(s)?'Fonte consultata il ':'';
    const labelsByStatus=national?{...statuses,withheld:'Stato non esposto',
      documented_request:'Domanda documentata',documented_listing:'Iscrizione riportata'}:statuses;
    // The field already says "Prefettura": list the places, so names fit on a phone.
    const authorities=uniqueOptions(sources,'authority','label').map(([key,label])=>
      [key,label.replace(/^Prefettura (?:di |del |della )?/,'').replace(/^dell['’]Aquila$/,'L’Aquila')])
      .sort((a,b)=>compare(a[1],b[1]));
    const filters=positionFilters;
    const years=[...new Set(sources.map(s=>s.date.slice(0,4)))].sort().reverse();
    let forms=[...foldedForms.keys()].filter(Boolean).sort(compare);
    let knownSections=allSections;
    if(pool!==entries||forms.some((form,i)=>i>0&&!compare(forms[i-1],form))){
      const knownForms=new Set();
      knownSections=0;
      for(const {row,sectionMask} of pool){
        if(row.form)knownForms.add(row.form);
        knownSections|=sectionMask;
      }
      forms=[...knownForms].sort(compare);
    }
    const sections=[...sectionBits.keys()].filter(v=>knownSections&sectionBits.get(v));
    const grouped=()=>Boolean(national)&&['compact','grouped'].includes(filters.kind);
    const unknown=()=>!authorities.some(([key])=>key===presenceAuthority)&&presenceAuthority!=='all';
    const pager=(bottom=false)=>`<nav class="pos-pager" aria-label="Paginazione ${bottom?'finale':'iniziale'}">
      <span class="pos-balance">
        <b ${bottom?'id="pos-range-bottom"':'id="pos-count" role="status" aria-atomic="true"'}></b><span ${bottom?'':'aria-hidden="true"'}><span class="pos-unit"></span><span class="pos-presences"></span></span>
      </span>
      <div class="pos-page-actions"><button class="btn" id="pos-prev${bottom?'-bottom':''}" type="button" aria-label="Precedente"><span>Precedente</span></button>
      ${bottom?'':'<label for="pos-page">Pagina</label><input id="pos-page" type="number" min="1" value="1" required inputmode="numeric"><button class="btn" id="pos-go" type="button">Vai</button>'}
      <button class="btn" id="pos-next${bottom?'-bottom':''}" type="button" aria-label="Successiva"><span>Successiva</span></button></div></nav>`;
    view.innerHTML=`
      <div class="toolbar pos-filters" role="search" aria-label="Cerca nel registro">
        <label class="pos-search"><span>Cerca impresa</span><input id="pos-query" type="search" aria-controls="pos-list" autocomplete="off" enterkeyhint="search" spellcheck="false" placeholder="Impresa, codice o Prefettura"></label>
        <div class="authority-control"><label>Prefettura<select id="national-authority">${option('all','Tutte',presenceAuthority)}
          ${authorities.map(([k,v])=>option(k,v,presenceAuthority)).join('')}
          ${unknown()?option(presenceAuthority,'Fonte non disponibile',presenceAuthority):''}</select></label>
        <button id="pos-find" class="btn" aria-label="Cerca Prefettura" title="Cerca Prefettura" aria-haspopup="dialog" aria-controls="pos-picker"><svg aria-hidden="true" width="21" height="21" viewBox="0 0 20 20"><circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 12L18 18" stroke="currentColor" stroke-width="3"/></svg></button></div>
        <label>Stato<select id="pos-state">${option('','Tutti gli stati',filters.state)}<option hidden value="multiple" id="pos-multiple"></option>${Object.entries(labelsByStatus).map(([v,l])=>option(v,l,filters.state)).join('')}</select></label>
        <button class="btn" id="pos-clear" type="button">Azzera</button>
        <label id="company-series-filter" hidden>Elenco<select id="company-series"></select></label>
      </div>
      <div class="pos-desk">
        <div class="pos-more">
          <details class="pos-extra" id="pos-extra">
            <summary><svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 5h18l-7 8v6l-4 2v-8Z"/></svg>Filtri<span id="pos-active"></span></summary>
            <div class="toolbar">
              <label ${national?'':'hidden'}>Schede<select id="pos-kind"><option value="compact">Compatta</option><option value="all">${hasPages?'Espandi minimizzate':'Singole posizioni'}</option><option value="company">Societarie</option>${hasPages?'<option value="consultation">Schede per elenco</option>':''}<option value="minimal">Minimizzate</option><option value="grouped">Minimizzate raggruppate</option></select></label>
              <label>Forma giuridica <select id="pos-form">${option('','Tutte',filters.form)}${forms.map(v=>option(v,v,filters.form)).join('')}</select></label>
              <label>Sezione riportata <select id="pos-section">${option('','Tutte',filters.section)}${sections.map(v=>option(v,v,filters.section)).join('')}</select></label>
              <label>Anno della fonte<select id="pos-year">${option('','Tutti',filters.year)}${years.map(y=>option(y,y,filters.year)).join('')}</select></label>
              <span>Cerca anche «sezione V». Le sezioni possono includere attività solo richieste.</span>
              <label>Fonte dal<input type="date" id="pos-from" aria-describedby="pos-date-error"></label>
              <label>Fonte al<input type="date" id="pos-to" aria-describedby="pos-date-error"></label>
              <p id="pos-date-error" role="alert"></p>
            </div>
            <fieldset id="pos-states"><legend>Stati nella fonte</legend>
              ${Object.entries(labelsByStatus).map(([v,l])=>`<label><input type="checkbox" value="${esc(v)}">${esc(l)}</label>`).join('')}
            </fieldset>
            <button type="button" class="btn" id="pos-done"></button>
          </details>
          <button type="button" id="pos-density"></button>
          <button type="button" aria-expanded="false" aria-controls="pos-options" id="pos-tools" title="Ordina e impagina" aria-label="Ordina e impagina"><svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 4v16m-4-4 4 4 4-4M13 5h9m-9 6h6m-6 6h3"/></svg></button>
          <button id="company-csv" type="button"><svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/></svg></button>
        </div>
        <div class="pos-options" id="pos-options">
          <label>Ordina per <select id="pos-sort"><option value="name">Nome A–Z</option><option value="reverse">Nome Z–A</option><option value="date">Data più recente</option><option value="oldest">Data meno recente</option><option value="authority">Prefettura A–Z</option><option value="backward">Prefettura Z–A</option></select></label>
          <label>Righe <select id="pos-size"><option>25</option><option>50</option><option>100</option></select></label>

          <a href="#privacy">Riuso e rettifiche</a>
        </div>
      </div>
      <dialog id="pos-picker" aria-labelledby="pos-picker-title">
        <div><b id="pos-picker-title">Cerca Prefettura</b><button class="btn" id="pos-close-picker" aria-label="Chiudi selettore">×</button></div>
        <input id="pos-lookup" autocomplete="off" type="search" aria-label="Nome Prefettura" aria-controls="pos-choices" placeholder="Digita il nome…" autofocus>
        <div id="pos-choice-count" role="status" aria-atomic="true"></div>
        <div id="pos-choices"></div>
      </dialog>
      <div id="pos-chips"></div>
      <div id="pos-coverage"></div>
      <div id="pos-results-title" role="region" aria-label="Risultati della ricerca" aria-describedby="pos-count" tabindex="-1">${pager()}</div>
      <div class="pos-table-head"><button data-sort="name reverse">Società / posizione</button><button data-sort="authority backward">Prefettura</button><span>Stato riportato</span><button data-sort="date oldest">Data della fonte</button></div>
      <div id="pos-list"></div>${pager(true)}`;
    const info=`
        <div id="company-coverage"></div>
        <p>La selezione delle imprese è parziale. Un’impresa può comparire in più elenchi. Gli stati si riferiscono all’edizione indicata. Non documentano di per sé il motivo di un provvedimento. Verifica la posizione attuale presso la Prefettura.</p>
        <p>Le denominazioni riportano il testo della fonte. Un campo vuoto indica che il dato non è stato verificato per questa scheda. L’ID presenza identifica una riga di un’edizione. I codici di fonte non provano che due righe riguardino la stessa impresa. La vista compatta raggruppa le schede minimizzate identiche.</p>
        <p>Il CSV include le schede filtrate dell’indice societario su tutte le pagine. Importa il codice come testo per conservare gli zeri iniziali. La scheda distingue la data dell’elenco dalla consultazione della fonte.</p>
        <a id="company-json" href="data/companies.json" download>JSON dell’indice societario</a> · <a href="#history">Storico</a>
      `;
    const sourcePanel=$('#national-sources');
    if(!national)sourcePanel.innerHTML=`<details class="national-sources" id="company-info"><summary>Fonti e file</summary>${info}</details>`;
    const el=id=>view.querySelector('#pos-'+id);
    const authority=$('#national-authority');
    const seriesSelect=$('#company-series');
    let pages=1,companies=[],local=[];
    function coverage(){
      const all=presenceAuthority==='all';
      local=all?sources:sources.filter(s=>s.authority===presenceAuthority);
      $('#company-series-filter').hidden=all||local.length<2;
      if(!local.some(s=>s.key===filters.series))filters.series='all';
      seriesSelect.innerHTML=option('all','Tutti gli elenchi',filters.series)+
        (all?'':local.map(s=>option(s.key,seriesLabel(s),filters.series)).join(''));
      const scoped=local.filter(s=>filters.series==='all'||filters.series===s.key);
      const linked=scoped.filter(s=>consultations?.has(s.key));
      const separate=linked.reduce((sum,s)=>sum+consultations.get(s.key),0);
      const n=scoped.reduce((sum,s)=>sum+s.rows.length,separate);
      const keys=new Set(scoped.map(s=>s.key));
      const residual=groups.reduce((sum,g)=>sum+(g.anonymous&&keys.has(g.series.key)?g.n:0),0);
      const current='#registry'+(all?'':'/'+presenceAuthority);
      const partial=!all&&scoped.length>0&&scoped.every(s=>dates.get(s.key)?.coverage==='corporate_only');
      const sourceRows=scoped.reduce((sum,s)=>sum+s.total,0);
      const unit=scoped.length===1&&scoped[0].population==='applicant'?'domande':'righe nei documenti';
      const documents=scoped.length>0&&scoped.every(s=>s.documentary);
      const documentary=!all&&scoped.some(s=>dates.get(s.key)?.coverage==='documentary_only');
      const totals=partial?`${fmt(n)} schede pubblicabili su ${fmt(sourceRows)} ${unit} · Copertura parziale`:
        national?`${fmt(n)} schede consultabili · ${fmt(residual)} minimizzate · ${fmt(n+residual)} presenze`:
        `${fmt(n)} schede consultabili`;
      el('coverage').classList.toggle('partial',partial||documentary);
      el('coverage').hidden=Boolean(national&&!partial&&!documentary);
      const datedDocumentary=documentary&&scoped.every(s=>savonaDated.has(s.key)||oristanoDated.has(s.key)||veneziaDated.has(s.key));
      el('coverage').innerHTML=separate&&!all?
        `<strong>${totals}</strong> · Copertura parziale. Stato attuale non verificato.
         ${linked.map(s=>consultationLink(dates.get(s.key),consultations.get(s.key))).join('')}
         <div>Le schede per elenco sono escluse dalla ricerca per nome e dai file dell’indice.</div>`:datedDocumentary?
        `<strong>${national?totals:`${fmt(n)} schede pubblicabili su ${fmt(sourceRows)} ${unit}`}</strong> · Copertura parziale. Stato attuale non verificato.`+(national?'':` · <a href="${esc(current)}">Mostra tutte le posizioni</a>`):documentary?
        '<strong>Copertura parziale.</strong> Stato attuale non verificato.':
        `<strong>${totals}</strong>`+
          (national?'':` · <a href="${esc(current)}">Mostra tutte le posizioni</a>`);
      const corp=(national?scoped:local).filter(s=>!s.documentary);
      if(national){
        const open=sourcePanel.querySelector('details')?.open;
        sourcePanel.innerHTML=presencePanel(filters.series,new Map(corp.map(s=>[s.key,s])),consultations);
        sourcePanel.querySelector('details').open=Boolean(open);
        sourcePanel.querySelector('[data-coverage]').onclick=()=>$('#national-coverage').click();
        sourcePanel.querySelector('[data-archive]').onclick=()=>$('#open-archive').click();
        $('#company-information').innerHTML=(documents?'<div id="company-coverage"></div>':info)+
          (separate?`<p>${fmt(separate)} schede sono consultabili esclusivamente per elenco. Le denominazioni restano fuori dalla ricerca nazionale e dai file dell’indice.</p>`:'');
        el('query').closest('label').hidden=documents&&!filters.query;
        for(const key of ['form','section']){
          el(key).closest('label').hidden=documents&&!filters.form&&!filters.section;
        }
        el('extra').querySelector('.toolbar span').hidden=documents;
        el('states').hidden=el('state').closest('label').hidden=documents&&!filters.state&&!filters.states.length;
        $('#company-csv').hidden=documents;

        el('kind').querySelector('[value="company"]').disabled=documents&&filters.kind!=='company';
      }
      const sourceDates=[...new Set(corp.map(s=>s.date))].sort();
      const observedOnly=corp.every(isObserved);
      const unknownDates=corp.some(s=>!['observation','source_reference'].includes(dates.get(s.key)?.date_basis));
      const referencesOnly=corp.every(s=>dates.get(s.key)?.date_basis==='source_reference');
      const when=!sourceDates.length?'':sourceDates.length===1?
        (observedOnly?'Data di osservazione ':referencesOnly?'Data di riferimento ':'Data ')+displayDate(sourceDates[0]):
        (observedOnly?'Osservazioni dal ':'Date dal ')+displayDate(sourceDates[0])+' al '+displayDate(sourceDates.at(-1));
      const rows=corp.reduce((sum,s)=>sum+s.rows.length,0);
      const total=corp.reduce((sum,s)=>sum+s.total,0);
      const requests=local.find(s=>s.population==='applicant'&&!s.rows.length);
      $('#company-coverage').innerHTML=corp.length?
        `<b>${fmt(rows)} schede ${separate?'nell’indice societario':'consultabili'}</b> su ${fmt(total)} righe delle fonti · ${esc(when)}`+
        (unknownDates?' <p>Per alcune date non è disponibile la distinzione tra riferimento e osservazione.</p>':'')+
        (presenceAuthority==='venezia'&&corp.some(s=>s.date==='2026-12-18')?
          '<p>Selezione parziale del 18 dicembre. 172 gruppi con struttura o lettura discordante esclusi dal conteggio nazionale; le ripetizioni per attività restano distinte.</p>':'')+
        (presenceAuthority==='oristano'&&corp.some(s=>s.date==='2026-12-09')?
          '<p>Selezione parziale del 9 dicembre. Una società può comparire in più sezioni. Sono escluse le 70 posizioni del foglio senza intestazioni certe.</p>':'')+
        (presenceAuthority==='savona'&&requests&&corp.every(s=>['2026-12-03','2026-12-18','2026-12-23'].includes(s.date))?
          `<p>Selezione parziale. Sono escluse le posizioni scadute o dubbie e tutte le ${fmt(requests.total)} richieste con esito da verificare.</p>`:'')+
        (presenceAuthority==='taranto'?' · <a href="#taranto">Confronta le edizioni</a>':'')+
        (all||!national?'':` · <a id="company-permalink" href="#societa/${esc(presenceAuthority)}">Società della Prefettura</a>`)+
        (all||national?'':`<ul class="company-editions">${corp.map(s=>`<li>${source(s,seriesLabel(s))} · ${datePrefix(s)}<time datetime="${esc(s.date)}">${esc(displayDate(s.date))}</time> · ${fmt(s.rows.length)} presenze su ${fmt(s.total)} righe</li>`).join('')}</ul>`):
        scoped.some(s=>s.documentary)?'':'Nessuna serie societaria disponibile per questa Prefettura.';
    }
    const sorters=[...view.querySelectorAll('[data-sort]')];
    for(const button of sorters){
      button.onclick=()=>{
        const [first,second]=button.dataset.sort.split(' ');
        el('sort').value=filters.sort===first?second:first;
        el('sort').onchange();
      };
    }
    const authorityNames=new Map(authorities);
    const picker=el('picker');
    const lookup=el('lookup');
    const choices=el('choices');
    const findAuthority=()=>{
      const tokens=fold(lookup.value).trim().split(/[^a-z0-9]+/).filter(Boolean);
      const list=[['all','Tutte le Prefetture'],...authorities].filter(([key,name])=>{
        const words=key==='all'?'tutte':fold(name+' '+key);
        return tokens.every(t=>words.includes(t));
      });
      const notice=!tokens.length?'':!list.length?'Nessuna Prefettura trovata':
        list.length===1?'1 risultato':fmt(list.length)+' risultati';
      if(el('choice-count').textContent!==notice)el('choice-count').textContent=notice;
      choices.innerHTML=list.map(([k,v])=>`<button type="button" data-choice="${esc(k)}" aria-pressed="${k===presenceAuthority}">${esc(v)}</button>`).join('');
      choices.scrollTop=0;
    };
    el('find').onclick=()=>{lookup.value='';findAuthority();picker.showModal();lookup.focus()};
    // On phones the sticky search field can cover controls reached by Shift+Tab
    // or when focus returns from the picker. Native scrolling ignores that overlap.
    const search=el('query');
    view.querySelector('.pos-filters').addEventListener('focusin',({target})=>{
      if(target===search||!target.matches(':focus-visible')||getComputedStyle(search.parentElement).position!=='sticky')return;
      if(target.getBoundingClientRect().top<search.getBoundingClientRect().bottom)target.scrollIntoView({block:'center'});
    });
    lookup.oninput=findAuthority;
    picker.onkeydown=e=>{
      if(e.isComposing)return;
      // A search input otherwise consumes the first Escape to clear its text.
      if(e.key==='Escape'){e.preventDefault();e.stopPropagation();picker.close();return}
      if(e.key==='Enter'&&e.target===lookup){e.preventDefault();choices.querySelector('button')?.click()}
      if(e.key==='ArrowDown'||e.key==='ArrowUp'){
        e.preventDefault();
        const next=e.target===lookup?choices.querySelector('button'):
          e.key==='ArrowDown'?e.target.nextElementSibling:e.target.previousElementSibling||lookup;
        next?.focus();
      }
    };
    choices.onclick=e=>{
      const btn=e.target.closest('button');
      if(!btn)return;
      picker.close();
      changeAuthority(btn.dataset.choice);
    };
    el('close-picker').onclick=()=>picker.close();
    const density=el('density');
    function showDensity(){
      const roomy=document.documentElement.dataset.density==='roomy';
      density.title=roomy?'Passa alla vista compatta':'Passa alla vista comoda';
      density.setAttribute('aria-pressed',String(roomy));
      density.setAttribute('aria-label','Righe comode');
    }
    showDensity();
    density.onclick=()=>{
      const next=document.documentElement.dataset.density==='roomy'?'compact':'roomy';
      document.documentElement.dataset.density=next;
      saveDisplay('density',next);
      showDensity();
    };
    const checks=[...el('states').querySelectorAll('input')];
    function showStates(){
      const multiple=filters.states.length>1;
      el('multiple').hidden=true;
      el('multiple').disabled=true;
      el('multiple').textContent=filters.states.length+' stati';
      el('state').value=multiple?'multiple':filters.state;
      for(const check of checks)check.checked=filters.states.includes(check.value)||filters.state===check.value;
    }
    el('states').onchange=()=>{
      const active=checks.filter(c=>c.checked).map(c=>c.value);
      if(active.length&&filters.kind==='consultation')el('kind').value=filters.kind='compact';
      filters.state=active.length===1?active[0]:'';
      filters.states=active.length>1?active:[];
      filters.page=0;showStates();filter();
    };
    for(const id of ['from','to']){
      const input=el(id);
      input.value=filters[id];
      input.onchange=()=>{
        filters[id]=input.value;
        filters.page=0;filter();
      };
    }
    el('done').onclick=()=>{el('extra').open=false;jump(0)};
    function chips(){
      const parts=[];
      const add=(key,label)=>parts.push(`<button type="button" data-remove="${key}" aria-label="Rimuovi ${esc(label)}">${esc(label)} ×</button>`);
      if(presenceAuthority!=='all')add('authority',authorityNames.get(presenceAuthority)||'Prefettura');
      if(filters.series!=='all')add('series',seriesSelect.selectedOptions[0].textContent);
      if(filters.state)add('state',labelsByStatus[filters.state]);
      for(const k of filters.states)add('state-'+k,labelsByStatus[k]);
      if(filters.kind!=='compact'&&national)add('kind',el('kind').selectedOptions[0].textContent);
      if(filters.form)add('form',filters.form);
      if(filters.section)add('section','Sezione '+filters.section);
      if(filters.year)add('year',filters.year);
      if(filters.from)add('from','Dal '+displayDate(filters.from));
      if(filters.to)add('to','Al '+displayDate(filters.to));
      el('active').textContent=parts.length?' ('+parts.length+')':'';
      const html=parts.join('');
      if(el('chips').innerHTML!==html)el('chips').innerHTML=html;
    }
    el('chips').onclick=e=>{
      const k=e.target.dataset.remove;
      if(!k)return;
      if(k==='authority')changeAuthority('all');
      else if(k.startsWith('state-')){
        const check=checks.find(c=>c.value===k.slice(6));
        check.checked=false;el('states').onchange();
      }else{
        filters[k]=positionDefaults()[k];
        filters.page=0;sync();
      }
      (el('chips').querySelector('button')||el('extra').querySelector('summary')).focus({preventScroll:true});
    };
    // Offset maps exist only for the visible page. Escape the original spelling, including punctuation.
    let tokens=[];
    function highlighted(value){
      if(!tokens.length)return esc(value);
      const chars=Array.from(value),hits=new Set();
      for(const compact of [false,true]){
        const offsets=[];
        let normal='';
        chars.forEach((c,i)=>{
          const part=compact?fold(c).replace(/[^a-z0-9]/g,''):fold(c);
          normal+=part;
          for(let j=0;j<part.length;j++)offsets.push(i);
        });
        for(const term of tokens){
          const key=compact?term.replace(/[^a-z0-9]/g,''):term;
          if(!key||compact&&!/[a-z]/.test(key))continue;
          for(let pos=normal.indexOf(key);pos>=0;pos=normal.indexOf(key,pos+key.length)){
            for(let i=offsets[pos];i<=offsets[pos+key.length-1];i++)hits.add(i);
          }
        }
      }
      if(!hits.size)return esc(value);
      return chars.map((c,i)=>(hits.has(i)&&!hits.has(i-1)?'<mark>':'')+esc(c)+(hits.has(i)&&!hits.has(i+1)?'</mark>':'')).join('');
    }
    function head(name,s,key,opensFile=false){
      const status=labelsByStatus[key];
      const shortStatus=({documented_listing:'Iscrizione',documented_request:'Domanda',pending:'Domanda'})[key]||status;
      const day=esc(displayDate(s.date));
      const dateLabel=datePrefix(s)+displayDate(s.date);
      return `<summary class="pos-row-summary"${opensFile&&dialog.showModal?' aria-haspopup="dialog" aria-controls="company-dossier"':''} aria-label="${esc(name+' · Prefettura: '+s.label+' · Stato: '+status+' · Data della fonte: '+dateLabel)}">
        <strong class="pos-name">${highlighted(name)}</strong><span class="pos-authority">${highlighted(authorityNames.get(s.authority)||s.label)}</span>
        <span class="pos-status" data-status="${esc(key)}">${esc(shortStatus)}</span><span class="pos-date">${day}</span></summary>`;
    }
    function card({series:s,row:r,anonymous,consultation,n}){
      if(consultation){
        const role=s.population==='listed'?'Elenco iscritte':'Domande';
        const label=`Consulta ${fmt(n)} schede`;
        return `<a class="pos-row-summary consultation-card" href="data/consultazione/${esc(s.key)}.html"
          aria-label="${esc(label+' · '+s.label+' · '+role+' · Osservazione del '+displayDate(s.date))}">
          <strong class="pos-name">${label}</strong><span class="pos-authority">${esc(authorityNames.get(s.authority))}</span>
          <span class="pos-status">${role}</span><span class="pos-date">${esc(displayDate(s.date))}</span></a>`;
      }
      if(anonymous)return `<details class="minimal-card">${head(grouped()?fmt(n)+(n===1?' presenza minimizzata':' presenze minimizzate'):'Presenza minimizzata',s,r.status)}
        <div class="pos-fields"><span>${esc(s.documentary?"Copertura parziale · stato attuale non verificato":seriesLabel(s))}</span><span>${esc(datePrefix(s)+displayDate(s.date))}</span><span>${esc(s.key)}</span>
        ${r.status==='documented_request'||r.status==='pending'?'<span>Una domanda non attesta un’iscrizione.</span>':''}
        <span>${grouped()?'':fmt(n)+' presenze con questi stessi campi. '}Nessun identificativo individuale.</span>
        <span>${source(s,s.documentary&&s.url.includes('/sites/default/files/')?'Documento ufficiale':'Pagina della Prefettura')}</span>
        ${grouped()&&n>1?'<button class="btn" type="button" data-expand-group>Mostra le singole posizioni</button>':''}</div></details>`;
      const dates=[['Iscrizione',r.listed],['Scadenza',r.expiry],['Domanda',r.application]].filter(([,d])=>d)
        .map(([label,d])=>`<span>${label} <b>${esc(displayDate(d))}</b></span>`).join('');
      return `<details>${head(r.name||(nameNote(r)?'Denominazione da verificare':'Denominazione omessa'),s,r.status,true)}
        <div class="pos-fields">${r.position?'<span>ID presenza <b>'+esc(r.position)+'</b></span><span>Identificativi di fonte <b>'+esc(sourceCodes(r)||'Non esposti')+'</b></span><span>Stato nell’edizione <b>'+esc(r.status_text===r.status?statuses[r.status]:r.status_text)+'</b></span>':'<span>Codice societario <b>'+esc(r.identifier)+'</b></span>'}<span>${esc(r.form||'Forma non determinata')}${r.single_member?' unipersonale':''}</span>
        ${reviewNote(r)?'<span>'+esc(reviewNote(r))+'</span>':''}
        ${r.abbreviation?'<span>Abbreviazione <b>'+esc(r.abbreviation)+'</b></span>':''}
        ${r.previous_name?'<span>Denominazione precedente <b>'+esc(r.previous_name)+'</b></span>':''}
        ${r.annotation&&!r.previous_name?'<span>Annotazione societaria <b>'+esc(r.annotation)+'</b></span>':''}
        ${r.annotation_date?'<span>Data annotazione <b>'+esc(r.annotation_date)+'</b></span>':''}
        ${r.source_name&&r.source_name!==r.name?'<span>Testo della fonte <b>'+esc(r.source_name)+'</b></span>':''}
        ${r.status==='documented_request'&&observedPositions.has(s.key)?'<span>Domanda riportata · esito non verificato</span>':r.status==='documented_request'?'<span>Prima istanza · stato attuale non indicato</span>':''}
        <span>${esc(seriesLabel(s))}</span>${dates}
        ${r.sections.length?'<span>Sezioni '+esc(r.sections.join(' · '))+'</span>':''}
        <span>${source(s,'Fonte ufficiale')} · ${esc(datePrefix(s)+displayDate(s.date))}</span></div></details>`;
    }
    // Neither documentary links nor minimised groups have a dossier in the index.
    const visible=[];
    const mark=name=>document.querySelector('.menubar [data-view="'+name+'"] .pixel')?.outerHTML||'';
    const folder='<svg aria-hidden="true" viewBox="0 0 24 24" shape-rendering="crispEdges"><path fill="#102046" d="M0 5h10v2h12v5h2v3h-1v3h-1v4H0Z"/><path fill="#efab21" d="M1 6h8v2h12v5H3v4H1Z"/><path fill="#263860" d="M4 2h12v2h2v2h2v10H4Z"/><path fill="#fff" d="M5 3h10v4h4v8H5Z"/><path fill="#3265b0" d="M7 5h6v1H7Zm0 3h10v1H7Zm0 2h9v1H7Z"/><path fill="#ffe269" d="M4 13h19v2h-1v3h-1v3H2v-3h1v-3h1Z"/></svg>';
    const dialog=document.createElement('dialog');
    dialog.className='dossier';
    dialog.id='company-dossier';
    dialog.setAttribute('aria-labelledby','dossier-name');
    view.append(dialog);
    const wide=matchMedia('(min-width:1024px)');
    let origin,activeTab=0;
    function restore(){
      origin?.removeAttribute('aria-current');
      if(origin?.isConnected&&view.getClientRects().length){
        origin.focus({preventScroll:true});
        origin.scrollIntoView({block:'nearest'});
      }
    }
    dialog.onclose=()=>{if(!dialog.open)restore()};
    // A native modal on small screens, a non-modal inspector alongside the list on desktop.
    function present(){
      if(wide.matches)dialog.show();
      else dialog.showModal();
    }
    const resize=()=>{
      if(dialog.open){dialog.close();present()}
    };
    dialog.addEventListener('close',()=>{if(!dialog.open)wide.removeEventListener('change',resize)});
    view.addEventListener('keydown',event=>{
      if(!dialog.open||picker.open||document.querySelector('.register-notice[open]')||event.altKey||event.metaKey||event.ctrlKey||event.shiftKey||
        event.target.closest('input,select,textarea'))return;
      if(event.key==='Escape'){event.preventDefault();dialog.close();return}
      if(event.key==='ArrowLeft'||event.key==='ArrowRight'){
        event.preventDefault();
        dialog.querySelector(event.key==='ArrowLeft'?'[data-prev]':'[data-next]').click();
      }
    });
    const field=(label,value)=>value?'<div><dt>'+esc(label)+'</dt><dd>'+esc(value)+'</dd></div>':'';
    function dossier(index,tab=0){
      const {row:r,series:s}=visible[index];
      const events=[
        ['Domanda',r.application,'application'],['Iscrizione',r.listed,'listed'],
        ['Scadenza indicata',r.expiry,'expiry']
      ].filter(([,d])=>d).sort((a,b)=>a[1].localeCompare(b[1]));
      const observed=isObserved(s);
      const basis=observed?'Consultazione della fonte':'Data dell’elenco';
      const pdf=/\.pdf$/i.test(s.url);
      const direct=pdf||s.url.includes('/sites/default/files/')||/\.(?:xlsx?|ods|csv)$/i.test(s.url);
      const destination=pdf?'Apri PDF':direct?'Apri file':s.url.includes('regione.vda.it/')?'Regione':'Prefettura';
      const missing=['pending','documented_request'].includes(r.status)?
        'Data della domanda non riportata.':'Nessuna data individuale riportata.';
      const docIcon='<svg class="pixel" aria-hidden="true" viewBox="0 0 24 24" shape-rendering="crispEdges"><path fill="#102046" d="M3 1h12l6 6v16H3z"/><path fill="#fff" d="M4 2h10v6h6v14H4z"/><path fill="#8bbaf0" d="M15 3v4h4z"/><path fill="#2656a0" d="M6 5h6v1H6zm0 5h12v1H6zm0 3h12v1H6zm0 3h8v1H6z"/><path fill="#b02d20" d="M12 17h10v5H12z"/><path fill="#fff" d="M14 19h6v1h-6z"/></svg>';
      const caption=(picture,title,subtitle)=>`<div class="file-caption">${picture}<div><h3>${esc(title)}</h3><small>${esc(subtitle)}</small></div></div>`;
      const sourceDate=`<div class="source-date">${docIcon}<span>${basis}</span><time datetime="${esc(s.date)}">${esc(displayDate(s.date))}</time></div>`;
      const stamp=datePrefix(s)+displayDate(s.date);
      const note=r.status==='pending'||r.status==='documented_request'?
        'Una domanda non attesta un’iscrizione.':'Verifica la validità attuale presso la Prefettura.';
      const sourceTitle=pdf?'Documento PDF':direct?'Documento ufficiale':'Pagina della '+destination;
      const sourceHint=direct?s.label:'Nessun link diretto al file';
      const action=source(s,destination+' ↗');
      function published(){
        // Keep the approved fields. The source link is already in the fixed footer.
        const fields=el('list').children[index].querySelector('.pos-fields').cloneNode(true);
        fields.querySelector('a')?.closest('span')?.remove();
        return fields.outerHTML;
      }
      const tabs=['Sintesi','Date','Fonti'];
      const panels=[
        ()=>`<section>
          <h3 class="pos-status" data-status="${esc(r.status)}">${esc(labelsByStatus[r.status])}</h3>
          <small>${esc(isObserved(s)?stamp:'Fonte del '+stamp)}</small>
          ${events.length?'':'<p class="missing-date">'+missing+'</p>'}${['pending','documented_request'].includes(r.status)?'<p>Una domanda non attesta un’iscrizione.</p>':''}<dl class="key-dates">${field('Domanda',r.application&&displayDate(r.application))}
          ${field('Iscrizione',r.listed&&displayDate(r.listed))}
          ${field('Scadenza indicata',r.expiry&&displayDate(r.expiry))}</dl>
          ${r.status==='documented_request'&&observedPositions.has(s.key)?'Domanda riportata · esito non verificato':r.status==='documented_request'?'Prima istanza · stato attuale non indicato':''}
          <dl>
          ${field('Forma giuridica',r.form)}${field('Sezioni riportate',r.sections.join(' · '))}
          ${field('Codice societario',r.identifier)}</dl>
          <small>${note}</small><button data-dates>${mark('history')}Date della scheda <span>›</span></button></section>`,
        ()=>`<section>${caption(mark('history'),'Date dell’impresa',labelsByStatus[r.status])}
          ${events.length?`<ol class="file-events">${events.map(([label,d,type])=>
            `<li data-event="${type}"><time datetime="${esc(d)}">${esc(displayDate(d))}</time><b>${label}</b></li>`).join('')}</ol>`:
            `<p class="missing-date">${missing}</p>`}
          ${sourceDate}
          ${r.expiry?'<small>La scadenza non attesta la cancellazione.</small>':''}
          <button data-source>${docIcon}Dettagli della fonte <span>›</span></button>
          <a class="source-history" href="#history">Storico degli elenchi</a></section>`,
        ()=>`<section>${caption(direct?docIcon:mark('prefectures'),sourceTitle,sourceHint)}
          <dl>${field('Elenco',seriesLabel(s))}${field(basis,displayDate(s.date))}
          ${field('Sezioni riportate',r.sections.join(' · '))}</dl>
          <details class="file-extra"><summary>Riferimenti tecnici</summary>
          <dl>${field('Serie',s.key)}${field('ID presenza',r.position)}</dl>
          <button data-copy>Copia riferimenti</button><small role="status"></small></details>
          <details class="file-extra"><summary data-fields>Dati pubblicati</summary>${published()}</details></section>`
      ];
      const ordinal=rank[index];
      function move(step){
        const next=ordinal+step;
        if(next<0||next>=companies.length)return;
        const target=named.length?named[next]:next;
        const page=Math.floor(target/filters.size);
        if(page!==filters.page){filters.page=page;draw(true)}
        dossier(target%filters.size,tab);
      }
      const opening=!dialog.open;
      activeTab=tab;
      origin?.removeAttribute('aria-current');
      origin=el('list').children[index].querySelector('summary');
      origin.setAttribute('aria-current','true');
      dialog.innerHTML=`<div class="file-title"><button aria-label="Chiudi fascicolo" autofocus>← Chiudi</button>Fascicolo impresa</div>
        <div class="file-name">${folder}<h2 aria-live="polite" id="dossier-name">${esc(r.name||(nameNote(r)?'Denominazione da verificare':'Denominazione omessa'))}</h2>${esc(s.label)}</div>
        <div class="file-tabs">${tabs.map((name,i)=>`<button aria-pressed="${tab===i}">${i===2?docIcon:mark(['registry','history'][i])}${name}</button>`).join('')}</div>
        <div class="file-body">${reviewNote(r)?`<p class="missing-date">${esc(reviewNote(r))}</p>`:''}${panels[tab]()}</div>
        <div class="file-footer"><button data-prev aria-label="Scheda precedente" ${ordinal===0?'disabled':''}>‹</button>
        <small aria-live="polite">${fmt(ordinal+1)} di ${fmt(companies.length)}</small>
        <button data-next aria-label="Scheda successiva" ${ordinal===companies.length-1?'disabled':''}>›</button>
        ${action}</div>`;
      dialog.querySelector('.file-title button').onclick=()=>dialog.close();
      dialog.querySelectorAll('.file-tabs button').forEach((btn,i)=>btn.onclick=()=>dossier(index,i));
      const body=dialog.querySelector('.file-body');
      body.querySelector('[data-dates]')?.addEventListener('click',()=>dossier(index,1));
      body.querySelector('[data-source]')?.addEventListener('click',()=>dossier(index,2));
      body.querySelector('[data-copy]')?.addEventListener('click',async event=>{
        const button=event.currentTarget;
        const refs=[s.label,seriesLabel(s),basis+' '+displayDate(s.date),s.key,r.position,s.url].filter(Boolean).join(' · ');
        try{
          await navigator.clipboard.writeText(refs);
          button.nextElementSibling.textContent='Riferimenti copiati';
        }catch{
          if(!button.isConnected)return;
          const area=document.createElement('textarea');
          area.readOnly=true;
          area.setAttribute('aria-label','Riferimenti da copiare');
          area.value=refs;
          button.nextElementSibling.textContent='Copia il testo selezionato';
          button.replaceWith(area);
          area.focus();
          area.select();
        }
      });
      dialog.querySelector('[data-prev]').onclick=()=>move(-1);
      dialog.querySelector('[data-next]').onclick=()=>move(1);
      let start;
      body.ontouchstart=e=>{start=e.touches.length===1&&!e.target.closest('a,button,summary,textarea')?e.touches[0]:null};
      body.ontouchcancel=()=>{start=null};
      body.ontouchend=e=>{
        if(!start||e.touches.length||wide.matches||!getSelection().isCollapsed)return;
        const end=e.changedTouches[0],dx=end.clientX-start.clientX,dy=end.clientY-start.clientY;
        start=null;
        if(Math.abs(dx)>60&&Math.abs(dx)>2*Math.abs(dy))move(dx<0?1:-1);
      };
      if(opening){wide.addEventListener('change',resize);present()}
      dialog.querySelector('[aria-pressed=true]').focus({preventScroll:true});
      if(wide.matches)origin.scrollIntoView({block:'nearest'});
    }

    // Only the desktop tree needs the region directory. A missing directory
    // must not prevent searches, exports or the ordinary authority picker.
    let updateTree=()=>{};
    if(national){
      const panel=view.closest('#national-panel');
      const toggle=document.createElement('button');
      toggle.type='button';
      toggle.className='btn folders';
      toggle.textContent='Cartelle';
      toggle.setAttribute('aria-controls','registry-tree');
      toggle.setAttribute('aria-expanded','true');
      panel.querySelector('.registry-tools').append(toggle);
      const tree=document.createElement('aside');
      tree.id='registry-tree';
      tree.setAttribute('aria-label','Esplora archivio');
      view.before(tree);
      toggle.onclick=()=>{
        tree.hidden=!tree.hidden;
        toggle.setAttribute('aria-expanded',String(!tree.hidden));
      };
      const wide=matchMedia('(min-width:1100px)');
      const branch=(title,body,open=false)=>`<details ${open?'open':''}><summary>${esc(title)}</summary>${body}</details>`;
      const pick=(key,value,label)=>`<button data-filter="${key}" data-value="${esc(value)}">${esc(label)}</button>`;
      async function populate(){
        if(!wide.matches||!tree.isConnected)return;
        wide.removeEventListener('change',populate);
        const directory=await loadData('robots').catch(()=>null);
        const regions=new Map((directory?.robots||[]).map(r=>[r.authority_key,r.region]));
        const areas=new Map();
        for(const [id,label] of authorities){
          const area=regions.get(id)||'Altre autorità';
          if(!areas.has(area))areas.set(area,[]);
          areas.get(area).push(pick('national-authority',id,label));
        }
        const items=[...areas].sort(([a],[b])=>compare(a,b)).map(([region,buttons])=>
          branch(region,buttons.join(''))).join('');
        tree.innerHTML='<b>Esplora archivio</b>'+pick('pos-clear','','Tutte le posizioni')+
          branch('Territorio',items,true)+branch('Stato nella fonte',Object.entries(labelsByStatus).map(([v,l])=>pick('pos-state',v,l)).join(''))+
          branch('Sezione riportata',sections.map(v=>pick('pos-section',v,'Sezione '+v)).join(''))+
          branch('Anno della fonte',years.map(y=>pick('pos-year',y,y)).join(''));
        let previousChoice;
        updateTree=()=>{
          const choice=[presenceAuthority,filters.state,filters.states.join(),filters.section,filters.year].join('|');
          if(previousChoice===choice)return;
          previousChoice=choice;
          for(const btn of tree.querySelectorAll('button[data-filter]')){
            const control=document.getElementById(btn.dataset.filter);
            if(control!==el('clear'))btn.setAttribute('aria-pressed',String(control.value===btn.dataset.value||
              (control===el('state')&&filters.states.includes(btn.dataset.value))));
          }
        };
        updateTree();
        tree.onclick=event=>{
          const button=event.target.closest('button');
          if(!button)return;
          const control=document.getElementById(button.dataset.filter);
          if(control===el('clear'))control.click();
          else{
            if(control===el('section')||control===el('year'))el('extra').open=true;
            control.value=control.value===button.dataset.value?'':button.dataset.value;
            if(control===authority&&!control.value)control.value='all';
            control.dispatchEvent(new Event('change'));
          }
          window.scrollTo(0,0);
        };
      }
      wide.addEventListener('change',populate);
      populate();
    }
    let matches=[],count=0,presences=0;
    // Map named positions to display offsets, including expanded anonymous cohorts.
    const named=[],rank=[];
    let previous=null;
    function sortSeries(field,cmp,descending){
      // A stable sort by a series attribute only needs to compare distinct
      // values. Collation ties share one bucket, even in descending order.
      const values=[...new Set(sources.map(s=>s[field]))].sort(cmp);
      const groups=[],byValue=new Map();
      for(let i=0;i<values.length;i++){
        if(!i||cmp(values[i-1],values[i]))groups.push([]);
        byValue.set(values[i],groups.at(-1));
      }
      for(const entry of matches)byValue.get(entry.series[field]).push(entry);
      if(descending)groups.reverse();
      let index=0;
      for(const group of groups)for(const entry of group)matches[index++]=entry;
    }
    function filter(){
      updateTree();
      // Match only the published section number, never infer an activity from the company name.
      const phrase=fold(filters.query).trim();
      const sectionTerm=phrase.match(/(?:^|\s)sezione\s+(viii|vii|iii|ii|iv|vi|ix|i|v|x)(?=\s|$)/);
      tokens=[...new Set(phrase.replace(sectionTerm?.[0]||'',' ').trim().split(/\s+/).filter(Boolean))];
      const terms=tokens.map(t=>{
        if(/^[a-z0-9_-]+\/\d{4}-\d{2}-\d{2}\/\d+$/.test(t))return e=>e.row.position===t;
        const compact=/[a-z]/.test(t)?t.replace(/[^a-z0-9]/g,''):'';
        const cities=new Set(authorities.filter(([,name])=>fold(name).includes(t)).map(([key])=>key));
        // A plain word searches both parts in one pass. Numbers may match
        // only the original fields, never digits joined by compacting a name.
        const test=compact===t?e=>e.query.includes(t):e=>{
          const index=e.query.indexOf(t);
          return (index>=0&&index<e.aliasStart)||Boolean(compact&&e.query.includes(compact,e.aliasStart));
        };
        return cities.size?e=>test(e)||cities.has(e.series.authority):test;
      });
      if(sectionTerm){
        const bit=sectionBits.get(sectionTerm[1].toUpperCase());
        terms.push(e=>e.sectionMask&bit);
      }
      const allowed=new Set(local.filter(s=>(!filters.from||s.date>=filters.from)&&(!filters.to||s.date<=filters.to)&&(!filters.year||s.date.startsWith(filters.year))&&(filters.series==='all'||s.key===filters.series)).map(s=>s.key));
      const keep=e=>allowed.has(e.series.key)&&(!filters.state||e.row.status===filters.state)&&(!filters.states.length||filters.states.includes(e.row.status));
      const minimalOnly=['minimal','grouped'].includes(filters.kind);
      const pagesOnly=filters.kind==='consultation';
      const companyFilter=terms.length||filters.form||filters.section;
      const unrestricted=!filters.form&&!filters.section&&!filters.state&&!filters.states.length&&allowed.size===sources.length;
      // Reuse a narrower pool only while the matching rules stay the same.
      // A numeric word can gain its first letter and start matching compact aliases.
      const query=fold(filters.query).trimStart();
      const scope=JSON.stringify([presenceAuthority,filters.series,filters.state,filters.form,filters.section,filters.year,filters.from,filters.to,filters.states,sectionTerm?.[1]]);
      const extendsQuery=previous&&previous.scope===scope&&query.startsWith(previous.query)&&/^[a-z0-9 ]+$/.test(previous.query);
      const base=extendsQuery&&(!/(?:^| )\d+$/.test(previous.query)||/^\d*(?:\s|$)/.test(query.slice(previous.query.length)))?
        previous.rows:pool;
      if(minimalOnly||pagesOnly)companies=[];
      else if(unrestricted&&!terms.length)companies=pool;
      else if(unrestricted&&terms.length===1&&base===entries){
        // Read the prebuilt strings in allocation order, then use their stable
        // positions to keep exactly the same presentation and export order.
        const matched=new Uint8Array(original.length),test=terms[0];
        for(const entry of original)if(test(entry))matched[entry.ordinal]=1;
        companies=entries.filter(entry=>matched[entry.ordinal]);
      }
      else if(unrestricted&&terms.length===1)companies=base.filter(terms[0]);
      else companies=base.filter(e=>keep(e)&&(!filters.form||filters.form===e.row.form)&&
        (!filters.section||e.row.sections.includes(filters.section))&&terms.every(test=>test(e)));
      // Extending an ordinal changes the exact match instead of narrowing it.
      previous=minimalOnly||pagesOnly||query.includes('/')?null:{scope,query,rows:companies};
      const cohorts=companyFilter||filters.kind==='company'?[]:groups.filter(g=>g.consultation?
        !minimalOnly&&!filters.state&&!filters.states.length&&allowed.has(g.series.key):!pagesOnly&&keep(g));
      const natural=filters.sort==='name';
      matches=natural&&!cohorts.length?companies:companies.concat(cohorts);
      chips();
      for(const button of sorters){
        const index=button.dataset.sort.split(' ').indexOf(filters.sort);
        const arrow=index<0?'':(['reverse','backward','date'].includes(filters.sort)?' ↓':' ↑');
        button.textContent=button.textContent.replace(/ [↑↓]$/,'')+arrow;
      }
      if(filters.sort==='reverse')matches.reverse();
      if(['date','oldest'].includes(filters.sort))
        sortSeries('date',(a,b)=>a.localeCompare(b),filters.sort==='date');
      if(['authority','backward'].includes(filters.sort))
        sortSeries('label',compare,filters.sort==='backward');


      $('#company-csv').disabled=!companies.length;
      $('#company-csv').title='Esporta CSV · '+fmt(companies.length)+' presenze societarie';
      $('#company-csv').setAttribute('aria-label',$('#company-csv').title);
      // In name order all individual cards precede the counted groups. Only
      // a mixed reordering needs a map from a card number to its display row.
      named.length=0;
      presences=companies.length+cohorts.reduce((sum,g)=>sum+g.n,0);
      count=companies.length+cohorts.reduce((sum,g)=>sum+weight(g),0);
      if(!natural&&cohorts.length&&companies.length){
        let offset=0;
        for(const entry of matches){
          if(!entry.anonymous&&!entry.consultation)named.push(offset);
          offset+=weight(entry);
        }
      }
      draw();
    }
    const weight=e=>e.anonymous&&!grouped()?e.n:1;
    function draw(navigating=false){
      if(dialog.open&&!navigating)dialog.close();
      const limit=filters.size;
      pages=Math.max(1,Math.ceil(count/limit));
      const page=filters.page=Math.max(0,Math.min(filters.page,pages-1));
      const initial=positionDefaults();
      el('clear').classList.toggle('idle',presenceAuthority==='all'&&Object.keys(initial).every(key=>key==='states'?!filters.states.length:filters[key]===initial[key]));
      const range=`${fmt(page*limit+1)}–${fmt(Math.min((page+1)*limit,count))}`;
      const invalid=Boolean(filters.from&&filters.to&&filters.from>filters.to);
      const error=invalid?'La data iniziale deve essere uguale o precedente alla data finale.':'';
      if(el('date-error').textContent!==error)el('date-error').textContent=error;
      for(const field of ['from','to']){
        if(invalid)el(field).setAttribute('aria-invalid','true');
        else el(field).removeAttribute('aria-invalid');
      }
      const compact=presences!==count||filters.kind==='grouped';
      const unit=filters.kind==='grouped'?' gruppi':grouped()?' righe compatte':' righe';
      const totals=invalid?'Intervallo non valido':compact?
        fmt(presences)+' presenze · '+(count===1?'1 '+(filters.kind==='grouped'?'gruppo':'riga'):fmt(count)+unit):(count===1?'1 risultato':fmt(count)+' risultati');
      el('done').textContent=invalid?totals:'Mostra '+totals;
      el('done').disabled=invalid;
      el('count').textContent=pages>1?`${range} di ${fmt(count)}`:totals;
      el('count').title=totals;
      el('count').setAttribute('aria-label',pages>1&&compact?`${range} di ${fmt(count)}${unit} · ${fmt(presences)} presenze`:
        pages>1?`Righe ${range} · ${totals}`:totals);
      // Pagination counts display rows. The presence total uses the filtered
      // population, including every member of each minimised group.
      for(const balance of view.querySelectorAll('.pos-balance')){
        balance.querySelector('.pos-unit').textContent=pages>1&&compact?unit:'';
        balance.querySelector('.pos-presences').textContent=pages>1&&compact?fmt(presences)+' presenze':'';
      }
      el('range-bottom').closest('nav').hidden=pages===1;
      el('page').parentElement.hidden=pages===1;
      el('range-bottom').textContent=el('count').textContent;
      el('page').value=page+1;el('page').max=pages;
      for(const suffix of ['', '-bottom']){
        el('prev'+suffix).disabled=page===0;el('next'+suffix).disabled=page>=pages-1;
      }
      visible.length=rank.length=0;
      let ordinal=named.length?0:Math.min(companies.length,page*limit);
      while(ordinal<named.length&&named[ordinal]<page*limit)ordinal++;

      let skip=page*limit,remaining=limit,html='';
      const start=count===matches.length?skip:0;
      skip-=start;
      for(let i=start;i<matches.length;i++){
        const e=matches[i];
        const size=weight(e);
        if(skip>=size){skip-=size;continue}
        const copies=Math.min(remaining,size-skip);
        for(let i=0;i<copies;i++){visible.push(e);rank.push(e.anonymous||e.consultation?-1:ordinal++)}
        html+=card(e).repeat(copies);
        skip=0;remaining-=copies;
        if(!remaining)break;
      }
      const noCompanies=local.length>0&&local.every(s=>s.documentary);
      const reason=invalid?'Verifica le date della fonte nei filtri.':unknown()?'Nessun elenco disponibile per questa Prefettura.':
        filters.kind==='consultation'?'Nessuna pagina di consultazione per questi filtri.':
        noCompanies&&local.some(s=>consultations?.has(s.key))?'Nessuna posizione corrisponde ai filtri. Le schede per elenco si aprono dai collegamenti della Prefettura.':noCompanies?
        'Qui sono disponibili solo presenze documentali senza denominazione o codice.':'Nessuna posizione consultabile con questi filtri.';
      el('list').innerHTML=html||`<p>${reason}${invalid?'':' Un risultato assente non dimostra l’esclusione di un’impresa.'}</p>
        <button class="btn" id="pos-recover" type="button">${invalid?'Correggi le date':unknown()?'Mostra tutte le Prefetture':'Azzera i filtri di ricerca'}</button>`;
      if(!html)el('recover').onclick=()=>{
        if(invalid){el('extra').open=true;el('from').focus();return}
        Object.assign(filters,positionDefaults());
        changeAuthority(unknown()?'all':presenceAuthority);
        (el('query').closest('label').hidden?authority:el('query')).focus();
      };
    }
    function sync(){
      for(const key of ['query','kind','state','size','sort','form','section','year'])el(key).value=filters[key];
      for(const id of ['from','to'])el(id).value=filters[id];
      showStates();
      authority.value=presenceAuthority;
      coverage();
      filter();
    }
    function changeAuthority(value){
      presenceAuthority=value;
      filters.series='all';filters.page=0;
      positionRoute=(national?'registry':'societa')+(value==='all'?'':'/'+value);
      history.replaceState(null,'','#'+positionRoute);
      sync();
    }
    authority.onchange=()=>changeAuthority(authority.value);
    seriesSelect.onchange=()=>{filters.series=seriesSelect.value;filters.page=0;coverage();filter()};
    for(const key of ['query','kind','state','size','sort','form','section','year']){
      el(key)[key==='query'?'oninput':'onchange']=()=>{
        filters[key]=key==='size'?Number(el(key).value):el(key).value;
        if(key==='state'){filters.states=[];showStates()}
        if(key==='kind'&&['minimal','grouped','consultation'].includes(filters.kind)){
          for(const k of ['query','form','section'])el(k).value=filters[k]='';
          if(filters.kind==='consultation'){filters.state='';filters.states=[];showStates()}
        }
        if(key==='state'&&filters.state&&filters.kind==='consultation')el('kind').value=filters.kind='compact';
        if(['query','form','section'].includes(key)&&filters[key]&&['minimal','grouped','consultation'].includes(filters.kind))
          el('kind').value=filters.kind='compact';
        filters.page=0;
        filter();
      };
    }
    el('list').onclick=event=>{
      const summary=event.target.closest('summary');
      if(summary&&!summary.closest('.minimal-card')&&dialog.showModal){
        event.preventDefault();
        dossier([...el('list').children].indexOf(summary.parentElement),dialog.open?activeTab:0);
        return;
      }
      const button=event.target.closest('[data-expand-group]');
      if(!button)return;
      const offset=[...el('list').children].indexOf(button.closest('details'));
      const index=filters.page*filters.size+offset;
      const before=matches.slice(0,index).reduce((n,e)=>n+(e.anonymous?e.n:1),0);
      el('kind').value=filters.kind=filters.kind==='grouped'?'minimal':'all';
      filters.page=Math.floor(before/filters.size);
      filter();
      const row=el('list').children[before%filters.size];
      row.open=true;
      row.querySelector('summary').focus();
    };
    $('#company-csv').onclick=()=>download(companies);
    el('clear').onclick=()=>{Object.assign(filters,positionDefaults());el('extra').open=false;changeAuthority('all');el('query').focus()};
    function jump(to){filters.page=to;draw();el('results-title').focus({preventScroll:true});el('results-title').scrollIntoView({block:'start'})}
    view.addEventListener('keydown',event=>{
      if(event.key==='/'&&!event.altKey&&!event.ctrlKey&&!event.metaKey&&!dialog.open&&!picker.open&&!document.querySelector('.register-notice[open]')&&
          !event.target.closest('input,textarea,select')&&!el('query').closest('label').hidden){
        event.preventDefault();el('query').focus();
      }
    });
    el('query').onkeydown=event=>{
      if(event.key==='Enter'&&!event.isComposing){
        event.preventDefault();
        el('results-title').focus({preventScroll:true});
        el('results-title').scrollIntoView({block:'start'});
      }
    };
    el('go').onclick=()=>{const n=el('page').valueAsNumber;if(Number.isInteger(n)&&n>=1&&n<=pages)jump(n-1);else el('page').reportValidity()};
    el('page').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();el('go').click()}};
    for(const suffix of ['', '-bottom']){
      el('prev'+suffix).onclick=()=>jump(filters.page-1);el('next'+suffix).onclick=()=>jump(filters.page+1);
    }
    el('extra').open=Boolean(filters.year||filters.form||filters.section||filters.kind!=='compact');
    sync();
    const tools=el('tools');
    tools.before(sourcePanel);
    tools.onclick=()=>tools.setAttribute('aria-expanded',String(tools.getAttribute('aria-expanded')!=='true'));
    if(!national){$('#company-title').focus({preventScroll:true});window.scrollTo(0,0)}
  }
  return {positions};
};
