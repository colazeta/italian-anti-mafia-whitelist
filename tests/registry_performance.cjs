// Optional paired Chromium benchmark. Use one local build and a reviewed baseline script.
// Compare result markup inside each pair. Never print rows, queries, markup or screenshots.
const {chromium,request}=require('playwright');
const {readFileSync}=require('node:fs');
const {createHash}=require('node:crypto');
const assert=require('node:assert/strict');
const digest=bytes=>createHash('sha256').update(bytes).digest('hex');
const screens=[[320,640],[360,800],[390,844],[768,1024],[1280,800],[1440,900]];
// Repeat the first keystroke alone at normal speed to investigate outliers.
const firstOnly=process.env.REGISTRY_FIRST_ONLY==='1';
const queries=firstOnly?['s']:['s','sa','sav','savo','savon','savona','','s.r.l.','','sezione iii','sezione iv',
  'srl sezione i','','zz-riscontro-inesistente',''];
const orders=firstOnly?[]:['authority','backward','date','oldest','reverse','name'];
let stage='setup';

function summary(pairs,key){
  const before=pairs.flatMap(p=>p[0][key]),after=pairs.flatMap(p=>p[1][key]);
  function stats(list){
    const values=[...list].sort((a,b)=>a-b),n=values.length;
    return {median:(values[Math.floor((n-1)/2)]+values[Math.floor(n/2)])/2,p95:values[Math.ceil(.95*n)-1]};
  }
  const changes=after.map((n,i)=>n-before[i]);
  return {n:changes.length,before:stats(before),after:stats(after),
    medianDelta:stats(changes).median,lower:changes.filter(n=>n<0).length};
}

async function sample(browser,url,script,[width,height],rate,files,exportAll){
  const page=await browser.newPage({viewport:{width,height},locale:'it-IT',isMobile:width<760,
    hasTouch:width<760,reducedMotion:'reduce',colorScheme:'light',serviceWorkers:'block'});
  try{
    const cdp=await page.context().newCDPSession(page);
    await cdp.send('Network.enable');
    await cdp.send('Network.setCacheDisabled',{cacheDisabled:true});
    await cdp.send('Emulation.setCPUThrottlingRate',{rate});
    await cdp.send('Performance.enable');
    let errors=0,loads=0;
    page.on('pageerror',()=>errors++);
    page.on('response',r=>{if(!r.ok())errors++});
    await page.route('**/*',route=>{
      const target=route.request().url();
      if(!target.startsWith(url.href)){errors++;return route.abort()}
      if(target===new URL('companies.js',url).href){
        loads++;
        return route.fulfill({body:script,contentType:'application/javascript'});
      }
      return route.continue();
    });
    await page.addInitScript(()=>{
      const observer=new MutationObserver(()=>{
        if(!document.querySelector('#pos-list details'))return;
        observer.disconnect();
        window.firstCard=performance.now();
        requestAnimationFrame(()=>requestAnimationFrame(()=>{window.firstFrame=performance.now()}));
      });
      observer.observe(document,{subtree:true,childList:true});
    });
    await page.goto(url.href+'#registry');
    await page.waitForFunction(()=>window.firstFrame>0);
    if(width>=1100)await page.locator('#registry-tree button').first().waitFor();
    const result=await page.evaluate(async ({terms,orders})=>{
      const list=document.querySelector('#pos-list'),input=document.querySelector('#pos-query');
      const lower=document.querySelector('.menubar').getBoundingClientRect().top;
      const visible=[...list.querySelectorAll('details')].filter(e=>{
        const r=e.getBoundingClientRect();
        return r.height>0&&r.top>=0&&r.bottom<=(lower>innerHeight/2?lower:innerHeight);
      }).length;
      if(document.hidden||!visible||document.documentElement.scrollWidth>innerWidth+1)throw Error();
      const results=[],inputMs=[],frameMs=[];
      async function record(){
        const markup=['#pos-count','#pos-results-title','#pos-list','#company-csv'].map(s=>document.querySelector(s).outerHTML).join('');
        const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(markup));
        results.push(Array.from(new Uint8Array(hash)));
      }
      await record();
      for(const value of terms){
        input.value=value;
        const t=performance.now();
        input.dispatchEvent(new Event('input',{bubbles:true}));
        inputMs.push(Math.round(performance.now()-t));
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        frameMs.push(Math.round(performance.now()-t));
        await record();
      }
      // Include the first keystroke separately so the boot cost cannot move
      // unnoticed to first use. Measure each full sort after clearing search.
      const sort=document.querySelector('#pos-sort'),sortMs=[],sortFrameMs=[];
      for(const value of orders){
        sort.value=value;
        const t=performance.now();
        sort.dispatchEvent(new Event('change',{bubbles:true}));
        const elapsed=Math.round(performance.now()-t);
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        if(value!=='name'&&value!=='reverse'){
          sortMs.push(elapsed);
          sortFrameMs.push(Math.round(performance.now()-t));
        }
        await record();
      }
      const end=performance.getEntriesByType('resource').find(e=>e.name.endsWith('/companies.json')).responseEnd;
      const resources=performance.getEntriesByType('resource').filter(e=>e.name.endsWith('.json'))
        .map(e=>[new URL(e.name).pathname.split('/').pop(),e.decodedBodySize]).sort();
      const bytes=performance.getEntriesByType('resource').filter(e=>/\.(js|css|json)$/.test(e.name))
        .reduce((n,e)=>n+e.decodedBodySize,performance.getEntriesByType('navigation')[0].decodedBodySize);
      return {visible,bytes,results,resources,firstCardMs:Math.round(firstCard),firstFrameMs:Math.round(firstFrame),
        afterDownloadMs:Math.round(firstFrame-end),firstInputMs:inputMs[0],firstInputFrameMs:frameMs[0],
        inputMs,frameMs,sortMs,sortFrameMs};
    },{terms:queries,orders});
    assert.equal(loads,1);
    for(const [key,file] of Object.entries(files)){
      assert.deepEqual(result.resources.filter(([name])=>name===key),[[key,file.bytes]]);
    }
    await cdp.send('HeapProfiler.collectGarbage');
    const {metrics}=await cdp.send('Performance.getMetrics');
    result.heapKiB=Math.round(metrics.find(m=>m.name==='JSHeapUsedSize').value/1024);
    if(exportAll){
      // Check the full order outside the timing window, then discard both files.
      const [file]=await Promise.all([page.waitForEvent('download'),page.locator('#company-csv').click()]);
      try{
        const bytes=readFileSync(await file.path());
        result.csv=digest(bytes);
        result.rows=bytes.reduce((n,value)=>n+(value===10),-1);
      }finally{await file.delete()}
    }
    assert.equal(errors,0);
    return result;
  }finally{await page.close()}
}

(async()=>{
  const url=new URL(process.env.PUBLIC_SITE_URL||'http://127.0.0.1:8765/');
  assert.ok(['127.0.0.1','localhost','[::1]'].includes(url.hostname)&&url.protocol==='http:'&&
    !url.username&&!url.password&&!url.search&&!url.hash&&url.pathname.endsWith('/'));
  const scripts=[readFileSync(process.env.BASELINE_COMPANIES_JS),readFileSync('public-site/companies.js')];
  const rounds=Number(process.env.REGISTRY_ROUNDS||3);
  assert.ok(Number.isInteger(rounds)&&rounds>0);
  const files={},api=await request.newContext();
  let cards,minimal,total,indexed;
  try{
    for(const name of ['companies.json','minime.json','presenze.json']){
      const res=await api.get(new URL('data/'+name,url).href,{maxRedirects:0});
      assert.ok(res.ok());
      const bytes=await res.body();
      files[name]={bytes:bytes.length,sha256:digest(bytes)};
      if(name==='minime.json'){
        const ledger=JSON.parse(bytes);
        ({corporate:cards,minimal}=ledger);
        indexed=cards-Object.values(ledger.consultation?.counts||{}).reduce((a,b)=>a+b,0);
      }
      if(name==='presenze.json')total=JSON.parse(bytes).total;
    }
  }finally{await api.dispose()}
  assert.equal(cards+minimal,total);
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try{
    console.log(JSON.stringify({version:browser.version(),files,scripts:scripts.map(digest),rounds,firstOnly,cards,minimal,total}));
    for(const rate of firstOnly?[1]:[1,4]){
      const pairs=[],rows={},bytes={};
      for(let rep=0;rep<rounds;rep++){
        for(const [i,screen] of screens.entries()){
          stage=`CPU ${rate}x, round ${rep+1}, width ${screen[0]}`;
          const pair=[];
          const exportAll=!firstOnly&&rate===1&&rep===0&&screen[0]===1440;
          for(const j of (rep+i)%2?[1,0]:[0,1])pair[j]=await sample(browser,url,scripts[j],screen,rate,files,exportAll);
          for(const key of ['results','resources','visible'])assert.deepEqual(pair[0][key],pair[1][key]);
          assert.equal(pair[1].bytes-pair[0].bytes,scripts[1].length-scripts[0].length);
          if(exportAll){
            assert.equal(pair[0].rows,indexed);
            assert.equal(pair[0].csv,pair[1].csv);
            console.log(JSON.stringify({sameOrderedCsv:true,indexed}));
          }
          rows[screen[0]]=pair[0].visible;
          bytes[screen[0]]=pair.map(s=>s.bytes);
          pairs.push(pair);
        }
      }
      const report={rate,rows,bytes,pairs:pairs.length};
      const measures=['firstCardMs','firstFrameMs','afterDownloadMs','firstInputMs','firstInputFrameMs','heapKiB'];
      if(!firstOnly)measures.push('inputMs','frameMs','sortMs','sortFrameMs');
      for(const key of measures)report[key]=summary(pairs,key);
      console.log(JSON.stringify(report));
    }
  }finally{await browser.close()}
})().catch(error=>{
  console.error('Registry benchmark failed',stage,error.name,error.stack?.match(/registry_performance\.cjs:\d+/g));
  process.exitCode=1;
});
