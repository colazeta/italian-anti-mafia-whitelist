// The same viewport-only evidence is collected before upload and from Pages.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const base=new URL(process.env.PUBLIC_SITE_URL||'http://127.0.0.1:8765/');
const entry=new URL('app.js?boot=2',base);
const out='test-results/screenshots';
const sizes=[[320,640],[360,800],[390,844],[1440,900]];
const report={revision:process.env.GITHUB_SHA,site:base.href,started:new Date().toISOString(),screens:[]};

async function capture(page,name,selector){
  await page.evaluate(async()=>{
    await document.fonts.ready;
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  });
  const result=await page.evaluate(selector=>{
    const nav=document.querySelector('.menubar').getBoundingClientRect();
    const bottom=nav.top>innerHeight/2?nav.top:innerHeight;
    const rows=[...document.querySelectorAll(selector)].map(e=>e.getBoundingClientRect());
    return {width:innerWidth,height:innerHeight,top:Math.round(rows[0].top),
      complete:rows.filter(r=>r.top>=0&&r.bottom<=bottom).length,
      overflow:document.documentElement.scrollWidth-innerWidth};
  },selector);
  const file=name+'-'+result.width+'x'+result.height+'.png';
  await page.screenshot({path:path.join(out,file),animations:'disabled',scale:'css'});
  report.screens.push({file,...result});
  console.log(file,result);
  assert.equal(result.overflow,0,'Horizontal page overflow');
  if(name!=='prefettura')assert.ok(result.complete>0,'No complete row above navigation');
}

(async()=>{
  fs.mkdirSync(out,{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try{
    for(const [width,height] of sizes){
      const mobile=width<760;
      const page=await browser.newPage({viewport:{width,height},locale:'it-IT',isMobile:mobile,
        hasTouch:mobile,colorScheme:'light',reducedMotion:'reduce'});
      const errors=[];
      page.on('pageerror',err=>errors.push(err.name));
      let bootRequests=0;
      page.on('request',request=>{
        const url=new URL(request.url());
        if(url.origin===entry.origin&&url.pathname===entry.pathname){
          bootRequests++;
          if(url.href!==entry.href)errors.push('Unexpected script URL');
        }
      });
      const assets=['app.js','companies.js','styles.css'].map(file=>({
        file,response:page.waitForResponse(r=>r.url()===(file==='app.js'?entry:new URL(file,base)).href,{timeout:60000})
      }));
      await page.goto(new URL('#registry',base).href,{waitUntil:'domcontentloaded'});
      const rows='#pos-list summary';
      await page.locator(rows).first().waitFor({timeout:60000});
      for(const {file,response} of assets){
        const bytes=await (await response).body();
        assert.ok(bytes.equals(fs.readFileSync('public-site/'+file)),file+' does not match the reviewed revision');
      }
      await capture(page,'registro',rows);
      const touch=locator=>mobile?locator.tap():locator.click();
      await touch(page.locator('.menubar [data-view=prefectures]'));
      const directory='.prefecture-grid tbody tr';
      const total=mobile?'.pref-total':'.desk-total';
      await page.locator(total).first().waitFor();
      await capture(page,'prefetture',directory);
      const row=page.locator(directory).filter({has:page.locator('.pref-total')}).first();
      await touch(row.locator(total));
      await row.locator('.pref-open').waitFor();
      assert.equal(new URL(page.url()).hash,'#prefectures');
      await capture(page,'prefettura',directory);
      assert.equal(bootRequests,1);
      assert.deepEqual(errors,[]);
      await page.close();
    }
  }finally{
    fs.writeFileSync(path.join(out,'manifest.json'),JSON.stringify(report,null,2));
    await browser.close();
  }
})().catch(err=>{console.error(err);process.exitCode=1});
