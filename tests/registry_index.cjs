// Exercise the actual register controls with invented positions. No remote URLs or row output.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');

const url=new URL(process.env.PUBLIC_SITE_URL||'http://127.0.0.1:8765/');
assert.ok(url.protocol==='http:'&&['127.0.0.1','[::1]','localhost'].includes(url.hostname)&&url.pathname.endsWith('/'));
const series=['Alfa','Álfa','Delta','Beta 2','Beta 10'].map((place,i)=>({
  key:'prova-'+i, label:'Prefettura di '+place,authority:'prova-'+i, register:'registro-'+i,
  population:'listed',date:'2026-03-0'+(i%3+1),url:'https://prefettura.interno.gov.it/',rows:[]
}));
function add(i,name,changes={}){
  const s=series[i],ordinal=s.rows.length+1;
  s.rows.push({name,identifier:'00000000001',status:'listed',status_text:'listed',form:'SRL',
    position:s.key+'/'+s.date+'/'+ordinal,source_codes:[],listed:'',expiry:'',application:'',sections:[],...changes});
  s.total=ordinal;
}
for(const [i,name] of ['ALFA 2','ÁLFA 2','Alfa 02','ALFA 10','A.B 1 2 C','', "D'ALFA",'X & X','ẞ','01','1','10','2'].entries())
  add(i%series.length,name);
add(0,'GÀMMA 1 2 C',{sections:['IV'],single_member:true,source_name:'GÀMMA 1 2 C'});
add(1,'PROVA',{previous_name:'ANTICA SOCIETÀ',abbreviation:'Z.E.T.A.',source_name:'ALIAS TEST',form:'srl',
  annotation_type:'storica',annotation_date:'2024-02-29',annotation:'riscontro'});
add(2,'VERIFICA',{source_codes:[{kind:'CF',value:'01234567890',valid:false},{kind:'PIVA',value:'00099900099',valid:true}]});
// Exercise cross-run ties, long uniform batches, non-ASCII prefixes and numeric order.
for(let i=0;i<5300;i++)add(i%series.length,(i%2?'SAMPLE ':'ŠAMPLE ')+(i%87));
const projection={schema_version:1,series};

// Pin only public editions and the full product. The allocation below is
// invented to exercise both a zero residual and a mixed documentary source.
async function checkConsultation(browser){
  const page=await browser.newPage({viewport:{width:1280,height:900},locale:'it-IT',serviceWorkers:'block'});
  const indexed=[24,4].map((total,i)=>({...series[i],label:i?'Prefettura di Zulu':'Prefettura di Alfa',
    rows:series[i].rows.slice(0,total),total}));
  const third='monza-e-della-brianza-listed-observed-20261226';
  const listed='rovigo-observed-20261226',request='rovigo-applicant-observed-20261226',date='2026-12-26';
  const document={authority_key:'rovigo',authority_name:'Prefettura di Rovigo',register_key:'rovigo-white-list',
    coverage:'documentary_only',date_basis:'observation',reference_date:date,digest_basis:'raw',
    source_url:'https://prefettura.interno.gov.it/it/prefetture/rovigo/prova'};
  const national={schema_version:1,authorities:4,partial_authorities:2,total:471,latest:date,series:[
    ...indexed.map(s=>({source_key:s.key,authority_key:s.authority,authority_name:s.label,register_key:s.register,
      population_scope:s.population,reference_date:s.date,date_basis:'source_reference',presences:s.total,source_url:s.url})),
    {...document,source_key:third,population_scope:'listed',presences:116,authority_key:'monza-e-della-brianza',
      register_key:'monza-e-della-brianza-white-list',authority_name:'Prefettura di Monza e della Brianza',
      source_url:'https://prefettura.interno.gov.it/it/prefetture/monza-e-brianza/prova',
      sha256:'6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090'},
    {...document,source_key:listed,population_scope:'listed',presences:285,sha256:'35fe57e8f4da03f8d8cbcd9b1179054e53e791bed525f15c07acc7863eae289e'},
    {...document,source_key:request,population_scope:'applicant',presences:42,sha256:'0988720bb88b16929362a4ed10e317cf386b079e6d5206430dd374d97331d2aa'}
  ]};
  const minimal={schema_version:1,corporate:452,minimal:19,series:{
    ...Object.fromEntries(indexed.map(s=>[s.key,{date:s.date,cells:{}}])),
    [third]:{date,cells:{}},[listed]:{date,cells:{documented_listing:19}},[request]:{date,cells:{}}},
    consultation:{sha256:'fc29ec0c82612e1aab720c2422b9ec750dcf35e56b21b7bd249946fd8ce82357',counts:{[third]:116,[listed]:266,[request]:42}}};
  const data=new Map([['companies',{schema_version:1,series:indexed}],['presenze',national],['minime',minimal],['robots',{robots:[]}]]
    .map(([key,value])=>[new URL('data/'+key+'.json',url).href,value]));
  let errors=0;
  page.on('pageerror',()=>errors++);
  await page.route('**/*',route=>{
    const target=route.request().url();
    if(data.has(target))return route.fulfill({json:data.get(target)});
    // Fail on automatic requests for documentary pages, even locally.
    if(!target.startsWith(url.href)||target.includes('/data/')){errors++;return route.abort()}
    return route.continue();
  });
  await page.goto(url.href+'#registry/rovigo');
  await page.locator('#pos-list .consultation-card').first().waitFor();
  assert.equal(await page.locator('#pos-count').innerText(),'327 presenze · 3 righe compatte');
  for(const selector of ['#pos-coverage .consultation-link','.national-series .consultation-link','#pos-list .consultation-card'])
    assert.deepEqual(await page.locator(selector).evaluateAll(links=>links.map(a=>a.getAttribute('href')).sort()),
      [listed,request].sort().map(key=>'data/consultazione/'+key+'.html'));
  await page.locator('#company-series').selectOption(request);
  assert.equal(await page.locator('#pos-count').innerText(),'42 presenze · 1 riga');
  assert.equal(await page.locator('#pos-list details').count(),0);
  assert.ok(await page.locator('#company-csv').isDisabled());
  await page.locator('#national-authority').selectOption('all');
  await page.locator('#pos-extra > summary').click();
  const kind=page.locator('#pos-kind');
  for(const [selection,totals] of [['consultation','424 presenze · 3 righe'],['minimal','19 risultati'],
      ['company','28 risultati'],['all','471 presenze · 50 righe']]){
    await kind.selectOption(selection);
    assert.equal(await page.locator('#pos-count').getAttribute('title'),totals);
  }
  await page.locator('#pos-extra > summary').click();
  await page.locator('#pos-query').fill('rovigo');
  assert.equal(await page.locator('#pos-list .consultation-card').count(),0);
  assert.ok(await page.locator('#company-csv').isDisabled());
  await page.locator('#pos-query').clear();
  await page.locator('[data-sort="authority backward"]').click();
  // Traverse three documentary groups, including the 19 expanded rows.
  await page.locator('#pos-list summary').nth(23).click();
  const dialog=page.locator('dialog.dossier[open]');
  await dialog.locator('[data-next]').click();
  assert.equal(await dialog.locator('.file-footer small').innerText(),'25 di 28');
  assert.equal(await page.locator('#pos-page').inputValue(),'2');
  await dialog.locator('[data-prev]').click();
  assert.equal(await dialog.locator('.file-footer small').innerText(),'24 di 28');
  await page.keyboard.press('Escape');
  const [csv]=await Promise.all([page.waitForEvent('download'),page.locator('#company-csv').click()]);
  try{assert.equal(readFileSync(await csv.path(),'utf8').trimEnd().split('\r\n').length,29)}
  finally{await csv.delete()}
  const rejected=await page.evaluate(({national,minimal,listed,request})=>[
    (n,m)=>m.consultation.sha256='b'.repeat(64),
    (n,m)=>m.consultation.counts[listed]=9,
    (n,m)=>m.consultation.counts.extra=10,
    (n,m)=>m.series[listed].cells.documented_listing++,
    (n,m)=>{m.consultation.counts[request]=41;m.series[request].cells.documented_request=1;
      m.consultation.counts[listed]=267;m.series[listed].cells.documented_listing=18},
    n=>n.series.at(-1).sha256='a'.repeat(64),
    n=>n.series.at(-1).population_scope='listed',
    (n,m)=>{delete m.consultation.counts[request]}
  ].every(mutate=>{
    const n=structuredClone(national),m=structuredClone(minimal);
    mutate(n,m);
    try{consultationCounts(n,m);return false}catch{return true}
  }),{national,minimal,listed,request});
  assert.ok(rejected);
  assert.equal(errors,0);
  await page.close();
}

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try{
    await checkConsultation(browser);
    const page=await browser.newPage({viewport:{width:768,height:1024},locale:'it-IT',serviceWorkers:'block'});
    let errors=0;
    page.on('pageerror',()=>errors++);
    await page.route('**/*',route=>{
      const target=route.request().url();
      if(target===new URL('data/companies.json',url).href)return route.fulfill({json:projection});
      if(target===new URL('data/presenze.json',url).href)return route.fulfill({json:{schema_version:1,series:[]}});
      if(!target.startsWith(url.href)||target.includes('/data/')){errors++;return route.abort()}
      return route.continue();
    });
    await page.goto(url.href+'#societa');
    await page.locator('#pos-list details').first().waitFor();
    const counts=await page.evaluate(async data=>{
      const check=ok=>{if(!ok)throw Error('Index mismatch')};
      const get=id=>document.querySelector('#pos-'+id);
      const change=(id,value)=>{
        const el=get(id);
        el.value=value;
        el.dispatchEvent(new Event(id==='query'?'input':'change',{bubbles:true}));
      };
      const positions=()=>[...get('list').querySelectorAll('details .pos-fields span:first-child b')].map(e=>e.textContent);
      const compare=new Intl.Collator('it',{sensitivity:'base',numeric:true}).compare;
      const all=data.series.flatMap(s=>s.rows.map(r=>({s,r})));
      const natural=all.slice().sort((a,b)=>Number(!a.r.name)-Number(!b.r.name)||compare(a.r.name,b.r.name)||
        compare(a.s.label,b.s.label)||compare(a.r.identifier,b.r.identifier));
      let pages=0;
      change('size','100');
      for(const order of ['name','authority','backward','date','oldest','reverse']){
        const sorted=natural.slice();
        if(order==='reverse')sorted.reverse();
        if(['authority','backward'].includes(order))sorted.sort((a,b)=>(order==='authority'?1:-1)*compare(a.s.label,b.s.label));
        if(['date','oldest'].includes(order))sorted.sort((a,b)=>(order==='date'?-1:1)*a.s.date.localeCompare(b.s.date));
        change('sort',order);
        for(let start=0;start<sorted.length;start+=100){
          if(start)get('next').click();
          const expected=sorted.slice(start,start+100).map(e=>e.r.position);
          check(JSON.stringify(positions())===JSON.stringify(expected));
          pages++;
        }
      }
      change('sort','name');
      const fields=[
        ['anticasocieta','PROVA'],['zeta','PROVA'],['aliastest','PROVA'],['storica','PROVA'],['riscontro','PROVA'],
        ['2024-02-29','PROVA'],['01234567890','VERIFICA'],['00099900099','VERIFICA'],['fallito','VERIFICA'],
        ['gamma sezione iv','GÀMMA 1 2 C'],['unipersonale','GÀMMA 1 2 C'],['12',null],['12c','GÀMMA 1 2 C'],
        ['gammA12c','GÀMMA 1 2 C'],['esitoassente',null]
      ];
      for(const [term,name] of fields){
        change('query',term);
        if(name==='GÀMMA 1 2 C'&&term==='12c')check(positions().length===2);
        else if(name)check(positions().length===1&&positions()[0]===all.find(e=>e.r.name===name).r.position);
        else if(term==='12')check(!positions().includes(all.find(e=>e.r.name==='GÀMMA 1 2 C').r.position));
        else check(!positions().length);
      }
      for(const r of [data.series[0].rows[0],data.series[0].rows[9]]){
        change('query',r.position);
        check(positions().length===1&&positions()[0]===r.position);
      }
      const invalid=[{expiry:'2026-02-29'},{identifier:'ABC'},{status:'invented'},{sections:[1]},
        {source_codes:[{kind:'CF',value:'01234567890',valid:1}]},{position:'diversa/2026-03-01/1'}];
      for(const update of invalid){
        const s=data.series[0];
        let failed=false;
        try{await window.createCompanyIndex({schema_version:1,series:[{...s,rows:[{...s.rows[0],...update}]}]})}
        catch{failed=true}
        check(failed);
      }
      return {pages,orders:6,rows:all.length,terms:fields.length+2,invalid:invalid.length};
    },projection);
    assert.equal(errors,0);
    console.log(JSON.stringify(counts));
  }finally{await browser.close()}
})().catch(error=>{
  console.error('Registry fixture failed',error.name,error.stack?.match(/(?:registry_index\.cjs|<anonymous>):\d+/g));
  process.exitCode=1;
});
