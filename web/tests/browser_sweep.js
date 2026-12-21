const {chromium}=require('playwright-core');
(async()=>{
const b=await chromium.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox']});
const p=await b.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
const tabs=await (async()=>{await p.goto(''+(process.argv[2]||'file://'+require('path').resolve('index.html'))+'');await p.waitForTimeout(400);return p.$$eval('[role=tab]',t=>t.map(x=>[x.id,x.getAttribute('aria-controls')]))})();
const dead=[],same=[];
for(const [tid,pid] of tabs){
 await p.goto(''+(process.argv[2]||'file://'+require('path').resolve('index.html'))+'');await p.evaluate(()=>localStorage.clear());await p.reload();await p.waitForTimeout(300);
 await p.click('#'+tid);
 const ids=await p.$$eval('#'+pid+' input, #'+pid+' select, #'+pid+' textarea',els=>els.filter(e=>e.id&&e.offsetParent!==null&&!e.closest('table')).map(e=>[e.id,e.tagName,e.type]));
 for(const [id,tag,type] of ids){
  if(!(await p.isVisible('#'+id)))continue;
  const txt=()=>p.$eval('#'+pid,e=>e.innerText.replace(/\s+/g,' '));
  const orig=await p.$eval('#'+id,e=>e.value);
  let vals;
  if(tag==='SELECT')vals=await p.$$eval('#'+id+' option',o=>o.map(x=>x.value));
  else if(type==='date')vals=['2016-06-01','2019-03-01','2023-06-01','2024-08-01','2025-12-01','2026-06-01'];
  else if(type==='number')vals=['0','1000','50000','400000','2500000','90000000'];
  else continue;
  const outs=new Set();
  for(const v of vals){ if(tag==='SELECT')await p.selectOption('#'+id,v);else await p.fill('#'+id,v); await p.waitForTimeout(15); outs.add(await txt()) }
  if(tag==='SELECT'){const per=[];for(const v of vals){await p.selectOption('#'+id,v);await p.waitForTimeout(15);per.push(await txt())}const n=new Set(per).size;if(n<vals.length)same.push(pid+':'+id+' '+n+'/'+vals.length)}
  if(outs.size<2)dead.push(pid+':'+id);
  if(tag==='SELECT')await p.selectOption('#'+id,orig);else await p.fill('#'+id,orig);
 }
}
console.log('DEAD (no value changes output):',dead.join(' ')||'none');
console.log('SELECT options giving identical output:',same.join(' ')||'none');
console.log('errors',errs);await b.close()})();
