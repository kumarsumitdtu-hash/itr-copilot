/* Interactive layer for the tools page: question box, sliders, live charts, pinned scenario, share links.
   It holds no tax rules. Every tax figure comes from the calculators in index.html, through window.ITR or their own output. */
(()=>{
const {tax,profile,inr}=window.ITR;
/* the English text of an element, whichever language is on screen */
const en=e=>window.ITR_I18N?window.ITR_I18N.en(e):e.textContent;
const shown=t=>window.ITR_I18N?window.ITR_I18N.t(t):t;
const $=id=>document.getElementById(id);
const make=(tag,props={},...kids)=>{const e=Object.assign(document.createElement(tag),props);e.append(...kids);return e};
const button=(text,fn)=>{const b=make('button',{type:'button',textContent:text});b.addEventListener('click',fn);return b};
const clamp=(v,a,b)=>Math.min(Math.max(v,a),b);
const short=v=>{const a=Math.abs(v),f=(x,u)=>+x.toFixed(x<10?2:1)+u;return a>=1e7?f(v/1e7,' Cr'):a>=1e5?f(v/1e5,' L'):a>=1e3?f(v/1e3,'k'):String(Math.round(v))};
const setVal=(id,v)=>{const e=$(id);if(!e)return;e.value=typeof v==='boolean'?+v:v;e.dispatchEvent(new Event('input',{bubbles:true}))};
const panelOf=()=>document.querySelector('[role=tabpanel]:not([hidden])');
const openTool=id=>$('tab-'+id).click();
const smooth=()=>matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth';

/* ---------- Sliders ---------- */
const money=short,plain=String;
const SLIDERS={
 salary:[0,5e6,1e4,money],age:[18,100,1,v=>v+' yrs'],hra:[0,6e5,5e3,money],c80:[0,15e4,5e3,money],d80:[0,5e4,1e3,money],
 home:[0,2e5,5e3,money],nps:[0,5e4,1e3,money],ltcg:[0,1e6,1e4,money],tds:[0,1e6,5e3,money],
 other:[0,1e6,1e4,money],stcg:[0,1e6,1e4,money],par:[0,5e4,1e3,money],pt:[0,2500,100,money],
 sAmt:[500,1e5,500,money],sRate:[1,25,.5,v=>v+'%'],sYrs:[1,40,1,v=>v+' yrs'],terD:[0,3,.05,v=>v+'%'],terR:[0,3,.05,v=>v+'%']};
const sliders=[];
for(const [id,[min,max,step,fmt]] of Object.entries(SLIDERS)){
 const box=$(id);if(!box)continue;
 const name=box.parentNode.firstChild.textContent.trim();
 const range=make('input',{type:'range',min,max,step});range.setAttribute('aria-label',name+' slider');
 const out=make('output');
 range.addEventListener('input',()=>setVal(id,range.value));
 box.after(make('span',{className:'slide'},range,out));
 sliders.push(()=>{const v=+box.value||0;if(document.activeElement!==range||+range.value!==v)range.value=v;
  out.textContent=fmt(v);range.setAttribute('aria-valuetext',fmt(v));range.style.setProperty('--p',clamp((v-min)/(max-min)*100,0,100)+'%')});
}

/* ---------- Charts ---------- */
const NS='http://www.w3.org/2000/svg';
const svgEl=(tag,attrs,text)=>{const e=document.createElementNS(NS,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);if(text!=null)e.textContent=text;return e};
const niceMax=v=>{const p=10**Math.floor(Math.log10(Math.max(v,1)));for(const m of[1,1.5,2,3,4,5,8,10])if(m*p>=v)return m*p;return 10*p};
/* series: [{name,color,at(x)}]; mark: x of the current value; onPick: called while dragging */
function lineChart(host,label,{onPick,tip,ticks,fmtX}){
 const svg=svgEl('svg',{role:'img','aria-label':label}),tipBox=make('div',{className:'tip',hidden:true}),plot=make('div',{className:'plot'+(onPick?' drag':'')},svg,tipBox);
 host.append(plot);
 let g=null,hover=null,dragging=false,data=null;
 function draw(){
  const w=plot.clientWidth;if(!w||!data)return;
  const h=w<520?210:250,L=46,R=14,T=12,B=30,{x0,x1,xs,series,mark}=data;
  const ys=series.map(s=>xs.map(s.at)),top=niceMax(Math.max(...ys.flat(),1));
  const X=v=>L+(v-x0)/(x1-x0)*(w-L-R),Y=v=>T+(1-v/top)*(h-T-B);
  g={X,inv:px=>x0+clamp((px-L)/(w-L-R),0,1)*(x1-x0),w};
  svg.replaceChildren();svg.setAttribute('height',h);svg.setAttribute('viewBox','0 0 '+w+' '+h);
  for(let i=0;i<=4;i++){const v=top*i/4;svg.append(svgEl('line',{x1:L,x2:w-R,y1:Y(v),y2:Y(v),stroke:'var(--line)'}),svgEl('text',{x:L-8,y:Y(v)+4,'text-anchor':'end'},short(v)))}
  for(const t of ticks(x0,x1,w))svg.append(svgEl('text',{x:X(t),y:h-8,'text-anchor':t===x0?'start':t===x1?'end':'middle'},fmtX(t)));
  series.forEach((s,i)=>{
   const pts=xs.map((x,j)=>X(x).toFixed(1)+','+Y(ys[i][j]).toFixed(1));
   if(s.area)svg.append(svgEl('polygon',{points:X(x0)+','+Y(0)+' '+pts.join(' ')+' '+X(x1)+','+Y(0),fill:s.color,opacity:.1}));
   svg.append(svgEl('polyline',{points:pts.join(' '),fill:'none',stroke:s.color,'stroke-width':2,'stroke-linejoin':'round'}))});
  const at=hover??mark;
  if(at!=null){
   svg.append(svgEl('line',{x1:X(at),x2:X(at),y1:T,y2:h-B,stroke:'var(--mute)','stroke-dasharray':hover==null?'none':'3 3'}));
   for(const s of series)svg.append(svgEl('circle',{cx:X(at),cy:Y(s.at(at)),r:5,fill:s.color,stroke:'var(--bg)','stroke-width':2}));
  }
  tipBox.hidden=hover==null;
  if(hover!=null){tipBox.replaceChildren(...tip(hover).map(t=>make('div',{textContent:shown(t)})));const tw=tipBox.offsetWidth,px=X(hover);tipBox.style.left=clamp(px+(px>w/2?-tw-14:14),0,w-tw)+'px'}
 }
 const pos=e=>data.snap(g.inv(e.clientX-svg.getBoundingClientRect().left));
 svg.addEventListener('pointerdown',e=>{if(!g||e.button)return;dragging=true;svg.setPointerCapture(e.pointerId);data.held=true;hover=pos(e);onPick?.(hover);draw()});
 svg.addEventListener('pointermove',e=>{if(!g)return;hover=pos(e);if(dragging)onPick?.(hover);draw()});
 const end=()=>{const was=dragging;dragging=false;if(was&&onPick)refresh()};
 svg.addEventListener('pointerup',e=>{end();if(e.pointerType!=='mouse'){hover=null;draw()}});
 svg.addEventListener('pointercancel',()=>{end();hover=null;draw()});
 svg.addEventListener('pointerleave',()=>{if(!dragging){hover=null;draw()}});
 new ResizeObserver(draw).observe(plot);
 return{set(d){/* keep the scale still while the marker is being dragged */if(dragging&&data){d.x0=data.x0;d.x1=data.x1;d.xs=data.xs}data=d;draw()}};
}
const key=items=>{const k=make('div',{className:'key'});for(const[c,t]of items){const s=make('span',{textContent:t});s.style.setProperty('--c',c);k.append(s)}return k};
const tableView=(head,id)=>{const t=make('table',{id}),d=make('details',{},make('summary',{textContent:'See these numbers as a table'}),make('div',{className:'scroll'},t));t.append(make('thead',{},make('tr',{},...head.map((h,i)=>make('th',{textContent:h,className:i?'n':''})))),make('tbody'));return{el:d,fill:rows=>t.tBodies[0].replaceChildren(...rows.map(r=>make('tr',{},...r.map((c,i)=>make('td',{textContent:c,className:i?'n':''})))))}};

/* Regime chart */
const OLD='var(--alt)',NEW='var(--new)';
const total=(p,salary,rg)=>tax({...p,salary},rg).total;
const regimeBox=make('div',{className:'chart',id:'regimeChart'},make('h3',{textContent:'Your tax at every salary'}),make('div',{className:'small',textContent:'Drag across the chart to change your salary. Your other figures stay the same.'}));
$('refund').after(regimeBox);
const regimeChart=lineChart(regimeBox,'Line chart of old and new regime tax at each salary, with your salary marked. The table below has the numbers.',{
 onPick:v=>setVal('salary',v),
 tip:x=>{const p=profile(),o=total(p,x,'old'),n=total(p,x,'new');return['Salary '+inr(x),'Old regime '+inr(o),'New regime '+inr(n),o===n?'Same tax':(o<n?'Old':'New')+' saves '+inr(Math.abs(o-n))]},
 ticks:(a,b,w)=>{const n=w<520?3:5;return Array.from({length:n+1},(_,i)=>a+(b-a)*i/n)},fmtX:short});
const breakEven=make('p',{id:'breakEven'});
const regimeTable=tableView(['Salary','Old regime','New regime'],'regimeTable');
regimeBox.append(key([[OLD,'Old regime'],[NEW,'New regime']]),breakEven,regimeTable.el);
function extraDeduction(p){
 /* HRA is subtracted from salary without a fixed cap, so it stands in for "any more old-regime deductions" */
 const n=tax(p,'new').total,old=x=>tax({...p,hra:p.hra+x},'old').total;
 if(old(0)<n)return 0;
 if(n===0)return null;
 let lo=0,hi=Math.max(p.salary-p.hra,0);if(old(hi)>=n)return null;
 while(hi-lo>500){const m=(lo+hi)/2;old(m)<n?hi=m:lo=m}
 return Math.ceil(hi/1e3)*1e3;
}
function regimeView(){
 const p=profile(),x1=p.salary>1e7?niceMax(p.salary*1.1):p.salary>25e5?Math.ceil(p.salary*1.25/1e6)*1e6:3e6,step=x1/300;
 regimeChart.set({x0:0,x1,xs:Array.from({length:301},(_,i)=>i*step),mark:Math.min(p.salary,x1),snap:v=>Math.round(v/1e4)*1e4,
  series:[{color:OLD,at:x=>total(p,x,'old')},{color:NEW,at:x=>total(p,x,'new')}]});
 const o=tax(p,'old').total,n=tax(p,'new').total,ex=extraDeduction(p);
 breakEven.textContent=!p.salary?'':o<n?'Your deductions already make the old regime cheaper.':ex===null?'At this salary, no amount of extra deductions makes the old regime cheaper.':'The old regime would start winning if you had about '+inr(ex)+' more in deductions, such as HRA or home-loan interest.';
 regimeTable.fill([5e5,75e4,1e6,125e4,15e5,2e6,25e5,3e6,5e6].map(s=>[inr(s),inr(total(p,s,'old')),inr(total(p,s,'new'))]));
}

/* SIP chart: same formula as sipCalc() in index.html */
const sipBox=make('div',{className:'chart',id:'sipChart'},make('h3',{textContent:'How it grows, year by year'}));
$('sipBar').after(sipBox);
const sipAt=y=>{const a=+$('sAmt').value||0,r=(+$('sRate').value||0)/1200,n=Math.round(y*12);return{inv:a*n,val:r?a*((1+r)**n-1)/r*(1+r):a*n}};
const sipChart=lineChart(sipBox,'Line chart of money invested and estimated value for each year of the SIP. The table below has the numbers.',{
 tip:y=>{const s=sipAt(y);return['After '+y+(y===1?' year':' years'),'Invested '+inr(s.inv),'Value '+inr(s.val),'Gain '+inr(s.val-s.inv)]},
 ticks:(a,b,w)=>{const st=Math.max(1,Math.ceil(b/(w<520?5:10))),t=[];for(let i=0;i<=b;i+=st)t.push(i);return t},fmtX:y=>y?y+' yr':'Now'});
const sipNote=make('p',{id:'sipNote'}),sipTable=tableView(['After','Invested','Estimated value'],'sipTable');
sipBox.append(key([[OLD,'You invest'],[NEW,'Estimated value']]),sipNote,sipTable.el);
function sipView(){
 const yrs=clamp(Math.round(+$('sYrs').value||0),1,60),xs=Array.from({length:yrs+1},(_,i)=>i);
 sipChart.set({x0:0,x1:yrs,xs,mark:null,snap:Math.round,series:[{color:NEW,area:true,at:y=>sipAt(y).val},{color:OLD,at:y=>sipAt(y).inv}]});
 const cross=xs.find(y=>y&&sipAt(y).val-sipAt(y).inv>sipAt(y).inv);
 sipNote.textContent=cross?'From year '+cross+', your returns are worth more than everything you put in.':'Over '+yrs+(yrs===1?' year':' years')+', most of the final value is still your own money. Try more years to see growth take over.';
 sipTable.fill(xs.slice(1).map(y=>{const s=sipAt(y);return[y+(y===1?' year':' years'),inr(s.inv),inr(s.val)]}));
}

/* ---------- Pin a scenario ---------- */
const pinBox=make('div',{className:'pin',id:'pin',hidden:true});let pinned=null;
const best=p=>{const o=tax(p,'old').total,n=tax(p,'new').total;return n<=o?['new',n]:['old',o]};
const nameOf=id=>en($(id).parentNode.firstChild).replace(/\s*\(.*\)/,'').trim();
const pinBtn=button('Pin this result to compare',()=>{pinned=profile();refresh()});pinBtn.id='pinBtn';
regimeBox.before(make('div',{className:'acts'},pinBtn),pinBox);
function pinView(){
 pinBox.hidden=!pinned;pinBtn.textContent=pinned?'Pin the current result instead':'Pin this result to compare';if(!pinned)return;
 const now=profile(),[r0,t0]=best(pinned),[r1,t1]=best(now),d=t1-t0;
 const ch=Object.keys(now).filter(k=>$(k)&&now[k]!==pinned[k]).map(k=>nameOf(k)+' '+(k==='parSr'?(now[k]?'yes':'no'):k==='age'?pinned[k]+' to '+now[k]:inr(pinned[k])+' to '+inr(now[k])));
 pinBox.replaceChildren(
  make('p',{},'Pinned: ',make('b',{textContent:inr(t0)}),' in the '+r0+' regime. Now: ',make('b',{textContent:inr(t1)}),' in the '+r1+' regime.'),
  make('p',{},ch.length?(d?make('b',{textContent:inr(Math.abs(d))+(d<0?' less tax':' more tax')}):make('b',{textContent:'Same tax'})):'Change any figure to see the difference.',ch.length?' after changing '+ch.join(', ')+'.':''),
  make('div',{className:'ask-act'},button('Go back to pinned',()=>{for(const k in pinned)setVal(k,pinned[k])}),button('Remove pin',()=>{pinned=null;refresh();pinBtn.focus()})));
}

/* ---------- Result bar on phones ---------- */
const bar=make('div',{className:'livebar'});bar.setAttribute('aria-hidden','true');document.body.append(bar);
let resSeen=true,toolSeen=true;
const io=new IntersectionObserver(es=>{for(const e of es){if(e.target===document.querySelector('#regime .res'))resSeen=e.isIntersecting||e.boundingClientRect.top<0;else toolSeen=e.isIntersecting}barView()});
io.observe(document.querySelector('#regime .res'));io.observe(document.querySelector('#regime .fields'));
function barView(){
 const on=toolSeen&&!resSeen&&!$('regime').hidden;bar.classList.toggle('on',on);if(!on)return;
 const p=profile(),o=tax(p,'old').total,n=tax(p,'new').total;
 bar.replaceChildren(...[['Old regime',o,o<n],['New regime',n,n<=o]].map(([l,v,w])=>make('div',{className:w?'best':''},make('span',{textContent:l}),make('b',{textContent:inr(v)}))));
}

/* ---------- Share links: #tool=<panel>&<field>=<value> ---------- */
const NO_LINK=['harvest'];/* its lots table isn't made of single fields */
const fieldsOf=panel=>[...panel.querySelectorAll('input[id],select[id]')].filter(e=>e.type!=='range');
const defaultOf=e=>e.tagName==='SELECT'?([...e.options].find(o=>o.defaultSelected)||e.options[0])?.value:e.defaultValue;
function linkFor(panel){
 const q=new URLSearchParams({tool:panel.id});
 for(const e of fieldsOf(panel))if(!e.closest('[hidden]')&&e.value!==defaultOf(e))q.set(e.id,e.value);
 return location.href.split('#')[0]+'#'+q;
}
function readLink(){
 const q=new URLSearchParams(location.hash.slice(1)),panel=$(q.get('tool')||'');
 if(!panel||panel.getAttribute('role')!=='tabpanel')return;
 openTool(panel.id);
 for(const e of fieldsOf(panel)){const v=q.has(e.id)?q.get(e.id):defaultOf(e);if(v||q.has(e.id))setVal(e.id,v)}
}
const linkMsg=make('span',{className:'small'});linkMsg.setAttribute('role','status');
const linkBtn=button('Copy link to this result',async()=>{
 const url=linkFor(panelOf());let ok=true;
 try{await navigator.clipboard.writeText(url)}catch{ok=false;history.replaceState(null,'',url)}
 linkMsg.textContent=ok?'Copied. The link includes the figures you entered.':'Your browser blocked copying, so the link is in the address bar.';
});linkBtn.id='linkBtn';
const linkRow=make('div',{className:'acts'},linkBtn,linkMsg);
document.querySelector('.plate').append(linkRow);

/* ---------- Question box ---------- */
const UNIT={crore:1e7,cr:1e7,lakh:1e5,lac:1e5,lpa:1e5,l:1e5,k:1e3,thousand:1e3};
const FIELD=[
 ['par',/(?:health |medical )?insurance for (?:my |the )?parents|parents'? (?:health |medical )?insurance/g],['other',/\b(?:fd|savings?|bank|deposit) interest\b|\bother income\b/g],
 ['home',/home[- ]?loan(?: interest)?|housing loan(?: interest)?/g],['d80',/\b80d\b|health insurance|mediclaim|medical insurance/g],
 ['nps',/\b80ccd(?:\s*\(1b\))?|\bnps\b/g],['c80',/\b80c\b|\bppf\b|\bepf\b|\belss\b/g],['hra',/\bhra\b/g],['tds',/\btds\b/g],
 ['gain',/\b(?:ltcg|stcg)\b|\b(?:capital |long[- ]term |short[- ]term )?(?:gains?|profit)\b/g],['loss',/\bloss(?:es)?\b|\blost\b/g],
 ['sip',/\bsips?\b/g],['due',/\bunpaid\b|\btax due\b|\bstill owe\b/g],
 ['salary',/\bsalary\b|\bctc\b|\bearn(?:ing|s)?\b|\bmake\b|\bincome\b|\bpackage\b|\bpaid\b|\blpa\b/g]];
function amounts(t){
 const out=[],re=/(rs\.?\s*|inr\s*|₹\s*)?(?<![\w.,(])(\d[\d,]*(?:\.\d+)?)\s*(crores?|cr|lakhs?|lacs?|lpa|l|k|thousand)?(?![\w%(])(\s*(?:\/|per|a|every|each)\s*month|\s*monthly|\s*p\.?m\b)?/g;
 for(const m of t.matchAll(re)){
  const n=+m[2].replace(/,/g,''),u=m[3]&&(UNIT[m[3]]||UNIT[m[3].replace(/s$/,'')]),after=t.slice(m.index+m[0].length);
  if(!u&&!m[1]&&(n<1000||/^\s*(-\s*\d|%|per ?cent|years?|yrs?|months?|days?)/.test(after)||(n>=1950&&n<=2099&&!m[2].includes(','))))continue;
  out.push({i:m.index,end:m.index+m[0].length,v:n*(u||1),monthly:!!m[4]||/monthly|per month/.test(t.slice(Math.max(0,m.index-22),m.index))});
 }
 return out;
}
/* Pair each amount with its nearest keyword; crossing a comma or "and" counts as further away */
function read(q){
 const t=(window.ITR_I18N?window.ITR_I18N.toEnglish(q):q).toLowerCase().replace(/[’]/g,"'"),am=amounts(t),kw=[],got={},pairs=[];
 for(const[f,re]of FIELD)for(const m of t.matchAll(re))if(!kw.some(k=>m.index<k.end&&m.index+m[0].length>k.i))kw.push({f,i:m.index,end:m.index+m[0].length});
 am.forEach((a,x)=>kw.forEach((k,y)=>{const gap=a.end<=k.i?t.slice(a.end,k.i):k.end<=a.i?t.slice(k.end,a.i):'';pairs.push([gap.length+(/[,;.?]| and | with | plus /.test(gap)?25:0),x,y])}));
 pairs.sort((a,b)=>a[0]-b[0]);const ax=new Set,ky=new Set;
 for(const[,x,y]of pairs){if(ax.has(x)||ky.has(y)||kw[y].f in got)continue;ax.add(x);ky.add(y);got[kw[y].f]={...am[x]}}
 const spare=am.filter((_,x)=>!ax.has(x));
 const age=t.match(/\b(?:age|aged|i am|i'm)\s+(\d{2})\b(?!\s*(?:lakh|lac|l\b|k\b|%|,\d))/)||t.match(/\b(\d{2})[- ]years?[- ]old\b/);
 return{t,got,spare,mentioned:new Set(kw.map(k=>k.f)),age:age?+age[1]:null};
}
const yearly=a=>Math.round(a.monthly?a.v*12:a.v);
const NAMES={salary:'Salary',home:'Home-loan interest',d80:'80D',nps:'NPS',c80:'80C',hra:'HRA exemption',tds:'TDS',par:'80D for parents',other:'Interest and other income',ltcg:'Long-term equity gains',stcg:'Short-term equity gains'};
const textOf=id=>en($(id)).replace(/\s+/g,' ').trim();
const tilesOf=id=>[...$(id).children].map(d=>en(d.children[0])+': '+en(d.children[1])).join('. ');
const iso=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
const nice=d=>d.toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'});

/* Each reply: {tool, set:{field:value}, read:[what we understood], say:()=>text or [headline, detail] once the calculator has run, note} */
function regimeReply(r,tool){
 const g=r.got,set={},seen=[],miss=[];
 const sal=g.salary||(r.spare.length===1&&!g.gain?r.spare[0]:null);
 if(!sal)return{tool,say:()=>'Tell me your yearly or monthly salary and I can work this out. For example: "My salary is 18 lakh with 2 lakh home loan interest".'};
 for(const k of Object.keys(profile()))set[k]=0;
 set.age=r.age||30;set.salary=yearly(sal);seen.push('Salary '+inr(set.salary)+(sal.monthly?' a year ('+inr(sal.v)+' x 12)':''));
 for(const k of['hra','c80','d80','home','nps','tds','par','other'])if(g[k]){set[k]=yearly(g[k]);seen.push(NAMES[k]+' '+inr(set[k]))}else if(r.mentioned.has(k))miss.push(NAMES[k]);
 if(g.gain){const k=/stcg|short/.test(r.t)?'stcg':'ltcg';set[k]=yearly(g.gain);seen.push(NAMES[k]+' '+inr(set[k]))}
 seen.push('Age '+set.age+(r.age?'':' (assumed)'));
 return{tool,set,read:seen,note:miss.length?'You mentioned '+miss.join(' and ').replace('Home','home')+' without an amount, so I used Rs 0. Add it below, since it can change the answer.':'',
  say:()=>{if(tool==='save')return textOf('saveV');const p=profile(),o=tax(p,'old').total,n=tax(p,'new').total;
   return'Old regime: '+inr(o)+'. New regime: '+inr(n)+'. '+(o===n?'Both come to the same tax.':'The '+(o<n?'old':'new')+' regime saves you '+inr(Math.abs(o-n))+' a year.')+(g.tds?' '+textOf('refund'):'')}};
}
function gainReply(r){
 const debt=/\bdebt\b|liquid fund|gilt/.test(r.t),g=r.got.gain||r.got.loss||r.spare[0];
 const sold=new Date();let bought=null,how='';
 const held=r.t.match(/(\d+(?:\.\d+)?)\s*(month|year|yr)s?/),yr=r.t.match(/(?:bought|purchased|invested|from|since|in)[^.?]*?\b((?:19|20)\d\d)\b/);
 if(held){bought=new Date(sold);bought.setMonth(bought.getMonth()-Math.round(held[1]*(held[2]==='month'?1:12)));if(held[2]!=='month')bought.setDate(bought.getDate()-1);how='held '+held[0]}
 else if(yr&&+yr[1]<sold.getFullYear()){bought=new Date(+yr[1],6,1);how='bought in '+yr[1]+' (1 July assumed)'}
 if(!g||!bought)return{tool:'cg',say:()=>'I need '+[!g&&'the gain',!bought&&'when you bought'].filter(Boolean).join(' and ')+' to work out the tax. Fill in the dates and amounts below, or ask again with them.'};
 const base=1e6,gain=Math.round(g.v)*(r.got.loss&&!r.got.gain?-1:1);
 return{tool:'cg',set:{cgA:debt?'debt':'equity',cgB:iso(bought),cgS:iso(sold),cgI:Math.max(base,-gain),cgR:Math.max(base,-gain)+gain,cgO:0,cgSlab:'30'},
  read:[debt?'Debt fund':'Equity fund or shares'+(/equity|share|stock/.test(r.t)?'':' (assumed)'),(gain<0?'Loss ':'Gain ')+inr(Math.abs(gain)),how,'Sold '+nice(sold)+' (assumed)',...(debt?['30% slab (assumed)']:[])],
  note:'The buy and sale amounts below are placeholders that give this gain. Replace them with yours.',say:()=>[tilesOf('cgF')+'.',textOf('cgV')]};
}
function sipReply(r){
 const a=r.got.sip||r.spare[0]||Object.values(r.got)[0],rate=r.t.match(/(\d+(?:\.\d+)?)\s*(?:%|per ?cent)/),y=r.t.match(/(\d+)\s*(?:years?|yrs?)/);
 if(!a)return{tool:'sip',say:()=>'How much do you want to invest each month? Set it below, or ask again with an amount, like "10,000 a month for 15 years".'};
 return{tool:'sip',set:{sAmt:a.v,sRate:rate?+rate[1]:12,sYrs:y?+y[1]:10},read:[inr(a.v)+' a month',(y?y[1]:10)+' years'+(y?'':' (assumed)'),(rate?rate[1]:12)+'% a year'+(rate?'':' (assumed)')],
  note:'Returns are not guaranteed.',say:()=>tilesOf('sipF')+'.'};
}
function itrReply(r){
 const t=r.t,pres=/44ad|presumptive/.test(t),biz=/freelanc|business|consult|self[- ]employed|f&o|f and o|futures|intraday|doctor|practice/.test(t),set={iBiz:pres?'pres':biz?'reg':'none',iHouse:$('iHouse').options[1].value,iCg:'none',iRes:/\bnri\b|non[- ]resident/.test(t)?'0':'1',iFor:/foreign|\brsus?\b|us stocks|abroad/.test(t)?'1':'0',iDir:/director|unlisted/.test(t)?'1':'0'};
 const seen=[pres?'Presumptive income (44AD or 44ADA)':biz?'Business income, not presumptive':'No business income'];
 if(/(two|2|second|three|3|multiple) (house|home|propert|flat)/.test(t)){set.iHouse=$('iHouse').options[2].value;seen.push('More than one house')}
 if(/gain|sold|stcg|ltcg|mutual fund|shares/.test(t)){set.iCg=r.got.gain&&r.got.gain.v<=125000&&!/stcg|short/.test(t)?'small':'other';seen.push(set.iCg==='small'?'Long-term gains up to Rs 1.25 lakh':'Capital gains')}
 if(set.iRes==='0')seen.push('Non-resident');if(set.iFor==='1')seen.push('Foreign assets');if(set.iDir==='1')seen.push('Director or unlisted shares');
 const inc=r.got.salary||r.spare[0];set.iInc=inc?yearly(inc):12e5;seen.push('Income '+inr(set.iInc)+(inc?'':' (assumed)'));
 return{tool:'itr',set,read:seen,note:'Check the other answers below, because any one of them can change the form.',say:()=>['File '+textOf('itrF')+'.',textOf('itrW')+' '+textOf('itrD')]};
}
function lateReply(r){
 const inc=r.got.salary||r.spare[0],due=r.got.due,set={lDate:iso(new Date()),lInc:inc?yearly(inc):1e6,lTax:due?due.v:0,lBiz:/freelanc|business|44ad/.test(r.t)?'1':'0'};
 return{tool:'late',set,read:['Filing today','Income '+inr(set.lInc)+(inc?'':' (assumed)'),'Unpaid tax '+inr(set.lTax)+(due?'':' (assumed)')],say:()=>tilesOf('lateF')?[tilesOf('lateF')+'.',textOf('lateV')]:textOf('lateV')};
}
function tradeReply(r){
 const g=r.got,pl=g.loss?-g.loss.v:g.gain?g.gain.v:null,intr=/intraday/.test(r.t)&&!/f&o|f and o|futures|options/.test(r.t);
 if(pl===null||!g.salary)return{tool:'trader',say:()=>'Enter your salary, profit or loss, and turnover below to see the tax, whether you need an audit, and which losses carry forward.'};
 const set={trSal:yearly(g.salary),trOth:0,trIP:0,trIT:0,trFP:0,trFT:0,trFE:0,trST:0,trLT:0,trAD:'0'};set[intr?'trIP':'trFP']=pl;
 return{tool:'trader',set,read:['Salary '+inr(set.trSal),(intr?'Intraday ':'F&O ')+(pl<0?'loss ':'profit ')+inr(Math.abs(pl))],note:'Add your turnover and expenses below. The audit check needs turnover.',say:()=>[tilesOf('trF')+'.',textOf('trV')]};
}
const opens=(tool,text)=>()=>({tool,say:()=>text});
const ROUTES=[
 [/(hide|conceal|not (?:report|show|declare)|show less|under[- ]?report|without (?:reporting|declaring)|fake|black money|avoid (?:reporting|declaring)|evade)/,()=>({say:()=>"I can't help hide or under-report income. I can show legal ways to pay less: compare the two regimes, or see which deductions you haven't used."})],
 [/which (?:stock|share|fund|mutual fund|crypto)s? (?:should|to|will|is)|(?:should i (?:buy|sell)|stock tip|best (?:stock|fund|mutual fund|share))/,()=>({say:()=>"I don't recommend stocks or funds. I can show the tax on an investment, or how a SIP could grow at a return you choose."})],
 [/notice|143\s*\(|139\s*\(9|\b148a?\b|142\s*\(1|intimation|defective/,r=>({tool:'notice',set:{nPick:'',nText:r.q},say:()=>{const o=$('nOut').children;return o.length>1?[en(o[0])+': '+en(o[1]),[...o].slice(2).map(en).join(' ')]:textOf('nOut')}})],
 [/which (?:itr|form|return)|itr[- ]?(?:form|[1-7])|what form/,itrReply],
 [/missed|belated|late fee|late filing|deadline|due date|after july|234f|file late|filing late/,lateReply],
 [/direct (?:vs|or|and) regular|\bsips?\b/,sipReply],
 [/harvest/,opens('harvest','The harvesting planner shows which units to sell before 31 March. Replace the sample funds below with yours.')],
 [/\bais\b|26as|mismatch/,opens('ais','Enter what your AIS shows next to what your return says. The check below flags anything missing.')],
 [/brokerage|\bstt\b|stamp duty|contract note|trad(?:e|ing) charges/,opens('charges','Pick a segment and enter your buy and sell values below for a full breakdown of charges.')],
 [/f&o|f and o|futures|intraday/,tradeReply],
 [/dividend|buy ?back|bonus share|stock split|\brsus?\b|us stocks/,opens('stocks','This tool covers buybacks, bonus shares, splits, US stocks and RSUs, and dividends. Replace the sample figures below with yours.')],
 [/gold|sgb|\breit|invit|international fund|hybrid fund|\bbonds?\b/,opens('ftype','Tax depends on the type of investment and the dates. Pick yours below to see the exact rule.')]];
function route(q){
 const r={...read(q),q};
 for(const[re,fn]of ROUTES)if(re.test(r.t))return fn(r);
 const gains=/\bsold\b|\bsell|\bredeem|capital gain|ltcg|stcg|\bgains?\b/.test(r.t);
 if(gains&&!(r.got.salary&&r.got.gain&&/ltcg|long|stcg|short/.test(r.t)))return gainReply(r);
 if(/(save|saving|reduce|lower)[^.?]*tax|more deduction|tax[- ]saving/.test(r.t))return regimeReply(r,'save');
 if(/salary|regime|\btax\b|\bctc\b|\blpa\b|earn|income|refund|slab|\bmake\b|\b80[cd]\b|\bhra\b/.test(r.t))return regimeReply(r,'regime');
 return{say:()=>"I didn't understand that one. I can work out salary tax, capital gains, SIP growth, late fees, which ITR form to file, and what a tax notice means. Try one of the examples above."};
}
const askIn=make('input',{id:'askBox',type:'text',maxLength:300,autocomplete:'off',placeholder:'My salary is 18 lakh with 2 lakh home loan interest'});
const askOut=make('div',{className:'ask-out'});askOut.setAttribute('aria-live','polite');
const form=make('form',{},askIn,make('button',{type:'submit',textContent:'Ask'}));
function ask(q){
 q=q.trim();if(!q)return askIn.focus();
 const a=route(q),panel=a.tool&&$(a.tool),before={tab:panelOf().id,vals:Object.fromEntries(Object.keys(a.set||{}).filter($).map(k=>[k,$(k).value]))};
 if(a.set)for(const k in a.set)setVal(k,a.set[k]);
 if(panel)openTool(a.tool);
 const parts=[];
 if(a.read)parts.push(make('div',{className:'small',textContent:'What I understood'}),make('ul',{className:'ask-read'},...a.read.map(t=>make('li',{textContent:t}))));
 const [head,detail]=[].concat(a.say());
 parts.push(make('p',{className:'lead',textContent:head}));if(detail)parts.push(make('p',{textContent:detail}));
 if(a.note)parts.push(make('p',{textContent:a.note}));
 if(panel){const acts=make('div',{className:'ask-act'},button('See it in the calculator',()=>$('hero').scrollIntoView({behavior:smooth()})));
  if(a.set)acts.append(button('Undo',()=>{for(const k in before.vals)setVal(k,before.vals[k]);openTool(before.tab);askOut.replaceChildren();askIn.focus()}));
  parts.push(acts)}
 askOut.replaceChildren(...parts);
}
form.addEventListener('submit',e=>{e.preventDefault();ask(askIn.value)});
const EX=['I make 1.5 lakh a month. Which regime?','I sold mutual funds bought in 2023 for a 2 lakh gain','10,000 a month SIP for 15 years','I freelance on 44ADA, which ITR form?','I missed the deadline, what now?'];
const label=make('label',{htmlFor:'askBox',className:'ask-label',textContent:'Ask a tax question'});
document.querySelector('.intro').append(make('div',{className:'ask',id:'ask'},label,form,make('div',{className:'presets'},...EX.map(q=>button(q,e=>{askIn.value=e.currentTarget.textContent;ask(askIn.value)}))),askOut,
 make('p',{className:'small',style:'margin:10px 0 0',textContent:'Simple rules in your browser read the question and the calculators below do the maths. No AI is used here, and your question stays on this page.'})));

/* ---------- Keep everything in step with the calculators ---------- */
let queued=false;
function paint(){
 queued=false;sliders.forEach(f=>f());
 const id=panelOf().id;if(id==='regime'){regimeView();pinView()}if(id==='sip')sipView();
 barView();linkRow.hidden=NO_LINK.includes(id);
 document.dispatchEvent(new CustomEvent('itr:paint',{detail:id}));
}
function refresh(){if(!queued){queued=true;requestAnimationFrame(paint)}}
document.addEventListener('input',e=>{linkMsg.textContent='';refresh()});
document.addEventListener('click',e=>{if(!e.target.closest('#linkBtn'))linkMsg.textContent='';refresh();
 const tab=e.target.closest('[role=tab]'),list=tab?.closest('.tabs');if(tab&&list.scrollWidth>list.clientWidth)list.scrollTo({left:tab.offsetLeft-list.offsetLeft-40,behavior:smooth()})});
document.addEventListener('keyup',e=>{if(e.target.closest?.('[role=tab]'))refresh()});
readLink();addEventListener('hashchange',readLink);
paint();
})();
