/* Look and feel of the tools page: tool header, answer buttons, donuts, bars, flowcharts and timelines.
   Like interactive.js it holds no tax rules. It draws what the calculators have already worked out. */
(()=>{
const {tax,profile,inr}=window.ITR;
const $=id=>document.getElementById(id);
const make=(tag,props={},...kids)=>{const e=Object.assign(document.createElement(tag),props);e.append(...kids);return e};
const NS='http://www.w3.org/2000/svg';
const svgEl=(tag,attrs,...kids)=>{const e=document.createElementNS(NS,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);e.append(...kids);return e};
const n=id=>+$(id).value||0;
const money=t=>+String(t).replace(/[^\d.-]/g,'').replace(/^\.+/,'')||0;
const tilesOf=id=>Object.fromEntries([...$(id).children].map(d=>[d.children[0].textContent,d.children[1].textContent]));
const set=(id,v)=>{$(id).value=v;$(id).dispatchEvent(new Event('input',{bubbles:true}))};
const TEAL='var(--new)',INDIGO='var(--c-indigo)',MINT='var(--c-mint)',ROSE='var(--c-rose)';

/* ---------- Tool header ---------- */
const TONE={'Filing':['--brand-soft','--brand'],'Mutual funds':['--brand-soft','--brand'],'Stocks and trading':['--indigo-soft','--indigo-ink'],'After filing':['--amber-soft','--amber-ink']};
const ART={
 'Filing':'<rect x="40" y="18" width="70" height="92" rx="8"/><path d="M54 42h42M54 56h42M54 70h28"/><circle class="f" cx="112" cy="96" r="20"/><path d="M103 96l7 7 12-14"/><rect x="138" y="30" width="54" height="70" rx="8" opacity=".45"/>',
 'Mutual funds':'<path class="f" d="M28 108V96l34-26 28 16 36-40 30 18 26-34v78z"/><path d="M20 108h170" opacity=".35"/><path d="M28 96l34-26 28 16 36-40 30 18 26-34"/><circle cx="182" cy="30" r="4"/>',
 'Stocks and trading':'<path d="M40 40v60M72 30v56M104 50v52M136 22v60M168 14v56"/><g class="s"><rect x="33" y="54" width="14" height="30" rx="2"/><rect x="65" y="38" width="14" height="34" rx="2" opacity=".4"/><rect x="97" y="60" width="14" height="26" rx="2"/><rect x="129" y="32" width="14" height="36" rx="2" opacity=".4"/><rect x="161" y="22" width="14" height="30" rx="2"/></g>',
 'After filing':'<path class="f" d="M110 14l44 16v30c0 28-20 46-44 54-24-8-44-26-44-54V30z"/><path d="M110 14l44 16v30c0 28-20 46-44 54-24-8-44-26-44-54V30zM92 62l13 13 24-26"/>'};
const hero=$('hero'),intros={};
for(const p of document.querySelectorAll('[role=tabpanel]')){const f=p.firstElementChild;if(f&&f.tagName==='P'){intros[p.id]=f.textContent;f.remove()}else intros[p.id]='Change any figure and both regimes update straight away.'}
function heroFor(id){
 const tab=$('tab-'+id),g=tab.dataset.group,[bg,fg]=TONE[g];if(hero.dataset.id===id)return;
 hero.dataset.id=id;hero.style.setProperty('--hb','var('+bg+')');hero.style.setProperty('--hf','var('+fg+')');
 const art=svgEl('svg',{viewBox:'0 0 210 124',class:'art','aria-hidden':'true'});art.innerHTML=ART[g];
 hero.replaceChildren(make('div',{},make('span',{className:'eyebrow',textContent:g}),make('h2',{textContent:tab.textContent}),make('p',{textContent:intros[id]})),art);
}

/* ---------- Tap-to-answer buttons in place of short dropdowns ---------- */
const segs=[];
for(const id of['parSr','hcity','cgA','cgSlab','trAD','chSeg','caT','iHouse','iCg','iBiz','iRes','iFor','iDir','lBiz']){
 const sel=$(id),label=sel.closest('label'),box=make('span',{className:'seg'});
 box.setAttribute('role','radiogroup');box.setAttribute('aria-label',label.firstChild.textContent.trim());
 const bs=[...sel.options].map((o,i)=>{const b=make('button',{type:'button',textContent:o.text});b.setAttribute('role','radio');
  b.addEventListener('click',e=>{e.preventDefault();set(id,o.value)});
  b.addEventListener('keydown',e=>{const d={ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[e.key];if(!d)return;e.preventDefault();const j=(i+d+bs.length)%bs.length;bs[j].click();bs[j].focus()});return b});
 box.append(...bs);sel.classList.add('sr');sel.tabIndex=-1;sel.setAttribute('aria-hidden','true');sel.after(box);
 if([...sel.options].reduce((s,o)=>s+o.text.length,0)>24)label.classList.add('wide');
 segs.push(()=>bs.forEach((b,i)=>{const on=i===sel.selectedIndex;b.setAttribute('aria-checked',on);b.tabIndex=on?0:-1}));
}

/* ---------- Drawing helpers ---------- */
const card=(title,cls='')=>{const body=make('div'),el=make('div',{className:'viz '+cls},make('h3',{textContent:title}),body);return{el,body,title:el.firstChild}};
const after=(ref,...els)=>ref.after(make('div',{className:'vizrow'},...els.map(e=>e.el)));
function donut(c,parts,centre){
 parts=parts.filter(p=>p[1]>0);const sum=parts.reduce((s,p)=>s+p[1],0);c.el.hidden=!sum;if(!sum)return;
 const R=62,C=2*Math.PI*R,svg=svgEl('svg',{viewBox:'0 0 180 180',class:'donut',role:'img','aria-label':parts.map(p=>p[0]+' '+inr(p[1])).join(', ')});
 const big=svgEl('text',{x:90,y:88,'text-anchor':'middle',class:'big'}),sub=svgEl('text',{x:90,y:107,'text-anchor':'middle'});
 const rest=()=>{big.textContent=centre[0];sub.textContent=centre[1]};rest();
 let at=0;const key=make('ul',{className:'legend'});
 for(const[name,v,color]of parts){
  const len=v/sum*C,gap=parts.length>1?Math.min(3,len/2):0,arc=svgEl('circle',{cx:90,cy:90,r:R,fill:'none',stroke:color,'stroke-width':24,'stroke-dasharray':(len-gap)+' '+(C-len+gap),'stroke-dashoffset':-at,transform:'rotate(-90 90 90)'});at+=len;
  const li=make('li',{},make('i'),make('span',{textContent:name}),make('b',{textContent:inr(v)}));li.style.setProperty('--c',color);
  const on=()=>{big.textContent=(v/sum*100).toFixed(1)+'%';sub.textContent=name.length>18?'':name;svg.classList.add('hot');arc.classList.add('on')},off=()=>{rest();svg.classList.remove('hot');arc.classList.remove('on')};
  for(const e of[arc,li]){e.addEventListener('pointerenter',on);e.addEventListener('pointerleave',off)}
  svg.append(arc);key.append(li)}
 svg.append(big,sub);c.body.replaceChildren(make('div',{className:'donutrow'},svg,key));
}
/* rows: [name, value, colour, text]; negative values grow left from a shared zero line */
function bars(c,rows){
 const lo=Math.min(0,...rows.map(r=>r[1])),hi=Math.max(0,...rows.map(r=>r[1])),span=hi-lo;c.el.hidden=!span;if(!span)return;
 const old=c.body.firstChild,same=old&&old.children.length===rows.length,box=same?old:make('div',{className:'hbars'});
 rows.forEach(([name,v,color,text],i)=>{
  const r=same?box.children[i]:make('div',{className:'hb'},make('span'),make('span',{className:'trk'},make('i')),make('b'));if(!same)box.append(r);
  r.children[0].textContent=name;r.children[2].textContent=text||inr(v);
  const bar=r.children[1].firstChild;bar.style.left=(Math.min(v,0)-lo)/span*100+'%';bar.style.width=Math.abs(v)/span*100+'%';bar.style.background=color;r.children[1].style.setProperty('--z',-lo/span*100+'%');r.classList.toggle('neg',lo<0)});
 if(!same)c.body.replaceChildren(box);
}
/* steps: [text, state, onClick]; state is on, warn, bad or empty */
function steps(c,list){
 c.body.replaceChildren(make('ol',{className:'flow'},...list.map(([t,state,fn])=>{const e=fn?make('button',{type:'button',textContent:t}):make('span',{textContent:t});if(fn){e.addEventListener('click',fn);e.setAttribute('aria-pressed',!!state)}const li=make('li',{},e);if(state)li.className=state;return li})));
}
const V={};

/* Regime: where the income goes */
{const c=card('Where your money goes'),s=card('Your deductions in the old regime');after($('refund'),c,s);
V.regime=()=>{const p=profile(),o=tax(p,'old').total,w=tax(p,'new').total,t=Math.min(o,w),inc=p.salary+(p.other||0)+(p.ltcg||0)+(p.stcg||0);
 donut(c,[['Tax, '+(w<=o?'new':'old')+' regime',t,INDIGO],['You keep',Math.max(inc-t,0),TEAL]],[inc?(t/inc*100).toFixed(1)+'%':'','goes in tax']);
 const caps=[['80C',p.c80,15e4,'c80'],['80D, self',p.d80,p.age>=60?5e4:25e3,'d80'],['NPS',p.nps,5e4,'nps'],['Home loan',p.home,2e5,'home']];
 s.body.replaceChildren(make('div',{className:'meters'},...caps.map(([l,v,cap,id])=>{const full=v>=cap,b=make('button',{type:'button',className:'mini',textContent:full?'Clear':'Use full limit'});b.setAttribute('aria-label',l+': '+(full?'clear':'use full limit'));b.addEventListener('click',()=>{set(id,full?0:cap);s.body.querySelectorAll('.mini')[caps.findIndex(x=>x[3]===id)]?.focus()});
  const i=make('i');i.style.width=Math.min(v/cap*100,100)+'%';return make('div',{className:'meter'},make('span',{textContent:l}),make('span',{textContent:inr(Math.min(v,cap))+' of '+inr(cap)}),b,make('span',{className:'trk'},i))})),
  make('p',{className:'small',textContent:'These only cut tax in the old regime.'}));
};}
/* Save more tax */
{const c=card('Which option costs least?');after($('saveF'),c);
V.save=()=>{const t=Object.entries(tilesOf('saveF')).map(([k,v])=>[k,money(v)]),m=Math.min(...t.map(x=>x[1]));bars(c,t.map(([k,v])=>[k,v,v===m?TEAL:'var(--c-slate)']))};}
/* Capital gains and fund type */
const typeState=t=>/^long/i.test(t)?'on':/^short/i.test(t)?'warn':'bad';
const held=(a,b)=>{const x=new Date($(a).value),y=new Date($(b).value),m=(y.getFullYear()-x.getFullYear())*12+y.getMonth()-x.getMonth()-(y.getDate()<x.getDate()?1:0);return m};
{const f=card('How it is taxed'),c=card('Your gain');after($('cgF'),c);after($('cgF'),f);
V.cg=()=>{const t=tilesOf('cgF');f.el.hidden=!t.Type;if(!t.Type){c.el.hidden=true;return}const g=money(t.Gain),x=money(t['Tax incl. 4% cess']);
 steps(f,[['Bought',''],['Held '+held('cgB','cgS')+' months',''],[t.Type,typeState(t.Type)],['Tax '+inr(x),'end']]);
 donut(c,g>0?[['Tax',x,INDIGO],['You keep',g-x,TEAL]]:[],[(g>0?(x/g*100).toFixed(1):0)+'%','goes in tax'])};}
{const f=card('How it is taxed'),c=card('Your gain');after($('ftF'),c);after($('ftF'),f);
V.ftype=()=>{const t=tilesOf('ftF');f.el.hidden=!t.Held;if(!t.Held){c.el.hidden=true;return}const g=n('ftR')-n('ftI'),x=money(t['Tax incl. 4% cess']),k=t['Type and rate'];
 steps(f,[['Bought',''],['Held '+t.Held,''],[k,typeState(k)],['Tax '+inr(x),'end']]);
 donut(c,g>0?[['Tax',x,INDIGO],['You keep',g-x,TEAL]]:[],[(g>0?(x/g*100).toFixed(1):0)+'%','goes in tax'])};}
/* Trader */
{const c=card('Your income this year');after($('trF'),c);
V.trader=()=>bars(c,[['Salary',n('trSal')],['Other income',n('trOth')],['F&O after expenses',n('trFP')-n('trFE')],['Intraday',n('trIP')],['Short-term gains',n('trST')],['Long-term gains',n('trLT')]].map(([k,v])=>[k,v,v<0?ROSE:TEAL]));}
/* Trade charges */
{const c=card('What you pay for');after($('chF'),c);
V.charges=()=>{const r=[...$('chT').tBodies[0].rows].slice(0,-1).map(x=>[x.cells[0].textContent,money(x.cells[1].textContent.replace('Rs','')),TEAL,x.cells[1].textContent]).filter(x=>x[1]).sort((a,b)=>b[1]-a[1]);bars(c,r)};}
/* Dividends */
{const c=card('Dividends by payer');after($('dvF'),c);
V.stocks=()=>bars(c,$('dvT').value.split('\n').map(l=>{const i=l.lastIndexOf(',');return[l.slice(0,i).trim(),money(l.slice(i+1)),TEAL]}).filter(r=>r[0]&&r[1]>0).slice(0,12));}
/* Harvesting */
{const c=card('Tax on your gains, before and after');after($('hvF'),c);
V.harvest=()=>{const t=tilesOf('hvF');bars(c,[['Now',money(t['Tax on gains now']),'var(--c-slate)'],['After harvesting',money(t['After harvesting']),TEAL]])};}
/* AIS check */
{const c=card('AIS against your return');after($('aisV'),c);
V.ais=()=>{const risk=($('aisV').querySelector('b')||{}).textContent;$('aisV').dataset.risk=risk;
 const rows=[...$('aisT').tBodies[0].rows].flatMap(r=>{const[a,b]=[...r.querySelectorAll('input')].map(i=>+i.value||0),l=r.cells[0].textContent;return Math.abs(a-b)>Math.max(.02*a,1000)?[[l+', AIS',a,INDIGO],[l+', return',b,TEAL]]:[]});
 c.title.textContent=rows.length?'Where AIS and your return differ':'AIS against your return';bars(c,rows)};}
/* Notice */
{const c=card('What to do, in order');after($('nOut'),c);
steps(c,[['Check it on the e-filing portal','on'],['Compare it with AIS and your return',''],['Respond online before the due date','on'],['Ask a CA if you are unsure','warn']]);V.notice=()=>{};}
/* ITR form: decision tree with the current path lit. Tapping a form fills in answers that lead to it */
{const c=card('How we got there. Tap a form to see what leads to it');after(document.querySelector('#itr .answer'),c);
const N={q1:[320,34,190,['Business or','freelance income?']],q2:[165,132,170,['Presumptive','(44AD or 44ADA)?']],q3:[475,132,230,['Bigger gains, 2+ houses, foreign','assets, or over Rs 50 lakh?']],
 f3:[90,240,120,['ITR-3']],f4:[240,240,120,['ITR-4','Sugam']],f1:[400,240,120,['ITR-1','Sahaj']],f2:[550,240,120,['ITR-2']]};
const E=[['q1','q2','yes'],['q1','q3','no'],['q2','f3','no'],['q2','f4','yes'],['q3','f1','no'],['q3','f2','yes']];
const EASY={iHouse:$('iHouse').options[1].value,iCg:'none',iRes:'1',iFor:'0',iDir:'0'};
const DEMO={f1:{...EASY,iBiz:'none'},f2:{...EASY,iBiz:'none',iCg:'other'},f3:{iBiz:'reg'},f4:{...EASY,iBiz:'pres'}};
const svg=svgEl('svg',{viewBox:'0 0 640 280',class:'tree',role:'group','aria-label':'Decision tree for the ITR forms'}),lines={},nodes={};
for(const[a,b,t]of E){const[x1,y1]=N[a],[x2,y2]=N[b],m=(y1+24+y2-24)/2,g=svgEl('g',{class:'edge'},svgEl('path',{d:`M${x1} ${y1+24}V${m}H${x2}V${y2-24}`}),svgEl('text',{x:x2+(x2<x1?10:-10),y:m+17,'text-anchor':x2<x1?'start':'end'},t));svg.append(g);lines[a+b]=g}
for(const[k,[x,y,w,t]]of Object.entries(N)){const leaf=k[0]==='f',g=svgEl('g',{class:'node'+(leaf?' leaf':'')},svgEl('rect',{x:x-w/2,y:y-24,width:w,height:48,rx:leaf?24:12}),...t.map((l,i)=>svgEl('text',{x,y:y+4.500+(i-(t.length-1)/2)*16,'text-anchor':'middle'},l)));svg.append(g);nodes[k]=g;
 if(leaf){g.setAttribute('role','button');g.setAttribute('tabindex','0');g.setAttribute('aria-label',t[0]);const go=()=>{if(k!=='f3'&&n('iInc')>5e6)set('iInc',12e5);for(const f in DEMO[k])set(f,DEMO[k][f])};g.addEventListener('click',go);g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go()}})}}
c.body.append(make('div',{className:'scroll'},svg));
V.itr=()=>{const form='f'+$('itrF').textContent[4],biz=$('iBiz').value;
 /* presumptive income with a complicated return also ends at ITR-3, through the "no" side of ITR-4 */
 const on=biz==='none'?['q1','q3',form]:['q1','q2',form];
 for(const k in nodes){nodes[k].classList.toggle('on',on.includes(k));if(k[0]==='f')nodes[k].setAttribute('aria-pressed',k===form)}
 for(const k in lines){const lit=on.includes(k.slice(0,2))&&on.includes(k.slice(2));lines[k].classList.toggle('on',lit);if(lit)nodes.q1.before(lines[k])}
 note.textContent=biz==='pres'&&form==='f3'?'You said presumptive, but your other answers rule out ITR-4, so it becomes ITR-3.':''};
const note=make('p',{className:'small'});c.body.append(note);}
/* Late filing */
{const c=card('Where you are. Tap a stage to try it');after($('lateV'),c);
V.late=()=>{const d=$('lDate').value,biz=$('lBiz').value==='1',due=biz?'2026-08-31':'2026-07-31',s=d<=due?0:d<='2026-12-31'?1:2;
 steps(c,[['On time, by '+(biz?'31 August':'31 July')+' 2026',s===0?'on':'',()=>set('lDate',due)],['Late return, by 31 December 2026',s===1?'warn':'',()=>set('lDate','2026-12-31')],['Updated return, after that',s===2?'bad':'',()=>set('lDate','2027-01-15')]])};}
V.sip=()=>{};

let shown='';
const paint=id=>{heroFor(id);segs.forEach(f=>f());V[id]();
 if(shown&&shown!==id){const p=$(id);p.classList.remove('in');void p.offsetWidth;p.classList.add('in')}shown=id};
document.addEventListener('itr:paint',e=>paint(e.detail));
/* light by default, with a dark option that is remembered */
const root=document.documentElement,mode=$('themeBtn'),label=()=>{mode.textContent=root.dataset.theme==='dark'?'Switch to light colours':'Switch to dark colours'};
mode.addEventListener('click',()=>{root.dataset.theme=root.dataset.theme==='dark'?'light':'dark';try{localStorage.setItem('itr-theme',root.dataset.theme)}catch{}label()});label();
/* the tool list runs top to bottom on wide screens */
document.querySelector('.tabs').addEventListener('keydown',e=>{const k={ArrowDown:'ArrowRight',ArrowUp:'ArrowLeft'}[e.key];if(k){e.preventDefault();e.target.dispatchEvent(new KeyboardEvent('keydown',{key:k,bubbles:true}))}});
document.querySelector('.tabs').addEventListener('click',e=>{if(e.isTrusted&&e.target.closest('[role=tab]'))hero.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})});
paint(document.querySelector('[role=tabpanel]:not([hidden])').id);
})();
