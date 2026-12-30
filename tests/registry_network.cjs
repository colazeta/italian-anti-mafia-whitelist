// Test the assembled portal over loopback. Never print data, queries, markup or page diagnostics.
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {setTimeout:delay}=require('node:timers/promises');
const base=new URL(process.env.PUBLIC_SITE_URL||'http://127.0.0.1:8765/');
assert.ok(base.protocol==='http:'&&['127.0.0.1','localhost','[::1]'].includes(base.hostname)&&
  !base.username&&!base.password&&!base.search&&!base.hash&&base.pathname.endsWith('/'));
const entry='app.js?boot=2';
const robotReport='https://raw.githubusercontent.com/colazeta/italian-anti-mafia-whitelist/robot-state/state.json';
const projection='data/companies.json',manifest='data/presenze.json',minimal='data/minime.json';
const sample={key:'prova-listed',authority:'prova',label:'Prefettura di prova',register:'registro',
  population:'listed',date:'2026-03-01',url:'https://prefettura.interno.gov.it/',total:11};
const fixture={
  [projection]:{schema_version:1,series:[{...sample,rows:[{name:'PROVA',identifier:'00000000001',
    status:'listed',form:'SRL',listed:'',expiry:'',application:'',sections:[]}]}]},
  [manifest]:{schema_version:1,total:11,latest:sample.date,authorities:1,partial_authorities:0,
    series:[{source_key:sample.key,authority_key:sample.authority,authority_name:sample.label,
      register_key:sample.register,population_scope:sample.population,reference_date:sample.date,
      date_basis:'source_reference',source_url:sample.url,coverage:'national',presences:11}]},
  [minimal]:{schema_version:1,corporate:1,minimal:10,series:{[sample.key]:{date:sample.date,cells:{withheld:10}}}}
};
let stage='setup';

async function open(browser,intercept,viewport={width:390,height:844},expectedEntry=entry){
  const page=await browser.newPage({viewport,locale:'it-IT',serviceWorkers:'block',reducedMotion:'reduce'});
  page.setDefaultTimeout(20000);
  const hits=new Map();
  let errors=0;
  page.on('pageerror',()=>errors++);
  const count=name=>hits.get(name)||0;
  await page.route('**/*',async route=>{
    const url=route.request().url();
    if(url===robotReport&&new URL(page.url()).hash==='#robots')return route.fulfill({status:404});
    if(!url.startsWith(base.href)){errors++;return route.abort()}
    const path=new URL(url).pathname.slice(base.pathname.length)||'index.html';
    if(path==='app.js'&&url!==base.href+expectedEntry){errors++;return route.abort()}
    if(path==='data/registry.json'||path==='data/history.json'){errors++;return route.abort()}
    hits.set(path,count(path)+1);
    if(intercept&&await intercept(path,route,count))return;
    return route.continue();
  });
  const check=expected=>{
    assert.equal(errors,0);
    assert.equal(count('app.js'),1);
    assert.equal(count('companies.js'),expected?1:0);
    assert.equal(count(projection),expected);
  };
  const data=()=>[...hits].filter(([key])=>key.startsWith('data/'))
    .flatMap(([key,n])=>Array(n).fill(key)).sort();
  return {page,count,check,data};
}

// Exercise the previous cache key with a sentinel representing an immediate startup.
// Routing disables the HTTP cache, so match the exact URL before serving the sentinel.
async function mixedBoot(browser){
  const html=readFileSync('public-site/index.html','utf8');
  for(const stale of [true,false]){
    stage=stale?'old boot key control':'current boot key';
    let resume;
    const gate=new Promise(resolve=>{resume=resolve});
    const {page,check,data}=await open(browser,async(path,route)=>{
      if(path==='index.html'&&stale){
        await route.fulfill({contentType:'text/html',body:html.replaceAll(entry,'app.js')});
        return true;
      }
      if(route.request().url()===base.href+'app.js'){
        await route.fulfill({contentType:'text/javascript',
          body:'window.earlyBoot=typeof robotDocumentaryPanel!=="function"'});
        return true;
      }
      if(path==='summary.js')await gate;
      return false;
    },undefined,stale?'app.js':entry);
    try{
      await Promise.all([page.waitForRequest(base.href+'summary.js'),
        page.goto(base.href+'#taranto',{waitUntil:'commit'})]);
      await page.waitForFunction(()=>window.earlyBoot!==undefined||typeof main==='function');
      assert.equal(await page.evaluate(()=>window.earlyBoot),stale?true:undefined);
      assert.equal(await page.locator('#taranto-title').count(),0);
      resume();
      await page.waitForLoadState('domcontentloaded');
      if(!stale){
        assert.equal(await page.locator('link[rel=preload][as=script][href="'+entry+'"]').count(),1);
        assert.equal(await page.locator('script[src="'+entry+'"]').count(),1);
        await page.locator('#taranto-title').waitFor();
      }
      check(0);
      assert.deepEqual(data(),[]);
    }finally{resume();await page.close()}
  }
}

async function skip(page,route){
  const length=await page.evaluate(()=>history.length);
  await page.locator('.skip-link').press('Enter');
  assert.equal(await page.locator('#main-content:focus').count(),1);
  assert.equal(await page.evaluate(()=>history.length),length);
  assert.equal(new URL(page.url()).hash,'#'+route);
}

// Holding a helper until the first response proves overlap without a timing threshold.
// The requested module can load, but the index needs calendarDate from summary.js.
async function direct(browser,route,mode){
  stage='direct '+mode;
  let resume;
  const gate=new Promise(resolve=>{resume=resolve});
  const {page,count,check}=await open(browser,async(path,request,hits)=>{
    if(path==='summary.js'){
      await gate;
      if(mode==='no-script'){await request.abort();return true}
    }
    if(!Object.hasOwn(fixture,path))return false;
    if(['retry','leave-failed'].includes(mode)&&path===projection&&hits(path)===1)await request.fulfill({status:503});
    else if((mode==='missing'||mode==='fallback')&&path===manifest)await request.abort();
    else await request.fulfill({json:fixture[path]});
    return true;
  });
  try{
    const [response]=await Promise.all([
      page.waitForResponse(base.href+projection),
      page.waitForRequest(base.href+'summary.js'),
      page.goto(base.href+'#'+route,{waitUntil:'commit'})
    ]);
    // The error path deliberately does not consume an HTTP error body.
    // Waiting for response.finished() here could block the helper release.
    assert.equal(response.status(),['retry','leave-failed'].includes(mode)?503:200);
    assert.equal(await page.locator('#national-panel').count(),0);
    assert.equal(count(manifest),0);
    assert.equal(count(minimal),0);
    if(mode.startsWith('leave'))await page.evaluate(()=>{location.hash='privacy'});
    resume();
    await page.waitForLoadState('domcontentloaded');
    if(mode.startsWith('leave')){
      await page.locator('#view-privacy.active').waitFor();
      assert.equal(count(manifest),0);
      assert.equal(await page.locator('#national-panel').count(),0);
      await skip(page,'privacy');
      check(1);
      await page.evaluate(()=>{location.hash='societa'});
      await page.locator('#company-title:focus').waitFor();
      assert.equal(count(manifest),1);
      assert.equal(count(minimal),0);
      check(mode==='leave'?1:2);
      return;
    }
    if(mode==='no-script'){
      await page.locator('#national-positions [role=alert]').waitFor();
      assert.equal(await page.locator('#pos-list').count(),0);
      assert.equal(count(minimal),0);
      check(1);
      return;
    }
    if(mode==='retry'){
      const retry=page.locator('#national-positions button');
      await retry.waitFor();
      check(1);
      assert.equal(await page.locator('#pos-list').count(),0);
      await retry.click();
    }
    if(mode==='fallback'){
      const link=page.locator('#view-registry a[href="#societa/prova"]');
      await link.waitFor();
      check(1);
      assert.equal(await page.locator('#pos-list').count(),0);
      await link.click();
      await page.locator('#company-title:focus').waitFor();
      assert.equal(await page.locator('#national-authority').inputValue(),'prova');
      assert.equal(await page.locator('#pos-list .minimal-card').count(),0);
      assert.equal(count(manifest),2);
      assert.equal(count(minimal),1);
      await skip(page,'societa/prova');
      check(1);
      return;
    }
    await page.locator('#pos-list details').first().waitFor();
    const national=route.startsWith('registry');
    assert.equal(await page.locator('#national-authority').inputValue(),route.includes('/')?'prova':'all');
    assert.equal(await page.locator('#pos-list .minimal-card').count(),national?1:0);
    assert.equal(count(minimal),national?(mode==='retry'?2:1):0);
    assert.equal(count(manifest),mode==='retry'?2:1);
    await skip(page,route);
    if(mode==='ok'){
      await page.evaluate(()=>{location.hash='societa/prova'});
      await page.locator('#company-title:focus').waitFor();
      assert.equal(await page.locator('#pos-list .minimal-card').count(),0);
      await skip(page,'societa/prova');
      await page.goBack();
      await page.locator('#pos-list .minimal-card').waitFor();
      assert.equal(count(manifest),1);
      assert.equal(count(minimal),1);
    }
    check(mode==='retry'?2:1);
  }finally{resume();await page.close()}
}

async function noRows(browser){
  const map='data/prefectures.json',sources='data/robots.json',site='data/site.json';
  const allowed={
    overview:[manifest,map,minimal,sources],privacy:[],taranto:[],method:[site,manifest,map,minimal],
    quality:[site,manifest,map,minimal],'prefectures/lig':[map,manifest,sources],statistics:['data/statistics.json'],
    electoral:['data/electoral.json'],robots:[sources,map]
  };
  for(const [fragment,route,selector] of [
    ['', 'overview','.overview-facts'],['#main-content','overview','.overview-facts'],
    ['#registry/prova/extra','overview','.overview-facts'],['#societa%2Fprova','overview','.overview-facts'],
    ['#privacy','privacy','#privacy-title'],['#quality','quality','#q-place'],
    ['#method','method','#method-query'],['#overview','overview','.overview-facts'],
    ['#prefectures/lig','prefectures/lig','#pref-q'],['#taranto','taranto','#taranto-title'],
    ['#electoral','electoral','#electoral-query'],['#robots','robots','#robot-q'],
    ['#statistics','statistics','#stats-authority'],['#archive','overview','.register-notice[open]'],
    ['#history','overview','.register-notice[open]'],['#statistics','overview','.register-notice[open]']
  ]){
    stage='navigation '+fragment;
    const {page,check,data}=await open(browser,async(path,request)=>{
      if(path==='data/statistics.json'&&route==='overview'){
        await request.fulfill({status:503});
        return true;
      }
      return false;
    });
    try{
      await page.goto(base.href+fragment);
      await page.locator(selector).waitFor();
      if(selector.startsWith('.register-notice')){
        await page.keyboard.press('Escape');
        await page.locator(selector).waitFor({state:'detached'});
      }
      await skip(page,route);
      check(0);
      const expected=[...allowed[route]];
      if(route==='overview'&&fragment==='#statistics')expected.push('data/statistics.json');
      assert.deepEqual(data(),expected.sort());
    }finally{await page.close()}
  }
}

// Optional paired comparison using the actual public data. Override the same two
// assets in both contexts. Delays affect requests after discovery, before local HTTP.
async function measure(browser,files,viewport,slow,expectedEntry){
  const {page,check,count}=await open(browser,async(path,route)=>{
    if(files.has(path)){
      await route.fulfill({body:files.get(path),contentType:path==='app.js'?'text/javascript':'text/html'});
      return true;
    }
    if(slow&&path==='summary.js')await delay(400);
    if(slow&&path===projection)await delay(500);
    return false;
  },viewport,expectedEntry);
  try{
    await page.addInitScript(()=>{
      const observer=new MutationObserver(()=>{
        if(!document.querySelector('#pos-list details'))return;
        observer.disconnect();
        window.inserted=performance.now();
        requestAnimationFrame(()=>requestAnimationFrame(()=>{window.painted=performance.now()}));
      });
      observer.observe(document,{subtree:true,childList:true});
    });
    await page.goto(base.href+'#registry');
    await page.waitForFunction(()=>window.painted>0);
    const result=await page.evaluate(async()=>{
      const resource=name=>performance.getEntriesByType('resource').find(e=>new URL(e.name).pathname.endsWith('/'+name));
      const data=resource('companies.json'),helper=resource('summary.js');
      const list=document.querySelector('#pos-list'),menu=document.querySelector('.menubar').getBoundingClientRect();
      const visible=[...list.querySelectorAll('details')].filter(el=>{
        const r=el.getBoundingClientRect();
        return r.height>0&&r.top>=0&&r.bottom<=(menu.top>innerHeight/2?menu.top:innerHeight);
      }).length;
      if(document.hidden||!visible||document.documentElement.scrollWidth>innerWidth+1)throw Error();
      const markup=['#pos-list','#pos-count','#pos-results-title','#national-coverage']
        .map(s=>document.querySelector(s).outerHTML).join('');
      const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(markup));
      const auxReady=Math.max(...['summary.js','history.js','electoral.js','robots.js']
        .map(name=>resource(name).responseEnd));
      const metrics={appReady:resource('app.js').responseEnd,auxReady,
        start:data.startTime,firstByte:data.responseStart-data.startTime,
        transfer:data.responseEnd-data.responseStart,afterDownload:window.painted-data.responseEnd,
        inserted:window.inserted,painted:window.painted};
      return {metrics,early:data.startTime<helper.responseEnd,visible,bytes:data.decodedBodySize,
        encoded:data.encodedBodySize,
        digest:Array.from(new Uint8Array(digest))};
    });
    check(1);
    assert.equal(count(manifest),1);
    assert.equal(count(minimal),1);
    return result;
  }finally{await page.close()}
}

async function compare(browser,baseline){
  const rounds=Number(process.env.REGISTRY_ROUNDS||2);
  assert.ok(Number.isSafeInteger(rounds)&&rounds>0);
  const versions=[baseline,'public-site'].map(dir=>new Map(
    ['app.js','index.html'].map(file=>[file,readFileSync(join(dir,file))])));
  const sizes=[[320,640],[360,800],[390,844],[768,1024],[1280,800],[1440,900]];
  for(const slow of [false,true]){
    const pairs=[];
    for(let r=0;r<rounds;r++)for(const [i,[width,height]] of sizes.entries()){
      stage='comparison '+width;
      const pair=[];
      for(const v of (r+i)%2?[1,0]:[0,1]){
        pair[v]=await measure(browser,versions[v],{width,height},slow,v?entry:'app.js');
      }
      const [a,b]=pair;
      assert.deepEqual(a.digest,b.digest);
      assert.equal(a.visible,b.visible);
      assert.ok(a.bytes>0&&a.bytes===b.bytes);
      assert.ok(a.encoded>0&&a.encoded===b.encoded);
      pairs.push(pair);
    }
    function distribution(values){
      const sorted=values.sort((a,b)=>a-b),n=values.length;
      return [Math.round((sorted[n/2-1]+sorted[n/2])/2),Math.round(sorted[Math.ceil(.95*n)-1])];
    }
    const metrics={};
    for(const key of Object.keys(pairs[0][0].metrics)){
      const sample=v=>pairs.map(p=>p[v].metrics[key]);
      const delta=pairs.map(([a,b])=>b.metrics[key]-a.metrics[key]);
      metrics[key]={before:distribution(sample(0)),after:distribution(sample(1)),
        delta:distribution(delta)[0],faster:delta.filter(n=>n<0).length};
    }
    console.log(JSON.stringify({profile:slow?'delayed':'loopback',pairs:pairs.length,
      bytes:pairs[0][0].bytes,encoded:pairs[0][0].encoded,
      early:[0,1].map(v=>pairs.filter(p=>p[v].early).length),metrics}));
  }
}

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try{
    await mixedBoot(browser);
    await noRows(browser);
    await direct(browser,'registry','ok');
    await direct(browser,'registry/prova','retry');
    await direct(browser,'registry/prova','fallback');
    await direct(browser,'societa/prova','missing');
    await direct(browser,'societa','no-script');
    await direct(browser,'societa','leave');
    await direct(browser,'registry','leave-failed');
    console.log('OK: direct links, one projection, retry, navigation, skip link and archive gates');
    if(process.env.BASELINE_REGISTRY_DIR)await compare(browser,process.env.BASELINE_REGISTRY_DIR);
  }finally{await browser.close()}
})().catch(error=>{
  const sites=error.stack?.match(/registry_network\.cjs:\d+/g)||[];
  console.error(stage,error.name,sites);
  process.exitCode=1;
});
