// Test the served projection, whether built from the approved snapshot alone
// or with newer releases. Never emit queries, individual rows or screenshots.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const baseURL=process.env.PUBLIC_SITE_URL||'http://127.0.0.1:8765/';
const projectionURL=new URL('data/companies.json',baseURL).href;
const metadataURL=new URL('data/presenze.json',baseURL).href;
const displayDate=iso=>iso.split('-').reverse().join('/');
let stage='launch',width;

async function checkSearchFields(page){
  // Synthetic rows isolate tokens that could be present elsewhere in the live population.
  const rows=[
    {name:'ALFA 10',sections:['II']},
    {name:'ALFA 2',sections:['I','II'],source_name:'ALFA 2',annotation:'TESTANNOTAZIONE'},
    {name:'alfa 2',sections:['III'],previous_name:'Vecchio alias',abbreviation:'Z.E.T.A.'},
    {name:'ÈSEMPIO 12.34',sections:['X'],source_name:'ÈSEMPIO 12.34'},
    {name:'ÁLFA 2',sections:[]},
    {name:'X A 1 2 B',sections:[],identifier:'89898989898'}
  ].map(row=>({identifier:'09090909090',form:'SRL',status:'listed',listed:'',expiry:'',application:'',...row}));
  // Force more than one batch and a tie between ASCII and accented initials.
  rows.push(...Array(2500).fill({...rows[0],name:'SUPPORTO',identifier:'77777777777',sections:[]}));
  const series={key:'test-listed',authority:'test',label:'Prefettura di Test',population:'listed',
    register:'test-ordinary',url:'https://prefettura.interno.gov.it/',date:'2026-01-01',rows,total:rows.length};
  await page.route(projectionURL,route=>route.fulfill({json:{schema_version:1,series:[series]}}));
  await page.goto(baseURL+'?local-search#societa');
  await page.locator('#company-title:focus').waitFor();
  for(const [text,indices] of [
    ['alfa',[1,2,4,0]],['esempio1234',[3]],['1234',[]],['12.34',[3]],['ÈSEMPIO',[3]],
    ['vecchioalias',[2]],['zeta',[2]],['test-annotazione',[]],['testannotazione',[1]],
    ['sezione i',[1]],['sezione ii',[1,0]],['sezione iii',[2]],['alfa sezione ii',[1,0]],
    ['sezione x',[3]],['09090909090',[1,2,4,0,3]]
  ]){
    await page.locator('#pos-query').fill(text);
    assert.deepEqual(await page.locator('#pos-list .pos-name').allTextContents(),indices.map(i=>rows[i].name));
  }
  const query=page.locator('#pos-query'),names=page.locator('#pos-list .pos-name');
  for(const [prefix,suffix] of [['12','b'],['x 12','b'],['12','-b'],['x 12','.b']]){
    await query.fill('');
    await query.pressSequentially(prefix);
    assert.ok(!(await names.allTextContents()).includes(rows[5].name));
    await query.pressSequentially(suffix);
    const typed=await names.allTextContents();
    await query.fill('');
    await query.fill(prefix+suffix);
    assert.deepEqual(await names.allTextContents(),[rows[5].name]);
    assert.deepEqual(typed,[rows[5].name]);
    await query.fill(prefix);
    await query.fill(prefix+suffix);
    assert.deepEqual(await names.allTextContents(),typed);
  }
}

async function checkCsv(page,series){
  const controls=page.locator('#pos-tools');
  if(await controls.isVisible()&&await controls.getAttribute('aria-expanded')==='false')await controls.click();
  const [file]=await Promise.all([page.waitForEvent('download'),page.locator('#company-csv').click()]);
  assert.equal(file.suggestedFilename(),'societa-white-list.csv');
  const lines=fs.readFileSync(await file.path(),'utf8').trimEnd().split('\r\n');
  assert.equal(lines.shift(),'prefettura,registro,serie,data_fonte,denominazione,forma,identificativo,stato,data_iscrizione,scadenza,data_domanda,sezioni,fonte,denominazione_originale,annotazione_societaria,abbreviazione,unipersonale_esplicita,denominazione_precedente,tipo_annotazione,data_annotazione,id_presenza,codici_fonte,stato_fonte');
  const actual=lines.map(line=>{
    const fields=line.match(/"(?:[^"]|"")*"/g);
    assert.equal(fields.length,23);
    assert.equal(fields.join(','),line);
    const cells=fields.map(field=>field.slice(1,-1).replaceAll('""','"'));
    for(const cell of cells)assert.doesNotMatch(cell.normalize('NFKC'),/^[\s\p{Cf}]*[=+@-]|[\x00-\x1f\x7f]/u);
    return [cells[2],cells[3],cells[6],cells[7],cells[12],cells[4],cells[13],cells[14],cells[15],cells[16],cells[17],cells[18],cells[19],cells[20],cells[21],cells[22]];
  });
  const expected=series.flatMap(s=>s.rows.map(r=>[s.key,s.date,r.identifier,r.status,s.url,r.name,r.source_name||r.name,r.annotation||'',r.abbreviation||'',r.single_member?'sì':'',r.previous_name||'',r.annotation_type||'',r.annotation_date||'',r.position||'',(r.source_codes||[]).map(c=>c.kind+' '+c.value+(c.valid?'':' · controllo formale fallito')).join(' | '),r.status_text||r.status]));
  assert.deepEqual(actual.sort(),expected.sort());
  await file.delete();
}

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try{
    for(width of [1440,768,390,320]){
      stage='Taranto';
      const page=await browser.newPage({viewport:{width,height:900}});
      let errors=0,requests=0;
      const background=[];
      page.on('pageerror',()=>errors++);
      page.on('request',req=>{
        requests++;
        if(/\/data\/|\/robot-state\//.test(req.url()))background.push(req.url());
      });
      await page.route('**/data/registry.json*',route=>route.abort());
      await page.goto(baseURL+'#taranto');
      await page.locator('#taranto-title:focus').waitFor();
      assert.deepEqual(background,[]);
      stage='company projection';
      const [response]=await Promise.all([page.waitForResponse(projectionURL),page.locator('#taranto-companies').click()]);
      assert.ok(response.ok());
      stage='independent download of served projection';
      // Large response bodies can be evicted from the browser network cache.
      const copy=await page.request.get(response.url());
      assert.ok(copy.ok());
      const {series}=await copy.json();
      await copy.dispose();
      stage='compare served series with the rendered index';
      const local=series.filter(s=>s.authority==='taranto');
      const rows=local.flatMap(s=>s.rows);
      const national=series.reduce((n,s)=>n+s.rows.length,0);
      assert.equal(local.length,2);
      assert.ok(rows.length>25&&national>rows.length);
      await page.locator('#company-title:focus').waitFor();
      assert.equal(page.url(),baseURL+'#societa/taranto');
      assert.equal(await page.locator('.tab[data-view="societa"]').count(),0);
      assert.equal(await page.locator('[aria-current=page]').getAttribute('data-view'),'registry');
      assert.deepEqual([...background].sort(),[projectionURL,metadataURL].sort());
      const loaded=requests;
      const authority=page.locator('#national-authority');
      const status=page.locator('#pos-state');
      const query=page.locator('#pos-query');
      const total=async()=>Number((await page.locator('#pos-count').textContent()).split(' di ').at(-1).split(' ')[0].replaceAll('.',''));
      const fits=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
      const table=page.locator('#pos-list details');
      assert.equal(await authority.inputValue(),'taranto');
      assert.equal(await total(),rows.length);
      assert.equal(await table.count(),25);
      const coverage=await page.locator('#company-coverage').textContent();
      assert.ok(coverage.includes(local.reduce((n,s)=>n+s.total,0).toLocaleString('it-IT')));
      for(const s of local)assert.ok(coverage.includes(displayDate(s.date)));
      const link=page.locator('#company-json[download]');
      assert.equal(await link.evaluate(a=>a.href),projectionURL);
      assert.ok(await fits());
      stage='pagination and CSV';
      await page.locator('#pos-next').click();
      await page.locator('#pos-results-title:focus').waitFor();
      assert.ok(await page.locator('#pos-prev').isEnabled());
      await checkCsv(page,local);
      stage='status and local search';
      const pending=rows.filter(r=>r.status==='pending');
      await status.selectOption('pending');
      assert.equal(await total(),pending.length);
      assert.ok(await page.locator('#pos-prev').isDisabled());
      const alone=r=>!r.position&&r.identifier&&!pending.some(x=>x!==r&&(x.identifier===r.identifier||x.source_codes?.some(c=>c.value===r.identifier)));
      const item=pending.find(r=>alone(r)&&!r.name)||pending.find(alone);
      await query.fill(item.identifier);
      assert.equal(await total(),pending.filter(r=>r.identifier===item.identifier||r.source_codes?.some(c=>c.value===item.identifier)).length);
      const first=table.first();
      await first.locator('summary').click();
      const file=page.locator('dialog.dossier[open]');
      await file.getByRole('button',{name:'Fonti',exact:true}).click();
      const dataTab=file.locator('[data-fields]');
      await dataTab.click();
      assert.equal(await file.locator('.pos-fields b').first().textContent(),item.identifier);
      assert.equal(await first.locator('strong').textContent(),item.name||'Denominazione omessa');
      const source=local.find(s=>s.rows.includes(item));
      assert.equal(await file.locator('a').getAttribute('href'),source.url);
      await file.locator('.file-title button').first().click();
      assert.ok(await first.locator('summary').evaluate(el=>document.activeElement===el));
      assert.equal(await query.inputValue(),item.identifier);
      assert.ok((await first.locator('.pos-date').textContent()).includes(displayDate(source.date)));
      assert.ok(await fits());
      const independent=pending.filter(r=>r.position).sort((a,b)=>b.position.length-a.position.length)[0];
      if(independent){
        if(/\/\d{2,}$/.test(independent.position)){
          const prefix=independent.position.slice(0,-1);
          await query.fill(prefix);
          assert.equal(await total(),pending.filter(r=>r.position===prefix).length);
        }
        await query.fill(independent.position);
        assert.equal(await total(),1);
        assert.equal(await table.first().locator('strong').textContent(),independent.name);
        await table.first().locator('summary').click();
        await file.getByRole("button",{name:"Fonti",exact:true}).click();
        await dataTab.click();
        assert.ok((await file.innerText()).includes(independent.position));
        await page.keyboard.press('Escape');
        assert.equal(await file.count(),0);
        assert.ok(await fits());
      }
      await query.fill('nessun-risultato-12345678901234567890');
      assert.equal(await total(),0);
      assert.ok(await page.locator('#company-csv').isDisabled());
      stage='national index';
      await page.locator('#pos-clear').click();
      assert.equal(await authority.inputValue(),'all');
      assert.equal(await status.inputValue(),'');
      assert.equal(await query.inputValue(),'');
      assert.equal(await total(),national);
      assert.ok(await fits());
      stage='literal source name and abbreviation search';
      for(const field of ['annotation','abbreviation']){
        const sample=series.flatMap(s=>s.rows).find(r=>r[field]);
        if(!sample)continue;
        await query.fill(sample.source_name);
        assert.ok(await total()>0);
        assert.ok((await table.locator('strong').allTextContents()).includes(sample.name));
        await query.fill(sample[field]);
        assert.ok(await total()>0);
        await query.fill('');
      }
      const other=series.find(s=>s.authority!=='taranto'&&s.rows.some(r=>r.name));
      await authority.selectOption(other.authority);
      const otherRows=series.filter(s=>s.authority===other.authority).flatMap(s=>s.rows);
      assert.equal(await total(),otherRows.length);
      const name=otherRows.find(r=>r.name).name;
      await query.fill(name.toLocaleLowerCase('it'));
      assert.ok(await total()>0);
      assert.ok((await table.locator('strong').allTextContents()).includes(name));
      assert.equal(page.url(),baseURL+'#societa/'+other.authority);
      stage='privacy and back navigation';
      await page.locator('#view-registry a[href="#privacy"]').click();
      await page.locator('#privacy-title:focus').waitFor();
      await page.goBack();
      await page.locator('#company-title:focus').waitFor();
      assert.equal(await authority.inputValue(),other.authority);
      assert.equal(await query.inputValue(),name.toLocaleLowerCase('it'));
      stage='observation dates for mutable sources';
      for(const key of ['potenza','milano','lodi','aosta']){
        await page.goto(baseURL+'#societa/'+key);
        await page.locator(`#national-authority option[value="${key}"]:checked`).waitFor({state:'attached'});
        const observed=series.filter(s=>s.authority===key);
        assert.equal(observed.length,['lodi','aosta'].includes(key)?2:1);
        const info=await page.locator('#company-coverage').textContent();
        assert.match(info,/Data di osservazione|Osservazioni dal/);
        for(const s of observed)assert.ok(info.includes('Fonte consultata il '+displayDate(s.date)));
        assert.equal(await total(),observed.reduce((sum,s)=>sum+s.rows.length,0));
        if(observed.some(s=>s.rows.length))assert.match(await table.first().locator('summary').getAttribute('aria-label'),/Fonte consultata il/);
        assert.ok(await fits());
        if(width===1440&&key==='potenza')await checkCsv(page,observed);
      }
      stage='local editions and direct links';
      for(const key of ['biella','como','oristano','savona']){
        // A PR preview cannot retrieve new private inputs. Main tests the released bytes.
        if(['oristano','savona'].includes(key)&&!series.some(s=>s.authority===key))continue;
        await page.goto(baseURL+'#societa/'+key);
        await page.locator(`#national-authority option[value="${key}"]:checked`).waitFor({state:'attached'});
        const editions=series.filter(s=>s.authority===key);
        assert.equal(editions.length,2);
        if(editions.some(s=>(key==='oristano'&&s.date==='2026-12-09')||(key==='savona'&&['2026-12-03','2026-12-18','2026-12-23'].includes(s.date)))){
          await page.locator('#company-info summary').click();
          assert.match(await page.locator('#company-coverage').innerText(),/Selezione parziale/);
          if(!editions.every(s=>s.date==='2026-12-23'&&s.authority==='savona'))assert.ok(editions.some(s=>s.rows.length>0));
          if(key==='savona'){
            const requests=editions.find(s=>s.population==='applicant');
            assert.equal(requests.rows.length,0);
            assert.ok((await page.locator('#company-coverage').innerText()).includes(`tutte le ${requests.total} richieste`));
          }
        }
        assert.equal(await query.inputValue(),'');
        assert.equal(await page.locator('#company-permalink').count(),0,'avoid a link to the current view');
        assert.equal(await page.locator('#pos-coverage a').getAttribute('href'),'#registry/'+key);
        const items=page.locator('.company-editions li');
        assert.equal(await items.count(),editions.length);
        for(const [index,s] of editions.entries()){
          const item=items.nth(index);
          assert.equal(await item.locator('a').getAttribute('href'),s.url);
          assert.equal(await item.locator('time').textContent(),displayDate(s.date));
          assert.ok((await item.textContent()).includes(s.rows.length.toLocaleString('it-IT')+' presenze su '+s.total.toLocaleString('it-IT')));
          await page.locator('#company-series').selectOption(s.key);
          assert.equal(await total(),s.rows.length);
          if(key==='savona'&&s.population==='applicant'&&!s.rows.length){
            assert.ok((await page.locator('#pos-coverage').innerText()).includes(`0 schede pubblicabili su ${s.total} domande`));
          }
          assert.ok(await fits());
          if(width===1440&&s.rows.length)await checkCsv(page,[s]);
        }
      }
      await authority.selectOption('biella');
      assert.equal(page.url(),baseURL+'#societa/biella');
      assert.equal(await page.locator('#company-series').inputValue(),'all');
      await page.locator('#pos-clear').click();
      assert.equal(page.url(),baseURL+'#societa');
      assert.equal(await total(),national);
      assert.ok(await page.locator('#company-series').isHidden());
      assert.equal(requests,loaded);
      assert.deepEqual([...background].sort(),[projectionURL,metadataURL].sort());
      if(width===1440){
        stage='literal, compact, numeric and section searches';
        await checkSearchFields(page);
      }
      if(width===390){
        stage='company-only fallback when source metadata is unavailable';
        await page.route('**/data/presenze.json',route=>route.abort());
        await page.goto(baseURL+'?missing-metadata#registry/aosta');
        const fallback=page.locator('#view-registry .bad a');
        assert.equal(await fallback.getAttribute('href'),'#societa/aosta');
        await fallback.click();
        await page.locator('#company-title:focus').waitFor();
        assert.equal(await authority.inputValue(),'aosta');
        assert.equal(await total(),series.filter(s=>s.authority==='aosta').reduce((n,s)=>n+s.rows.length,0));
        assert.match(await page.locator('#company-coverage').textContent(),/non è disponibile la distinzione/);
        stage='company-only fallback with a pending source request';
        await page.unroute('**/data/presenze.json');
        let pending;
        await page.route('**/data/presenze.json',route=>{pending=route});
        await page.goto(baseURL+'?pending-metadata#societa/aosta',{waitUntil:'domcontentloaded'});
        await page.locator('#company-title:focus').waitFor({timeout:15000});
        assert.ok(pending);
        assert.equal(await authority.inputValue(),'aosta');
        assert.match(await page.locator('#company-coverage').textContent(),/non è disponibile la distinzione/);
        await pending.abort();
      }
      assert.equal(errors,0);
      await page.close();
    }
  }finally{await browser.close()}
})().catch(error=>{
  // Playwright diagnostics and assertion diffs can contain row values.
  console.error(`Company index check failed at ${stage} (${width||0}px)`);
  console.error(String(error.stack||'').match(/companies_browser\.cjs:\d+:\d+/)?.[0]||'no test line');
  process.exitCode=1;
});
