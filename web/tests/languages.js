/* Browser checks for docs/i18n.js and docs/lang/. Run: node web/tests/languages.js [url]   (needs playwright)
   Tries many inputs in every tool in Hindi, Tamil and Telugu, and looks for English left behind or changed numbers. */
const {chromium}=require('playwright');
const url=process.argv[2]||'file://'+require('path').resolve(__dirname,'../../docs/index.html');
let bad=0;const ok=(name,cond,info='')=>{if(!cond)bad++;console.log((cond?'ok   ':'FAIL ')+name+(cond?'':'  '+info))};
const EXAMPLES=5;
/* asked in English on every version of the page, so that each kind of answer is seen in each language */
const MORE=['My salary is 18 lakh with 2 lakh home loan interest','My salary is 18 lakh with a home loan and HRA. Old or new regime?',"I'm 62 and earn 9,50,000. tax for FY 2025-26?",'salary 8 lakh and ltcg 3 lakh','salary 8 lakh and short term gains 1 lakh','What are the new tax regime slabs for FY 2025-26?','how can I save tax on 15 lakh salary','Sold shares after 8 months with a profit of 50,000','I sold debt fund held 2 years, gain 1 lakh','sold shares bought in 2024 at a loss of 40,000','I sold some mutual funds','I sold mutual funds for a gain of 2 lakh','I sold shares bought in 2022','sip','sip of 5000 for 20 years at 10%','sip of 5000','Which ITR form if I have two houses?','which itr for f&o trading','which itr form for salary of 60 lakh','which itr form with foreign shares','which itr form','I got a notice under section 143(1)','I got a notice','salary 12 lakh, f&o loss of 1.5 lakh','intraday profit 50000','f&o turnover audit','How can I show less income to hide it?','Which mutual fund should I buy?','what is the weather','tax loss harvesting','check my AIS','zerodha brokerage charges','tax on dividend','tax on RSU','tax on gold','late filing with tax due 20000'];
/* typed in the language: [question, tool, fields] */
const TYPED={
 hi:[['मेरी सैलरी 18 लाख है और होम लोन ब्याज 2 लाख','regime',{salary:'1800000',home:'200000'}],['मेरा वेतन 1 लाख महीना है, कितना टैक्स लगेगा?','regime',{salary:'1200000'}],['5000 महीने का SIP 20 साल के लिए','sip',{sAmt:'5000',sYrs:'20'}],['धारा 143(1) का नोटिस मिला है','notice',{}],['8 महीने बाद शेयर बेचे, 50,000 का मुनाफा','cg',{cgA:'equity'}]],
 ta:[['என் சம்பளம் 18 லட்சம், வீட்டுக் கடன் வட்டி 2 லட்சம்','regime',{salary:'1800000',home:'200000'}],['என் சம்பளம் மாதம் 1 லட்சம், வரி எவ்வளவு?','regime',{salary:'1200000'}],['மாதம் 5000 SIP 20 ஆண்டுகளுக்கு','sip',{sAmt:'5000',sYrs:'20'}],['பிரிவு 143(1) நோட்டீஸ் வந்தது','notice',{}],['8 மாதங்கள் கழித்து பங்குகள் விற்றேன், 50,000 லாபம்','cg',{cgA:'equity'}]],
 te:[['నా జీతం 18 లక్షలు, గృహ రుణ వడ్డీ 2 లక్షలు','regime',{salary:'1800000',home:'200000'}],['నా జీతం నెలకు 1 లక్ష, పన్ను ఎంత?','regime',{salary:'1200000'}],['నెలకు 5000 SIP 20 సంవత్సరాలు','sip',{sAmt:'5000',sYrs:'20'}],['సెక్షన్ 143(1) నోటీసు వచ్చింది','notice',{}],['8 నెలలు ఉంచి షేర్లు అమ్మాను, 50,000 లాభం','cg',{cgA:'equity'}]]};

/* runs in the page */
async function sweep(){
 const T=window.ITR_I18N,wait=(ms=0)=>new Promise(r=>setTimeout(r,ms)),diffs=new Set;
 let seed=7;const rnd=n=>(seed=(seed*48271)%2147483647)%n;
 const digits=s=>(s.match(/\d[\d,.]*\d|\d/g)||[]).sort().join(' ');
 const fire=e=>{e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))};
 const pick={number:e=>{const v=[0,1,40000,125000,400000,500000,900000,1500000,5200000,30000000,-60000];const x=v[rnd(v.length)],hi=e.max===''?Infinity:+e.max,lo=e.min===''?-Infinity:+e.min;return hi<1000?lo+rnd(Math.max(1,hi-lo)):Math.min(hi,Math.max(lo,x))},date:()=>`20${[17,20,22,23,24,25,26,27][rnd(8)]}-${String(1+rnd(12)).padStart(2,'0')}-15`};
 for(const tab of document.querySelectorAll('[role=tab]')){
  tab.click();await wait(20);
  const panel=document.getElementById(tab.getAttribute('aria-controls'));
  const check=()=>{for(const b of panel.querySelectorAll('p,li,td,th,h3,h4,label,text,summary,button'))if(!b.closest('[hidden]')&&!b.querySelector('select')){const s=digits(T.en(b)),o=digits(b.textContent);if(s!==o)diffs.add(tab.id+': '+T.en(b).slice(0,120)+' -> '+b.textContent.slice(0,120))}};
  const fields=()=>[...panel.querySelectorAll('input:not([type=range]):not([type=checkbox]),select')];
  check();
  for(const s of panel.querySelectorAll('select'))for(let i=0;i<s.options.length;i++){s.selectedIndex=i;fire(s);await wait();
   for(let k=0;k<4;k++){for(const f of fields())if(f.tagName!=='SELECT'&&f.type in pick){f.value=pick[f.type](f);fire(f)}await wait();check()}}
  for(let k=0;k<40;k++){for(const f of fields()){if(f.tagName==='SELECT')f.selectedIndex=rnd(f.options.length);else if(f.type in pick)f.value=pick[f.type](f);fire(f)}await wait();check()}
 }
 return{missing:[...T.missing],diffs:[...diffs]};
}
(async()=>{
const b=await chromium.launch();
const open=async(h='',o={viewport:{width:1280,height:900}})=>{const c=await b.newContext(o),p=await c.newPage();p.errs=[];p.on('pageerror',e=>p.errs.push(e.message));p.setDefaultTimeout(8000);await p.goto(url+h);await p.waitForTimeout(400);return p};
const ask=async(p,q)=>{await p.fill('#askBox',q);await p.press('#askBox','Enter');await p.waitForTimeout(80);return p.evaluate(()=>window.ITR_I18N.en(document.querySelector('.ask-out')))};
const english=await open(),before=await english.evaluate(()=>document.body.innerText);
const questions=await english.$$eval('#ask > .presets button',e=>e.map(x=>x.textContent));
ok('example questions found',questions.length>=EXAMPLES,questions.length+'');
const answers=[],more=[];for(const q of questions)answers.push(await ask(english,q));
for(const q of MORE)more.push(await ask(english,q));

await Promise.all(['hi','ta','te'].map(async code=>{
 const p=await open('?lang='+code);
 ok(code+': the link opens in the language',await p.evaluate(()=>document.documentElement.lang)===code);
 const r=await p.evaluate(sweep);
 ok(code+': nothing left in English',!r.missing.length,'\n   '+r.missing.join('\n   '));
 ok(code+': every number is unchanged',!r.diffs.length,'\n   '+r.diffs.slice(0,30).join('\n   '));
 const eg=await p.$$eval('#ask > .presets button',e=>e.map(x=>x.textContent));
 for(let i=0;i<eg.length;i++){const a=await ask(p,eg[i]);ok(code+': example '+(i+1)+' gets the English answer',a===answers[i],eg[i]+'\n   '+a+'\n   '+answers[i])}
 for(let i=0;i<MORE.length;i++){const a=await ask(p,MORE[i]);if(a!==more[i])ok(code+': '+MORE[i],false,a+'\n   '+more[i])}
 for(const[q,tool,f]of TYPED[code]){await ask(p,q);const got=await p.evaluate(f=>[document.querySelector('[role=tab][aria-selected=true]').id.slice(4),...Object.keys(f).map(k=>document.getElementById(k).value)],f);ok(code+': typed '+q,got+''===[tool,...Object.values(f)]+'',got+'')}
 /* pin, share link, chart tooltip, form tree and late stages */
 await p.click('#tab-regime');await p.click('#pinBtn');await p.fill('#nps','50000');await p.fill('#salary','1600000');await p.click('#linkBtn');await p.waitForTimeout(100);
 await p.locator('#regimeChart svg').scrollIntoViewIfNeeded();const bb=await p.locator('#regimeChart svg').boundingBox();await p.mouse.move(bb.x+bb.width*.5,bb.y+80);await p.waitForTimeout(100);
 const tip=await p.innerText('#regimeChart .tip');ok(code+': the chart tooltip is translated',!/[a-z]{4}/.test(tip),tip);
 await p.click('#pin button');
 await p.click('#tab-itr');for(const f of['ITR-2','ITR-4','ITR-3','ITR-1']){await p.click('.tree [aria-label="'+f+'"]');await p.waitForTimeout(60);ok(code+': tree tap '+f,(await p.innerText('#itrF')).startsWith(f))}
 const over=await p.$$eval('.tree g',gs=>gs.flatMap(g=>{const r=g.querySelector('rect,polygon,path');if(!r)return[];const b=r.getBoundingClientRect();return[...g.querySelectorAll('text')].filter(t=>{const x=t.getBoundingClientRect();return x.left<b.left-1||x.right>b.right+1}).map(t=>t.textContent)}));ok(code+': tree words fit their boxes',!over.length,over+'');
 await p.click('#tab-late');for(let i=1;i<4;i++){await p.click('#late .flow li:nth-child('+i+') button');await p.waitForTimeout(60)}
 ok(code+': the answers are translated',!(await p.evaluate(()=>window.ITR_I18N.missing.size)),'\n   '+(await p.evaluate(()=>[...window.ITR_I18N.missing].join('\n   '))));
 ok(code+': no page errors',!p.errs.length,p.errs+'');

 const q=await open();
 await q.click('.lang button[lang='+code+']');await q.waitForTimeout(300);
 ok(code+': the button changes the page',(await q.innerText('body'))!==before&&q.url().includes('lang='+code));
 await q.click('.lang button[lang=en]');await q.waitForTimeout(100);
 ok(code+': English comes back exactly',(await q.innerText('body'))===before);
 await q.click('.lang button[lang='+code+']');await q.reload();await q.waitForTimeout(400);
 ok(code+': the choice is remembered',await q.evaluate(()=>document.documentElement.lang)===code);

 for(const width of[1280,390]){
  const w=await open('?lang='+code,{viewport:{width,height:850}});
  const wide=await w.evaluate(async()=>{const out=[];for(const t of document.querySelectorAll('[role=tab]')){t.click();await new Promise(r=>setTimeout(r,60));const e=document.documentElement;if(e.scrollWidth>e.clientWidth+1)out.push(t.id+' '+e.scrollWidth)}return out});
  ok(code+': no sideways scroll at '+width,!wide.length,wide+'');
 }
}));
await b.close();
console.log(bad?bad+' failed':'all passed');process.exit(bad?1:0);
})();
