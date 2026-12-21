/*ASSET-ENGINE*/
const AS={equity_share:'Listed Indian shares (STT paid)',equity_fund:'Equity mutual fund: equity, ELSS, index, equity ETF, arbitrage, aggressive hybrid (65%+ Indian equity)',equity_fof:'Fund of funds putting 90%+ in equity ETFs',reit_invit:'Listed REIT or InvIT units',debt_fund:'Debt mutual fund (65%+ in debt or money market): liquid, gilt, corporate bond, debt FoF',gold_intl_fund:'Gold, silver or international fund / fund of funds (not listed)',hybrid_fund:'Hybrid fund with 35-65% Indian equity, balanced advantage, multi-asset',listed_etf_other:'Gold, silver or international ETF (listed)',sgb:'Sovereign Gold Bond',listed_bond:'Listed bond or debenture',unlisted_bond:'Unlisted bond or debenture',foreign_share:'Foreign shares (US stocks, RSUs, ESPP)',unlisted_share:'Unlisted Indian shares (startup ESOPs, pre-IPO)'};
const SGBM={exchange:'Sold on the stock exchange',rbi_maturity_original:'Redeemed with RBI at maturity, bought at issue (original subscriber)',rbi_maturity_secondary:'Redeemed with RBI at maturity, bought on the exchange',rbi_early:'Early redemption with RBI (after 5 years)'};
const CII={2001:100,2002:105,2003:109,2004:113,2005:117,2006:122,2007:129,2008:137,2009:148,2010:167,2011:184,2012:200,2013:220,2014:240,2015:254,2016:264,2017:272,2018:280,2019:289,2020:301,2021:317,2022:331,2023:348,2024:363,2025:376};
const pd=s=>{const[y,m,d]=String(s).split('-').map(Number);return y&&m&&d?{y,m,d}:null};
const dkey=o=>o.y*1e4+o.m*100+o.d;
const addM=(o,n)=>{const t=o.m-1+n,y=o.y+Math.floor(t/12),m=t%12+1,dim=new Date(Date.UTC(y,m,0)).getUTCDate();return{y,m,d:Math.min(o.d,dim)}};
const nextDay=o=>{const x=new Date(Date.UTC(o.y,o.m-1,o.d+1));return{y:x.getUTCFullYear(),m:x.getUTCMonth()+1,d:x.getUTCDate()}};
const mHeld=(b,s)=>{const m=(s.y-b.y)*12+s.m-b.m;return s.d>=b.d?m:m-1};
const fyS=o=>o.m>=4?o.y:o.y-1;
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],fmtD=o=>o?o.d+' '+MON[o.m-1]+' '+o.y:'';
const rsIN=x=>{x=Math.round(x);const t=String(Math.abs(x));let o=t;if(t.length>3){let h=t.slice(0,-3);const g=[];while(h.length>2){g.unshift(h.slice(-2));h=h.slice(0,-2)}if(h)g.unshift(h);o=g.join(',')+','+t.slice(-3)}return(x<0?'-':'')+'Rs '+o};
function classify(a,b,s,mode){
 const K=dkey(s),B=dkey(b),nw=K>=20240723,r={asset:a,lt_months:null,st:'slab',lt:'slab',idx:false,choice:false,exemption:0,gf:false,notes:[]},n=r.notes;
 if(a==='equity_fof'&&!nw){a='gold_intl_fund';n.push('Before 23 July 2024 a fund of equity ETFs was not equity-oriented, so the non-equity fund rules apply.')}
 if(['equity_share','equity_fund','equity_fof','reit_invit'].includes(a)){
  Object.assign(r,{lt_months:12,st:nw?.2:.15,lt:nw?.125:.1,exemption:K>=20240401?125000:100000});
  if(a==='reit_invit'&&!nw){r.lt_months=36;n.push('Before 23 July 2024, REIT and InvIT units became long-term after 36 months.')}
  if(['equity_share','equity_fund','reit_invit'].includes(a)&&B<=20180131)r.gf=true;
  n.push({equity_share:"Listed shares sold on the exchange with STT paid. Off-market sales don't get these rates.",equity_fund:'Equity-oriented fund. ELSS units can only be sold after their 3-year lock-in.',equity_fof:'Counts as equity-oriented because 90%+ sits in equity ETFs.',reit_invit:'Listed units. Distributions (interest, dividend, debt repayment) are taxed separately.'}[a]);
  n.push('Short-term: Section 111A. Long-term: Section 112A, '+(nw?'12.5%':'10%')+' above Rs '+(r.exemption===125000?'1.25':'1')+' lakh of long-term equity gains a year, no indexation. '+(nw?'Rates for sales on or after 23 July 2024.':'Rates for sales before 23 July 2024.'));
  return r}
 if(a==='debt_fund'){
  if(B>=20230401){n.push('Debt fund units bought on or after 1 April 2023 are taxed at your slab rate however long you hold them (Section 50AA). No indexation.');return r}
  if(nw){Object.assign(r,{lt_months:24,lt:.125});n.push('Bought before 1 April 2023 and sold on or after 23 July 2024: long-term after 24 months, 12.5% without indexation.')}
  else{Object.assign(r,{lt_months:36,lt:.2,idx:true});n.push('Bought before 1 April 2023 and sold before 23 July 2024: long-term after 36 months, 20% with indexation.')}
  return r}
 if(a==='gold_intl_fund'||a==='listed_etf_other'){
  const L=a==='listed_etf_other';
  if(B>=20230401&&K<20250401){n.push("Bought on or after 1 April 2023 and sold before 1 April 2025: this was a 'specified mutual fund' (35% or less in Indian equity), so slab rate whatever the holding period.");return r}
  if(nw){Object.assign(r,{lt_months:L?12:24,lt:.125});n.push((L?'Listed units':'Unlisted fund units')+': long-term after '+(L?12:24)+' months, 12.5% without indexation; short-term at slab rate.')}
  else{Object.assign(r,{lt_months:36,lt:.2,idx:true});n.push('Sold before 23 July 2024: long-term after 36 months, 20% with indexation; short-term at slab.')}
  if(B>=20230401&&K>=20250401)n.push("From 1 April 2025 these funds are no longer 'specified' funds, so normal capital gains rules apply even though you bought after 1 April 2023.");
  return r}
 if(a==='hybrid_fund'){
  if(nw){Object.assign(r,{lt_months:24,lt:.125});n.push("More than 35% but less than 65% in Indian equity: never a 'specified' fund. Long-term after 24 months, 12.5% without indexation; short-term at slab rate.")}
  else{Object.assign(r,{lt_months:36,lt:.2,idx:true});n.push('Sold before 23 July 2024: long-term after 36 months, 20% with indexation; short-term at slab.')}
  return r}
 if(a==='sgb'){
  if(mode!=='exchange'){
   if(mode==='rbi_maturity_original'){Object.assign(r,{st:'exempt',lt:'exempt'});n.push('Redeemed with RBI at maturity by the original subscriber: the gain is exempt.');return r}
   if(K<20260401){Object.assign(r,{st:'exempt',lt:'exempt'});n.push('Any redemption with RBI before 1 April 2026 was exempt, whoever held the bond.');return r}
   n.push('From 1 April 2026 (Budget 2026) only original subscribers who hold to maturity are exempt. '+(mode==='rbi_maturity_secondary'?'Redeeming a bond you bought on the exchange':'Early redemption')+' is taxed like any listed security.')}
  r.lt_months=12;
  if(nw){r.lt=.125;n.push('Listed: long-term after 12 months, 12.5% without indexation; short-term at slab rate.')}
  else{Object.assign(r,{lt:.1,choice:true});n.push('Sold before 23 July 2024: long-term after 12 months, the lower of 10% without indexation and 20% with indexation; short-term at slab rate.')}
  n.push('The 2.5% yearly interest is taxed at your slab rate every year, whatever happens on redemption.');
  return r}
 if(a==='listed_bond'){Object.assign(r,{lt_months:12,lt:nw?.125:.1});n.push('Listed: long-term after 12 months, '+(nw?'12.5%':'10%')+' without indexation (bonds never get indexation); short-term at slab rate. Market-linked debentures are always slab.');return r}
 if(a==='unlisted_bond'){
  if(nw)n.push('Unlisted bonds and debentures sold on or after 23 July 2024 are taxed at slab rate however long you hold them (Section 50AA).');
  else{Object.assign(r,{lt_months:36,lt:.2});n.push('Sold before 23 July 2024: long-term after 36 months, 20% without indexation (not allowed on debentures); short-term at slab rate.')}
  return r}
 if(nw){Object.assign(r,{lt_months:24,lt:.125});n.push('Not listed in India: long-term after 24 months, 12.5% without indexation; short-term at slab rate.')}
 else{Object.assign(r,{lt_months:36,lt:.2,idx:true});n.push('Sold before 23 July 2024: long-term after 36 months, 20% with indexation; short-term at slab.')}
 if(a==='foreign_share')n.push('Report the shares in Schedule FA and file ITR-2 or ITR-3. Convert at the SBI TT buying rate.');
 return r}
function assetTax(a,b,s,o){
 o=o||{};const cost=o.cost,sale=o.sale,slabPct=o.slab??30,mode=o.sgb||'exchange';
 if(dkey(s)<dkey(b))return{err:'The sale date is before the purchase date.'};
 if(dkey(s)<20180401)return{err:'Sales before 1 April 2018 are not covered.'};
 const r=classify(a,b,s,mode),notes=r.notes.slice(),lm=r.lt_months,long=lm!=null&&dkey(s)>dkey(addM(b,lm));
 const out={held:mHeld(b,s),gain:sale-cost,cost_used:cost,exempt:0,taxable:0,tax:0,cess:0,long,lm,ltFrom:lm?nextDay(addM(b,lm)):null,rule:r,notes};
 let rate=long?r.lt:r.st;
 if(rate==='exempt'){out.type='Exempt';out.rate='exempt';return out}
 let cu=cost;
 if(long&&r.gf){if(o.fmv==null||o.fmv==='')notes.push('Bought on or before 31 January 2018: enter the value on 31 January 2018 to apply grandfathering; without it the actual cost is used.');else{cu=Math.max(cost,Math.min(+o.fmv,sale));notes.push('Grandfathering: cost taken as '+rsIN(cu)+', the higher of your actual cost and the lower of the 31 January 2018 value and the sale value.')}}
 let lab=rate==='slab'?'slab':(+(rate*100).toFixed(2))+'%',tg=sale-cu;
 if(long&&(r.idx||r.choice)){
  if(dkey(b)<20010401)return{err:'Indexation needs a purchase date on or after 1 April 2001.'};
  const ic=cost*CII[fyS(s)]/CII[fyS(b)],ig=sale-ic;
  if(r.idx){cu=ic;tg=ig;rate=.2;lab='20% with indexation';notes.push('Indexed cost: '+rsIN(ic)+' (CII '+CII[fyS(b)]+' to '+CII[fyS(s)]+').')}
  else if(Math.max(ig,0)*.2<Math.max(tg,0)*.1){cu=ic;tg=ig;rate=.2;lab='20% with indexation (lower)'}
  else lab='10% without indexation (lower)';
 }
 out.cost_used=cu;out.adj=tg;
 out.type=lm==null?'Slab rate, any holding period':long?'Long-term (LTCG)':'Short-term (STCG)';
 if(rate==='slab')lab='slab ('+slabPct+'%)';
 out.rate=lab;
 if(tg<=0){out.type=lm!=null?(long?'Long-term':'Short-term')+' loss':'Loss';notes.push('A long-term loss can be set off only against long-term gains; a short-term loss against any capital gain. Carry forward 8 years if you file on time.');return out}
 let tx=tg;
 if(long&&r.exemption){const left=o.ex==null||o.ex===''?r.exemption:Math.min(Math.max(+o.ex,0),r.exemption);out.exempt=Math.min(tx,left);tx-=out.exempt}
 const t=tx*(rate==='slab'?slabPct/100:rate);
 out.taxable=tx;out.tax=t;out.cess=t*1.04;
 if(!long&&lm&&dkey(s)>=20240723)notes.push('It becomes long-term if you sell on or after '+fmtD(out.ltFrom)+'.');
 return out}
/*END-ASSET-ENGINE*/
if(typeof module!=='undefined')module.exports={assetTax,classify,pd,AS,SGBM};
