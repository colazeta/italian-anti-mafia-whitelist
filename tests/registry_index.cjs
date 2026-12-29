// Exercise the actual register controls with invented positions. No remote URLs or row output.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');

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

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||undefined});
  try{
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
