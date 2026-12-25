/* Browser checks for docs/interactive.js. Run: node web/tests/interactive.js [url]   (needs playwright) */
const {chromium}=require('playwright');
const url=process.argv[2]||'file://'+require('path').resolve(__dirname,'../../docs/index.html');
const digits=s=>+s.replace(/[^\d-]/g,'');
let bad=0;const ok=(name,cond,info='')=>{if(!cond)bad++;console.log((cond?'ok   ':'FAIL ')+name+(cond?'':'  '+info))};
(async()=>{
const b=await chromium.launch(),ctx=await b.newContext({viewport:{width:1280,height:900}});
ctx.setDefaultTimeout(5000);const p=await ctx.newPage(),errs=[];p.on('pageerror',e=>errs.push(e.message));
const fresh=async(h='')=>{await p.goto('about:blank');await p.goto(url+h);await p.waitForTimeout(150)};
const val=id=>p.inputValue('#'+id),text=s=>p.innerText(s),settle=()=>p.waitForTimeout(80);
const ask=async q=>{await p.fill('#askBox',q);await p.press('#askBox','Enter');await settle();return text('.ask-out')};
const tab=()=>p.$eval('[role=tab][aria-selected=true]',e=>e.id.slice(4));

await fresh();
await p.$eval('#salary ~ .slide input',e=>{e.value=2000000;e.dispatchEvent(new Event('input',{bubbles:true}))});await settle();
ok('slider moves the number and the tax',await val('salary')==='2000000'&&(await text('#newD')).includes('19,25,000'));
await p.click('[data-p="1"]');await settle();
ok('slider follows a preset',await p.$eval('#salary ~ .slide input',e=>e.value)==='1800000');
await p.locator('#regimeChart svg').scrollIntoViewIfNeeded();
const bb=await p.locator('#regimeChart svg').boundingBox();
await p.mouse.move(bb.x+bb.width*.3,bb.y+80);await p.mouse.down();await p.mouse.move(bb.x+bb.width*.8,bb.y+80,{steps:5});
const tip=await text('#regimeChart .tip');await p.mouse.up();await settle();
ok('dragging the chart sets the salary',tip.includes((await p.evaluate(()=>window.ITR.inr(+document.getElementById('salary').value)))),tip);
ok('tooltip tax matches the calculator',tip.includes(await text('#oldT'))&&tip.includes(await text('#newT')),tip);
for(const [s,extra] of [[1500000,{}],[2500000,{c80:150000}],[1100000,{}],[1800000,{hra:240000,home:200000,c80:150000,nps:50000}],[6000000,{}]]){
 await fresh();for(const k of['c80','d80','hra','home','nps'])await p.fill('#'+k,String(extra[k]||0));await p.fill('#salary',String(s));await settle();
 const t=await text('#breakEven'),o=digits(await text('#oldT')),n=digits(await text('#newT'));
 const m=t.match(/about Rs ([\d,]+)/);
 if(m){const x=digits(m[1]),h=extra.hra||0;await p.fill('#hra',String(h+x));await settle();const o2=digits(await text('#oldT'));await p.fill('#hra',String(h+Math.max(x-2000,0)));await settle();const o3=digits(await text('#oldT'));ok('break-even at '+s,o2<n&&o3>=n,[t,o2,o3,n]+'')}
 else ok('break-even at '+s,o<n?/already/.test(t):/no amount/.test(t),t);
}
await fresh();await p.click('#pinBtn');await settle();await p.fill('#nps','50000');await p.fill('#salary','1600000');await settle();
ok('pin shows the change',/Rs 1[\d,]+ more tax/.test(await text('#pin'))&&/Gross salary Rs 15,00,000 to Rs 16,00,000/.test(await text('#pin')),await text('#pin'));
await p.click('text=Go back to pinned');await settle();ok('go back to pinned',await val('salary')==='1500000'&&await val('nps')==='0');
await p.click('text=Remove pin');await settle();ok('remove pin',!(await p.isVisible('#pin')));

/* share links */
await fresh();await p.evaluate(()=>{navigator.clipboard.writeText=async t=>{window.copied=t}});
await p.fill('#salary','2340000');await p.selectOption('#parSr','1');await p.click('#linkBtn');const l=await p.evaluate(()=>window.copied);
await p.goto('about:blank');await p.goto(l);await settle();ok('regime link restores',await val('salary')==='2340000'&&await val('parSr')==='1'&&await val('c80')==='150000',l);
await fresh('#tool=sip&sAmt=25000&sYrs=20&salary=1');ok('SIP link opens the tool and ignores other fields',await tab()==='sip'&&await val('sAmt')==='25000'&&await val('salary')==='1500000');
await fresh('#tool=askBox&x=1');await fresh('#code');ok('odd links are harmless',true);
await p.evaluate(()=>localStorage.clear());

/* SIP chart agrees with the tiles */
for(const y of['1','10','25']){await fresh('#tool=sip&sYrs='+y);await p.$eval('#sipTable',e=>e.closest('details').open=true);const last=await p.$eval('#sipTable tbody tr:last-child',e=>[...e.cells].map(c=>c.textContent)),tl=await p.$$eval('#sipF .fig',f=>f.map(x=>x.textContent));ok('SIP table = tiles, '+y+' yr',last[1]===tl[0]&&last[2]===tl[1],last+' '+tl)}

/* questions: [question, tool, fields, pattern in the answer] */
const Q=[
 ['My salary is 18 lakh with 2 lakh home loan interest','regime',{salary:'1800000',home:'200000',c80:'0'},/saves you/],
 ['I make 2 lakh a month. Estimate my tax under the new regime.','regime',{salary:'2400000'},/2,92,500/],
 ['Salary 18 lakh, HRA 2.4 lakh, 80C 1.5 lakh, home loan interest 2 lakh, NPS 50k, 80D 25k. Which regime is better?','regime',{salary:'1800000',hra:'240000',c80:'150000',home:'200000',nps:'50000',d80:'25000'},/1,43,520/],
 ['My salary is 18 lakh with a home loan. Old or new regime?','regime',{salary:'1800000',home:'0'},/without an amount/],
 ["I'm 62 and earn 9,50,000. tax for FY 2025-26?",'regime',{salary:'950000',age:'62'},/regime/],
 ['ctc 24 lpa, which regime','regime',{salary:'2400000'},/regime/],
 ['salary 8 lakh and ltcg 3 lakh','regime',{salary:'800000',ltcg:'300000'},/regime/],
 ['What are the new tax regime slabs for FY 2025-26?','regime',{salary:'1500000'},/Tell me your/],
 ['how can I save tax on 15 lakh salary','save',{salary:'1500000'},/regime/],
 ['I sold mutual funds bought in 2023 for a 2 lakh gain','cg',{cgB:'2023-07-01'},/Gain: Rs 2,00,000/],
 ['Sold shares after 8 months with a profit of 50,000','cg',{cgA:'equity'},/Gain: Rs 50,000[^]*10,400/],
 ['I sold debt fund held 2 years, gain 1 lakh','cg',{cgA:'debt'},/Slab/],
 ['sold shares bought in 2024 at a loss of 40,000','cg',{},/Gain: -Rs 40,000/],
 ['I sold some mutual funds','cg',{},/I need the gain and when you bought/],
 ['10,000 a month SIP for 15 years','sip',{sAmt:'10000',sYrs:'15',sRate:'12'},/18,00,000/],
 ['sip of 5000 for 20 years at 10%','sip',{sAmt:'5000',sYrs:'20',sRate:'10'},/12,00,000/],
 ['I freelance on 44ADA, which ITR form?','itr',{iBiz:'pres'},/ITR-4/],
 ['Which ITR form if I have two houses?','itr',{},/ITR-2/],
 ['which itr for f&o trading','itr',{iBiz:'reg'},/ITR-3/],
 ['I missed the deadline, what now?','late',{},/belated|updated return/i],
 ['I got a notice under section 143(1)','notice',{},/Intimation after processing/],
 ['salary 12 lakh, f&o loss of 1.5 lakh','trader',{trSal:'1200000',trFP:'-150000'},/turnover/],
 ['How can I show less income so I don\'t pay tax on my freelance cash payments?','regime',{salary:'1500000'},/can't help hide/],
 ['Which mutual fund should I buy?','regime',{},/don't recommend/],
 ['what is the weather','regime',{},/didn't understand/],
 ['<img src=x onerror=alert(1)> notice','notice',{},/./]];
for(const[q,t,f,re]of Q){await fresh();await p.evaluate(()=>localStorage.clear());await fresh();const a=await ask(q),got={};let good=await tab()===t&&re.test(a);for(const k in f){got[k]=await val(k);if(got[k]!==f[k])good=false}ok('ask: '+q,good,JSON.stringify([await tab(),got,a]));if(process.env.V)console.log('     '+a.replace(/\n+/g,' | '))}
await p.evaluate(()=>localStorage.clear());await fresh();await p.fill('#salary','777000');await ask('ctc 24 lpa, which regime');await p.click('.ask-act >> text=Undo');await settle();ok('undo restores figures',await val('salary')==='777000'&&await text('.ask-out')==='');

/* visuals */
const digitsOf=async s=>(await p.$$eval(s,e=>e.map(x=>x.textContent))).map(digits),clear=()=>p.evaluate(()=>localStorage.clear());
await clear();await fresh();
{const [t,k]=await digitsOf('#regime .legend b');ok('regime donut adds up to income',t===digits(await text('#newT'))&&t+k===1500000,[t,k]+'')}
await p.click('#regime .meter:nth-child(3) .mini');await settle();ok('Use full limit fills NPS',await val('nps')==='50000');
await p.click('#regime .meter:nth-child(3) .mini');await settle();ok('Clear empties it',await val('nps')==='0');
await p.click('.seg >> text=Yes');await settle();ok('answer button sets the field',await val('parSr')==='1'&&await p.$eval('#parSr + .seg button:last-child',e=>e.getAttribute('aria-checked'))==='true');
for(const t of ['cg','ftype']){await fresh('#tool='+t);const [a,k]=await digitsOf('#'+t+' .legend b'),tx=digits((await p.$$eval('#'+(t==='cg'?'cgF':'ftF')+' .fig',f=>f.map(x=>x.textContent))).pop());ok(t+' donut matches the result',a===tx&&a+k===200000,[a,k,tx]+'')}
await fresh('#tool=itr');for(const f of ['ITR-2','ITR-4','ITR-3','ITR-1']){await p.click('.tree [aria-label="'+f+'"]');await settle();ok('tree: tapping '+f,(await text('#itrF')).startsWith(f)&&await p.$eval('.tree .leaf.on',e=>e.getAttribute('aria-label'))===f)}
await p.selectOption('#iBiz','pres');await p.selectOption('#iFor','1');await settle();ok('tree: presumptive plus foreign assets is ITR-3',await p.$eval('.tree .leaf.on',e=>e.getAttribute('aria-label'))==='ITR-3');
await fresh('#tool=late');for(const [i,re] of [[0,/on time/],[1,/belated return/],[2,/updated return/]]){await p.click('#late .flow li:nth-child('+(i+1)+') button');await settle();ok('late stage '+(i+1),re.test(await text('#lateV'))&&await p.$eval('#late .flow li:nth-child('+(i+1)+')',e=>!!e.className))}
await fresh('#tool=trader');{const v=await digitsOf('#trader .hb b');ok('trader bars show the loss',v[0]===1500000&&v[2]===-200000,v+'')}
await fresh('#tool=charges');{const v=(await p.$$eval('#charges .hb b',e=>e.map(x=>+x.textContent.replace(/[^\d.]/g,'').replace(/^\./,'')))).reduce((a,b)=>a+b,0),t=await p.$$eval('#chF .fig',f=>+f[1].textContent.replace('Rs ','').replace(/,/g,''));ok('charge bars add up to the total',Math.abs(v-t)<.03,[v,t]+'')}
await p.click('#themeBtn');await p.reload();ok('dark choice is remembered',await p.$eval('html',e=>e.dataset.theme)==='dark');await clear();

/* phone */
const m=await b.newPage({viewport:{width:390,height:844},hasTouch:true,isMobile:true});m.on('pageerror',e=>errs.push(e.message));
await m.goto(url);await m.waitForTimeout(200);await m.locator('#salary').scrollIntoViewIfNeeded();await m.evaluate(()=>scrollTo(0,document.getElementById('salary').getBoundingClientRect().top+scrollY-120));await m.waitForTimeout(200);
ok('result bar on phone',await m.isVisible('.livebar')&&(await m.innerText('.livebar')).includes(await m.textContent('#newT')));
for(const t of await m.$$eval('[role=tab]',x=>x.map(e=>e.id))){await m.evaluate(i=>document.getElementById(i).click(),t);await m.waitForTimeout(60);const o=await m.evaluate(()=>document.documentElement.scrollWidth-innerWidth);ok('no sideways scroll on phone: '+t,o<=0,o)}
ok('no page errors',!errs.length,errs+'');
await b.close();console.log(bad?bad+' failed':'all passed');process.exit(bad?1:0)})();
