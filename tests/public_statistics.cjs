// Prove parity on the exact build, including the browser's fallback and cache boundaries.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const {publicStatistics,compactStatistics,publicDateDistributions,defaultStatisticsPeriod}=require('../public-site/summary.js');
const filename='public-site/data/statistics.json';
const aggregate=JSON.parse(fs.readFileSync(filename));
const dialog='dialog.register-notice[open]';
const bar='#view-statistics .stat-table:has(.stat-bar) [data-stat-status=pending][data-stat-authority=all]';

async function unavailableArchive(browser,base){
  // The overview already has national counts. A failed historical request
  // from a chart must not switch to the national row file as a fallback.
  const page=await browser.newPage({viewport:{width:390,height:840}});
  const downloads=[];
  try{
    await page.route(/\/data\/(registry|companies)\.json$/,r=>{
      downloads.push(new URL(r.request().url()).pathname.split('/').pop());
      return r.fulfill({status:503,body:'Unavailable in this test'});
    });
    await page.goto(base);
    await page.locator('#overview-title').waitFor();
    await page.locator('[data-view=statistics]').click();
    await page.locator(bar).click();
    assert.deepEqual(downloads,[]);
    await page.locator(dialog+' [value=confirm]').click();
    await page.getByRole('heading',{name:'Archivio non disponibile'}).waitFor();
    assert.equal(new URL(page.url()).hash,'#statistics');
    await page.keyboard.press('Escape');
    await page.locator('dialog.register-notice').waitFor({state:'detached'});
    await page.locator(bar).press('Enter');
    await page.locator(dialog).waitFor();
    assert.match(await page.locator(dialog).innerText(),/113 MB/);
    assert.deepEqual(downloads,['registry.json']);
  }finally{await page.close()}
}

function parity(registry){
  const original=publicStatistics(registry.records);
  const initial=defaultStatisticsPeriod(original.latest);
  const grouped=new Map();
  const sources=new Map();
  for(const row of original.latest){
    if(!grouped.has(row.authority_key))grouped.set(row.authority_key,[]);
    grouped.get(row.authority_key).push(row);
    const fields=['authority_key','authority_name','register_name','source_key','reference_date',
      'capture_sha256','population_scope','resource_url'];
    const identity=JSON.stringify([row.source_key,row.reference_date,row.capture_sha256]);
    if(!sources.has(identity))sources.set(identity,Object.fromEntries(fields.map(k=>[k,row[k]])));
  }
  assert.equal(aggregate.registry_sha256,createHash('sha256').update(fs.readFileSync('public-site/data/registry.json')).digest('hex'));
  assert.deepEqual(aggregate.editions,[...sources.values()]);
  assert.deepEqual(aggregate.authorities.map(g=>g.key),[...grouped.keys()]);
  for(const key of ['all',...grouped.keys()]){
    const full=key==='all'?original:publicStatistics(grouped.get(key),key);
    const compact=compactStatistics(aggregate,key);
    assert.deepEqual(defaultStatisticsPeriod(compact.latest),initial);
    assert.deepEqual(compact.prefectures,original.prefectures);
    assert.equal(compact.total,full.total);
    assert.deepEqual(compact.statuses,full.statuses);
    for(const period of [initial,{fromYear:initial.fromYear,toYear:initial.toYear,interval:'month'},
      {fromYear:2026,toYear:2026,interval:'year'}]){
      assert.deepEqual(publicDateDistributions(compact.selected,period),publicDateDistributions(full.selected,period));
    }
  }
}

async function checkStatistics(browser,base,registry){
  parity(registry);
  await unavailableArchive(browser,base);
  for(const width of [320,360,390,768,1280,1440]){
    const page=await browser.newPage({viewport:{width,height:840}});
    const downloads=[];
    page.on('request',req=>{
      if(req.url().includes('/data/'))downloads.push(new URL(req.url()).pathname.split('/').pop());
    });
    try{
      await page.goto(base+'#statistics');
      await page.locator('#stats-authority').waitFor();
      assert.deepEqual(downloads,['statistics.json']);
      assert.equal(await page.locator(dialog).count(),0);
      assert.equal(await page.locator('#view-statistics a').count(),aggregate.editions.length);
      assert.equal(await page.locator('#stats-authority option').count(),aggregate.authorities.length+1);
      await page.locator('#stats-authority').selectOption('bologna');
      assert.equal(await page.evaluate(()=>document.activeElement.id),'stats-authority');
      await page.locator('#stats-interval').selectOption('month');
      await page.locator('#stats-period [type=submit]').click();
      assert.equal(await page.locator('#stats-period-error').innerText(),'');
      assert.ok(await page.locator('[data-date-bin]').count()>=24);
      await page.locator('#stats-period-reset').click();
      await page.locator('#stats-authority').selectOption('all');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      const target=page.locator(bar);
      await target.press('Enter');
      await page.locator(dialog).waitFor();
      assert.match(await page.locator(dialog).innerText(),/113 MB/);
      await page.keyboard.press('Escape');
      await page.locator('dialog.register-notice').waitFor({state:'detached'});
      assert.equal(new URL(page.url()).hash,'#statistics');
      assert.ok(await target.evaluate(el=>document.activeElement===el));
      assert.deepEqual(downloads,['statistics.json']);
      if(width===390){
        await target.click();
        await page.locator(dialog+' [value=confirm]').click();
        await page.locator('#reg-q:focus').waitFor({timeout:60000});
        assert.equal(await page.locator('#reg-status').inputValue(),'pending');
        assert.equal(await page.locator('#reg-latest').isChecked(),true);
        assert.equal(downloads.filter(name=>name==='registry.json').length,1);
        await page.goBack();
        await page.locator('#view-statistics.active #stats-authority').waitFor();
        assert.equal(downloads.filter(name=>name==='statistics.json').length,1);
      }
    }finally{await page.close()}
  }

  // Force a stale aggregate in an engine ignoring fetch integrity. Web Crypto
  // must still reject it before parsing, and only an explicit click may fall back.
  const stale=await browser.newPage();
  let requests=0;
  try{
    await stale.addInitScript(()=>{
      const original=window.fetch;
      window.fetch=(url,options)=>original(url,{...options,integrity:''});
    });
    await stale.route('**/data/statistics.json',r=>r.fulfill({json:{...aggregate,registry_sha256:'a'.repeat(64)}}));
    await stale.route('**/data/registry.json',r=>{requests++;return r.abort()});
    await stale.goto(base+'#statistics');
    await stale.locator(dialog).waitFor();
    assert.match(await stale.locator(dialog).innerText(),/113 MB/);
    assert.equal(await stale.locator('#stats-authority').count(),0);
    assert.equal(requests,0);
    await stale.keyboard.press('Escape');
    await stale.locator('dialog.register-notice').waitFor({state:'detached'});
    await stale.unroute('**/data/statistics.json');
    await stale.locator('[data-view=statistics]').click();
    await stale.locator('#stats-authority').waitFor();
    assert.equal(requests,0);
  }finally{await stale.close()}

  // Neither an old cached script nor a missing digest API authorises row downloads.
  for(const unavailable of ['reader','crypto']){
    const legacy=await browser.newPage();
    const downloads=[];
    try{
      if(unavailable==='reader'){
        const body=fs.readFileSync('public-site/summary.js','utf8').replace('async function fetchStatistics()', 'async function inactiveReader()');
        await legacy.route('**/summary.js',r=>r.fulfill({contentType:'text/javascript',body}));
      }else await legacy.addInitScript(()=>Object.defineProperty(window.crypto,'subtle',{value:null}));
      legacy.on('request',req=>{
        if(/\/data\/(statistics|registry|companies)\.json$/.test(req.url()))downloads.push(req.url());
      });
      await legacy.goto(base+'#statistics');
      await legacy.locator(dialog).waitFor();
      assert.match(await legacy.locator(dialog).innerText(),/113 MB/);
      await legacy.keyboard.press('Escape');
      await legacy.locator('dialog.register-notice').waitFor({state:'detached'});
      assert.deepEqual(downloads,[]);
    }finally{await legacy.close()}
  }

  // No delayed view, stale filter application or second download after navigation.
  const race=await browser.newPage();
  let resume;
  const paused=new Promise(resolve=>{resume=resolve});
  try{
    await race.route('**/data/statistics.json',async r=>{await paused;return r.continue()});
    await race.goto(base);
    await race.locator('#overview-title').waitFor();
    await Promise.all([race.waitForRequest('**/data/statistics.json'),race.locator('[data-view=statistics]').click()]);
    await race.locator('[data-view=prefectures]').click();
    await race.locator('#pref-q').waitFor();
    resume();
    await race.waitForFunction(()=>loadedData.has('statistics'));
    assert.equal(new URL(race.url()).hash,'#prefectures');
    await race.locator('[data-view=statistics]').click();
    await race.locator('#stats-authority').waitFor();
    // Same editions but a different result count must stop the drill-down.
    await race.route('**/data/registry.json',r=>r.fulfill({json:{records:[],meta:registry.meta}}));
    await race.locator(bar).click();
    await race.locator(dialog+' [value=confirm]').click();
    await race.getByRole('heading',{name:'Archivio aggiornato'}).waitFor();
    assert.equal(new URL(race.url()).hash,'#statistics');
    assert.equal(await race.locator('#view-statistics .stat-bar').count(),0);
  }finally{resume();await race.close()}

  // A changed capture is significant even if the selected count still matches.
  const changed=await browser.newPage();
  try{
    const [status,count]=aggregate.counts.reduce((a,b)=>a[1]<=b[1]?a:b);
    const source=aggregate.editions[0];
    const sha=source.capture_sha256==='a'.repeat(64)?'b'.repeat(64):'a'.repeat(64);
    const sources=registry.meta.sources.map(s=>s.source_key===source.source_key?{...s,sha256:sha}:s);
    const records=Array.from({length:count},()=>({...source,register_key:'synthetic',capture_sha256:sha,source_status:status}));
    await changed.route('**/data/registry.json',r=>r.fulfill({json:{records,meta:{...registry.meta,sources}}}));
    await changed.goto(base+'#statistics');
    await changed.locator(`[data-stat-status="${status}"][data-stat-authority=all]`).click();
    await changed.locator(dialog+' [value=confirm]').click();
    await changed.getByRole('heading',{name:'Archivio aggiornato'}).waitFor();
    assert.equal(new URL(changed.url()).hash,'#statistics');
    assert.equal(await changed.locator('#view-statistics a').count(),1);
  }finally{await changed.close()}
  console.log('Statistics parity, six viewports, keyboard, confirmation, integrity and stale release checks passed');
}
module.exports={checkStatistics};
