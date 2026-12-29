// The overview must work without fetching names or saving a query.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const defaultBase='http://127.0.0.1:8765/';
const read=name=>JSON.parse(fs.readFileSync('public-site/data/'+name+'.json'));
const national=read('presenze'),minimal=read('minime'),directory=read('robots').robots;
const number=text=>Number(text.replace(/\D/g,''));
async function checkOverview(browser,base=defaultBase,registry=read('registry')){
    await require('./public_statistics.cjs').checkStatistics(browser,base,registry);
    for(const width of [320,390,768,1024,1280,1440,2560]){
      const page=await browser.newPage({viewport:{width,height:840}});
      const heavy=[];
      page.on('request',req=>{if(/\/data\/(companies|registry)\.json$/.test(req.url()))heavy.push(req.url())});
      await page.goto(base);
      await page.locator('.overview-facts').waitFor();
      assert.equal(await page.evaluate(()=>innerWidth),width,`Effective overview viewport ${width}`);
      const values=await page.locator('.overview-facts dd').allTextContents();
      assert.deepEqual(values.slice(0,3).map(number),[national.total,minimal.corporate,minimal.minimal]);
      const coverage=await page.locator('#overview-coverage').innerText();
      assert.match(coverage,new RegExp((national.authorities-national.partial_authorities)+' integrali'));
      assert.match(coverage,new RegExp(national.partial_authorities+' parziali'));
      assert.match(coverage,/Non attesta la completezza o l’attualità/);
      await page.locator('#overview-history').click();
      await page.locator('dialog.register-notice').waitFor();
      assert.match(await page.locator('dialog.register-notice').innerText(),/113 MB/);
      await page.locator('dialog.register-notice button').first().click();
      await page.locator('dialog.register-notice').waitFor({state:'detached'});
      assert.equal(new URL(page.url()).hash,'#overview');
      assert.deepEqual(heavy,[]);
      await page.locator('#overview-history').click();
      await page.keyboard.press('Escape');
      await page.locator('dialog.register-notice').waitFor({state:'detached'});
      assert.deepEqual(heavy,[]);
      assert.equal(await page.locator('.geo-grid a').count(),new Set(directory.map(r=>r.region)).size);
      assert.equal((await page.locator('.area-table tbody td:nth-child(3)').allTextContents())
        .reduce((n,s)=>n+number(s),0),national.total);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.locator('.geo-grid a[href="#prefectures/cal"]').click();
      await page.locator('#pref-q').waitFor();
      assert.equal(await page.locator('.prefecture-grid tbody tr').count(),directory.filter(r=>r.region==='Calabria').length);
      assert.equal(await page.locator('#pref-region').inputValue(),'Calabria');
      await page.locator('#global-open').click();
      await page.locator('#global-dialog input').waitFor();
      await page.keyboard.press('Escape');
      await page.goBack();
      await page.locator('#view-overview.active .overview-facts').waitFor();
      assert.deepEqual(heavy,[]);
      if(width===390){
        await page.locator('#view-overview input').fill('zz_no_position_xyz');
        await page.locator('#view-overview button[type=submit]').click();
        await page.locator('#pos-query').waitFor();
        assert.equal(await page.locator('#pos-query').inputValue(),'zz_no_position_xyz');
        assert.equal(page.url(),base+'#registry');
      }
      await page.close();
      console.log(`Overview viewport ${width}: coverage, confirmation and regional navigation passed`);
    }
    const page=await browser.newPage();
    await page.route('**/data/minime.json',r=>r.fulfill({json:{...minimal,minimal:minimal.minimal+1}}));
    await page.goto(base);
    await page.locator('#view-overview [role=alert]').waitFor();
    assert.equal(await page.locator('.overview-facts').count(),0);
    await page.unroute('**/data/minime.json');
    await page.locator('#view-overview button').click();
    await page.locator('.overview-facts').waitFor();
    await page.close();
    const historic=await browser.newPage();
    const requests=[];
    await historic.route('**/data/registry.json',r=>{requests.push(r.request().url());return r.fulfill({status:503,body:'Unavailable in this test'});});
    await historic.goto(base);
    await historic.locator('#overview-history').click();
    assert.deepEqual(requests,[]);
    await Promise.all([historic.waitForResponse(r=>r.url().endsWith('/data/registry.json')&&r.status()===503),historic.locator('dialog.register-notice button[value=confirm]').click()]);
    assert.equal(historic.url(),base+'#history');
    assert.equal(requests.length,1);
    await historic.close();
    // All entry points must ask before even initiating a nominative transfer.
    // Abort the heavy file deliberately: these tests never retrieve its bytes.
    for(const entry of ['history-tab','statistics-tab','method-archive','history','archive','statistics']){
      const route=entry==='method-archive'?'archive':entry.replace('-tab','');
      const cold=entry===route;
      const p=await browser.newPage({viewport:{width:390,height:840}});
      let attempts=0;
      // Preserve the full confirmation matrix for missing and corrupt aggregates.
      if(route==='statistics')await p.route('**/data/statistics.json',r=>r.fulfill(cold?
        {status:503,body:'Unavailable in this test'}:{json:{version:0}}));
      await p.route('**/data/registry.json',r=>{attempts++;return r.fulfill({status:503,body:'Unavailable in this test'})});
      const show=async()=>{
        if(cold)await p.goto(base+'#'+route);
        else if(entry==='method-archive'){
          if(new URL(p.url()).hash!=='#method')await p.goto(base+'#method');
          const detail=p.locator('#view-method details').filter({has:p.locator('a[href="#archive"]')});
          if(!await detail.evaluate(el=>el.open))await detail.locator('summary').click();
          await detail.locator('a[href="#archive"]').click();
        }else{
          if(new URL(p.url()).hash!=='#overview')await p.goto(base);
          await p.locator('#overview-title').waitFor();
          await p.locator('[data-view='+route+']').click();
        }
        await p.locator('dialog.register-notice[open]').waitFor();
      };
      await show();
      const prior=entry==='method-archive'?'#method':'#overview';
      const dialog=p.locator('dialog.register-notice[open]');
      assert.match(await dialog.innerText(),/113 MB/);
      assert.equal(attempts,0,entry+' must not transfer before confirmation');
      assert.equal(await dialog.count(),1,entry+' must not ask twice');
      await dialog.locator('button').first().click();
      await p.locator('dialog.register-notice').waitFor({state:'detached'});
      assert.equal(attempts,0,entry+' cancel must not transfer');
      assert.equal(new URL(p.url()).hash,prior);
      if(!cold&&entry!=='method-archive')
        assert.equal(await p.evaluate(()=>document.activeElement.dataset.view),route);
      await show();
      await Promise.all([p.waitForResponse(r=>r.url().endsWith('/data/registry.json')&&r.status()===503),dialog.locator('[value=confirm]').click()]);
      assert.equal(attempts,1,entry+' confirm must initiate exactly one transfer');
      assert.equal(await dialog.count(),0);
      if(!cold&&entry!=='method-archive'){
        await p.goBack();
        await p.locator('#view-overview.active .overview-facts').waitFor();
        assert.equal(attempts,1,entry+' back must not trigger another transfer');
      }
      await p.close();
      console.log('History confirmation path '+entry+' passed');
    }
    // Slow aggregate load on a cold deep link must not create stacked confirmations.
    const racing=await browser.newPage({viewport:{width:390,height:840}});
    let releaseOverview,registryAttempts=0;
    const hold=new Promise(resolve=>{releaseOverview=resolve});
    await racing.route('**/data/presenze.json',async r=>{await hold;return r.continue()});
    await racing.route('**/data/registry.json',r=>{registryAttempts++;return r.fulfill({status:503,body:'Unavailable in this test'})});
    await racing.goto(base+'#history',{waitUntil:'domcontentloaded'});
    await racing.locator('#view-overview.active').waitFor();
    await racing.locator('[data-view=statistics]').click();
    releaseOverview();
    const pending=racing.locator('dialog.register-notice[open]');
    await pending.waitFor();
    assert.equal(await pending.count(),1);
    assert.match(await pending.innerText(),/Confronto storico/);
    assert.equal(registryAttempts,0);
    await pending.locator('button').first().click();
    await racing.locator('dialog.register-notice').waitFor({state:'detached'});
    await racing.locator('[data-view=statistics]').click();
    await racing.locator('#stats-authority').waitFor();
    assert.equal(await pending.count(),0);
    assert.equal(registryAttempts,0);
    await racing.close();
    const wrong=await browser.newPage();
    await wrong.route('**/data/presenze.json',r=>r.fulfill({json:{...national,partial_authorities:national.partial_authorities+1}}));
    await wrong.goto(base);
    await wrong.locator('#view-overview [role=alert]').waitFor();
    assert.equal(await wrong.locator('#overview-coverage').count(),0);
    await wrong.unroute('**/data/presenze.json');
    await wrong.locator('#view-overview button').click();
    await wrong.locator('#overview-coverage').waitFor();
    await wrong.close();
    console.log('Overview balances, no nominal download, regional routes, back, search and retry passed');
}
module.exports={checkOverview};
if(require.main===module){
  (async()=>{
    const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
    try{await checkOverview(browser)}finally{await browser.close()}
  })().catch(err=>{console.error(err);process.exitCode=1});
}
