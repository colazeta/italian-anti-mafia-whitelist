// Exercise the actual approved data and failures at the network boundary.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {checkOverview}=require('./public_overview.cjs');
const nationalData=JSON.parse(fs.readFileSync('public-site/data/presenze.json'));
const corporateSeries=JSON.parse(fs.readFileSync('public-site/data/companies.json')).series;
const minimalData=JSON.parse(fs.readFileSync('public-site/data/minime.json'));
const consultation=minimalData.consultation?.counts||{};
const linkedPages=Object.keys(consultation).length;
const linkedCards=Object.values(consultation).reduce((a,b)=>a+b,0);
const pageLink=key=>'data/consultazione/'+key+'.html';
if(minimalData.consultation){
  assert.equal(minimalData.consultation.sha256,'fc29ec0c82612e1aab720c2422b9ec750dcf35e56b21b7bd249946fd8ce82357');
  assert.equal(linkedCards,424);
  assert.equal(consultation['varese-listed-observed-20261226'],43);
  assert.equal(consultation['vicenza-listed-observed-20261228'],38);
  assert.equal(consultation['latina-observed-20261225'],49);
  assert.equal(consultation['mantova-listed-observed-20261226'],24);
  assert.equal(consultation['sondrio-listed-observed-20261226'],28);
  assert.equal(consultation['vercelli-observed-20261226'],12);
  assert.equal(consultation['vibo-valentia-listed-observed-20261228'],16);
  assert.equal(consultation['vibo-valentia-observed-20261226'],39);
  assert.equal(consultation['rovigo-observed-20261226'],31);
  assert.equal(consultation['verona-observed-20261226'],53);
  assert.equal(consultation['monza-e-della-brianza-listed-observed-20261226'],20);
  assert.equal(consultation['monza-e-della-brianza-observed-20261226'],10);
  assert.equal(consultation['ragusa-listed-observed-20261226'],50);
  assert.equal(consultation['la-spezia-listed-observed-20261226'],11);
  assert.ok(linkedPages===14&&Object.keys(consultation).every(k=>
    /^(varese|vicenza|mantova|latina|sondrio|terni|vibo-valentia|rovigo|verona|novara|vercelli|monza-e-della-brianza|ragusa|la-spezia)-/.test(k)));
  assert.ok(Object.entries(consultation).every(([key,count])=>Number.isSafeInteger(count)&&count>=10&&
    nationalData.series.some(s=>s.source_key===key&&s.coverage==='documentary_only'&&s.date_basis==='observation')&&
    !corporateSeries.some(s=>s.key===key)));
}
const documents=nationalData.series.filter(n=>n.coverage==='documentary_only');
assert.equal(documents.length,46);
assert.equal(new Set(documents.map(n=>n.authority_key)).size,32);
const expanded=new Map([
  ['la-spezia',{listed:[65,'2026-12-26'],applicant:[13,'2026-12-26']}],
  ['vibo-valentia',{listed:[116,'2026-12-28'],applicant:[218,'2026-12-26']}],
  ['monza-e-della-brianza',{listed:[116,'2026-12-26'],applicant:[49,'2026-12-26']}],
  ['latina',{listed:[41,'2026-12-26'],applicant:[202,'2026-12-25']}],
  ['mantova',{listed:[222,'2026-12-26'],applicant:[44,'2026-12-26']}],
  ['novara',{listed:[10,'2026-12-26'],applicant:[244,'2026-12-21']}],
  ['ragusa',{listed:[209,'2026-12-26'],applicant:[42,'2026-12-21']}],
  ['rovigo',{listed:[285,'2026-12-26'],applicant:[42,'2026-12-26']}],
  ['salerno',{listed:[696,'2026-12-26'],applicant:[352,'2026-12-26']}],
  ['sondrio',{listed:[132,'2026-12-26'],applicant:[27,'2026-12-26']}],
  ['varese',{listed:[199,'2026-12-26']}],
  ['vicenza',{listed:[265,'2026-12-28'],applicant:[95,'2026-12-28']}],
]);
const rovigo=documents.filter(n=>n.authority_key==='rovigo');
assert.equal(rovigo.length,2);
assert.equal(rovigo.find(n=>n.population_scope==='listed').sha256,'35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e');
assert.equal(rovigo.find(n=>n.population_scope==='applicant').sha256,'0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa');
assert.ok(rovigo.every(n=>!corporateSeries.some(s=>s.key===n.source_key)));
assert.equal(nationalData.authorities,106);
assert.equal(nationalData.partial_authorities,32);
const recentDocuments=new Map([
  ['reggio-emilia',['listed','2026-12-21',1000,'38ed86dec9852fb1d70fd59a57a36da140515af894b4433f1ecb0cd075bb58a2',/disciplina ordinaria e quella post-sisma.*non sono ancora distinte per regime/]],
  ['trieste',['listed','2026-12-26',39,'a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb',/Per Trieste contiamo 39 iscrizioni nella sola sezione I/]],
  ['verbano-cusio-ossola',['applicant','2026-12-26',73,'b4b778d73dc4c9fe785af68b48317b3a18397302b02020f0d52abe642a1890e5',/73 domande nell’elenco del 12 agosto 2025/]],
  ['verona',['applicant','2026-12-26',214,'774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c',/Per Verona contiamo 214 domande/]],
  ['siena',['listed','2026-12-26',14,'219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7',/Per Siena contiamo 14 iscrizioni/]],
  ['vercelli',['listed','2026-12-26',85,'33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43',/Per Vercelli contiamo 85 iscrizioni/]],
  ['isernia',['listed','2026-12-26',42,'5f4272d304079c9cb81dce645aa8e0ff95e564f08c31a11fe476ccb8612dd57b',/Per Isernia contiamo solo le iscrizioni/]],
]);
for(const [key,[role,day,count,digest]] of recentDocuments){
  const found=documents.filter(n=>n.authority_key===key);
  assert.equal(found.length,1);
  const [item]=found;
  assert.deepEqual([item.population_scope,item.reference_date,item.presences,item.sha256],[role,day,count,digest]);
}
for(const n of documents){
  if(n.authority_key==='savona'){
    const group=corporateSeries.find(s=>s.key===n.source_key);
    const applicant=n.population_scope==='applicant';
    assert.equal(n.date_basis,'source_reference');
    assert.equal(n.reference_date,'2026-12-23');
    assert.equal(n.presences,applicant?29:437);
    assert.equal(n.sha256,applicant?'8aa6a54cf13ace64ae60a4a1376b966a8e8acd7500c8a04942fba824bfe21008':'9c836659bdb172982f6f53225de69fd9c356890d1a31687241753af7ed095bfc');
    assert.equal(group.total,n.presences);
    assert.ok(group.rows.length<=(applicant?0:134));
    assert.ok(group.rows.every(r=>['listed','renewal_update_in_progress'].includes(r.status)));
    assert.deepEqual(minimalData.series[n.source_key].cells,{[applicant?'documented_request':'withheld']:n.presences-group.rows.length});
    continue;
  }
  if(n.authority_key==='oristano'){
    const group=corporateSeries.find(s=>s.key===n.source_key);
    const applicant=n.population_scope==='applicant';
    assert.equal(n.date_basis,'source_reference');
    assert.equal(n.reference_date,'2026-12-09');
    assert.equal(n.presences,applicant?19:283);
    assert.equal(n.sha256,applicant?'ae36c6de4d7aff793955996d1ccec36444c285373be787d42ea11edada9d0e36':'ba2ff1df3201e92d3785a6d85815af4bacfe20fead56bd80ffb0c368a3e46880');
    assert.equal(group.total,applicant?19:353);
    assert.ok(group.rows.length<=(applicant?8:117));
    assert.ok(group.rows.every(r=>r.status===(applicant?'pending':'listed')));
    assert.deepEqual(minimalData.series[n.source_key].cells,{[applicant?'documented_request':'withheld']:n.presences-group.rows.length});
    continue;
  }
  if(n.authority_key==='venezia'){
    const group=corporateSeries.find(s=>s.key===n.source_key);
    const applicant=n.population_scope==='applicant';
    assert.equal(n.date_basis,'source_reference');
    assert.equal(n.reference_date,'2026-12-18');
    assert.equal(n.presences,applicant?251:1499);
    assert.equal(n.sha256,applicant?'900b3aad8cca3ad4b3efa919f3d5a72b2bd9ac5bb8997763b1c07af4c25c6194':'c27afbd0209b87e69158c39c8119fecb5222e20083d86e29b14c2184ada9e87d');
    assert.equal(group.total,applicant?307:1615);
    assert.ok(group.rows.length<=(applicant?166:496));
    assert.ok(group.rows.every(r=>r.status===(applicant?'pending':'listed')));
    assert.deepEqual(minimalData.series[n.source_key].cells,{[applicant?'documented_request':'withheld']:n.presences-group.rows.length});
    continue;
  }
  assert.equal(n.date_basis,'observation');
  assert.equal(n.reference_date,expanded.get(n.authority_key)?.[n.population_scope]?.[1]||recentDocuments.get(n.authority_key)?.[1]||'2026-12-21');
  assert.match(n.sha256,/^[a-f0-9]{64}$/);
  if(["reggio-emilia","reggio-calabria","livorno","nuoro","pavia","massa-carrara","rimini","treviso","teramo"].includes(n.authority_key)&&corporateSeries.some(s=>s.key===n.source_key)){
    const group=corporateSeries.find(s=>s.key===n.source_key);
    const listed=n.population_scope==='listed';
    const expiry=['livorno','pavia'].includes(n.authority_key);
    assert.equal(group.rows.length,n.presences);
    assert.equal(new Set(group.rows.map(r=>r.position)).size,n.presences);
    assert.ok(group.rows.every(r=>r.status===(listed?'documented_listing':'documented_request')&&
      (expiry?r.expiry&&!r.listed:!r.expiry&&(listed?r.listed:r.application))&&!r.identifier));
    assert.deepEqual(minimalData.series[n.source_key].cells,{});
    continue;
  }
  if(n.authority_key==='salerno'&&corporateSeries.some(s=>s.key===n.source_key)){
    const group=corporateSeries.find(s=>s.key===n.source_key);
    const listed=n.population_scope==='listed';
    assert.equal(group.rows.length,n.presences);
    assert.equal(new Set(group.rows.map(r=>r.position)).size,n.presences);
    assert.ok(group.rows.every(r=>r.status===(listed?'documented_listing':'documented_request')));
    assert.deepEqual(minimalData.series[n.source_key].cells,{});
    continue;
  }
  const remaining=n.presences-(consultation[n.source_key]||0);
  assert.ok(remaining===0||remaining>=10);
  assert.deepEqual(minimalData.series[n.source_key].cells,remaining?{[n.population_scope==='listed'?'documented_listing':'documented_request']:remaining}:{});
}
const selectedSeries=nationalData.series.filter(n=>!documents.includes(n)||corporateSeries.some(s=>s.key===n.source_key)).map(n=>{
  const s=corporateSeries.find(item=>item.key===n.source_key);
  assert.equal(s.date,n.reference_date);
  if(n.authority_key==='oristano'&&n.population_scope==='listed')assert.equal(s.total,353);
  else if(n.authority_key==='venezia')assert.equal(s.total,n.population_scope==='listed'?1615:307);
  else assert.equal(n.coverage==='corporate_only'?s.rows.length:s.total,n.presences);
  assert.equal(s.rows.length+Object.values(minimalData.series[s.key].cells).reduce((a,b)=>a+b,0),n.presences);
  return s;
});
const corporateCount=selectedSeries.reduce((sum,s)=>sum+s.rows.length,0);
const residualCount=nationalData.total-corporateCount-linkedCards;
const expandedRows=corporateCount+residualCount+linkedPages;
assert.equal(minimalData.corporate,corporateCount+linkedCards);
assert.equal(minimalData.minimal,residualCount);
const electoral=JSON.parse(fs.readFileSync('public-site/data/electoral.json'));
const registry=JSON.parse(fs.readFileSync('public-site/data/registry.json'));
const {publicStatistics,defaultStatisticsPeriod,publicDateDistributions}=require('../public-site/summary.js');
const dateNumber=text=>Number(text.replace(/\./g,''));
const baseURL=process.env.PUBLIC_SITE_URL||'http://127.0.0.1:8765/';

function visibleFocus(el){
  const box=el.getBoundingClientRect(),style=getComputedStyle(el);
  return el===document.activeElement&&el.matches(':focus-visible')&&
    style.outlineStyle!=='none'&&parseFloat(style.outlineWidth)>=2&&
    el.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2));
}

async function checkRegisterNavigation(page,width){
  const rows=corporateCount+linkedPages+Object.values(minimalData.series).reduce((n,s)=>n+Object.keys(s.cells).length,0);
  const results=page.getByRole('region',{name:'Risultati della ricerca'});
  const find=page.getByRole('button',{name:'Cerca Prefettura',exact:true});
  const picker=page.locator('#pos-picker'),lookup=picker.getByRole('searchbox');
  assert.ok(await page.locator('#national-panel [id]').evaluateAll(nodes=>new Set(nodes.map(el=>el.id)).size===nodes.length));
  // Reuse the loaded register and restore each viewport before continuing.
  for(const size of width===1440?[1280,width]:width===390?[360,width]:[width]){
    if(size!==page.viewportSize().width)await page.setViewportSize({width:size,height:900});
    await page.locator('#pos-query').press('Enter');
    assert.ok(await results.evaluate(visibleFocus));
    assert.ok(await results.evaluate(el=>el.scrollWidth<=el.clientWidth&&document.documentElement.scrollWidth<=innerWidth));
    const balance=await results.locator('.pos-balance').innerText();
    assert.equal(dateNumber(balance.match(/di ([\d.]+)\s+righe compatte/)[1]),rows);
    assert.equal(dateNumber(balance.match(/([\d.]+) presenze/)[1]),nationalData.total);
    assert.equal(await page.locator('#national-panel').getByRole('button',{name:'',exact:true}).count(),0);
    if(size<=760){
      await page.locator('#pos-state').focus();
      assert.ok(await page.locator('#pos-state').evaluate(visibleFocus));
      await page.keyboard.press('Shift+Tab');
      assert.ok(await find.evaluate(visibleFocus));
      await page.keyboard.press('Shift+Tab');
      assert.ok(await page.locator('#national-authority').evaluate(visibleFocus));
      await page.keyboard.press('Tab');
    }
    await find.press('Enter');
    await lookup.fill('zz_inesistente_qz');
    assert.equal(await picker.getByRole('status').innerText(),'Nessuna Prefettura trovata');
    await lookup.press('Escape');
    assert.equal(await picker.isVisible(),false);
    await page.waitForFunction(visibleFocus,await find.elementHandle());
    assert.equal(await page.locator('#national-authority').inputValue(),'all');
  }
}

async function checkCorporateBoundary(page){
  // Expanded groups have no dossier. They occupy the tail in A–Z and the
  // start in Z–A, including when a page straddles the boundary.
  const size=Number(await page.locator('#pos-size').inputValue());
  const file=page.locator('dialog.dossier[open]');
  for(const [sort,index,ordinal,step] of [
    ['reverse',residualCount+linkedPages,1,1],['name',corporateCount-1,corporateCount,-1]
  ]){
    await page.locator('#pos-sort').selectOption(sort);
    await page.locator('#pos-page').fill(String(Math.floor(index/size)+1));
    await page.locator('#pos-go').click();
    const row=page.locator('#pos-list > *').nth(index%size);
    assert.equal(await row.evaluate(el=>el.classList.contains('minimal-card')),false);
    await row.locator('summary').click();
    const read=async()=>(await file.locator('.file-footer small').innerText()).split(' di ').map(dateNumber);
    assert.deepEqual(await read(),[ordinal,corporateCount]);
    assert.ok(await file.locator(step>0?'[data-prev]':'[data-next]').isDisabled());
    await page.keyboard.press(step>0?'ArrowRight':'ArrowLeft');
    assert.deepEqual(await read(),[ordinal+step,corporateCount]);
    assert.equal(Number(await page.locator('#pos-page').inputValue()),Math.floor((index+step)/size)+1);
    await page.keyboard.press('Escape');
    await file.waitFor({state:'hidden'});
  }
}

(async()=>{
  fs.mkdirSync('test-results',{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try{
    // This workflow builds all approved aggregate and individual projections.
    // Run before the snapshot tests open the historical register.
    await checkOverview(browser,baseURL,registry);
    for(const width of [1440,768,390,320]){
      const page=await browser.newPage({viewport:{width,height:900}});
      const more=page.locator('#more-toggle');
      async function openSection(name){
        const tab=page.getByRole('button',{name,exact:true});
        if(width<=760&&['Robot','Tempi elettorali','Metodo e fonti'].includes(name)){
          await more.click();
          assert.equal(await more.getAttribute('aria-expanded'),'true');
        }
        await tab.click();
        assert.equal(await more.getAttribute('aria-expanded'),'false');
        assert.equal(await page.locator('.tab[aria-current=page]').count(),1);
      }
      const errors=[];
      page.on('pageerror',error=>errors.push(error.message));
      let registryRequests=0;
      const background=[];
      page.on('request',req=>{if(/\/data\/|\/robot-state\//.test(req.url()))background.push(req.url())});
      await page.goto(baseURL+'#taranto');
      await page.locator('#taranto-title:focus').waitFor();
      const comparison=await page.locator('#taranto-summary').textContent();
      assert.equal(await page.locator('#taranto-summary a').count(),3);
      assert.deepEqual(await page.locator('#taranto-summary tbody td').allTextContents(),['383','401','+18','226','220','-6']);
      const download=page.locator('#view-taranto a[download]');
      assert.equal(await page.locator('.research-table tbody tr').count(),10);
      assert.equal(await download.getAttribute('download'),'taranto-2026-12-11.csv');
      const [saved]=await Promise.all([page.waitForEvent('download'),download.click()]);
      assert.deepEqual(fs.readFileSync(await saved.path()),fs.readFileSync('docs/publication/riuso/taranto-2026-12-11/dati.csv'));
      assert.equal(await page.locator('#view-taranto .research-links a').count(),3);
      assert.deepEqual(background,[],'the comparison must load without national data or monitoring services');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.route('**/data/registry.json',route=>{registryRequests++;return route.abort()});
      await page.route('**/robot-state/state.json',route=>route.fulfill({json:{schema_version:1,robots:{cosenza:{status:'unchanged',checked_at:'2026-09-27T20:00:00Z',last_successful_check_at:'2026-09-27T20:00:00Z',requests:2,captured_urls:[],errors:[],pending_urls:[]}}}}));
      await page.locator('.research-credit a').click();
      await page.locator('#view-privacy.active').waitFor();
      assert.match(await page.locator('#view-privacy').innerText(),/Finalità e minimizzazione/);
      const inbox=page.locator('#privacy-contact');
      assert.equal(await inbox.getAttribute('href'),'mailto:'+await inbox.textContent());
      assert.equal(await page.locator('#privacy-title').evaluate(el=>el===document.activeElement),true);
      assert.equal(await page.locator('#privacy-objection').isVisible(),true);
      assert.equal(await page.locator('#privacy-reuse').isVisible(),true);
      assert.equal(await page.locator('#view-privacy a[href^="mailto:"]').count(),1);
      assert.deepEqual(background,[]);
      assert.equal(registryRequests,0);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      assert.equal(await more.isVisible(),width<=760);
      if(width<=760){
        const nav=page.locator('.menubar');
        assert.ok(await nav.evaluate(bar=>getComputedStyle(bar).position==='fixed'&&
          Math.abs(bar.getBoundingClientRect().bottom-innerHeight)<2));
        const tabs=nav.locator(':scope > button');
        assert.equal(await tabs.count(),5);
        assert.ok(await tabs.evaluateAll(items=>items.every(tab=>{
          const {width,height}=tab.getBoundingClientRect();
          return width>=44&&height>=44&&tab.scrollWidth<=tab.clientWidth+1;
        })));
        await more.click();
        await page.locator('#more-tabs [data-view="robots"]:focus').waitFor();
        await page.keyboard.press('Escape');
        assert.ok(await more.evaluate(el=>el===document.activeElement));
        assert.equal(await page.locator('#more-tabs').isVisible(),false);
        await more.click();
        await page.locator('#privacy-title').click();
        assert.equal(await page.locator('#more-tabs').isVisible(),false);
      }
      await page.goto(baseURL+'#method');
      await page.locator('#method-sources').waitFor();
      assert.equal(await page.locator('[data-view="quality"],#view-updates').count(),0);
      await page.locator('#method-quality > summary').click();
      assert.match(await page.locator('#method-quality').innerText(),/CONTROLLI E LIMITI/);
      await page.goto(baseURL+'#quality');
      await page.locator('#view-method.active #method-quality[open] summary:focus').waitFor();
      assert.equal(await page.locator('#view-quality').count(),0);
      assert.equal(await page.locator('#method-quality').count(),1);
      await page.locator('#q-status').waitFor();
      assert.equal(await page.locator('#q-results details').count(),nationalData.authorities);
      assert.deepEqual(await page.locator('#q-results .consultation-link').evaluateAll(nodes=>nodes.map(a=>a.getAttribute('href')).sort()),
        Object.keys(consultation).map(pageLink).sort());
      if(linkedPages){
        await page.locator('#q-consultation').evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
        await page.locator('#q-consultation').check();
        const places=new Set(documents.filter(s=>consultation[s.source_key]).map(s=>s.authority_key));
        assert.equal(await page.locator('#q-results details').count(),places.size);
        assert.equal(await page.locator('#q-results .consultation-link:visible').count(),linkedPages);
        await page.locator('#q-consultation').uncheck();
      }
      const fiscalPin=require('node:crypto').createHash('sha256').update(JSON.stringify(nationalData)).digest('hex');
      assert.equal(await page.locator('#q-fiscal').count(),
        Number(fiscalPin==='3b8150f8715b89c5eb74044b1893edb8b5232dbbf4b16e169acb74785ccc7f09'));
      if(await page.locator('#q-fiscal').count()){
        assert.match((await page.locator('#q-fiscal').textContent()).replace(/[.\s]/g,''),/82749presenze/);
        assert.match((await page.locator('#q-fiscal').textContent()).replace(/[.\s]/g,''),/Rieti·2250presenze/);
        assert.match(await page.locator('[data-place="rieti"] .q-source-balance').textContent(),/277 domande.*211.*67/);
        assert.match(await page.locator('[data-place="terni"] .q-source-balance').textContent(),/716[\s\S]*383/);
        assert.match(await page.locator('[data-place="vibo-valentia"] .q-source-balance').textContent(),/334[\s\S]*331/);
      }
      const coverage=await page.locator('#q-export').getAttribute('href');
      const coverageRows=decodeURIComponent(coverage.split(',')[1]).trimEnd().split('\r\n').slice(1).map(l=>l.split(','));
      assert.equal(coverageRows.length,nationalData.series.length);
      const withoutCards=new Set(coverageRows.map(r=>r[0]));
      for(const row of coverageRows){
        const source=nationalData.series.find(s=>s.source_key===row[1]);
        const hidden=Object.values(minimalData.series[row[1]].cells).reduce((a,b)=>a+b,0);
        const separate=consultation[row[1]]||0;
        assert.deepEqual(row,[source.authority_key,source.source_key,source.population_scope,source.date_basis,
          source.reference_date,source.presences,source.presences-hidden,source.presences-hidden-separate,
          separate,hidden,source.digest_basis||'',source.sha256||''].map(String));
        if(source.presences>hidden)withoutCards.delete(source.authority_key);
      }
      await page.selectOption('#q-access','none');
      assert.equal(await page.locator('#q-results details').count(),withoutCards.size);
      await page.selectOption('#q-access','all');
      await page.locator('#q-residual').check();
      const residualPlaces=new Set(nationalData.series.filter(s=>Object.keys(minimalData.series[s.source_key].cells).length).map(s=>s.authority_key));
      assert.equal(await page.locator('#q-results details').count(),residualPlaces.size);
      await page.locator('#q-residual').uncheck();
      await page.locator('#q-place').fill('Rovigo');
      assert.equal(await page.locator('#q-results details').count(),1);
      await page.locator('#q-results summary').click();
      assert.equal(await page.locator('#q-results a:not(.consultation-link)').getAttribute('href'),'#registry/rovigo');
      assert.match(await page.locator('#q-results').innerText(),/285 presenze[\s\S]*42 presenze|42 presenze[\s\S]*285 presenze/);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await page.route('**/robot-state/qualita*',route=>route.fulfill({status:404,body:''}));
      await page.locator('#q-verify').click();
      await page.locator('#q-evidence').filter({hasText:'indisponibile'}).waitFor();
      assert.equal(await page.locator('#q-results details').count(),1);
      await page.unroute('**/robot-state/qualita*');
      await openSection('Metodo e fonti');
      await page.locator('#view-method.active #method-sources').waitFor();
      await page.locator('#method-query').fill('ferrara');
      const visible=await page.locator('#method-sources li:visible').allTextContents();
      assert.ok(visible.length&&visible.every(s=>s.includes('Ferrara')));
      await page.locator('#method-query').fill('inesistente_0');
      assert.equal(await page.locator('#method-sources li:visible').count(),0);
      assert.match(await page.locator('#method-count').innerText(),/Nessuna fonte/);
      await page.locator('#method-query').clear();
      assert.equal(await page.locator('#method-sources li:visible').count(),await page.locator('#method-sources li').count());
      assert.equal(registryRequests,0,'The method and source index must not fetch the historical file');
      assert.deepEqual(await page.locator('#method-sources a:not(.consultation-link)').evaluateAll(links=>links.map(a=>a.getAttribute('href')).sort()),
        [...new Set(nationalData.series.map(s=>s.source_url))].sort());
      assert.deepEqual(await page.locator('#method-sources .consultation-link').evaluateAll(nodes=>nodes.map(a=>a.getAttribute('href')).sort()),
        Object.keys(consultation).map(pageLink).sort());
      const sourceLabels=await page.locator('#method-sources a:not(.consultation-link)').allTextContents();
      assert.equal(new Set(sourceLabels).size,sourceLabels.length,'Distinct source links require distinct accessible names');
      assert.ok(sourceLabels.some(s=>s.includes('Bologna')&&s.includes('post-sisma')));
      assert.ok(sourceLabels.some(s=>s.includes('Ferrara')&&s.includes('ricostruzione')));
      assert.equal(await page.locator('#view-method a[href="#archive"]').count(),1);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.goto(baseURL+'#electoral');
      await page.locator('#electoral-event').waitFor();
      assert.equal(registryRequests,0,'electoral deep link must not download registry');
      assert.equal(await page.locator('#electoral-event option').count(),6);
      assert.equal(await page.locator('#view-electoral .electoral-grid tbody tr').count(),111);
      for(const metric of ['weighted_mean_hours','weighted_p90_hours','last_hours']){
        await page.locator('#electoral-metric').selectOption(metric);
        const scores=await page.locator('.electoral-grid tbody tr').evaluateAll(rows=>rows.map(row=>row.cells[2].textContent).filter(value=>value!=='—').map(value=>Number(value.replace(',','.'))));
        assert.deepEqual(scores,[...scores].sort((a,b)=>a-b));
      }
      for(const event of electoral.events){
        await page.locator('#electoral-event').selectOption(event.id);
        assert.equal(await page.locator('.electoral-grid tbody tr').count(),event.provinces.length);
      }
      await page.locator('#electoral-event').selectOption('overall');
      await page.locator('#electoral-query').pressSequentially('Roma');
      assert.equal(await page.locator('#electoral-query').inputValue(),'Roma');
      const rankBefore=await page.locator('.electoral-grid tbody tr').first().locator('td').first().innerText();
      await page.locator('#electoral-query').fill('');
      const roma=page.locator('.electoral-grid tbody tr').filter({has:page.getByText('ROMA',{exact:true})});
      assert.equal(await roma.locator('td').first().innerText(),rankBefore,'filter preserves national rank');
      assert.deepEqual(await page.evaluate(()=>electoralRank([{province:'B',n:1},{province:'A',n:1},{province:'C',n:2}],p=>p.n).map(p=>p.rank)),[1,1,3]);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.screenshot({path:`test-results/electoral-${width}.png`,fullPage:false});
      await openSection('Robot');
      await page.locator('#robot-q').waitFor();
      assert.equal(await page.locator('#documentary-taranto').count(),0);
      assert.equal(await page.locator('#view-robots a[href="#taranto"]').count(),1);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.getByRole('button',{name:'Prefetture',exact:true}).click();
      const partialReview=page.locator('#partial-source-review');
      await partialReview.locator('summary').click();
      assert.equal(await partialReview.locator('article').count(),4);
      assert.equal(await partialReview.locator('article').filter({hasText:'Data di edizione non accertata'}).count(),2);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      const csvPartial=await partialReview.locator('[download]').getAttribute('href');
      const partialLines=decodeURIComponent(csvPartial.split(',')[1]).trim().split('\n');
      assert.equal(partialLines.length,5);
      for(const line of partialLines.slice(1)){
        const fields=line.split(',');
        assert.equal(fields.length,13);
        if(fields[0]==='Brindisi'){
          assert.equal(+fields[5],+fields[6]+ +fields[7]+ +fields[8]);
          assert.equal(fields[2],'2026-12-18');
        }else{
          assert.equal(fields[0],'Ragusa');
          assert.equal(fields[2],'');
          assert.equal(+fields[6],fields[1]==='Iscritte'?657:42);
        }
      }
      await partialReview.locator('summary').click();
      const totals=page.locator('#source-totals');
      await totals.locator('summary').click();
      assert.equal(await totals.locator('article').count(),8);
      const bresciaTotals=totals.locator('[data-authority=brescia]');
      assert.match(await bresciaTotals.innerText(),/22\/12\/2026 · edizione/);
      assert.deepEqual((await bresciaTotals.locator('dd').allTextContents()).map(dateNumber),[2048,156,970]);
      assert.match(await bresciaTotals.locator('a').getAttribute('href'),/52704899044\/job\/163112888713$/);
      assert.match(await totals.locator('[data-authority=potenza]').innerText(),/25\/12\/2026 · osservazione/);
      assert.deepEqual(await totals.locator('[data-authority=biella] dd').allTextContents(),['206','22','20']);
      const brindisiTotals=totals.locator('[data-authority=brindisi]');
      assert.match(await brindisiTotals.innerText(),/23\/12\/2026 · edizione/);
      assert.deepEqual(await brindisiTotals.locator('dd').allTextContents(),['328','90','32']);
      assert.match(await brindisiTotals.locator('a').getAttribute('href'),/52338980422\/job\/161879960220$/);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      const historyPanel=totals.locator('#potenza-history');
      assert.deepEqual(await historyPanel.locator('tbody tr td:last-child').allTextContents(),['+4','-3','+9','+10']);
      const [potenzaFile]=await Promise.all([page.waitForEvent('download'),historyPanel.locator('a[download]').click()]);
      assert.equal(potenzaFile.suggestedFilename(),'potenza-osservazioni.csv');
      assert.deepEqual(fs.readFileSync(await potenzaFile.path(),'utf8').trim().split('\n').slice(1).map(s=>s.split(',').slice(0,5).join(',')),
        ['2026-12-13,272,410,376,1058','2026-12-16,271,411,381,1063','2026-12-20,271,411,381,1063','2026-12-25,276,407,385,1068']);
      const [countsFile]=await Promise.all([page.waitForEvent('download'),totals.locator('a[download="stati-documentali.csv"]').click()]);
      assert.equal(countsFile.suggestedFilename(),'stati-documentali.csv');
      const csv=fs.readFileSync(await countsFile.path(),'utf8').trim().split('\n');
      assert.deepEqual(csv.slice(1).map(s=>s.split(',').slice(0,7).join(',')),[
        'Biella,2026-12-21,edizione,206,22,20,248',
        'Brescia,2026-12-22,edizione,2048,156,970,3174','Brindisi,2026-12-23,edizione,328,90,32,450','Cagliari,2026-12-13,edizione,750,56,31,837','Como,2026-12-24,edizione,358,41,19,418','Lucca,2026-12-15,edizione,218,138,107,463',
        'Potenza,2026-12-25,osservazione,276,407,385,1068','Taranto,2026-12-23,edizione,229,176,224,629']);
      assert.ok(csv.every(line=>line.split(',').length===10));
      assert.deepEqual(csv.at(-1).split(',').slice(-2),['2026-12-23','2026-12-23']);
      assert.match(await totals.locator('[data-authority=taranto]').innerText(),/23\/12\/2026 · edizione/);
      await totals.locator('summary').click();
      const docs=page.locator('#document-counts');
      await docs.locator('summary').click();
      assert.deepEqual(await docs.locator('.document-admitted').allTextContents(),['oristano','savona'].map(key=>{
        const n=nationalData.series.filter(s=>s.authority_key===key).reduce((sum,s)=>sum+s.presences,0);
        return n.toLocaleString('it-IT')+' presenze documentali nel registro';
      }));
      assert.deepEqual(await docs.locator('dl:first-of-type dd').allTextContents(),['353','19','437','29','438','28']);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      const [exported]=await Promise.all([page.waitForEvent('download'),docs.locator('[download="occorrenze-documentali.csv"]').click()]);
      const rows=fs.readFileSync(await exported.path(),'utf8').trim().split('\n');
      assert.ok(rows.every(line=>line.split(',').length===8));
      assert.deepEqual(rows.slice(1).map(s=>s.split(',').slice(0,4).join(',')),[
        'Oristano,2026-12-09,353,19','Savona,2026-12-23,437,29','Savona,2026-12-18,438,28']);
      const savonaCurrent=docs.locator('article').filter({hasText:'23/12/2026'});
      assert.equal(await savonaCurrent.locator('.document-groups').count(),0);
      assert.match(await savonaCurrent.textContent(), /466 presenze documentali nel registro/);
      assert.ok(rows[2].endsWith('/runs/52260478768/job/161613044860'));
      assert.match(await docs.locator('article').filter({hasText:'18/12/2026'}).locator('h3').textContent(),/storico/);
      const [detailFile]=await Promise.all([page.waitForEvent('download'),docs.locator('[download="dettaglio-elenchi.csv"]').click()]);
      const detailRows=fs.readFileSync(await detailFile.path(),'utf8').trim().split('\n').slice(1);
      const values=['73','36','57','22','68','32','5','5','10','45','36','130','68','128','76'];
      assert.deepEqual(await docs.locator('.document-groups dd').allTextContents(),values);
      assert.deepEqual(detailRows.map(line=>line.split(',')[5]),values);
      assert.ok(detailRows.every(line=>line.split(',').length===8));
      assert.equal(detailRows[13].split(',')[4],'Nulla osta scaduto');
      await docs.locator('summary').click();
      await page.locator('#pref-q').fill('Taranto');
      const beforeComparison=background.length;
      await page.locator('.prefecture-grid .row-toggle').first().click();
      await page.locator('#taranto-verifica').click();
      await page.locator('#taranto-title:focus').waitFor();
      assert.equal(background.length,beforeComparison);
      assert.equal(new URL(page.url()).hash,'#taranto');
      assert.equal(await page.locator('#taranto-summary').textContent(),comparison);
      await page.goBack();
      assert.equal(await page.locator('#pref-q').inputValue(),'Taranto');
      await openSection('Robot');
      await page.locator('#robot-q').waitFor();
      assert.equal(registryRequests,0);
      assert.equal(await page.locator('.robot-grid tbody tr').count(),106);
      if(width<=760){
        assert.ok(await page.locator('.robot-grid').evaluate(table=>table.scrollWidth<=table.clientWidth));
        assert.equal(await page.locator('.robot-grid tbody tr').first().locator('td').nth(3).getAttribute('data-label'),'Ultima edizione pubblicata');
      }
      assert.equal(await page.locator('#robot-sort').inputValue(),'gap');
      assert.match(await page.locator('.robot-grid tbody tr').first().locator('td').first().innerText(),/Cosenza/);
      await page.locator('#robot-sort').selectOption('name');
      assert.match(await page.locator('.robot-grid tbody tr').first().locator('td').first().innerText(),/Agrigento/);
      await page.locator('#robot-sort').selectOption('not_comparable');
      await page.locator('#robot-sort').selectOption('gap');
      assert.deepEqual((await page.locator('.robot-grid thead th').allTextContents()).slice(3,5),
        ['Ultima edizione pubblicata','Documenti successivi rilevati']);
      const cosenzaPublic=JSON.parse(fs.readFileSync('public-site/data/prefectures.json')).prefectures.find(p=>p.authority_key==='cosenza');
      assert.ok(cosenzaPublic?.last_source_update);
      assert.equal((await page.locator('.robot-grid tbody tr').count()),106);
      await page.locator('#robot-q').fill('cosenza');
      assert.equal(await page.locator('.robot-grid tbody tr').count(),1);
      assert.equal((await page.locator('.robot-grid tbody tr td').nth(3).innerText()).trim(),
        cosenzaPublic.last_source_update.split('-').reverse().join('/'));
      assert.match((await page.locator('.robot-grid tbody tr td').nth(4).innerText()),/0/);
      await page.getByRole('button',{name:'Apri robot',exact:true}).click();
      assert.match(await page.locator('#view-robots').innerText(),/Nessuna variazione rilevata/);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.screenshot({path:`test-results/robots-${width}.png`,fullPage:false});
      await page.getByRole('button',{name:'Registro',exact:true}).click();
      await page.locator('#open-archive').waitFor({state:'attached'});
      assert.equal(registryRequests,0,'National counts do not load historical records');
      assert.equal(await page.locator('#pos-open').count(),0);
      assert.equal(await page.locator('[data-view="societa"]').count(),0);
      await page.locator('#pos-query').waitFor();
      assert.equal(await page.locator('#pos-coverage').isVisible(),false);
      const sourceMenu=page.locator('#national-sources summary');
      async function registryTool(id,mobile){
        // On narrow screens the desktop button exists during loading and
        // moves into the sources menu once positions have rendered.
        const panel=page.locator('#view-registry.active #national-panel[data-ready]');
        await panel.locator('#pos-query').waitFor();
        const button=panel.locator(id);
        const compact=width<=760 && await panel.locator('.public-banner').count()>0;
        assert.equal(await button.isVisible(),!compact,'Archive and coverage controls must match the settled layout');
        if(!compact)return button.click();
        if(!await page.locator('#national-sources details').evaluate(el=>el.open))await sourceMenu.click();
        await page.locator('#national-sources '+mobile).click();
      }
      await registryTool('#national-coverage','[data-coverage]');
      assert.deepEqual((await page.locator('.register-notice div p').first().innerText()).match(/[\d.]+(?= )/g).slice(0,3).map(dateNumber),[corporateCount+linkedCards,residualCount,nationalData.total]);
      await page.keyboard.press('Escape');
      await registryTool('#open-archive','[data-archive]');
      await page.locator('.register-notice button').first().click();
      if(await page.locator('#national-sources details').evaluate(el=>el.open))await sourceMenu.click();
      assert.equal(registryRequests,0);
      assert.equal(await page.locator('#pos-list summary').count(),25);
      const firstRow=page.locator('#pos-list summary').first();
      assert.ok(await firstRow.evaluate(el=>el.getBoundingClientRect().top<innerHeight-100),'The first result must fit on the initial screen');
      assert.equal(await page.locator('.view.active h1').count(),1);
      if(width<=760){
        assert.ok(await firstRow.evaluate(el=>el.getBoundingClientRect().bottom<
          document.querySelector('.menubar').getBoundingClientRect().top));
        await page.locator('#pos-query').fill('zz_no_position_xyz');
        await page.locator('#pos-query').press('Enter');
        assert.equal(await page.evaluate(()=>document.activeElement.id),'pos-results-title');
        await openSection('Metodo e fonti');
        await openSection('Registro');
        await page.locator('#pos-recover').waitFor();
        assert.equal(await page.locator('#pos-query').inputValue(),'zz_no_position_xyz');
        assert.ok(!page.url().includes('zz_no_position_xyz'));
        await page.locator('#pos-clear').click();
        await page.locator('#pos-list summary').first().waitFor();
      }
      // The searchable directory and the native selection share one filter.
      await checkRegisterNavigation(page,width);
      await page.locator('#pos-find').click();
      assert.equal(await page.locator('#pos-choices button').count(),nationalData.authorities+1);
      await page.locator('#pos-lookup').fill('reggio cala');
      assert.equal(await page.locator('#pos-picker [role=status]').innerText(),'1 risultato');
      await page.locator('#pos-lookup').press('ArrowDown');
      assert.ok(await page.locator('#pos-choices button').first().evaluate(visibleFocus));
      await page.keyboard.press('ArrowUp');
      assert.ok(await page.locator('#pos-lookup').evaluate(visibleFocus));
      await page.locator('#pos-lookup').press('Enter');
      assert.equal(await page.locator('#national-authority').inputValue(),'reggio-calabria');
      await page.locator('[data-remove="authority"]').click();
      assert.equal(await page.locator('#national-authority').inputValue(),'all');
      const token=await firstRow.locator('.pos-name').evaluate(el=>el.textContent.replace(/[^A-Za-z0-9]/g,'').slice(0,6));
      assert.ok(token);
      await page.locator('#pos-query').fill(token);
      assert.ok(await page.locator('#pos-list .pos-name mark').count()>0);
      await page.locator('#pos-clear').click();
      await page.locator('#pos-extra summary').click();
      for(const value of ['listed','pending'])await page.locator('#pos-states input[value="'+value+'"]').check();
      assert.equal(await page.locator('#pos-state').inputValue(),'multiple');
      await page.locator('[data-remove="state-pending"]').click();
      assert.equal(await page.locator('#pos-state').inputValue(),'listed');
      await page.locator('#pos-from').fill('2026-12-10');
      await page.locator('#pos-to').fill('2026-12-01');
      assert.ok(await page.locator('#pos-done').isDisabled());
      assert.equal(await page.locator('#pos-extra [aria-invalid=true][aria-describedby=pos-date-error]').count(),2);
      assert.match(await page.locator('#pos-extra [role=alert]').innerText(),/data iniziale.*data finale/);
      assert.equal(await page.locator('#pos-count').innerText(),'Intervallo non valido');
      await page.locator('#pos-extra summary').click();
      await page.getByRole('button',{name:'Correggi le date'}).press('Enter');
      assert.ok(await page.locator('#pos-from').evaluate(visibleFocus));
      assert.equal(await page.locator('#pos-from').inputValue(),'2026-12-10');
      assert.equal(await page.locator('#pos-state').inputValue(),'listed');
      await page.locator('#pos-from').fill('2026-12-01');
      assert.equal(await page.locator('#pos-extra [aria-invalid=true]').count(),0);
      assert.equal(await page.locator('#pos-date-error').textContent(),'');
      assert.ok(await page.locator('#pos-done').isEnabled());
      await page.locator('#pos-clear').click();
      // The named-record cursor must cross page boundaries without losing the tab.
      const lastRow=page.locator('#pos-list summary').nth(24);
      assert.equal(await lastRow.getAttribute('aria-haspopup'),'dialog');
      await lastRow.press('Enter');
      const dossier=page.locator('dialog.dossier[open]');
      assert.equal(await lastRow.getAttribute('aria-controls'),await dossier.getAttribute('id'));
      assert.ok(await dossier.locator('.file-tabs [aria-pressed=true]').evaluate(visibleFocus));
      await page.keyboard.press('Shift+Tab');
      assert.ok(await dossier.getByRole('button',{name:'Chiudi fascicolo'}).evaluate(visibleFocus));
      assert.equal(await dossier.getByRole('button',{name:'',exact:true}).count(),0);
      await dossier.locator('[data-dates]').click();
      assert.equal(await dossier.locator('.source-date time').count(),1);
      const eventDates=await dossier.locator('.file-events time').evaluateAll(nodes=>nodes.map(el=>el.dateTime));
      assert.deepEqual(eventDates,[...eventDates].sort());
      const destination=await dossier.locator('.file-footer a').getAttribute('href');
      await dossier.locator('[data-source]').click();
      assert.equal(await dossier.locator('.file-footer a').getAttribute('href'),destination);
      assert.equal(await dossier.locator('.file-extra[open]').count(),0);
      await dossier.locator('.file-extra summary').first().click();
      assert.ok(await dossier.locator('[data-copy]').isVisible());
      await dossier.locator('.file-tabs button').nth(1).click();
      await page.keyboard.press('ArrowRight');
      assert.equal(await page.locator('#pos-page').inputValue(),'2');
      assert.equal(await dossier.locator('[aria-pressed=true]').innerText(),'Date');
      assert.equal(await firstRow.getAttribute('aria-current'),'true');
      if(width>=1024){
        assert.ok(await firstRow.evaluate(el=>el.offsetWidth>400 &&
          el.getBoundingClientRect().right<=document.querySelector('.dossier').getBoundingClientRect().left));
        await page.locator('#pos-list summary').nth(1).click();
        assert.equal(await dossier.locator('[aria-pressed=true]').innerText(),'Date');
        await page.keyboard.press('ArrowLeft');
      }
      await dossier.locator('[data-prev]').click();
      assert.equal(await page.locator('#pos-page').inputValue(),'1');
      await dossier.getByRole('button',{name:'Chiudi fascicolo'}).click();
      await page.waitForFunction(()=>document.activeElement===document.querySelectorAll('#pos-list summary')[24]);
      await page.evaluate(()=>window.scrollTo(0,0));
      // An observation is never a substitute for an individual date.
      const undated=corporateSeries.flatMap(s=>s.rows).find(r=>r.position&&!r.application&&!r.listed&&!r.expiry);
      if(undated){
        await page.locator('#pos-query').fill(undated.position);
        await firstRow.click();
        await dossier.locator('[data-dates]').click();
        assert.equal(await dossier.locator('.file-events').count(),0);
        assert.ok(await dossier.locator('.missing-date').isVisible());
        assert.equal(await dossier.locator('time').count(),1);
        await page.keyboard.press('Escape');
        await page.locator('#pos-clear').click();
      }
      // A punctuation-free alias must still return the source spelling.
      const sample=await page.locator('#pos-list .pos-name').first().textContent();
      const alias=sample.replace(/[^A-Za-z0-9 ]/g,'').trim();
      if(alias&&/^[a-z0-9. ]+$/i.test(sample)){
        await page.locator('#pos-query').fill(alias);
        assert.ok((await page.locator('#pos-list .pos-name').allTextContents()).includes(sample));
        await page.locator('#pos-clear').click();
      }
      if(width>=1100){
        const tree=page.locator('#registry-tree');
        await tree.locator('[data-filter="national-authority"]').first().waitFor({state:'attached'});
        assert.equal(await tree.locator('[data-filter="national-authority"]').count(),nationalData.authorities);
        await page.locator('.folders').click();
        assert.equal(await tree.isVisible(),false);
        await page.locator('.folders').click();
      }
      const controls=page.locator('#pos-tools');
      assert.equal(await controls.isVisible(),true);
      {
        assert.equal(await page.locator('#pos-options').isVisible(),false);
        await controls.focus();
        await controls.press('Enter');
        assert.equal(await controls.getAttribute('aria-expanded'),'true');
      }
      assert.equal(await page.locator('#pos-options').isVisible(),true);
      assert.equal(await page.locator('#pos-list .pos-row-summary').first().locator('strong, span').count(),4);
      assert.match(await page.locator('#pos-list .pos-row-summary').first().getAttribute('aria-label'),/Prefettura:.*Stato:.*Data della fonte:/);
      assert.match(await page.locator('#pos-count').innerText(),/^1–25 di [\d.]+$/);
      assert.equal(await page.locator('#pos-count').innerText(),await page.locator('#pos-range-bottom').innerText());
      assert.equal(await page.locator('#pos-kind').inputValue(),'compact');
      assert.equal(await page.locator('#view-registry .national-sources').count(),1);
      const positions=page.locator('#pos-list details');
      await page.locator('#national-authority').selectOption('latina');
      const latina=documents.filter(s=>s.authority_key==='latina');
      const remaining=latina.filter(s=>s.presences!==consultation[s.source_key]).length;
      const compact=remaining+latina.filter(s=>consultation[s.source_key]).length;
      assert.equal(await positions.count(),remaining);
      assert.equal(await page.locator('#pos-count').innerText(),`243 presenze · ${compact} righe compatte`);
      assert.equal(await page.locator('.pos-unit:not(:empty),.pos-presences:not(:empty)').count(),0);
      assert.equal(await positions.first().locator('summary').getAttribute('aria-haspopup'),null);
      await positions.first().locator('summary').click();
      await positions.first().locator('[data-expand-group]').click();
      assert.equal(await page.locator('#pos-list > *').count(),25);
      assert.ok(await positions.first().locator('summary').evaluate(e=>e===document.activeElement));
      assert.equal(await page.locator('#pos-query').isVisible(),false);
      // A filter entered nationally remains visible when changing territory.
      await page.locator('#national-authority').selectOption('all');
      await page.locator('#pos-query').fill('zz_no_position_xyz');
      await page.locator('#national-authority').selectOption('latina');
      assert.ok(await page.locator('#pos-query').isVisible());
      await page.locator('#pos-recover').click();
      assert.ok(await page.locator('#national-authority').evaluate(el=>el===document.activeElement));
      assert.equal(await page.locator('#national-authority').inputValue(),'latina');
      assert.equal(await positions.count(),remaining);
      await page.locator('#pos-clear').click();
      await page.locator('#pos-extra summary').click();
      await page.locator('#pos-form').selectOption('SRL');
      await page.locator('#pos-section').selectOption('III');
      const filtered=selectedSeries.flatMap(s=>s.rows).filter(r=>r.form==='SRL'&&r.sections.includes('III')).length;
      assert.ok(filtered>0);
      assert.equal(dateNumber((await page.locator('#pos-count').innerText()).split(' di ').at(-1).split(' ')[0]),filtered);
      assert.equal(await page.locator('.minimal-card').count(),0);
      const csvLabel=await page.locator('#company-csv').getAttribute('aria-label');
      assert.equal(dateNumber(csvLabel.match(/CSV · ([\d.]+) presenze societarie$/)[1]),filtered);
      const [filteredFile]=await Promise.all([page.waitForEvent('download'),page.locator('#company-csv').click()]);
      assert.equal(filteredFile.suggestedFilename(),'societa-white-list.csv');
      assert.equal(fs.readFileSync(await filteredFile.path(),'utf8').trimEnd().split('\r\n').length,filtered+1);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.locator('#pos-kind').selectOption('minimal');
      for(const field of ['form','section'])assert.equal(await page.locator('#pos-'+field).inputValue(),'');
      await page.locator('#pos-kind').selectOption('all');
      await page.locator('#pos-extra summary').click();
      assert.equal(await page.locator('#pos-kind').isVisible(),false);
      if(width===1440||width===390)await checkCorporateBoundary(page);
      await page.locator('#pos-sort').selectOption('date');
      const latest=[...nationalData.series].filter(s=>s.presences).map(s=>s.reference_date).sort().at(-1);
      assert.ok((await page.locator('.pos-date').first().innerText()).includes(latest.split('-').reverse().join('/')));
      await page.locator('#pos-sort').selectOption('name');
      await page.locator('#pos-size').selectOption('100');
      assert.equal(await page.locator('#pos-list summary').count(),100);
      await page.locator('#pos-page').fill('2');
      await page.locator('#pos-go').click();
      assert.match(await page.locator('#pos-count').innerText(),/^101–200 di /);
      await page.locator('#pos-prev-bottom').click();
      assert.match(await page.locator('#pos-count').innerText(),/^1–100 di /);
      const lastPositionPage=Math.ceil(expandedRows/100);
      await page.locator('#pos-page').fill(String(lastPositionPage));
      await page.locator('#pos-go').click();
      assert.equal(await page.locator('#pos-list > *').count(),expandedRows-(lastPositionPage-1)*100);
      assert.equal(await page.locator('#pos-next-bottom').isDisabled(),true);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.locator('#pos-clear').click();
      assert.equal(await page.locator('#pos-list summary').count(),25);
      assert.equal(await page.locator('#pos-size').inputValue(),'25');
      await page.locator('#pos-extra summary').click();
      await page.locator('#pos-kind').selectOption('minimal');
      assert.equal(dateNumber((await page.locator('#pos-count').innerText()).split(' di ').at(-1).split(' ')[0]),residualCount);
      await page.locator('.minimal-card summary').first().click();
      assert.equal(await page.locator('.minimal-card[open] .pos-fields b').count(),0);
      assert.ok(await page.locator('#company-csv').isDisabled());
      await page.locator('#pos-kind').selectOption('grouped');
      assert.match(await page.locator('#pos-count').getAttribute('aria-label'),/gruppi/);
      assert.equal(dateNumber((await page.locator('#pos-results-title .pos-balance').innerText()).match(/([\d.]+) presenze/)[1]),residualCount);
      assert.match(await page.locator('.minimal-card summary').first().innerText(),/presenze/);
      await page.locator('#pos-query').fill('zz_no_position_xyz');
      assert.equal(await page.locator('.minimal-card').count(),0);
      await page.locator('#pos-clear').click();
      for(const doc of documents){
        if(expanded.has(doc.authority_key)||['savona','oristano','venezia'].includes(doc.authority_key))continue;
        await page.locator('#national-authority').selectOption(doc.authority_key);
        assert.equal(dateNumber((await page.locator('#pos-count').innerText()).split(' di ').at(-1).split(' ')[0]),doc.presences);
        assert.match(await page.locator('#pos-coverage').innerText(),/Copertura parziale.*Stato attuale non verificato/);
        const observed=doc.reference_date.split('-').reverse().join('/');
        if(corporateSeries.some(s=>s.key===doc.source_key)){
          assert.ok(await page.locator('#pos-query').isVisible());
          assert.equal(await page.locator('#company-csv').evaluate(el=>el.hidden),false);
          const first=page.locator('#pos-list summary').first();
          assert.ok((await first.textContent()).includes(observed));
          assert.ok((await first.innerText()).includes(doc.population_scope==='listed'?'Iscrizione':'Domanda'));
          await first.click();
          const file=page.locator('dialog.dossier[open]');
          assert.ok(!(await file.innerText()).includes('Prima istanza'));
          await file.locator('.file-tabs button').nth(2).click();
          await file.locator('[data-fields]').click();
          const fields=file.locator('.pos-fields');
          assert.ok((await fields.innerText()).includes(doc.source_key+'/2026-12-21/'));
          assert.ok(!(await fields.innerText()).includes('Prima istanza'));
          await file.getByRole('button',{name:'Chiudi fascicolo',exact:true}).click();
          await file.waitFor({state:'detached'});
          assert.equal(await page.locator('dialog.dossier[open]').count(),0);
          assert.equal(await page.locator('#company-csv').isEnabled(),true);
          assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
          continue;
        }
        assert.ok((await page.locator('.minimal-card summary').first().textContent()).includes(observed));
      }
      for(const authority of ['oristano','savona','venezia','biella','como','potenza','taranto','brindisi','cagliari','lucca']){
        const count=selectedSeries.filter(s=>s.authority===authority).reduce((n,s)=>n+s.rows.length,0);
        await page.locator('#national-authority').selectOption(authority);
        assert.equal(dateNumber((await page.locator('#pos-coverage').innerText()).split(' ')[0]),count);
        if(!count){
          assert.ok(await page.locator('.minimal-card').count()>0);
          continue;
        }
        await page.locator('#pos-list summary').first().click();
        const file=page.locator('dialog.dossier[open]');
        await file.locator('.file-tabs button').nth(2).click();
        await file.locator('[data-fields]').click();
        const fields=file.locator('.pos-fields');
        assert.ok(await fields.isVisible());
        const id=await fields.locator('b').first().textContent();
        await file.locator('.file-tabs button').nth(1).click();
        assert.equal(await file.locator('.source-date time').count(),1);
        assert.ok(await file.locator('.file-events time,.missing-date').count()>0);
        await file.locator('.file-tabs button').nth(2).click();
        assert.equal(await file.locator('a[href^="https:"]').count(),1);
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('.dossier[open]').count(),0);
        await page.locator('#pos-query').fill(id);
        assert.ok(await page.locator('#pos-list summary').count()>0);
        assert.equal(new URL(page.url()).hash,'#registry/'+authority);
        assert.equal(await page.locator('.minimal-card').count(),0);
        assert.ok(await page.locator('#company-csv').isEnabled());
        await page.locator('#pos-query').fill('zz_no_position_xyz');
        assert.equal(await page.locator('#pos-list summary').count(),0);
        await page.locator('#pos-clear').click();
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      }
      await page.locator('#national-authority').selectOption('all');
      assert.equal(registryRequests,0,'National positions must not load the historical registry');
      await page.locator('#national-authority').selectOption('savona');
      const requests=selectedSeries.find(s=>s.authority==='savona'&&s.population==='applicant');
      await page.locator('#company-series').selectOption(requests.key);
      assert.ok((await page.locator('#pos-coverage').innerText()).includes('0 schede consultabili · 29 minimizzate · 29 presenze'));
      assert.equal(await page.locator('#pos-list summary').count(),1);
      assert.equal(await page.locator('#company-permalink').getAttribute('href'),'#societa/savona');
      await page.locator('#national-authority').selectOption('all');
      await registryTool('#open-archive','[data-archive]');
      assert.match(await page.locator('.register-notice').innerText(),/113 MB/);
      await page.locator('.register-notice [value=confirm]').click();
      await page.locator('#open-archive[data-retry]').waitFor();
      assert.equal(await page.locator('.national-series li').count(),nationalData.series.length);
      await page.getByRole('button',{name:'Prefetture',exact:true}).click();
      await page.locator('#pref-q').waitFor();
      await openSection('Metodo e fonti');
      await page.locator('#view-method.active #method-quality > summary').click();
      await page.locator('#method-quality .section-title').first().waitFor();
      await openSection('Tempi elettorali');
      await page.locator('#electoral-event').waitFor();
      assert.equal(registryRequests,1,'failed registry is not silently refetched by other sections');
      await page.unroute('**/data/registry.json');
      await page.getByRole('button',{name:'Registro',exact:true}).click();
      await page.locator('#pos-query').waitFor();
      const banner=await page.locator('#view-registry .public-banner').innerText();
      assert.ok(banner.includes(nationalData.authorities+' Prefetture'));
      assert.ok((await page.locator('#pos-coverage').innerText()).includes(nationalData.total.toLocaleString('it-IT')+' presenze'));
      assert.ok((await page.locator('#national-sources').textContent()).includes(nationalData.latest.split('-').reverse().join('/')));
      assert.equal(await page.locator('.national-series li a:not(.consultation-link)').count(),nationalData.series.length);
      assert.equal(await page.locator('.national-series li .consultation-link').count(),linkedPages);
      assert.equal(await page.locator('.national-series code').count(),nationalData.series.length);
      await page.locator('#national-sources summary').click();
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      assert.equal(await page.locator('.documentary-note').count(),0);
      for(const [key,expected] of expanded){
        await page.locator('#national-authority').selectOption(key);
        const groups=documents.filter(s=>s.authority_key===key);
        if(key==='salerno'&&corporateSeries.some(s=>s.authority===key)){
          assert.equal(corporateSeries.filter(s=>s.authority===key).length,2);
          assert.equal(await page.locator('#pos-query').isVisible(),true);
          assert.equal(dateNumber((await page.locator('#pos-count').innerText()).split(' di ').at(-1).split(' ')[0]),1048);
          for(const row of groups){
            await page.locator('#company-series').selectOption(row.source_key);
            const summary=page.locator('#pos-list summary').first();
            const listed=row.population_scope==='listed';
            assert.equal(dateNumber((await page.locator('#pos-count').innerText()).split(' di ').at(-1).split(' ')[0]),listed?696:352);
            assert.ok((await summary.innerText()).includes(listed?'Iscrizione':'Domanda'));
            assert.equal(await summary.locator('.pos-date').innerText(),'26/12/2026');
            assert.match(await summary.getAttribute('aria-label'),/Fonte consultata il/);
            assert.equal(await summary.locator('button').count(),0);
            assert.equal(await page.locator('#company-csv').isEnabled(),true);
            await summary.locator('.pos-date').click();
            assert.equal(await page.locator('.register-notice').count(),0);
            if(!listed)assert.ok((await page.locator('dialog.dossier[open]').innerText()).includes('stato attuale non indicato'));
            await page.keyboard.press('Escape');
            assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
          }
          await page.locator('#company-series').selectOption('all');
          continue;
        }
        assert.equal(await page.locator('#pos-state').isVisible(),false);
        assert.equal(groups.length,Object.keys(expected).length);
        const sum=Object.values(expected).reduce((a,[n])=>a+n,0);
        const countLabel=async()=>dateNumber((await page.locator('#national-count').innerText()).split(' ')[0]);
        assert.equal(await countLabel(),sum);
        assert.equal(await page.locator('#pos-list summary').count(),groups.filter(g=>consultation[g.source_key]!==g.presences).length);
        assert.equal(await page.locator('#pos-list .consultation-card').count(),groups.filter(g=>consultation[g.source_key]).length);
        assert.equal(await page.locator('#company-series-filter').isVisible(),groups.length>1);
        assert.equal(await page.locator('#pos-query').isVisible(),false);
        assert.equal(await page.locator('.documentary-note').count(),1);
        if(key==='la-spezia')assert.match(await page.locator('.documentary-note').textContent(),/65 posizioni datate.*13 domande.*Copertura parziale/s);
        const historyPanel=page.locator('#vicenza-history');
        assert.equal(await historyPanel.count(),key==='vicenza'?1:0);
        if(key==='vicenza'){
          const [csv]=await Promise.all([page.waitForEvent('download'),historyPanel.locator('a[download]').click()]);
          const rows=fs.readFileSync(await csv.path(),'utf8').trim().split('\n').slice(1);
          assert.deepEqual(rows.map(line=>line.split(',').slice(0,3).join(',')),[
            '2026-12-04,265,86','2026-12-10,263,90','2026-12-14,269,92','2026-12-21,266,91','2026-12-28,265,95']);
          assert.deepEqual(await historyPanel.locator('tbody a').evaluateAll(a=>a.map(x=>x.href)),
            rows.map(line=>line.split(',')[3]));
          await csv.delete();
        }
        if(key==='vicenza')assert.match(await page.locator('.documentary-note').textContent(),/265 posizioni verificate.*95 domande.*copertura parziale/s);
        if(key==='vibo-valentia')assert.match(await page.locator('.documentary-note').textContent(),/116 posizioni datate.*218 domande/s);
        if(key==='rovigo')assert.match(await page.locator('.documentary-note').textContent(),/285 iscrizioni verificate e 42 domande documentate.*Copertura parziale/);
        for(const row of groups){
          const role=row.population_scope;
          const [count,day]=expected[role];
          assert.equal(row.reference_date,day);
          assert.equal(row.presences,count);
          if(groups.length>1)await page.locator('#company-series').selectOption(row.source_key);
          assert.equal(await countLabel(),count);
          assert.equal(await page.locator('.national-series code').textContent(),row.sha256);
          assert.equal(await page.locator('.national-series li a:not(.consultation-link)').getAttribute('href'),row.source_url);
          const linked=consultation[row.source_key]||0;
          if(linked){
            for(const selector of ['#pos-coverage .consultation-link','.national-series .consultation-link','#pos-list .consultation-card']){
              assert.equal(await page.locator(selector).getAttribute('href'),pageLink(row.source_key));
              assert.ok((await page.locator(selector).textContent()).includes(linked+' schede'));
            }
          }
          assert.equal(await page.locator('#pos-list summary').count(),Number(count>linked));
          const summary=await page.locator(count>linked?'#pos-list summary':'#pos-list .consultation-card').textContent();
          assert.ok(summary.includes(count>linked?(role==='listed'?'Iscrizione':'Domanda'):(role==='listed'?'Elenco iscritte':'Domande')));
          assert.ok(summary.includes(day.split('-').reverse().join('/')));
          assert.ok(await page.locator('#company-csv').isDisabled());
          assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
        }
        if(groups.length>1)await page.locator('#company-series').selectOption('all');
        assert.equal(await countLabel(),sum);
      }
      for(const [key,[role,,count,digest,description]] of recentDocuments){
        const source=documents.find(n=>n.authority_key===key);
        await page.locator('#national-authority').selectOption(key);
        const displayedCount=await page.evaluate(n=>new Intl.NumberFormat('it-IT').format(n),count);
        assert.equal(await page.locator('#national-count').innerText(),displayedCount+' presenze · 1 elenco');
        assert.match(await page.locator('.documentary-note').innerText(),description);
        if(key==='reggio-emilia'&&corporateSeries.some(s=>s.key===source.source_key)){
          assert.ok(await page.locator('#pos-query').isVisible());
          assert.equal(await page.locator('.national-series code').textContent(),digest);
          assert.ok(await page.locator('#company-csv').isEnabled());
          continue;
        }
        assert.equal(await page.locator('#pos-query').isVisible(),false);
        const linked=consultation[source.source_key]||0;
        assert.equal(await page.locator('#company-information').innerText(),linked?
          `${linked} schede sono consultabili esclusivamente per elenco. Le denominazioni restano fuori dalla ricerca nazionale e dai file dell’indice.`:'');
        for(const selector of ['#pos-coverage .consultation-link','.national-series .consultation-link','#pos-list .consultation-card']){
          const link=page.locator(selector);
          assert.equal(await link.count(),Number(linked>0));
          if(linked){
            assert.equal(await link.getAttribute('href'),pageLink(source.source_key));
            assert.ok((await link.innerText()).includes(linked+' schede'));
          }
        }
        assert.equal(await page.locator('#pos-tools').getAttribute('aria-label'),'Ordina e impagina');
        assert.equal(await page.locator('.national-series li a:not(.consultation-link)').getAttribute('href'),source.source_url);
        assert.equal(await page.locator('.national-series code').textContent(),digest);
        assert.equal(await page.locator('#pos-list summary').count(),Number(count>linked));
        if(count>linked){
          const residual=await page.locator('#pos-list summary').innerText();
          assert.ok(residual.includes(role==='listed'?'Iscrizione':'Domanda'));
          assert.equal(await page.locator('#pos-list summary .pos-name').innerText(),
            new Intl.NumberFormat("it-IT").format(count-linked)+' presenze minimizzate');
        }
        assert.ok(await page.locator('#company-csv').isDisabled());
      }
      for(const [key,total] of [['oristano',302],['savona',466],['venezia',1750],['biella',248],['como',413],['taranto',628],['potenza',1063],['brescia',3187],['brindisi',448],['cagliari',837],['lucca',463]]){
        await page.locator('#national-authority').selectOption(key);
        assert.ok(await page.locator('#pos-query').isVisible());
        const label=await page.locator('#national-count').innerText();
        assert.equal(label.replace(/\.(?=\d{3} presenze)/,''),String(total)+(key==='potenza'?' presenze · 1 elenco':' presenze · 2 elenchi'));
        assert.equal(await page.locator('.national-series li').count(),key==='potenza'?1:2);
        const marker=page.locator('#venezia-marker-evidence');
        const newer=page.locator('#newer-presence-edition');
        if(['brescia','brindisi','biella','como','taranto'].includes(key)){
          assert.equal(await newer.count(),1,key);
          const csv=decodeURIComponent((await newer.locator('[download]').getAttribute('href')).split(',').slice(1).join(','));
          assert.equal(csv.trim().split('\n').length,2);
          assert.equal(csv.split('\n')[1].split(',')[0],key);
          if(key==='brescia'){
            assert.match(csv,/brescia,2026-12-22,2048,156,970,3174,/);
            assert.match(await newer.textContent(),/13 presenze in meno/);
          }
        }else assert.equal(await newer.count(),0);
        if(key==='brescia'){
          const selected=await page.locator('#national-sources details.national-sources').textContent();
          assert.match(selected,/2\.?011 iscritte · 180 aggiornamenti in corso · 996 domande/);
          assert.doesNotMatch(selected,/2\.?048 iscritte/);
        }
        if(key==='venezia'){
          assert.equal(await marker.count(),1);
          assert.match(await marker.textContent(),/479 diciture di aggiornamento.*798 posizioni.*già comprese.*1\.?499 presenze.*non indicano imprese distinte o iscrizioni oggi valide/s);
          assert.equal(await marker.locator('a').first().getAttribute('href'),'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/52287557783/job/161702913551');
          assert.equal(await marker.locator('a[download]').getAttribute('download'),'venezia-diciture-2026-12-18.csv');
          await page.locator('#company-series').selectOption('venezia-applicants');
          assert.equal(await marker.count(),0);
          await page.locator('#company-series').selectOption('venezia-listed');
          assert.equal(await marker.count(),1);
          assert.equal(dateNumber((await page.locator('#national-count').innerText()).split(' ')[0]),1499);
          await page.locator('#company-series').selectOption('all');
          assert.equal(dateNumber((await page.locator('#national-count').innerText()).split(' ')[0]),1750);
        }else assert.equal(await marker.count(),0);
      }
      await page.locator('#national-authority').selectOption('all');
      assert.match(await page.locator('#national-sources').textContent(),/Ultima edizione nazionale/);
      await registryTool('#open-archive','[data-archive]');
      assert.match(await page.locator('.register-notice').innerText(),/113 MB/);
      await page.locator('.register-notice [value=confirm]').click();
      await page.locator('#reg-q').waitFor({timeout:60000});
      assert.equal(await page.locator('#reg-status').inputValue(),'listed');
      assert.equal(await page.locator('#national-positions').count(),0);
      assert.equal(new URL(page.url()).hash,'#archive');
      // A selected state with zero rows must remain visible after narrowing scope.
      // Previously the select displayed "Iscritte (855)" while filtering cancellations.
      await page.locator('#reg-status').selectOption('cancellation_related');
      await page.locator('#reg-authority').selectOption('agrigento');
      assert.equal(await page.locator('#reg-status').inputValue(),'cancellation_related');
      assert.equal(await page.locator('#reg-status option:checked').innerText(),'Cancellazione / cessazione (0)');
      assert.equal(await page.locator('#view-registry tbody').innerText(),'Nessun risultato.');
      assert.equal(await page.evaluate(()=>document.activeElement.id),'reg-authority');
      await page.locator('#reg-q').fill('filtro_da_azzerare');
      await page.locator('#reg-latest').check();
      await page.getByRole('button',{name:'Azzera filtri',exact:true}).click();
      assert.equal(await page.locator('#reg-q').inputValue(),'');
      assert.equal(await page.locator('#reg-status').inputValue(),'listed');
      assert.equal(await page.locator('#reg-authority').inputValue(),'all');
      assert.equal(await page.locator('#reg-register').inputValue(),'all');
      assert.equal(await page.locator('#reg-latest').isChecked(),false);
      assert.equal(await page.evaluate(()=>document.activeElement.id),'reg-q');

      // Page controls are available above long mobile card lists. Moving from
      // either end returns the reader to the new results, below the sticky menu.
      const firstLocator=await page.locator('.registry-grid .clickrow').first().getAttribute('data-record');
      await page.locator('#next').click();
      assert.notEqual(await page.locator('.registry-grid .clickrow').first().getAttribute('data-record'),firstLocator);
      assert.equal(await page.evaluate(()=>document.activeElement.id),'registry-results');
      assert.ok(await page.locator('#registry-results').evaluate(el=>{
        const top=el.getBoundingClientRect().top;
        const menu=document.querySelector('.menubar').getBoundingClientRect();
        const above=menu.top<innerHeight/2;
        return top>=(above?menu.bottom:0)&&top<innerHeight/2&&
          el.getBoundingClientRect().bottom<=(above?innerHeight:menu.top);
      }));
      await page.locator('#prev-top').click();
      assert.equal(await page.locator('.registry-grid .clickrow').first().getAttribute('data-record'),firstLocator);

      await page.getByRole('button',{name:'Prefetture',exact:true}).click();
      await page.locator('#pref-q').waitFor();
      const directory=JSON.parse(fs.readFileSync('public-site/data/prefectures.json')).prefectures;
      const partial=new Set(nationalData.series.filter(s=>s.coverage==='corporate_only').map(s=>s.authority_key));
      assert.deepEqual([...partial].sort(),[]);
      for(const n of documents)partial.add(n.authority_key);
      for(const row of directory)if(partial.has(row.authority_key)){row.published=true;row.mapping_status='partial'}
      const sources=new Map(JSON.parse(fs.readFileSync('public-site/data/robots.json')).robots.map(r=>[r.authority_key,r]));
      const mapped=p=>sources.get(p.authority_key).source_map.every(s=>s.applicant.length&&s.listed.length);
      const onlyMapped=directory.filter(p=>!p.published&&mapped(p));
      const missing=directory.filter(p=>!p.published);
      const n=directory.length-missing.length;
      const share=(100*n/directory.length).toLocaleString('it-IT',{maximumFractionDigits:1});
      assert.equal(await page.locator('#pref-ratio').innerText(),`${n}/${directory.length} (${share}%)`);
      const linked=directory.filter(p=>p.verified_primary_page||p.official_white_list_urls.length);
      assert.equal(await page.locator('#pref-linked').innerText(),`${linked.length}/${directory.length}`);
      // The deep-link test deliberately retains the Taranto filter across views.
      // Reset before asserting the complete default directory.
      await page.locator('#pref-reset').click();
      assert.equal(await page.locator('#pref-size').inputValue(),'0');
      const names=page.locator('.prefecture-grid tbody td:first-child b');
      assert.deepEqual(await names.allTextContents(),directory.map(p=>p.jurisdiction_name));
      const allScopes=[...sources.values()].flatMap(r=>r.source_map);
      const reviewRows=directory.filter(p=>sources.get(p.authority_key).source_map.some(s=>!s.applicant.length));
      const rowSource=p=>p.verified_primary_page||sources.get(p.authority_key).source_map.find(s=>s.review)?.listed[0]||p.official_white_list_urls[0];
      assert.equal(sources.size,directory.length);
      assert.equal(await page.locator('#pref-roles').innerText(),`${directory.length-reviewRows.length}/${directory.length}`);
      assert.equal(await page.locator('#pref-scopes').innerText(),`${allScopes.filter(s=>s.applicant.length).length}/${allScopes.length}`);
      const checkDownload=async expected=>{
        const link=page.locator('#pref-mapping-csv');
        const [file]=await Promise.all([page.waitForEvent('download'),link.click()]);
        assert.equal(file.suggestedFilename(),'mappatura-fonti.csv');
        const csv=fs.readFileSync(await file.path(),'utf8').trim().split(/\r?\n/);
        assert.match(csv.shift(),/fonti_richiedenti/);
        const scopeRows=expected.flatMap(r=>sources.get(r.authority_key).source_map.map(s=>[r,s]));
        assert.equal(csv.length,scopeRows.length);
        for(const [index,[r,s]] of scopeRows.entries()){
          const line=csv[index];
          assert.ok(line.includes(';"'+r.authority_key+'";'));
          assert.ok(line.includes(';"'+s.regime_code+'";'));
          for(const url of [...s.listed,...s.applicant])assert.ok(line.includes(url));
          if(!s.applicant.length)assert.ok(line.includes(';"da verificare";'));
          if(s.sha256)assert.ok(line.includes(s.sha256));
        }
      };
      await checkDownload(directory);
      for(const [key,expected] of expanded){
        const tr=page.locator('.prefecture-grid tr').filter({has:page.locator('a[href="#registry/'+key+'"]')});
        const split=Object.entries(expected).map(([role,[n]])=>n.toLocaleString('it-IT')+
          (role==='listed'?' iscrizioni':' domande')).join(' · ');
        assert.equal(await tr.locator('td[data-label="Disponibilità"] .small').textContent(),split);
      }
      if(!await page.locator('#pref-status').isVisible())await page.locator('.pref-settings summary').click();
      await page.locator('#pref-status').selectOption('unmapped');
      assert.deepEqual(await names.allTextContents(),reviewRows.map(p=>p.jurisdiction_name));
      if(reviewRows.length){
        await checkDownload(reviewRows);
        for(const row of reviewRows){
          const tr=page.locator('.prefecture-grid tbody tr').filter({hasText:row.jurisdiction_name}).first();
          const item=sources.get(row.authority_key).source_map.find(s=>s.review);
          assert.equal(await tr.locator('.pref-review').first().textContent(),item.review);
          await tr.locator('.row-toggle').click();
          assert.match(await tr.innerText(),/Richiedenti da verificare/);
          const urls=await tr.locator('td:last-child a').evaluateAll(as=>as.map(a=>a.href));
          assert.ok(urls.includes(item.listed[0]));
          if(item.document)assert.ok(urls.includes(item.document));
          assert.equal(new Set(urls).size,urls.length);
        }
      }
      await page.locator('#pref-reset').click();
      await page.locator('#pref-q').fill('calabria');
      assert.deepEqual(await names.allTextContents(),directory.filter(r=>sources.get(r.authority_key).region==='Calabria').map(r=>r.jurisdiction_name));
      await page.locator('#pref-reset').click();
      const lodiDates=await page.locator('.prefecture-grid tbody tr').filter({has:page.locator('a[href="#registry/lodi"]')}).locator('td').nth(3).innerText();
      for(const row of nationalData.series.filter(s=>s.authority_key==='lodi')){
        assert.ok(lodiDates.includes(row.reference_date.split('-').reverse().join('/')));
      }
      assert.equal(await page.locator('.prefecture-wrap').evaluate(el=>el.scrollWidth>el.clientWidth),false);
      for(const [key,expected] of [
        ['documentary',new Set(documents.map(s=>s.authority_key))],
        ['corporate',new Set(nationalData.series.filter(s=>s.coverage==='corporate_only').map(s=>s.authority_key))]
      ]){
        const filter=page.locator(`[data-pref-filter="${key}"]`);
        await filter.click();
        assert.equal(await filter.getAttribute('aria-pressed'),'true');
        assert.deepEqual(await names.allTextContents(),directory.filter(p=>expected.has(p.authority_key)).map(p=>p.jurisdiction_name));
      }
      await page.locator('#pref-reset').click();
      await page.locator('#pref-size').selectOption('25');
      assert.equal(await names.count(),25);
      await page.locator('#pref-next-top').click();
      assert.deepEqual(await names.allTextContents(),directory.slice(25,50).map(p=>p.jurisdiction_name));
      await page.locator('#pref-reset').click();
      assert.equal(await names.count(),directory.length);
      for(const query of ['forli cesena','verbano cusio ossola']){
        await page.locator('#pref-q').fill(query);
        const expected=directory.filter(p=>p.authority_key.replace(/-/g,' ')===query);
        assert.equal(expected.length,1);
        assert.deepEqual(await names.allTextContents(),expected.map(p=>p.jurisdiction_name));
      }
      await page.locator('#pref-reset').click();
      assert.equal(await names.count(),directory.length);
      const priorRequests=background.length;
      if(missing.length){
        await page.locator('#pref-gaps summary').click();
        for(const [key,group] of [['mapped',onlyMapped],['pending',missing.filter(p=>!mapped(p))]]){
          const links=page.locator(`#pref-gaps [data-group="${key}"] a`);
          assert.deepEqual(await links.allTextContents(),group.map(p=>p.jurisdiction_name));
          assert.deepEqual(await links.evaluateAll(xs=>xs.map(a=>a.getAttribute('href'))),group.map(rowSource));
        }
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
        await page.locator('#pref-gaps summary').click();
        await page.locator('#pref-q').fill('');
        await page.locator('[data-pref-filter="missing"]').click();
        assert.deepEqual(await page.locator('.prefecture-grid tbody td:first-child b').allTextContents(),missing.map(p=>p.jurisdiction_name));
        if(!await page.locator('#pref-status').isVisible())await page.locator('.pref-settings summary').click();
      await page.locator('#pref-status').selectOption('unmapped');
        assert.deepEqual(await names.allTextContents(),missing.filter(p=>!mapped(p)).map(p=>p.jurisdiction_name));
        await page.locator('#pref-reset').click();
      }else{
        assert.equal(await page.locator('#pref-gaps,[data-pref-filter="missing"]').count(),0);
        assert.equal(await page.locator('.prefecture-grid a[href^="#registry/"]').count(),directory.length);
      }
      assert.equal(background.length,priorRequests);
      if(onlyMapped.length){
        await page.locator('[data-pref-filter="missing"]').click();
        await page.locator('#pref-status').selectOption('mapped');
        assert.deepEqual(await names.allTextContents(),onlyMapped.map(p=>p.jurisdiction_name));
        for(const row of onlyMapped){
          assert.equal(row.published,false);
          assert.ok(mapped(row));
          await page.locator('#pref-q').fill(row.authority_key);
          const hit=page.locator('.prefecture-grid tbody tr').filter({hasText:row.jurisdiction_name}).first();
          assert.match(await hit.innerText(),/Fonte individuata/);
          assert.equal(await hit.locator('a').first().getAttribute('href'),rowSource(row));
        }
        await page.locator('#pref-status').selectOption('all');
      }
      await page.locator('#pref-q').fill('zzzz_no_prefecture');
      assert.match(await page.locator('.prefecture-grid tbody').innerText(),/Nessuna Prefettura/);
      await openSection('Metodo e fonti');
      await page.locator('#view-method.active #method-quality > summary').click();
      await page.locator('#method-quality .section-title').first().waitFor();
      await page.goBack();
      await page.locator('#pref-q').waitFor();
      assert.equal(await page.locator('#pref-q').inputValue(),'zzzz_no_prefecture');
      await page.goForward();
      await page.locator('#view-method.active #method-quality').waitFor();
      await page.getByRole('button',{name:'Registro',exact:true}).click();
      await registryTool('#open-archive','[data-archive]');
      assert.match(await page.locator('.register-notice').innerText(),/113 MB/);
      await page.locator('.register-notice [value=confirm]').click();
      await page.locator('#reg-q').waitFor();
      const beforeQuery=await page.locator('#registry-results').innerText();
      const beforeRows=await page.locator('.registry-grid .clickrow').count();
      await page.locator('#reg-q').pressSequentially('zzzz_no_company');
      assert.equal(await page.locator('#view-registry tbody').innerText(),'Nessun risultato.');
      await page.locator('#reg-q').fill('');
      assert.equal(await page.locator('#registry-results').innerText(),beforeQuery);
      assert.equal(await page.locator('.registry-grid .clickrow').count(),beforeRows);
      if(width<=600){
        assert.equal(await page.locator('.registry-grid .grid').evaluate(el=>el.scrollWidth<=el.parentElement.clientWidth),true);
        assert.ok(await page.locator('#reg-q').evaluate(el=>el.getBoundingClientRect().height>=44));
        assert.equal(await page.locator('.registry-grid .clickrow').first().locator('td').nth(4).isVisible(),true,'register identity remains visible on mobile cards');
      }
      await page.screenshot({path:`test-results/registry-${width}.png`,fullPage:false});
      await page.locator('#view-registry .clickrow').first().press('Enter');
      await page.locator('#detail.open').waitFor();
      await page.keyboard.press('Escape');
      assert.equal(await page.locator('#detail').getAttribute('aria-hidden'),'true');
      assert.equal(await page.locator('.window').evaluate(el=>el.inert),false);
      await page.locator('#reg-q').focus();
      await page.keyboard.press('Escape');
      assert.equal(await page.evaluate(()=>document.activeElement.id),'reg-q','Escape outside a dialog must not restore stale row focus');
      assert.equal(await page.locator('#registry-reuse').getAttribute('href'),'#privacy');
      await page.locator('#view-registry .clickrow').first().press('Enter');
      await page.locator('#detail-rights').click();
      await page.locator('#view-privacy.active').waitFor();
      assert.equal(page.url(),baseURL+'#privacy');
      assert.equal(await page.locator('#detail').getAttribute('aria-hidden'),'true');
      assert.equal(await page.locator('.window').evaluate(el=>el.inert),false);
      await page.getByRole('button',{name:'Statistiche',exact:true}).click();
      await page.locator('#stats-authority').waitFor();
      const stats=publicStatistics(registry.records),initialPeriod=defaultStatisticsPeriod(stats.latest);
      const assertDates=async(authority,period)=>{
        for(const expected of publicDateDistributions(publicStatistics(registry.records,authority).selected,period)){
          const panel=page.locator(`[data-date-distribution="${expected.key}"]`);
          for(const key of ['total','inPeriod'])assert.equal(dateNumber(await panel.locator(`[data-date-count="${key}"]`).innerText()),expected[key]);
          assert.deepEqual((await panel.locator('.date-coverage .value').allTextContents()).map(dateNumber),[expected.missing,expected.uninterpretable,expected.before,expected.after]);
          assert.deepEqual(await panel.locator('[data-date-bin]').evaluateAll(cells=>cells.map(cell=>({period:cell.dataset.dateBin,count:Number(cell.textContent.replace(/\./g,''))}))),expected.bins);
          assert.equal(await panel.locator('[role="img"]').count(),expected.inPeriod?1:0);
          if(expected.inPeriod)assert.equal(await panel.locator('.timeline-ticks').evaluate(axis=>{
            const bounds=[...axis.children].filter(el=>getComputedStyle(el).display!=='none').map(el=>el.getBoundingClientRect());
            return bounds.every((box,i)=>i===0||box.left>=bounds[i-1].right);
          }),true,'horizontal date labels must not overlap');
        }
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      };
      await assertDates('all',initialPeriod);
      assert.deepEqual(await page.locator('.timeline-y').allTextContents(),Array(2).fill(await page.locator('.timeline-y').first().textContent()),'both charts share the count scale');
      for(const key of ['pending','renewal_update_in_progress']){
        const panel=page.locator(`[data-date-distribution="${key}"]`);
        await panel.screenshot({path:`test-results/statistics-${key}-${width}.png`});
        const summary=panel.locator('summary');
        await summary.focus();await page.keyboard.press('Enter');
        assert.equal(await panel.locator('[data-date-values]').isVisible(),true);
        await page.keyboard.press('Enter');
      }
      await page.locator('#stats-authority').selectOption('bologna');
      await assertDates('bologna',initialPeriod);
      assert.equal(await page.evaluate(()=>document.activeElement.id),'stats-authority');
      assert.match(await page.locator('[data-date-distribution="pending"] [data-date-empty]').innerText(),/Nessuna presenza con una data interpretabile/);
      await page.locator('#stats-authority').selectOption('cosenza');
      await page.locator('#stats-from-year').fill('2025');
      await page.locator('#stats-to-year').fill('2026');
      await page.locator('#stats-interval').selectOption('month');
      await page.getByRole('button',{name:'Applica periodo',exact:true}).click();
      await assertDates('cosenza',{fromYear:2025,toYear:2026,interval:'month'});
      assert.match(await page.locator('#stats-date-status').innerText(),/2025–2026/);
      await page.locator('[data-date-distribution="pending"]').screenshot({path:`test-results/statistics-months-${width}.png`});
      await page.locator('#stats-from-year').fill('2027');
      await page.getByRole('button',{name:'Applica periodo',exact:true}).click();
      assert.match(await page.locator('#stats-period-error').innerText(),/anno iniziale/);
      assert.equal(await page.locator('[data-date-distribution]').count(),0,'invalid range must not leave stale charts');
      await page.locator('#stats-authority').selectOption('bologna');
      await assertDates('bologna',{fromYear:2025,toYear:2026,interval:'month'});
      assert.equal(await page.locator('#stats-from-year').inputValue(),'2025');
      assert.equal(await page.locator('#stats-period-error').innerText(),'');
      await page.locator('#stats-authority').selectOption('cosenza');
      await page.getByRole('button',{name:'Periodo iniziale',exact:true}).click();
      await assertDates('cosenza',initialPeriod);
      assert.equal(await page.evaluate(()=>document.activeElement.id),'stats-period-reset');
      await page.locator('#stats-authority').selectOption('all');
      await assertDates('all',initialPeriod);
      // The pre-existing status chart still opens the matching latest rows.
      await page.locator('[data-stat-status="pending"][data-stat-authority="all"]').click();
      await page.locator('#reg-latest').waitFor();
      assert.equal(await page.locator('#reg-latest').isChecked(),true);
      assert.equal(await page.locator('#reg-status').inputValue(),'pending');
      for(const [name,id] of [['Storico','history'],['Metodo e fonti','method']]){
        await openSection(name);
        await page.locator(`#view-${id} .section-title`).first().waitFor();
      }
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      assert.deepEqual(errors,[]);
      await page.close();
    }
    // Phone navigation: each section keeps its place, fields survive typing,
    // folded rows open in place and nothing jumps while data arrive.
    for(const colorScheme of ['light','dark']){
      const app=await browser.newPage({viewport:{width:390,height:844},hasTouch:true,isMobile:true,colorScheme});
      const errors=[];
      app.on('pageerror',error=>errors.push(error.message));
      await app.addInitScript(()=>{
        window.layoutShift=0;
        new PerformanceObserver(list=>list.getEntries().forEach(e=>{if(!e.hadRecentInput)window.layoutShift+=e.value}))
          .observe({type:'layout-shift',buffered:true});
      });
      await app.goto(baseURL+'#registry');
      await app.locator('#pos-list summary').first().waitFor();
      const theme=app.locator('#wl-theme');
      assert.equal(await theme.getAttribute('aria-pressed'),String(colorScheme==='dark'));
      await theme.tap();
      assert.equal(await theme.getAttribute('aria-pressed'),String(colorScheme!=='dark'));
      await theme.tap();
      const trigger=app.locator('#pos-list summary').nth(2);
      await trigger.tap();
      await app.locator('.dossier[open] .file-title button').first().tap();
      assert.equal(await trigger.evaluate(el=>el===document.activeElement),true);
      // Native focus can return before the queued dialog close handler scrolls the row.
      await app.waitForFunction(row=>!row.hasAttribute('aria-current'),await trigger.elementHandle());
      await app.evaluate(()=>window.scrollTo(0,300));
      await app.locator('.menubar [data-view="prefectures"]').tap();
      const row=app.locator('.prefecture-grid tbody tr').first();
      await row.waitFor();
      assert.equal(await app.evaluate(()=>window.scrollY),0);
      assert.equal(await row.locator('td').nth(3).isVisible(),false);
      assert.equal(await row.locator('.pref-open').isVisible(),false);
      await row.locator('.pref-total').tap();
      assert.equal(await row.locator('.pref-open').isVisible(),true);
      assert.equal(await row.locator('.row-toggle').getAttribute('aria-expanded'),'true');
      assert.equal(await row.locator('td').nth(3).isVisible(),true);
      await app.evaluate(()=>{window.searchField=document.querySelector('#pref-q')});
      await app.locator('#pref-q').pressSequentially('calabria');
      assert.ok(await app.evaluate(()=>window.searchField.isConnected&&document.activeElement===window.searchField),
        'typing must not replace the field in use');
      await app.locator('.menubar [data-view="registry"]').tap();
      assert.equal(await app.evaluate(()=>window.scrollY),300);
      assert.equal(await app.locator('.dossier[open]').count(),0);
      assert.equal(await app.locator('#pos-list summary').count(),25);
      const search=await app.locator('.pos-search').boundingBox();
      assert.ok(search.y>=0&&search.y<120,'the search field stays in reach');
      assert.ok(await app.evaluate(()=>window.layoutShift)<.1);
      assert.deepEqual(errors,[]);
      await app.locator('#pos-density').click();
      await app.locator('#pos-query').fill('never_persist_this_query');
      await theme.tap();
      await app.reload();
      await app.locator('#pos-query').waitFor();
      assert.equal(await app.locator('#pos-density').getAttribute('aria-pressed'),'true');
      assert.equal(await theme.getAttribute('aria-pressed'),String(colorScheme!=='dark'));
      assert.equal(await app.locator('#pos-query').inputValue(),'');
      assert.equal(await app.evaluate(()=>JSON.stringify(localStorage).includes('never_persist_this_query')),false);
      await app.screenshot({path:`test-results/app-${colorScheme}.png`});
      await app.close();
    }
    const plain=await browser.newPage({javaScriptEnabled:false,viewport:{width:320,height:900}});
    const background=[];
    plain.on('request',req=>{if(/\/data\/|\/robot-state\//.test(req.url()))background.push(req.url())});
    await plain.goto(baseURL+'#privacy');
    assert.equal(await plain.locator('#privacy-contact').isVisible(),true);
    assert.equal(await plain.locator('#privacy-objection').isVisible(),true);
    assert.deepEqual(background,[]);
    await plain.close();
  }finally{await browser.close()}
  console.log('Public snapshot browser acceptance passed: desktop/tablet/320/390px, robots, electoral ranking, independent loading, recovery, registry, temporal distributions, history.');
})().catch(error=>{console.error(error);process.exit(1)});
