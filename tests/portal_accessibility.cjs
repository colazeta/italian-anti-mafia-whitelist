// Exercise the assembled public edition over loopback. Keep the report aggregate:
// Chromium's accessibility tree, Playwright diagnostics and downloads can contain names.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require('playwright');
const base=new URL(process.env.PUBLIC_SITE_URL||'http://127.0.0.1:8765/');
assert.ok(base.protocol==='http:'&&['127.0.0.1','localhost','[::1]'].includes(base.hostname));
const sizes=[[320,640],[360,800],[390,844],[768,1024],[1280,800],[1440,900]];
const totals={pages:0,views:0,tables:0,controls:0,scrollable:0,downloads:0};
let step='initialization';

function visibleFocus(){
  const target=document.activeElement;
  return target.matches(':focus-visible')&&getComputedStyle(target).outlineStyle!=='none'&&
    [...target.getClientRects()].some(r=>{
      // Wrapped links have multiple rectangles. A table row can extend
      // outside a horizontal scroll area on tablets.
      const x=(Math.max(0,r.left)+Math.min(innerWidth,r.right))/2;
      return target.contains(document.elementFromPoint(x,r.top+r.height/2));
    });
}

// Check the actual colors of the skip link and its outline on the header.
// The link and header use solid, opaque colors in both themes.
function skipContrast(){
  const link=getComputedStyle(document.querySelector('.skip-link'));
  const bar=getComputedStyle(document.querySelector('.titlebar'));
  function luminance(value){
    if(!/^rgb\(/.test(value))throw Error('Expected an opaque color');
    return value.match(/\d+/g).map(x=>Number(x)/255)
      .map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4)
      .reduce((sum,x,i)=>sum+x*[.2126,.7152,.0722][i],.05);
  }
  function ratio(a,b){
    const [x,y]=[a,b].map(luminance);
    return Math.max(x,y)/Math.min(x,y);
  }
  const inset=parseFloat(link.outlineOffset)<=-parseFloat(link.outlineWidth);
  return [ratio(link.color,link.backgroundColor),ratio(link.outlineColor,inset?link.backgroundColor:bar.backgroundColor)];
}

async function checkView(page,client,route,ready){
  step=route;
  await page.waitForFunction(route=>location.hash==='#'+route,route);
  await page.locator('.view.active '+ready).first().waitFor();
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  assert.equal(await page.locator('.view.active h1').count(),1);
  assert.equal(await page.locator('.tab[aria-current=page]').count(),1);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  assert.ok(await page.evaluate(()=>{
    const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
    return new Set(ids).size===ids.length&&
      [...document.querySelectorAll('.view.active [aria-controls],.view.active [aria-labelledby],.view.active [aria-describedby]')]
        .filter(el=>el.getClientRects().length).every(el=>['aria-controls','aria-labelledby','aria-describedby']
          .every(attr=>!el.hasAttribute(attr)||el.getAttribute(attr).split(/\s+/).every(id=>document.getElementById(id))));
  }));
  // Use native accessible names. A hidden label can pass getByRole even
  // when Chromium exposes an unnamed spinbutton on phones.
  const {nodes}=await client.send('Accessibility.getFullAXTree');
  for(const node of nodes){
    const role=node.role?.value;
    if(node.ignored||!['button','link','spinbutton','checkbox','combobox','searchbox','textbox','table','region','heading','navigation'].includes(role))continue;
    assert.ok(node.name?.value?.trim(),'Unnamed '+role);
    if(role==='table')totals.tables++;
    else totals.controls++;
  }
  if(['registry','societa'].includes(route))
    assert.ok(nodes.some(n=>!n.ignored&&n.role?.value==='spinbutton'&&n.name?.value==='Pagina'));
  for(const wrap of await page.locator('.view.active :is(.gridwrap,.table-scroll):visible').all()){
    const scroll=await wrap.evaluate(el=>el.scrollWidth>el.clientWidth||el.scrollHeight>el.clientHeight);
    assert.equal(await wrap.evaluate(el=>el.tabIndex===0),scroll);
    if(scroll){
      assert.equal(await wrap.getAttribute('role'),'region');
      assert.ok(await wrap.evaluate(el=>el.getAttribute('aria-label')?.includes(el.querySelector('table').getAttribute('aria-label'))));
      totals.scrollable++;
    }
  }
  totals.views++;
}

async function scenario(browser,width,height,colorScheme){
  const page=await browser.newPage({viewport:{width,height},locale:'it-IT',colorScheme,
    reducedMotion:'reduce',serviceWorkers:'block',acceptDownloads:true});
  page.setDefaultTimeout(45000);
  const client=await page.context().newCDPSession(page);
  let rows=0,errors=0;
  const unavailable=r=>r.fulfill({status:503,body:'Unavailable during this test'});
  page.on('pageerror',()=>errors++);
  await page.route('**/*',route=>{
    const url=route.request().url();
    if(!url.startsWith(base.href))return route.abort();
    if(url.endsWith('/data/registry.json'))rows++;
    return route.continue();
  });
  const locate=s=>page.locator(s);
  const enter=selector=>locate(selector).first().press('Enter');
  const key=k=>page.keyboard.press(k);
  const check=(route,ready)=>checkView(page,client,route,ready);
  async function section(route,ready){
    step='menu '+route;
    const tab='.tab[data-view='+route+']';
    if(!await locate(tab).isVisible())await enter('#more-toggle');
    await enter(tab);
    if(route==='electoral'){
      await locate('.view.active [role=alert]').waitFor();
      assert.equal(await locate('.view.active h1').count(),1);
      await enter('.view.active [data-retry]');
    }
    if(route==='history'){
      assert.equal(rows,0);
      await enter('dialog.register-notice[open] [value=confirm]');
    }
    await check(route,ready);
    assert.ok(await page.evaluate(()=>document.querySelector('#main-content').contains(document.activeElement)));
    assert.equal(await locate('#more-toggle').getAttribute('aria-expanded'),'false');
    await key('Tab');
    assert.ok(await page.evaluate(()=>document.activeElement.closest('.view.active')!==null));
    assert.ok(await page.evaluate(visibleFocus));
  }
  try{
    step='missing overview';
    await page.route('**/data/prefectures.json',unavailable,{times:1});
    await page.goto(base.href+'#overview');
    await locate('#view-overview [role=alert]').waitFor();
    assert.equal(await locate('html').getAttribute('data-theme'),colorScheme);
    await key('Tab');
    assert.ok(await locate('.skip-link:focus').count());
    assert.ok(await page.evaluate(visibleFocus));
    const [text,outline]=await page.evaluate(skipContrast);
    assert.ok(text>=4.5&&outline>=3);
    const length=await page.evaluate(()=>history.length);
    await key('Enter');
    assert.ok(await locate('#main-content:focus-visible').count());
    assert.equal(await page.evaluate(()=>history.length),length);
    assert.equal(new URL(page.url()).hash,'#overview');
    await enter('#view-overview button');
    await check('overview','.overview-facts');

    if(width<=760){
      step='mobile menu';
      await enter('#more-toggle');
      assert.ok(await locate('#more-tabs [data-view=robots]:focus').count());
      await key('Escape');
      assert.ok(await locate('#more-toggle:focus').count());
    }

    await section('prefectures','#pref-q');
    assert.ok(await locate('#pref-q:focus').count());
    await locate('#pref-q').fill('zz_inesistente_qz');
    await enter('#pref-reset');
    assert.ok(await locate('#pref-q:focus').count());
    await enter('#source-totals > summary');
    const local=locate('#potenza-history .table-scroll');
    await local.waitFor();
    assert.ok(await local.locator('table').getAttribute('aria-label'));
    if(width<=760){
      await locate('#potenza-history [tabindex="0"]').waitFor();
      await local.press('ArrowRight');
      await page.waitForFunction(()=>document.querySelector('#potenza-history .table-scroll').scrollLeft>0);
      await page.setViewportSize({width:1280,height:800});
      await page.waitForFunction(()=>document.querySelector('#potenza-history .table-scroll').tabIndex<0);
      await page.setViewportSize({width,height});
      await locate('#potenza-history [tabindex="0"]').waitFor();
    }
    await enter('#source-totals > summary');
    const [download]=await Promise.all([
      page.waitForEvent('download'),enter('.pref-downloads a[href="data/prefectures.csv"]')
    ]);
    assert.ok(fs.statSync(await download.path()).size>0);
    await download.delete();
    totals.downloads++;

    await section('statistics','#stats-authority');
    assert.ok(await locate('#stats-authority:focus').count());
    const bar=locate('.stat-bar').first();
    await bar.press('Enter');
    await locate('dialog.register-notice[open]').waitFor();
    await key('Escape');
    await locate('dialog.register-notice').waitFor({state:'detached'});
    assert.ok(await bar.evaluate(el=>document.activeElement===el));
    assert.equal(rows,0);

    await section('robots','#robot-q');
    await enter('#view-robots details.coverage summary');
    await enter('#view-robots a[href="#taranto"]');
    await check('taranto','#taranto-title:focus');
    await page.route('**/data/electoral.json',unavailable,{times:1});
    await section('electoral','#electoral-query');
    assert.equal(await locate('#view-electoral').getByRole('heading',{level:2}).count(),2);
    await section('method','#method-query');
    await enter('#view-method a[href="#quality"]');
    await check('quality','#method-quality[open] > summary:focus');
    await section('privacy','#privacy-title');

    step='national search';
    await enter('#global-open');
    await locate('#global-dialog[open] input:focus').waitFor();
    await key('Escape');
    assert.ok(await locate('#global-open:focus').count());
    await page.route('**/data/companies.json',unavailable,{times:1});
    await enter('#global-open');
    await locate('#global-dialog input').fill('zz_inesistente_qz');
    await key('Enter');
    await locate('#national-positions [role=alert]').waitFor();
    await enter('#national-positions button');
    await locate('#pos-query').waitFor();
    assert.ok(await locate('#pos-query').inputValue()==='zz_inesistente_qz');
    assert.equal(await locate('#pos-list details').count(),0);
    await enter('#pos-clear');
    await check('registry','#pos-list details');
    assert.equal(rows,0);

    // Fail one confirmed download before counting successful archive requests.
    step='archive recovery';
    await page.route('**/data/registry.json',unavailable,{times:1});
    await page.evaluate(()=>location.hash='archive');
    await enter('dialog.register-notice[open] [value=confirm]');
    await locate('#open-archive[data-retry]').waitFor();
    assert.equal(new URL(page.url()).hash,'#registry');
    assert.ok((await page.title()).startsWith('Registro · '));
    assert.equal(await locate('#main-content').getAttribute('aria-label'),'Registro');
    await section('history','#h-authority');
    assert.equal(rows,1);
    await section('method','#method-query');
    const notes=locate('#view-method details:has(a[href="#archive"])');
    if(!await notes.evaluate(el=>el.open))await notes.locator('summary').press('Enter');
    await notes.locator('a[href="#archive"]').press('Enter');
    await check('archive','#reg-q');
    const wrap=locate('.registry-grid');
    if(await wrap.evaluate(el=>el.scrollWidth>el.clientWidth)){
      await wrap.press('ArrowRight');
      await page.waitForFunction(()=>document.querySelector('.registry-grid').scrollLeft>0);
      await wrap.evaluate(el=>el.scrollLeft=0);
    }
    const row=locate('.clickrow').first();
    await row.press('Enter');
    assert.ok(await locate('#detail-close:focus').count());
    assert.equal(await locate('#detail').getByRole('table',{name:'Fonte e riferimenti'}).count(),1);
    for(const direction of ['Shift+Tab','Tab']){
      for(let n=0;n<6;n++){
        await key(direction);
        assert.ok(await locate('#detail.open :focus').count());
        assert.ok(await page.evaluate(visibleFocus));
      }
    }
    await key('Escape');
    assert.ok(await row.evaluate(el=>el===document.activeElement));
    assert.ok(await page.evaluate(visibleFocus));
    assert.equal(await locate('.window').evaluate(el=>el.inert),false);
    await enter('#registry-companies');
    await check('societa','#pos-list details');
    assert.equal(rows,1);
    assert.equal(errors,0);
    totals.pages++;
  }finally{await page.close()}
}

async function run(){
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH});
  try{
    for(const [width,height] of sizes){
      for(const theme of ['light','dark']){
        await scenario(browser,width,height,theme);
        console.log('Passed',width,height,theme);
      }
    }
    console.log(totals);
  }finally{await browser.close()}
}
run().catch(error=>{
  console.error('Failed at',step,error.name,error.stack?.match(/portal_accessibility\.cjs:\d+/g));
  process.exitCode=1;
});
