// The overview must work without fetching names or saving a query.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const base='http://127.0.0.1:8765/';
const read=name=>JSON.parse(fs.readFileSync('public-site/data/'+name+'.json'));
const national=read('presenze'),minimal=read('minime'),directory=read('robots').robots;
const number=text=>Number(text.replace(/\D/g,''));
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try{
    for(const width of [320,390,768,1024,1280,1440,2560]){
      const page=await browser.newPage({viewport:{width,height:840}});
      const heavy=[];
      page.on('request',req=>{if(/\/data\/(companies|registry)\.json$/.test(req.url()))heavy.push(req.url())});
      await page.goto(base);
      await page.locator('.overview-facts').waitFor();
      const values=await page.locator('.overview-facts dd').allTextContents();
      assert.deepEqual(values.slice(0,3).map(number),[national.total,minimal.corporate,minimal.minimal]);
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
    console.log('Overview balances, no nominal download, regional routes, back, search and retry passed');
  }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
