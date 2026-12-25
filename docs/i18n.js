/* Languages for the tools page: English, Hindi, Tamil and Telugu.
   The calculators always write English. This file swaps what is on screen, using docs/lang/<code>.js, where the English
   sentence is the key. In a key {1} stands for a number or an amount in rupees and {a} for any text, which is looked up in turn.
   Text with no translation stays in English. Code that reads words back from the page must use ITR_I18N.en(element). */
(()=>{
const LANGS={en:'English',hi:'हिन्दी',ta:'தமிழ்',te:'తెలుగు'};
const DICT={},root=document.documentElement;
let lang='en',cache=new Map;

/* ---------- Looking up a sentence ---------- */
const NUM='-?(?:Rs )?-?\\d[\\d,]*(?:\\.\\d+)?%?',ANY='(?:(?!\\. [A-Z]).)+?';
const MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function add(code,words){
 const exact=new Map,patterns=[];
 for(const [en,out] of Object.entries(words)){
  if(!/\{\w\}/.test(en)){exact.set(en,out);continue}
  const names=[],bits=en.split(/\{(\w)\}/);let re='';
  bits.forEach((b,i)=>{if(i%2){names.push(b);re+='('+(/\d/.test(b)?NUM:ANY)+')'}else re+=b.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')});
  const fixed=bits.filter((_,i)=>i%2===0).sort((a,b)=>b.length-a.length);
  patterns.push({re:new RegExp('^'+re+'$'),names,out,hint:fixed[0],size:fixed.join('').length,loose:fixed.join('').replace(/<\/?b>|[^A-Za-z]/g,'').length<5});
 }
 patterns.sort((a,b)=>b.size-a.size);
 DICT[code]={exact,patterns};
}
const hasWords=s=>/[A-Za-z]{2}/.test(s.replace(/\bRs\b/g,''));
/* one sentence or label; null when there is no translation. `several` means s is more than one sentence. */
function lookup(s,several){
 const d=DICT[lang],hit=d.exact.get(s);if(hit!=null)return hit;
 for(const p of d.patterns){
  if(!s.includes(p.hint))continue;
  const m=s.match(p.re);if(!m)continue;
  /* "{a} and {b}" fits almost anything, so it counts only when both halves are known */
  if(p.loose&&p.names.some((k,i)=>/[a-z]/.test(k)&&hasWords(m[i+1])&&lookup(m[i+1])==null))continue;
  return p.out.replace(/\{(\w)\}/g,(_,k)=>{const v=m[p.names.indexOf(k)+1];return /\d/.test(k)?v:translate(v)});
 }
 if(several)return null;
 /* the same sentence without its full stop, as in lists */
 if(/[a-z)]$/.test(s)){const whole=d.exact.get(s+'.');if(whole!=null)return whole.replace(/[.।]$/,'')}
 const date=s.match(/^(\d{1,2}) ([A-Z][a-z]{2})t? (\d{4})$/),mon=date&&MONTHS.indexOf(date[2]);
 if(date&&mon>=0)return date[1]+' '+d.exact.get('months').split(' ')[mon]+' '+date[3];
 /* "Label: value", "Label Rs 100", and lists of known parts */
 let m=s.match(/^([^:]+): (.+?)(\.?)$/);
 if(m&&!m[1].includes('<')){const l=hasWords(m[1])?lookup(m[1]):m[1];if(l)return l+': '+translate(m[2])+(m[3]&&lang==='hi'?'।':m[3])}
 m=s.match(new RegExp('^(.+?) ('+NUM+')(\\.?)$'));
 if(m){const l=d.exact.get(m[1]);if(l)return l+' '+m[2]+m[3]}
 for(const sep of['; ',', '])if(s.includes(sep)){
  const parts=s.split(sep),out=parts.map(p=>hasWords(p)?lookup(p):p);
  if(out.every(x=>x!=null))return out.join(sep);
 }
 return null;
}
/* any text: the longest runs of sentences that have a translation */
function translate(text){
 if(lang==='en'||!DICT[lang]||!hasWords(text))return text;
 const lead=text.match(/^\s*/)[0],tail=text.match(/\s*$/)[0],s=text.trim().replace(/\s+/g,' ');
 let out=cache.get(s);
 if(out==null){
  const bits=s.replace(/([.?!](?:<\/b>)?) (?=[A-Z0-9"<])/g,'$1\n').replace(/incl\.\n/g,'incl. ').split('\n'),done=[];
  out=lookup(s,bits.length>1);
  if(out==null){
   for(let i=0;i<bits.length;){
    let j=bits.length,hit=null;
    for(;j>i;j--){const part=bits.slice(i,j).join(' ');hit=hasWords(part)?lookup(part,j-i>1):null;if(hit!=null)break}
    if(hit==null){if(hasWords(bits[i]))api.missing.add(bits[i]);hit=bits[i];j=i+1}
    done.push(hit);i=j}
   out=done.join(' ')}
  if(cache.size>4000)cache.clear();
  cache.set(s,out)}
 return out===s?text:lead+out+tail;
}

/* ---------- Putting it on the page ---------- */
const SKIP='script,style,textarea,pre,code,.lang,#team>section',ATTRS=['aria-label','aria-valuetext','placeholder','data-l'];
const seen=new WeakMap;/* text node -> {src,out} or, for text mixed with bold words, {src,out,run} */
const attrs=new WeakMap;
const isText=n=>n.nodeType===3,isBold=n=>n.nodeType===1&&n.tagName==='B'&&[...n.childNodes].every(isText);
const fresh=n=>{const r=seen.get(n);return r&&(n.nodeType!==3||n.data===r.out)?r:null};
function doText(n){
 if(fresh(n))return;seen.delete(n);
 const src=n.data,out=translate(src);
 if(out!==src){n.data=out;seen.set(n,{src,out})}
}
/* A sentence with bold words is translated whole, because the word order changes */
function doRun(nodes){
 if(nodes.some(fresh))return;
 const text=nodes.map(n=>isBold(n)?'<b>'+n.textContent+'</b>':n.data).join(''),out=translate(text);
 if(out===text)return;
 const made=out.split(/(<b>.*?<\/b>)/).filter(Boolean).map(p=>{const m=p.match(/^<b>(.*)<\/b>$/);if(!m)return document.createTextNode(p);const b=document.createElement('b');b.textContent=m[1];return b});
 const run={orig:nodes,made},plain=nodes.map(n=>n.textContent).join('');
 nodes[0].before(...made);nodes.forEach(n=>n.remove());
 made.forEach((n,i)=>seen.set(n,{src:i?'':plain,out:n.data,run}));
}
function doAttrs(e){
 for(const a of ATTRS){
  const v=e.getAttribute(a);if(!v)continue;
  const r=attrs.get(e)||{};if(r[a]&&r[a].out===v)continue;
  const out=translate(v);if(out!==v){r[a]={src:v,out};attrs.set(e,r);e.setAttribute(a,out)}
 }
}
function apply(e){
 if(e.nodeType!==1||e.closest(SKIP))return;
 doAttrs(e);
 let run=[];
 const flush=()=>{if(run.length>1&&run.some(isBold)&&run.some(n=>isText(n)&&n.data.trim()))doRun(run);else run.forEach(n=>isText(n)?doText(n):fresh(n)||apply(n));run=[]};
 for(const n of[...e.childNodes]){if(isText(n)||isBold(n))run.push(n);else{flush();if(n.nodeType===1)apply(n)}}
 flush();
}
function restore(e){
 for(const n of[...e.childNodes]){
  const r=fresh(n);
  if(r&&r.run){if(r.run.made[0]===n){n.before(...r.run.orig);r.run.made.forEach(x=>x.remove())}}
  else if(r)n.data=r.src;
  else if(n.nodeType===1)restore(n);
  seen.delete(n);
 }
 const a=attrs.get(e);if(a){for(const k in a)if(e.getAttribute(k)===a[k].out)e.setAttribute(k,a[k].src);attrs.delete(e)}
}
/* The English behind an element, whatever language it shows */
function en(n){
 const r=fresh(n);if(r)return r.src;
 if(n.nodeType===3)return n.data;
 if(n.nodeType!==1)return'';
 if(n.tagName==='BR')return'\n';
 return[...n.childNodes].map(c=>en(c)+(/^(P|DIV|LI|H3)$/.test(c.tagName)?' ':'')).join('');
}
const watcher=new MutationObserver(list=>{
 if(lang==='en')return;
 for(const t of new Set(list.map(r=>r.type==='characterData'?r.target.parentNode:r.target)))if(t&&t.isConnected)apply(t);
 watcher.takeRecords();
});
watcher.observe(document.body,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:ATTRS});

/* ---------- Questions typed in Hindi, Tamil or Telugu ----------
   Turns the words the question box knows into English; the box then reads them as usual. */
const ASK=[
 [/(^|[^\d,.])(\d{1,3}(?:\.\d+)?)\s*(?:महीने|महीनों|महीना|माह|மாதங்கள்|மாதங்களுக்கு|மாதங்களில்|మాసాలు|నెలల|నెలలు)/g,'$1$2 months '],
 [/(\d+(?:\.\d+)?)\s*(?:साल|वर्ष|सालों|ஆண்டுகள்|ஆண்டுகளுக்கு|ஆண்டு|வருடங்கள்|வருடங்களுக்கு|வருடம்|సంవత్సరాల|సంవత్సరాలు|సంవత్సరం|ఏళ్ల|ఏళ్లు|ఏళ్ళు)/g,'$1 years '],
 [/ITR फॉर्म|ITR फ़ॉर्म|ITR படிவம்|ITR ఫారం/gi,' itr form '],
 [/करोड़|करोड|கோடி|కోట్లు|కోట్ల|కోటి/g,' crore '],[/लाख|லட்சம்|லட்ச|இலட்சம்|లక్షలు|లక్షల|లక్ష/g,' lakh '],[/हज़ार|हजार|ஆயிரம்|వేలు|వేల/g,' thousand '],
 [/हर महीने|प्रति माह|महीने|महीना|मासिक|மாதம் தோறும்|மாதந்தோறும்|மாதத்திற்கு|மாதாந்திர|மாதம்|ప్రతి నెల|నెలకు|నెలవారీ|నెల/g,' per month '],
 [/होम लोन|गृह ऋण|வீட்டுக் கடன்|வீட்டுக்கடன்|ஹோம் லோன்|గృహ రుణ|గృహ రుణం|హోమ్ లోన్/g,' home loan '],
 [/स्वास्थ्य बीमा|हेल्थ इंश्योरेंस|மருத்துவக் காப்பீடு|சுகாதாரக் காப்பீடு|ఆరోగ్య బీమా|హెల్త్ ఇన్సూరెన్స్/g,' health insurance '],
 [/म्यूचुअल फंड|மியூச்சுவல் ஃபண்ட்|మ్యూచువల్ ఫండ్/g,' mutual fund '],[/डेट फंड|டெப்ட் ஃபண்ட்|డెట్ ఫండ్/g,' debt fund '],
 [/सैलरी|वेतन|तनख्वाह|कमाता|कमाती|कमाई|आय|சம்பளம்|சம்பாதிக்கிறேன்|வருமானம்|జీతం|సంపాదిస్తున్నాను|సంపాదిస్తాను|ఆదాయం/g,' salary '],
 [/बेचे|बेचा|बेची|விற்றேன்|விற்ற|అమ్మాను|అమ్మిన/g,' sold '],[/(\d{4})\s*(?:में खरीद\S*|இல் வாங்கிய\S*|ல் வாங்கிய\S*|లో కొన్న\S*|లో కొనుగోలు\S*)/g,' bought in $1 '],
 [/मुनाफ़ा|मुनाफा|फ़ायदा|फायदा|लाभ|லாபம்|ஆதாயம்|లాభం/g,' gain '],[/नुकसान|घाटा|நஷ்டம்|இழப்பு|నష్టం/g,' loss '],
 [/फ्रीलांस\S*|ஃப்ரீலான்ஸ்\S*|ఫ్రీలాన్స్\S*/g,' freelance '],[/व्यवसाय|बिज़नेस|तொழில்|வணிகம்|வியாபாரம்|వ్యాపారం/g,' business '],
 [/शेयर|பங்குகள்|பங்கு|షేర్లు|షేర్ల|షేరు/g,' shares '],[/इंट्राडे|இன்ட்ராடே|ఇంట్రాడే/g,' intraday '],[/डिविडेंड|லாபாंश|டிவிடெண்ட்|డివిడెండ్/g,' dividend '],
 [/नोटिस|நோட்டீஸ்|నోటీసు/g,' notice '],[/धारा|பிரிவு|సెక్షన్/g,' section '],
 [/(?:अंतिम |आख़िरी |आखिरी )?(?:तारीख|तिथि|डेडलाइन)|கடைசி தேதி|காலக்கெடு|గడువు/g,' deadline '],
 [/कर व्यवस्था|व्यवस्था|रिजीम|வரி முறை|முறை|పన్ను విధానం|విధానం/g,' regime '],[/फॉर्म|फ़ॉर्म|படிவம்|ఫారం/g,' form '],
 [/बचा\S*|बचत|சேமிக்க\S*|మిగుల్చు\S*|ఆదా/g,' save '],[/टैक्स|(^|[^\u0900-\u097F])कर(?![\u0900-\u097F]|\s*(?:सक|रहा|रही|रहे|दि|दू|ना))|வரி|పన్ను/g,'$1 tax '],[/रिफंड|ரீஃபண்ட்|రీఫండ్/g,' refund '],[/प्रतिशत|சதவீதம்|శాతం/g,'% ']];
const toEnglish=q=>/[\u0900-\u097F\u0B80-\u0C7F]/.test(q)?ASK.reduce((s,[re,to])=>s.replace(re,to),q.normalize('NFC')).replace(/\s+/g,' ').trim():q;

/* ---------- Choosing a language ---------- */
const src=(document.currentScript||{}).src||'',version=(src.match(/\?.*$/)||[''])[0];
const load=code=>DICT[code]||code==='en'?Promise.resolve():new Promise((ok,no)=>{const s=document.createElement('script');s.src='lang/'+code+'.js'+version;s.onload=ok;s.onerror=()=>{s.remove();no()};document.head.append(s)});
const box=document.createElement('div');box.className='lang';box.setAttribute('role','group');box.setAttribute('aria-label','Language');
const buttons={};
for(const code in LANGS){const b=buttons[code]=document.createElement('button');b.type='button';b.lang=code;b.textContent=LANGS[code];b.addEventListener('click',()=>choose(code));box.append(b)}
const say=document.createElement('p');say.className='small';say.setAttribute('role','status');say.hidden=true;
document.querySelector('.side .logo').after(box,say);
const title=document.title;let wanted='en';
function show(code){
 if(lang!=='en'){restore(document.body);document.title=title}
 lang=code;cache=new Map;root.lang=code;
 if(code!=='en'){apply(document.body);document.title=translate(title)}
 watcher.takeRecords();
 for(const c in buttons)buttons[c].setAttribute('aria-pressed',c===code);
}
async function choose(code){
 wanted=code;say.hidden=true;
 try{await load(code)}catch{if(wanted===code){say.textContent='Could not load '+LANGS[code]+'. Check your connection and try again.';say.hidden=false}return}
 if(wanted!==code)return;
 show(code);
 try{localStorage.setItem('itr-lang',code)}catch{}
 /* keep the language in the address, so a copied link opens the same way */
 try{const u=new URL(location.href);code==='en'?u.searchParams.delete('lang'):u.searchParams.set('lang',code);history.replaceState(null,'',u)}catch{}
}
const api=window.ITR_I18N={add,en,t:translate,toEnglish,choose,missing:new Set,get lang(){return lang}};
/* an option without a value uses its text as the value, so fix the value before the text changes */
for(const o of document.querySelectorAll('option:not([value])'))o.setAttribute('value',o.value);
show('en');
let first=new URLSearchParams(location.search).get('lang');
if(!LANGS[first]){try{first=localStorage.getItem('itr-lang')}catch{first=null}}
if(LANGS[first]&&first!=='en')choose(first);
})();
