const {chromium}=require('playwright');
const {createHash}=require('node:crypto');
const assert=require('node:assert/strict');
// Optional offline comparison of two assembled builds. Never print rows, markup or queries.
const urls=[process.env.STATISTICS_BASELINE,process.env.PUBLIC_SITE_URL];
const hash=value=>createHash('sha256').update(value).digest('hex');
const sizes=[320,360,390,768,1280,1440];
let stage='startup';
async function sample(browser,url,width,rate){
  const page=await browser.newPage({viewport:{width,height:840},isMobile:width<760,hasTouch:width<760,locale:'it-IT',serviceWorkers:'block',reducedMotion:'reduce'});
  try{
    stage='settings';
    const cdp=await page.context().newCDPSession(page);
    await cdp.send('Network.enable');
    await cdp.send('Network.setCacheDisabled',{cacheDisabled:true});
    await cdp.send('Emulation.setCPUThrottlingRate',{rate});
    let errors=0,external=0;
    page.on('pageerror',()=>errors++);
    await page.route('**/*',r=>{if(r.request().url().startsWith(url))return r.continue();external++;return r.abort()});
    await page.addInitScript(()=>{
      window.downloads=0;
      const observer=new MutationObserver(()=>{
        const confirm=document.querySelector('dialog.register-notice[open] [value=confirm]');
        if(confirm&&!window.downloads){window.downloads++;confirm.click()}
        if(document.querySelector('#view-statistics.active #stats-date-status')?.textContent&&document.querySelector('#status').textContent==='Sezione caricata'){
          window.readyStats=performance.now();
          observer.disconnect();
        }
      });
      observer.observe(document,{subtree:true,childList:true});
    });
    stage='initial';
    await page.goto(url+'#statistics');
    await page.waitForFunction(()=>window.readyStats>0,null,{timeout:60000});
    const result=await page.evaluate(()=>{
      const requests=performance.getEntriesByType('resource').filter(r=>r.name.includes('/data/'));
      return {ready:window.readyStats,confirmations:window.downloads,bytes:requests.reduce((n,r)=>n+r.decodedBodySize,0),files:requests.map(r=>r.name.split('/').pop()).sort()};
    });
    stage='filters';
    result.timings=[];result.outputs=[];
    for(const authority of ['all','bologna','cosenza','all']){
      const check=await page.evaluate(authority=>{
        const el=document.querySelector('#stats-authority');
        el.focus();
        const t=performance.now();
        el.value=authority;
        el.dispatchEvent(new Event('change',{bubbles:true}));
        const time=performance.now()-t;
        const view=document.querySelector('#view-statistics');
        return {time,focus:document.activeElement?.id,valid:document.querySelector('#stats-authority')?.value===authority,markup:view.innerHTML,overflow:document.documentElement.scrollWidth>innerWidth};
      },authority);
      assert.equal(check.focus,'stats-authority');assert.equal(check.valid,true);assert.equal(check.overflow,false);
      result.timings.push(check.time);result.outputs.push(hash(check.markup));
    }
    assert.equal(errors,0);assert.equal(external,0);
    return result;
  }finally{await page.close()}
}
async function fingerprint(url,file){
  const res=await fetch(url+'data/'+file,{redirect:'error'});
  assert.equal(res.status,200);
  const digest=createHash('sha256');
  for await(const chunk of res.body)digest.update(chunk);
  return digest.digest('hex');
}
function sampleStats(values){
  const sorted=values.slice().sort((a,b)=>a-b),n=values.length;
  return {n,median:(sorted[Math.floor((n-1)/2)]+sorted[Math.floor(n/2)])/2,
    p95:sorted[Math.ceil(n*.95)-1]};
}
(async()=>{
  for(const entry of urls){
    const u=new URL(entry);
    assert.ok(u.protocol==='http:'&&['127.0.0.1','localhost','[::1]'].includes(u.hostname));
    assert.ok(!u.search&&!u.hash&&!u.username&&!u.password&&u.href===entry&&entry.endsWith('/'));
  }
  assert.notEqual(urls[0],urls[1]);
  const registry=await fingerprint(urls[0],'registry.json');
  assert.equal(registry,await fingerprint(urls[1],'registry.json'));
  const statistics=await fingerprint(urls[1],'statistics.json');
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try {
    console.log(JSON.stringify({version:browser.version(),registry,statistics,sizes}));
    for(const rate of [1,3]){
      const pairs=[];
      for(const [i,width] of sizes.entries()){
        const pair=[];
        for(const n of i%2?[1,0]:[0,1])pair[n]=await sample(browser,urls[n],width,rate);
        assert.deepEqual(pair[0].outputs,pair[1].outputs);
        assert.equal(pair[0].confirmations,1);
        assert.equal(pair[1].confirmations,0);
        assert.ok(pair[0].files.includes('registry.json'));
        assert.deepEqual(pair[1].files,['statistics.json']);
        pairs.push(pair);
      }
      const result={rate};
      for(const key of ['ready','timings','bytes']){
        const [before,after]=[0,1].map(side=>pairs.flatMap(pair=>pair[side][key]));
        const deltas=after.map((n,i)=>n-before[i]);
        result[key]={before:sampleStats(before),after:sampleStats(after),
          smaller:deltas.filter(d=>d<0).length,pairedMedianChange:sampleStats(deltas).median};
      }
      console.log(JSON.stringify(result));
    }
  }finally{await browser.close()}
})().catch(err=>{
  console.error('Statistics benchmark failed',stage,err.name,err.stack?.match(/statistics_performance\.cjs:\d+/g));
  process.exitCode=1;
});
