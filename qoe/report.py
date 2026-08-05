"""
The deliverable. Everything else in this repo produces evidence; this renders it.

Two things are normally separate and are joined here. A retention cockpit shows what the
numbers are — bridge, cohorts, concentration, trend. A diligence file shows where a number
came from — the clause, the judgement, the sign-off. Neither answers the other's question,
and in diligence you are always asked both.

So every movement in every period drills to the contract behind it, and every contract
carries the full chain: source text, what agent 1 read, what agent 2 concluded, why the
gate escalated it, and who signed.

    Executive        period bridge exhibit + waterfall + register + provenance
    Retention        drivers, ladder, trend, cohorts, concentration
    Adjustments      QoE what-ifs — reported ARR becomes adjusted ARR, live
    Reconciliations  three controls a reader can check without trusting the model
    Review queue     the gate, worked live

The fact table is embedded and every aggregate is computed in the browser, so period and
filter changes are instant and the file stays a single self-contained artifact: no server,
no network, no build step.
"""
from __future__ import annotations
import html, json, os
from dataclasses import asdict

from . import tools, history

_CSS = """
:root{--ink:#16233B;--ink2:#22314E;--paper:#F7F5F0;--card:#FFF;--line:#E3DFD6;--mut:#6B7280;
--loss:#B5483A;--gain:#2E7D6B;--tot:#33415C;--amber:#D9A441;--amber-d:#B8860B;
--mono:ui-monospace,'SF Mono','Cascadia Mono','Segoe UI Mono',Menlo,monospace;
--sans:'Segoe UI',system-ui,-apple-system,'Helvetica Neue',Arial,sans-serif}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--paper);color:var(--ink);font-family:var(--sans);font-size:14px}
header{background:var(--ink);color:#EDE9DF;padding:14px 22px 0;display:flex;align-items:baseline;gap:18px;flex-wrap:wrap}
header h1{font-size:19px;font-weight:600;letter-spacing:.4px}
header .sub{color:#B9C2D4;font-size:12.5px}
header .tag{margin-left:auto;font-family:var(--mono);font-size:11px;color:var(--amber);
border:1px solid var(--amber-d);padding:3px 9px;border-radius:3px}
nav{background:var(--ink);padding:12px 22px 0;display:flex;gap:3px;flex-wrap:wrap}
nav button{background:transparent;border:0;border-bottom:3px solid transparent;color:#B9C2D4;
padding:9px 15px;font-size:13px;cursor:pointer;font-family:var(--sans);border-radius:4px 4px 0 0}
nav button:hover{color:#EDE9DF;background:#1B2A47}
nav button.on{color:var(--amber);border-bottom-color:var(--amber);font-weight:600;background:var(--paper)}
nav button.on:hover{background:var(--paper)}
.ctl{background:#EFEBE2;border-bottom:1px solid var(--line);padding:9px 22px;display:flex;
gap:16px;align-items:center;flex-wrap:wrap;font-size:12px}
.ctl label{color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:.7px}
.seg{display:flex;border:1px solid #C9C4B8;border-radius:4px;overflow:hidden}
.seg button{background:#fff;border:0;padding:5px 13px;font-size:12px;cursor:pointer;font-family:var(--sans);color:var(--ink)}
.seg button.on{background:var(--amber);color:#1E1607;font-weight:600}
select{font-family:var(--sans);font-size:12px;padding:5px 8px;border:1px solid #C9C4B8;border-radius:4px;background:#fff}
main{padding:18px 22px;display:flex;flex-direction:column;gap:14px;max-width:1420px}
.pane{display:none;flex-direction:column;gap:14px}.pane.on{display:flex}
.persist{border-top:2px solid var(--line);padding-top:14px;margin-top:2px}
.dsnote{font-size:11.5px;padding:3px 10px;border-radius:3px;border:1px solid;line-height:1.4}
.dsnote.fx{color:var(--loss);border-color:#E0AFA7;background:#FBF1EF}
.dsnote.ev{color:var(--gain);border-color:#A8CFC5;background:#F0F8F6}
svg g.cbar{cursor:pointer}svg g.cbar:hover rect:first-child{fill:#F5F1E8}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:12px 15px}
.tile.hero{border:1.5px solid var(--gain);background:#F4FAF8}
.tile.warn{border:1.5px solid var(--amber-d);background:#FDF9F0}
.tile .lbl{font-size:11px;letter-spacing:1.1px;text-transform:uppercase;color:var(--mut)}
.tile .val{font-family:var(--mono);font-size:24px;font-weight:600;margin:3px 0 1px}
.tile .basis{font-size:10px;color:#9AA2AE;margin-top:5px;border-top:1px dashed var(--line);padding-top:4px}
.card{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:13px 15px}
.card h2{font-size:13px;font-weight:600;margin-bottom:9px;display:flex;justify-content:space-between;
align-items:baseline;gap:10px;flex-wrap:wrap}
.card h2 span{font-size:10.5px;color:var(--mut);font-weight:400;font-family:var(--mono)}
.row2{display:grid;grid-template-columns:1.35fr 1fr;gap:12px}
.row2e{display:grid;grid-template-columns:1fr 1fr;gap:12px}
svg text{font-family:var(--mono)}
svg .bar{cursor:pointer}svg .bar:hover{opacity:.78}
.xscroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:11.5px}
th{font-size:10px;text-transform:uppercase;letter-spacing:.6px;color:var(--mut);text-align:right;
padding:5px 7px;border-bottom:1px solid var(--line)}
th:first-child,td:first-child{text-align:left;font-family:var(--sans)}
td{padding:5px 7px;text-align:right;font-family:var(--mono);border-bottom:1px solid #F0EDE5}
tr.tot td{font-weight:700;border-top:1.5px solid var(--ink);background:#FAF8F3}
tr.sec td{font-weight:700;font-size:10px;letter-spacing:.6px;text-transform:uppercase;
background:#F1EEE6;border-bottom:1.5px solid var(--ink);padding-top:8px}
tbody tr.pick{cursor:pointer}tbody tr.pick:hover{background:#FCF6E8}
tbody tr.on{background:#FCF6E8;box-shadow:inset 3px 0 0 var(--amber)}
tr.sub td{font-size:10.5px;color:#6B7280;background:#FCFBF8}tr.sub td:first-child{padding-left:22px}
/* period bridge exhibit */
.bx{width:max-content;min-width:100%}
.bx th{background:var(--tot);color:#fff;cursor:pointer;user-select:none;white-space:nowrap}
.bx th.sel{background:var(--amber);color:#1E1607}
.bx th:first-child{cursor:default;position:sticky;left:0;z-index:2}
.bx td:first-child,.bx tr.sec td:first-child{position:sticky;left:0;background:var(--card);
min-width:210px;border-right:1px solid var(--line);z-index:1}
.bx tr.sec td:first-child{background:#F1EEE6}
.bx tr.tot td:first-child{background:#FAF8F3}
.bx td{white-space:nowrap}.bx td.selc{background:#FCF6E8}
.neg{color:var(--loss)}.pos{color:var(--gain)}
.pill{display:inline-block;font-family:var(--mono);font-size:9.5px;padding:1.5px 6px;border-radius:9px;border:1px solid;white-space:nowrap}
.p-auto{color:var(--gain);border-color:#A8CFC5;background:#F0F8F6}
.p-hum{color:var(--amber-d);border-color:#E0C489;background:#FDF7EA}
.p-fix{color:var(--loss);border-color:#E0AFA7;background:#FBF1EF}
.flags{display:flex;flex-wrap:wrap;gap:4px;margin-top:5px}
.ok{color:var(--gain);font-weight:700}.bad{color:var(--loss);font-weight:700}
.prov{display:grid;grid-template-columns:1fr 1fr;gap:11px}
.stage{border:1px solid var(--line);border-radius:5px;padding:10px 12px;background:#FCFBF8}
.stage.s1{border-left:3px solid #7B95C4}.stage.s2{border-left:3px solid var(--amber)}
.stage.s3{border-left:3px solid var(--gain)}.stage.s0{border-left:3px solid var(--mut)}
.stage h4{font-size:10.5px;letter-spacing:1.1px;text-transform:uppercase;color:var(--mut);margin-bottom:7px}
.kv{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;font-size:11.5px}
.kv dt{color:var(--mut)}.kv dd{font-family:var(--mono)}
pre{font-family:var(--mono);font-size:11px;line-height:1.55;white-space:pre-wrap;color:#374151;
background:#fff;border:1px solid var(--line);border-radius:4px;padding:9px;max-height:220px;overflow:auto}
.rat{font-size:11.5px;line-height:1.5;color:#374151;font-style:italic;margin-top:6px;border-left:2px solid var(--line);padding-left:8px}
.adj{display:flex;gap:11px;align-items:flex-start;padding:10px 0;border-bottom:1px solid #F0EDE5}
.adj:last-child{border-bottom:0}
.adj input{margin-top:3px;width:16px;height:16px;accent-color:var(--amber);cursor:pointer;flex:none}
.adj .body{flex:1}.adj .t{font-size:12.5px;font-weight:600}
.adj .d{font-size:11px;color:var(--mut);line-height:1.5;margin-top:2px}
.adj .cite{font-size:10px;color:#9AA2AE;font-family:var(--mono);margin-top:3px}
.adj .amt{font-family:var(--mono);font-size:12.5px;white-space:nowrap;text-align:right;min-width:96px}
.q-item{border:1px solid var(--line);border-radius:5px;padding:11px 13px;margin-bottom:9px;background:#FCFBF8}
.q-item.done{background:#F4FAF8;border-color:#A8CFC5}.q-item.over{background:#FBF1EF;border-color:#E0AFA7}
.q-head{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:baseline}
.q-act{display:flex;gap:6px;margin-top:8px;align-items:center;flex-wrap:wrap}
.q-act button{border:1px solid var(--line);background:#fff;border-radius:4px;padding:5px 11px;font-size:11.5px;cursor:pointer;font-family:var(--sans)}
.q-act button:hover{background:#FCF6E8;border-color:var(--amber)}
.q-act button.acc:hover{background:#F0F8F6;border-color:var(--gain)}
.ledger{font-size:12.5px;line-height:1.7}
.ledger .q{color:var(--ink)}.ledger .q::before{content:'>> ';color:var(--loss);font-family:var(--mono);font-weight:700}
.ledger .a{color:#4B5563;padding-left:20px}.ledger .a::before{content:'<< ';color:var(--gain);font-family:var(--mono);font-weight:700}
.hint{font-size:11px;color:var(--mut);margin-top:7px;line-height:1.55}
footer{padding:10px 22px 26px;font-size:11px;color:var(--mut);line-height:1.6}
@media(max-width:1000px){.kpis{grid-template-columns:1fr 1fr}.row2,.row2e{grid-template-columns:1fr}.prov{grid-template-columns:1fr}}
"""

_JS = r"""
'use strict';
const RAW=window.__QOE__;
// Both datasets live in one file. They answer different questions and a reviewer needs
// both: the generated set carries enough volume for the exhibits to mean anything, and the
// golden set is the only one whose labels were reasoned independently of the contract text,
// so it is the only one that can grade the model. Switching is instant because nothing is
// fetched — the cost is a larger file, which is the right trade for a single artifact.
let D, M, CUR, PRI, byId={};
function setDataset(k){
  RAW.active=k; D=RAW.datasets[k];
  M=D.n_months; CUR=D.current_m; PRI=D.prior_m;
  byId={}; D.contracts.forEach(c=>byId[c.contract_id]=c);
  // Reset every selection: contract ids, products and periods do not survive the switch.
  S.sel=-1; S.selM=null; S.prod=''; selBucket=null; selContract=null;
  const sel=document.getElementById('fProd');
  const prods=[...new Set(D.contracts.flatMap(c=>(c.lines||[]).map(l=>l.product)))].sort();
  sel.innerHTML='<option value="">All products</option>'+prods.map(p=>`<option>${p}</option>`).join('');
  document.getElementById('dsNote').textContent=D.note;
  document.getElementById('dsNote').className='dsnote '+(D.is_evidence?'ev':'fx');
}
/* Each level can only report the events it is capable of observing.
   Customer level compares account TOTALS, so "lost product" and "cross-sell" are not
   small numbers there — they are unobservable, and the movement is only ever a net
   expansion or contraction of unknown cause. Showing those rows as zero would claim a
   measurement of nil where none was taken, which is the same error as a bridge row that
   can never populate. So the driver SET changes with the level, and the two surviving
   movement rows are renamed to match what they actually mean at that grain. */
const DG={
 customer:['Lost Customer','Lost Customer (Temporary)','Contraction','Expansion',
           'New Customer (Reclaimed)','New Customer'],
 product :['Lost Customer','Lost Customer (Temporary)','Lost Product','Product Downsell',
           'Product Upsell','New Product (Cross-Sell)','New Customer (Reclaimed)','New Customer']};
const DRVS=g=>DG[g||S.grain];
const DOWN=g=>(g||S.grain)==='customer'?'Contraction':'Product Downsell';
const UP  =g=>(g||S.grain)==='customer'?'Expansion':'Product Upsell';
const TSD=DG.product;
const S={period:'Q',prod:'',sel:-1,grain:'product',tw:3,measure:'ARR'};
let selBucket=null, selContract=null;
const adjOn=new Set(), decisions={};
const mScale=()=>S.measure==='ARR'?1:1/12;

/* ---- evaluation: the model's report card, per dataset ---- */
function renderEval(){
  const e=D.eval, pr=v=>v==null?'n/a':pct(v);
  const warn=D.is_evidence?'':
    `<tr><td colspan="2" class="bad" style="text-align:left;font-size:11px;line-height:1.5">
      These scores are NOT evidence. This dataset's labels and its contract text come from the
      same rules, so the model is graded against the logic that wrote the sentence it read.
      Switch to the golden set for any measured claim.</td></tr>`;
  document.getElementById('evalT').innerHTML=
   `<thead><tr><th>Metric</th><th>Value</th></tr></thead><tbody>${warn}
    <tr class="sec"><td>Reading — agent 1</td><td></td></tr>
    <tr><td>Extraction accuracy</td><td>${pr(e.extraction_accuracy)}</td></tr>
    <tr><td>Reading errors</td><td>${e.reading_errors}</td></tr>
    <tr class="sec"><td>Reasoning — agent 2</td><td></td></tr>
    <tr><td>Reasoning errors</td><td>${e.reasoning_errors}</td></tr>
    <tr><td>Accuracy on auto-approved</td><td>${pr(e.model_auto_accuracy)}</td></tr>
    <tr class="sec"><td>The gate</td><td></td></tr>
    <tr><td>Auto-approved share</td><td>${pr(e.auto_approved_share)}</td></tr>
    <tr><td>Recall on model errors <span style="color:#9AA2AE">only counts wrong labels</span></td>
        <td>${pr(e.gate_recall_on_model_errors)}</td></tr>
    <tr class="tot"><td>Recall vs expert judgement <span style="color:#9AA2AE">the honest one</span></td>
        <td class="${e.gate_recall_vs_expert!=null&&e.gate_recall_vs_expert<0.95?'bad':'ok'}">
        ${pr(e.gate_recall_vs_expert)}</td></tr>`
   +((e.review_misses||[]).length
     ?`<tr><td class="bad">Review misses <span style="color:#9AA2AE">auto-approved, expert wanted review</span></td>
        <td class="bad">${e.review_misses.join(', ')}</td></tr>
       <tr><td class="bad">False-clear rate</td><td class="bad">${pr(e.false_clear_rate)}</td></tr>`
     :`<tr><td>Review misses</td><td class="ok">none</td></tr>`)
   +`<tr class="tot"><td>Auto errors escaped <span style="color:#9AA2AE">reached the financials unreviewed</span></td>
        <td class="${e.auto_errors_escaped?'bad':'ok'}">${e.auto_errors_escaped}</td></tr></tbody>`;
  document.getElementById('evalSub').textContent=D.label;
}

const money=v=>(v<0?'-':'')+'$'+Math.round(Math.abs(v)).toLocaleString();
const fmtK=v=>{const a=Math.abs(v);const s=v<0?'-':'';
  return a>=1e6?s+'$'+(a/1e6).toFixed(2)+'M':a>=1e3?s+'$'+Math.round(a/1e3)+'K':s+'$'+Math.round(a)};
const pct=v=>v==null?'n/a':(v*100).toFixed(1)+'%';
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

/* ============ adjustments: scale a contract's facts by the surviving fraction ============ */
const RULES={
  side_letter:c=>c.read_side_letter?0.10:0,
  usage:c=>c.final_treatment==='usage_variable'?1:0,
  conversion:c=>c.final_bucket==='conversion'?1:0,
  hybrid_licence:c=>c.final_treatment==='license_plus_ratable_support'?0.40:0,
  low_conf:c=>c.read_confidence<0.90?1:0
};
// byId is rebuilt by setDataset() — contract ids do not survive a dataset switch.
function keepFrac(cid){const c=byId[cid]; if(!c)return 1;
  let cut=0; adjOn.forEach(k=>{cut+=RULES[k](c)}); return Math.max(0,1-cut);}
function facts(){
  const s=mScale();
  return D.facts.filter(f=>!S.prod||f.product===S.prod)
    .map(f=>{const k=keepFrac(f.contract_id)*s; return k===1?f:{...f,acv:f.acv*k}})
    .filter(f=>f.acv>0);
}

/* ============ engine: mirrors qoe/tools.py ============ */
function series(F){const pl={},nm={};
  for(const f of F){(pl[f.contract_id]=pl[f.contract_id]||{});
    (pl[f.contract_id][f.product]=pl[f.contract_id][f.product]||new Array(M).fill(0))[f.m]+=f.acv;
    nm[f.contract_id]=f.customer;}
  const tot={};for(const c in pl){tot[c]=new Array(M).fill(0);
    for(const p in pl[c])for(let m=0;m<M;m++)tot[c][m]+=pl[c][p][m];}
  return {pl,tot,nm};}
const ends=()=>S.period==='M'?[...Array(M).keys()]:[...Array(M).keys()].filter(m=>(m+1)%3===0);
function walk(F,grain){
  grain=grain||S.grain;
  const KEYS=DRVS(grain), dn=DOWN(grain), up=UP(grain);
  const {pl,tot}=series(F), E=ends(), rows=[];
  for(let k=1;k<E.length;k++){
    const a=E[k-1],b=E[k], d={},cn={};KEYS.forEach(x=>{d[x]=0;cn[x]=new Set()});
    for(const c in tot){const prev=tot[c][a],cur=tot[c][b];
      if(!prev&&!cur)continue;
      if(prev>0&&cur===0){
        let back=false;for(let j=b+1;j<Math.min(b+1+S.tw,M);j++)if(tot[c][j]>0){back=true;break}
        const key=back?'Lost Customer (Temporary)':'Lost Customer';
        for(const p in pl[c])if(pl[c][p][a]>0){d[key]-=pl[c][p][a];cn[key].add(c);}
      }else if(prev===0&&cur>0){
        let before=false;for(let j=0;j<=a;j++)if(tot[c][j]>0){before=true;break}
        const key=before?'New Customer (Reclaimed)':'New Customer';
        for(const p in pl[c])if(pl[c][p][b]>0){d[key]+=pl[c][p][b];cn[key].add(c);}
      }else if(grain==='customer'){
        // Only the account's NET movement is observable — a dropped product and a
        // cross-sell inside the same account cancel, and neither event is recoverable.
        if(cur>prev){d[up]+=cur-prev;cn[up].add(c);}
        else if(cur<prev){d[dn]+=cur-prev;cn[dn].add(c);}
      }else{
        for(const p in pl[c]){const x=pl[c][p][a],y=pl[c][p][b];
          if(x>0&&y===0){d['Lost Product']-=x;cn['Lost Product'].add(c);}
          else if(x===0&&y>0){d['New Product (Cross-Sell)']+=y;cn['New Product (Cross-Sell)'].add(c);}
          else if(y>x){d[up]+=y-x;cn[up].add(c);}
          else if(y<x){d[dn]+=y-x;cn[dn].add(c);}}}}
    let beg=0,end=0,bc=0,ec=0;
    for(const c in tot){beg+=tot[c][a];end+=tot[c][b];if(tot[c][a]>0)bc++;if(tot[c][b]>0)ec++;}
    const cnt={};KEYS.forEach(x=>cnt[x]=cn[x].size);
    rows.push({m:b,label:D.months[b],beg,end,begC:bc,endC:ec,d,cnt,keys:KEYS});}
  return rows;}

/* ---- trailing-twelve-month retention: the figure people actually quote ---- */
function ttm(F,endM,excl){
  const {tot}=series(F); const e=endM==null?CUR:endM, s=e-12;
  if(s<0)return null;
  let base=0,kept=0;
  for(const c in tot){ if(excl&&excl.has(c))continue; if(tot[c][s]<=0)continue;
    base+=tot[c][s]; kept+=tot[c][e]; }
  return base?{base,kept,net:kept/base}:null;}

function concentration(F,n){
  const t={},nm={};for(const f of F)if(f.m===CUR){t[f.contract_id]=(t[f.contract_id]||0)+f.acv;nm[f.contract_id]=f.customer;}
  const total=Object.values(t).reduce((a,v)=>a+v,0);
  const rank=Object.entries(t).sort((a,b)=>b[1]-a[1]).slice(0,n||3);
  const all=ttm(F); if(!all)return{all:null,rows:[]};
  return {all:all.net,rows:rank.map(([c,v])=>{
    const ex=ttm(F,null,new Set([c]));
    return {id:c,name:nm[c],share:v/total,net:ex?ex.net:null,swing:ex?ex.net-all.net:null};})};}

function summary(row,ppy){
  const d=row.d,base=row.beg,bc=row.begC,lad=ladder(d,base);
  const lost=row.cnt['Lost Customer']||0, temp=row.cnt['Lost Customer (Temporary)']||0;
  const gains=d['New Customer']+d['New Customer (Reclaimed)']+d['Product Upsell']+d['New Product (Cross-Sell)'];
  const losses=Math.abs(d['Lost Customer']+d['Lost Customer (Temporary)']+d['Lost Product']+d['Product Downsell']);
  const ann=v=>v==null||v<=0?null:Math.pow(v,ppy);
  return {gross:lad[1].value, netx:lad[2].value, net:lad[3].value,
    logo:bc?1-lost/bc:null, logoTemp:bc?1-(lost+temp)/bc:null,
    churn:1-lad[1].value, quick:losses?gains/losses:null,
    grossAnn:ann(lad[1].value), netAnn:ann(lad[3].value), logoAnn:ann(bc?1-lost/bc:null)};}
function ladder(d,base,grain){if(!base)return[];let r=1;
  const g=grain||S.grain, v=k=>d[k]||0;
  // The rungs are the same four measures at both levels, but at customer level two of
  // them are built from an unobservable-free subset: there is no lost product to add to
  // gross, and no cross-sell to add at the top. The rung still computes; it just cannot
  // see the events that would move it, which is exactly what the grain comparison shows.
  const rows = g==='customer'
   ? [['Lost-customer retention',(v('Lost Customer')+v('Lost Customer (Temporary)'))/base,'customers who left entirely'],
      ['Gross retention',v('Contraction')/base,'adds net spend reductions — product losses are invisible here'],
      ['Net retention, excl. cross-sell',v('Expansion')/base,'adds net spend increases'],
      ['Net retention, incl. cross-sell',v('New Customer (Reclaimed)')/base,'adds returning customers — cross-sell is invisible here']]
   : [['Lost-customer retention',(v('Lost Customer')+v('Lost Customer (Temporary)'))/base,'customers who left entirely'],
      ['Gross retention',(v('Lost Product')+v('Product Downsell'))/base,'adds products dropped and prices cut'],
      ['Net retention, excl. cross-sell',v('Product Upsell')/base,'adds more spend on products they had'],
      ['Net retention, incl. cross-sell',(v('New Product (Cross-Sell)')+v('New Customer (Reclaimed)'))/base,'adds first-time products and returns']];
  return rows.map(([l,dl,n])=>{r+=dl;return{label:l,delta:dl,value:r,note:n}});}

/* ============ period bridge exhibit ============ */
function drawWalkTable(rows){
  const show=rows.slice(-(S.period==='M'?24:12));
  if(S.sel<0||S.sel>=show.length)S.sel=show.length-1;
  const si=S.sel;
  const cell=(t,cls,i)=>`<td class="${cls||''}${i===si?' selc':''}">${t}</td>`;
  const row=(name,fn,rc)=>`<tr${rc?` class="${rc}"`:''}><td>${name}</td>`+
    show.map((r,i)=>{const v=fn(r);return cell(v.t,v.c,i)}).join('')+'</tr>';
  const sec=n=>`<tr class="sec"><td>${n}</td>${show.map(()=>'<td></td>').join('')}</tr>`;
  let h=`<tr><th>Run rate, beginning of period</th>`+
    show.map((r,i)=>`<th data-i="${i}" class="${i===si?'sel':''}">${r.label}</th>`).join('')+'</tr>';
  h+=row('Run rate, beginning of period',r=>({t:fmtK(r.beg)}),'tot');
  DRVS().forEach(k=>h+=row(k,r=>({t:fmtK(r.d[k]),c:r.d[k]<0?'neg':(r.d[k]>0?'pos':'')})));
  h+=row('Run rate, end of period',r=>({t:fmtK(r.end)}),'tot');
  h+=sec('Growth &amp; attrition rates');
  DRVS().forEach(k=>h+=row(k,r=>{const v=r.d[k]/(r.beg||1);return{t:pct(v),c:v<0?'neg':(v>0?'pos':'')}}));
  h+=row('Net growth rate',r=>{const v=DRVS().reduce((a,k)=>a+(r.d[k]||0),0)/(r.beg||1);
    return{t:pct(v),c:v<0?'neg':'pos'}},'tot');
  h+=sec('Retention rates');
  [0,1,2,3].forEach(ix=>h+=row(['Lost-customer retention','Gross retention',
    'Net retention, excl. cross-sell','Net retention, incl. cross-sell'][ix],
    r=>({t:pct(ladder(r.d,r.beg)[ix].value)}),ix===3?'tot':''));
  h+=sec('Customer counts');
  h+=row('Customer count, beginning',r=>({t:String(r.begC)}),'tot');
  DRVS().forEach(k=>h+=row(k,r=>({t:String(r.cnt[k]||0)})));
  h+=row('Customer count, end',r=>({t:String(r.endC)}),'tot');
  // Track the selected period by MONTH, not by position. S.sel indexes the sliced display
  // array; every other view iterates the full row set, and the two only coincide when the
  // slice happens to cover everything. Quarterly does, monthly does not, so indexing by
  // position silently showed a different period on the retention tab.
  S.selM=show[si].m;
  const el=document.getElementById('walkT');el.innerHTML=h;
  el.querySelectorAll('th[data-i]').forEach(th=>th.addEventListener('click',()=>{
    S.sel=+th.dataset.i;selBucket=null;
    // renderAll, not renderExec: the period drives the driver decomposition and the ladder
    // on the retention tab too. Re-rendering only this tab left those frozen at whatever
    // period was current when the page loaded.
    renderAll();}));
  const sc=el.parentElement;sc.scrollLeft=sc.scrollWidth;
  return show[si];}

/* ============ waterfall for the selected period ============ */
function drawWaterfall(r){
  const K=DRVS(); const labels=['Beginning',...K,'Ending'], vals=[r.beg,...K.map(k=>r.d[k]||0),r.end];
  const W=1000,H=300,padL=62,padB=64,padT=24,inner=W-padL-14,bw=inner/labels.length;
  let cum=0,bars=[],top=0;
  labels.forEach((l,i)=>{const v=vals[i];let y0,y1,col;
    if(i===0||i===labels.length-1){y0=0;y1=v;col='var(--tot)';cum=v;}
    else{y0=Math.min(cum,cum+v);y1=Math.max(cum,cum+v);col=v>=0?'var(--gain)':'var(--loss)';cum+=v;}
    bars.push({l,v,y0,y1,col,k:(i>0&&i<labels.length-1)?l:null});top=Math.max(top,y1);});
  const sy=v=>padT+(H-padT-padB)*(1-v/(top*1.1||1));
  let s=`<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block">`;
  for(let g=0;g<=4;g++){const gv=top*1.1*g/4;
    s+=`<line x1="${padL}" x2="${W-10}" y1="${sy(gv)}" y2="${sy(gv)}" stroke="#EAE6DC"/>
        <text x="${padL-6}" y="${sy(gv)+3}" font-size="9" fill="#8A8F98" text-anchor="end">${fmtK(gv)}</text>`;}
  bars.forEach((b,i)=>{const x=padL+i*bw+bw*0.13,ww=bw*0.74,yT=sy(b.y1),hh=Math.max(2,sy(b.y0)-sy(b.y1));
    const on=b.k&&b.k===selBucket;
    s+=`<rect class="${b.k?'bar':''}" data-k="${b.k||''}" x="${x}" y="${yT}" width="${ww}" height="${hh}"
        rx="2" fill="${b.col}" ${on?'stroke="var(--amber)" stroke-width="3"':''}/>
        <text x="${x+ww/2}" y="${yT-5}" font-size="9" fill="#33415C" text-anchor="middle">${fmtK(b.v)}</text>`;
    b.l.replace(' (','\n(').split('\n').forEach((wd,j)=>{
      s+=`<text x="${x+ww/2}" y="${H-padB+15+j*10}" font-size="8.2" fill="${on?'#B8860B':'#6B7280'}"
          text-anchor="middle" font-family="var(--sans)">${wd}</text>`;});});
  s+='</svg>';
  document.getElementById('wf').innerHTML=s;
  document.querySelectorAll('#wf rect.bar').forEach(el=>el.addEventListener('click',()=>{
    selBucket=(selBucket===el.dataset.k?null:el.dataset.k);selContract=null;renderExec();}));}

/* ============ which contracts drove the selected movement in the selected period ============ */
function contractsFor(row,driver){
  const {pl,tot}=series(facts()); const E=ends(); const bi=E.indexOf(row.m);
  const a=E[bi-1],b=E[bi],out=[];
  for(const c in tot){const prev=tot[c][a],cur=tot[c][b];
    if(!prev&&!cur)continue; let hit=0;
    if(prev>0&&cur===0){let back=false;for(let j=b+1;j<Math.min(b+4,M);j++)if(tot[c][j]>0){back=true;break}
      const key=back?'Lost Customer (Temporary)':'Lost Customer';
      if(key===driver)for(const p in pl[c])hit-=pl[c][p][a];
    }else if(prev===0&&cur>0){let bf=false;for(let j=0;j<=a;j++)if(tot[c][j]>0){bf=true;break}
      const key=bf?'New Customer (Reclaimed)':'New Customer';
      if(key===driver)for(const p in pl[c])hit+=pl[c][p][b];
    }else{for(const p in pl[c]){const x=pl[c][p][a],y=pl[c][p][b];
      if(x>0&&y===0){if(driver==='Lost Product')hit-=x;}
      else if(x===0&&y>0){if(driver==='New Product (Cross-Sell)')hit+=y;}
      else if(y>x){if(driver==='Product Upsell')hit+=y-x;}
      else if(y<x){if(driver==='Product Downsell')hit+=y-x;}}}
    if(Math.abs(hit)>0.5)out.push({contract_id:c,amount:hit});}
  return out.sort((p,q)=>Math.abs(q.amount)-Math.abs(p.amount));}

function drawRegister(row){
  const list=(selBucket&&row)?contractsFor(row,selBucket)
    :Object.keys(series(facts()).tot).map(c=>({contract_id:c,amount:null}));
  document.getElementById('regSub').textContent=(selBucket&&row)
    ?`${selBucket} · ${row.label} · ${list.length} contract${list.length===1?'':'s'}`
    :selContract
      // Selected from concentration rather than a movement: keep the whole book listed and
      // highlight the one account, so its size is visible in context instead of alone.
      ?`${selContract} selected · ${list.length} contracts shown for context`
      :`${list.length} contracts · select a bridge movement or a top customer`;
  let h='<thead><tr><th>Contract</th><th>Effect</th><th>Treatment</th><th>Conf.</th><th>Routing</th></tr></thead><tbody>';
  for(const it of list){const c=byId[it.contract_id]; if(!c)continue;
    const pill=c.corrected?'<span class="pill p-fix">corrected</span>'
      :c.routed_to==='agent_auto'?'<span class="pill p-auto">auto</span>'
      :'<span class="pill p-hum">reviewed</span>';
    h+=`<tr class="pick ${c.contract_id===selContract?'on':''}" data-id="${c.contract_id}">
      <td><b>${c.contract_id}</b> <span style="color:#9AA2AE">${esc(c.customer)}</span></td>
      <td class="${it.amount<0?'neg':(it.amount>0?'pos':'')}">${it.amount==null?'—':fmtK(it.amount)}</td>
      <td style="font-size:10.5px">${esc(c.final_treatment)}</td>
      <td class="${c.confidence<0.75?'neg':''}">${c.confidence.toFixed(2)}</td><td>${pill}</td></tr>`;}
  const t=document.getElementById('reg');t.innerHTML=h+'</tbody>';
  t.querySelectorAll('tr.pick').forEach(tr=>tr.addEventListener('click',()=>{
    selContract=(selContract===tr.dataset.id?null:tr.dataset.id);drawProv();
    t.querySelectorAll('tr.pick').forEach(x=>x.classList.toggle('on',x.dataset.id===selContract));}));}

function drawProv(){
  const el=document.getElementById('prov'), c=byId[selContract];
  if(!c){el.innerHTML='<div class="hint">Pick a period column, then a movement in the waterfall, '
    +'then a contract — every number on this page traces to a clause and a sign-off.</div>';return;}
  const flags=c.flags.length?`<div class="flags">${c.flags.map(f=>`<span class="pill p-hum">${esc(f)}</span>`).join('')}</div>`:'';
  const why=c.routed_to==='agent_auto'?'Auto-approved — confident and unflagged.'
    :c.confidence<0.75?`Escalated: confidence ${c.confidence.toFixed(2)} below the 0.75 threshold.`
    :`Escalated on flags despite confidence ${c.confidence.toFixed(2)} — above the 0.75 threshold. `
     +'A confidence check alone would have passed this through.';
  const verdict=c.corrected
    ?`<span class="bad">Reviewer overrode the model.</span> Proposed <b>${esc(c.proposed_treatment)}</b>, concluded <b>${esc(c.final_treatment)}</b>.`
    :c.routed_to==='agent_auto'?'<span class="ok">No review required.</span>':'<span class="ok">Reviewer confirmed the model.</span>';
  el.innerHTML=`<div class="stage s0"><h4>Source · what the contract says</h4><pre>${esc(c.contract_text)}</pre></div>
   <div><div class="stage s1"><h4>Agent 1 · reading</h4><dl class="kv">
     <dt>licence model</dt><dd>${esc(c.read_license_model)}</dd><dt>conversion</dt><dd>${c.read_conversion}</dd>
     <dt>usage</dt><dd>${c.read_usage}</dd><dt>side letter</dt><dd>${c.read_side_letter}</dd>
     <dt>confidence</dt><dd>${Number(c.read_confidence).toFixed(2)}</dd></dl></div>
    <div class="stage s2" style="margin-top:10px"><h4>Agent 2 · reasoning</h4><dl class="kv">
     <dt>treatment</dt><dd>${esc(c.proposed_treatment)}</dd><dt>bucket</dt><dd>${esc(c.proposed_bucket)}</dd>
     <dt>confidence</dt><dd class="${c.confidence<0.75?'neg':''}">${c.confidence.toFixed(2)}</dd></dl>
     ${c.rationale?`<div class="rat">${esc(c.rationale)}</div>`:''}${flags}</div>
    <div class="stage s3" style="margin-top:10px"><h4>Gate · routing and sign-off</h4>
     <div style="font-size:11.5px;line-height:1.55">${why}</div>
     <div style="font-size:11.5px;line-height:1.55;margin-top:6px">${verdict}</div>
     ${c.review_note?`<div class="rat">${esc(c.review_note)} — <b>${esc(c.reviewer)}</b></div>`:''}</div></div>`;}

/* ============ retention tab ============ */
function drawTrend(rows){
  const take=rows.slice(-(S.period==='M'?18:10)), W=560,H=230,padL=46,padB=28,padT=12;
  const pts=take.map(r=>ladder(r.d,r.beg));
  if(!pts.length||!pts[0].length){document.getElementById('trend').innerHTML='<div class="hint">No data.</div>';return;}
  const ser=[[1,'Gross','#33415C'],[2,'Net excl. XS','#2E7D6B'],[3,'Net incl. XS','#D9A441']];
  let mn=1,mx=1;pts.forEach(p=>ser.forEach(([i])=>{mn=Math.min(mn,p[i].value);mx=Math.max(mx,p[i].value)}));
  mn=Math.min(mn,0.95);mx=Math.max(mx,1.05);
  const sx=i=>padL+(W-padL-12)*i/Math.max(1,take.length-1), sy=v=>padT+(H-padT-padB)*(1-(v-mn)/(mx-mn||1));
  let s=`<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block">
    <line x1="${padL}" x2="${W-10}" y1="${sy(1)}" y2="${sy(1)}" stroke="#C9C4B8" stroke-dasharray="4 3"/>
    <text x="${padL-5}" y="${sy(1)+3}" font-size="9" fill="#8A8F98" text-anchor="end">100%</text>`;
  ser.forEach(([ix,nm,col],k)=>{let d='';pts.forEach((p,i)=>{d+=(i?'L':'M')+sx(i)+' '+sy(p[ix].value)+' '});
    s+=`<path d="${d}" fill="none" stroke="${col}" stroke-width="2"/>
        <circle cx="${sx(pts.length-1)}" cy="${sy(pts[pts.length-1][ix].value)}" r="3" fill="${col}"/>
        <text x="${padL+4+k*160}" y="${H-6}" font-size="9.5" fill="${col}">â–  ${nm}</text>`;});
  take.forEach((r,i)=>{if(i%Math.ceil(take.length/6)===0)
    s+=`<text x="${sx(i)}" y="${H-padB+13}" font-size="8.5" fill="#8A8F98" text-anchor="middle">${r.label}</text>`;});
  document.getElementById('trend').innerHTML=s+'</svg>';}

function drawCohort(F){
  const {tot}=series(F), Y=Math.ceil(M/12);
  const yEnd=[...Array(Y).keys()].map(y=>Math.min((y+1)*12-1,M-1));
  const coh={};for(const c in tot){const f=tot[c].findIndex(v=>v>0);if(f>=0)coh[c]=Math.floor(f/12);}
  const grid={};for(const c in tot){if(coh[c]==null)continue;grid[coh[c]]=grid[coh[c]]||{};
    yEnd.forEach((me,y)=>grid[coh[c]][y]=(grid[coh[c]][y]||0)+tot[c][me]);}
  let h=`<tr><th>Cohort</th>${yEnd.map((_,y)=>`<th style="text-align:center">Y${y}</th>`).join('')}</tr>`;
  Object.keys(grid).sort().forEach(k=>{const base=grid[k][k];
    h+=`<tr><td>Y${k} <span style="color:#9AA2AE">${fmtK(base)}</span></td>`;
    yEnd.forEach((_,y)=>{if(y<k||!base){h+='<td style="background:#FAF8F3;color:#C7C2B6;text-align:center">—</td>';return}
      const rel=grid[k][y]/base*100;
      const bg=rel>=100?`rgba(46,125,107,${(0.10+0.35*Math.min(1,(rel-100)/60)).toFixed(2)})`
                       :`rgba(181,72,58,${(0.10+0.35*Math.min(1,(100-rel)/40)).toFixed(2)})`;
      h+=`<td style="background:${bg};text-align:center">${Math.round(rel)}%</td>`;});
    h+='</tr>';});
  document.getElementById('cohort').innerHTML=h;}

function drawTop(F){
  const t={},nm={};for(const f of F)if(f.m===CUR){t[f.contract_id]=(t[f.contract_id]||0)+f.acv;nm[f.contract_id]=f.customer;}
  const r=Object.entries(t).sort((a,b)=>b[1]-a[1]),total=r.reduce((a,x)=>a+x[1],0);
  const top=r.slice(0,10),other=total-top.reduce((a,x)=>a+x[1],0);
  const W=470,rh=23,H=(top.length+1)*rh+8,mx=Math.max(...top.map(x=>x[1]),other,1);
  let s=`<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block">`;
  const bar=(n,v,i,col,id)=>{const y=5+i*rh,bw=(W-215)*(v/mx);
    const on=id&&id===selContract;
    s+=`<g class="${id?'cbar':''}" ${id?`data-id="${id}"`:''}>
        <rect x="0" y="${y}" width="${W}" height="${rh-2}" fill="${on?'#FCF6E8':'transparent'}"/>
        <text x="126" y="${y+13}" font-size="10.5" fill="#374151" text-anchor="end"
          font-weight="${on?'700':'400'}" font-family="var(--sans)">${esc(n)}</text>
        <rect x="132" y="${y+2}" width="${Math.max(2,bw)}" height="15" rx="2" fill="${col}"
          ${on?'stroke="var(--amber)" stroke-width="2"':''}/>
        <text x="${138+bw}" y="${y+13}" font-size="9.5" fill="#33415C">${fmtK(v)} (${(v/total*100).toFixed(1)}%)</text>
        </g>`;};
  top.forEach((x,i)=>bar(nm[x[0]]||x[0],x[1],i,'var(--tot)',x[0]));
  bar('All others',other,top.length,'#B9B3A6',null);
  const el=document.getElementById('top'); el.innerHTML=s+'</svg>';
  // Concentration is only a fact until you can see what it is made of. Clicking a bar
  // drops that customer into the persistent register below, so "19.7% of ARR" becomes a
  // contract, a clause, and a sign-off without leaving the page.
  el.querySelectorAll('g.cbar').forEach(g=>g.addEventListener('click',()=>{
    selContract=(selContract===g.dataset.id?null:g.dataset.id);
    selBucket=null; drawRegister(null); drawProv(); drawTop(facts());}));
  document.getElementById('topSub').textContent=`${D.months[CUR]} · ${fmtK(total)} total · click a bar`;}

/* ============ adjustments ============ */
function renderAdj(){
  const F0=D.facts.filter(f=>!S.prod||f.product===S.prod);
  const rep=F0.filter(f=>f.m===CUR).reduce((a,f)=>a+f.acv,0);
  document.querySelectorAll('.adj').forEach(el=>{const k=el.dataset.k;
    const amt=F0.filter(f=>f.m===CUR).reduce((a,f)=>a+f.acv*RULES[k](byId[f.contract_id]||{}),0);
    el.querySelector('.amt').innerHTML=`<span class="${adjOn.has(k)?'neg':''}">${adjOn.has(k)?'-'+fmtK(amt):fmtK(amt)}</span>`;});
  const F=facts(), adj=F.filter(f=>f.m===CUR).reduce((a,f)=>a+f.acv,0);
  const rows=walk(F), last=rows[rows.length-1];
  const nd=last?ladder(last.d,last.beg)[3].value:null;
  document.getElementById('adjOut').innerHTML=
    `<tr><td>Reported ending ARR</td><td>${money(rep)}</td></tr>`
   +[...adjOn].map(k=>{const amt=F0.filter(f=>f.m===CUR).reduce((a,f)=>a+f.acv*RULES[k](byId[f.contract_id]||{}),0);
      return `<tr><td>&nbsp;&nbsp;less ${esc(document.querySelector('.adj[data-k="'+k+'"] .t').textContent)}</td>
              <td class="neg">${money(-amt)}</td></tr>`}).join('')
   +`<tr class="tot"><td>Adjusted ending ARR</td><td>${money(adj)}</td></tr>`
   +`<tr><td>Impact</td><td class="${adj<rep?'neg':''}">${money(adj-rep)} (${rep?((adj/rep-1)*100).toFixed(1):'0.0'}%)</td></tr>`
   +`<tr><td>Net retention, latest period</td><td>${pct(nd)}</td></tr>`;}
document.querySelectorAll('.adj input').forEach(cb=>cb.addEventListener('change',()=>{
  const k=cb.closest('.adj').dataset.k;cb.checked?adjOn.add(k):adjOn.delete(k);renderAll();}));

/* ============ reconciliations — recomputed per dataset ============ */
function renderRecon(){
  const rows=D.contracts.map(c=>({contract_id:c.contract_id,customer:c.customer,
    prior_acv:c.prior_acv,current_acv:c.current_acv,arr_bucket:c.final_bucket}));
  const bridgeEnd=rows.reduce((a,r)=>{
    const k=r.arr_bucket;
    return a+(k==='new'||k==='conversion'?r.current_acv
      :k==='expansion'||k==='contraction'?r.current_acv-r.prior_acv
      :k==='churn'?-r.prior_acv:0);},rows.reduce((a,r)=>a+r.prior_acv,0));
  const billing=rows.reduce((a,r)=>a+r.current_acv,0);
  const r1=Math.abs(bridgeEnd-billing)<0.01;
  const implied=r=>r.prior_acv===0&&r.current_acv>0?'new'
    :r.prior_acv>0&&r.current_acv===0?'churn'
    :r.current_acv>r.prior_acv?'expansion'
    :r.current_acv>0&&r.current_acv<r.prior_acv?'contraction':'flat';
  const r2ex=rows.filter(r=>{const i=implied(r);
    return !(r.arr_bucket===i||(r.arr_bucket==='conversion'&&i==='new'));});
  const zero=rows.filter(r=>r.prior_acv>0&&r.current_acv===0).map(r=>r.contract_id);
  const lab=rows.filter(r=>r.arr_bucket==='churn').map(r=>r.contract_id);
  const r3ex=[...zero.filter(c=>!lab.includes(c)).map(c=>`${c} at zero ACV but not labelled churn`),
              ...lab.filter(c=>!zero.includes(c)).map(c=>`${c} labelled churn but still billing`)];
  const block=(id,name,ok,detail,ex)=>
   `<tr><td>${id} · ${name}</td><td class="${ok?'ok':'bad'}">${ok?'✓ pass':'⚑ EXCEPTIONS'}</td></tr>
    <tr><td colspan="2" style="text-align:left;font-family:var(--mono);font-size:10px;color:#9AA2AE">${detail}</td></tr>`
   +ex.slice(0,6).map(t=>`<tr><td colspan="2" class="bad" style="text-align:left;font-size:10.5px">&nbsp;&nbsp;⚑ ${esc(t)}</td></tr>`).join('');
  document.getElementById('reconT').innerHTML=
    block('R1','Bridge ties to billing figures',r1,
          `ending ARR ${money(bridgeEnd)} vs sum of current ACV ${money(billing)}`,[])
   +block('R2','Bucket agrees with ACV movement',!r2ex.length,
          `${rows.length-r2ex.length} of ${rows.length} contracts agree`,
          r2ex.map(r=>`${r.contract_id} ${r.customer} — labelled ${r.arr_bucket}, movement implies ${implied(r)}`))
   +block('R3','Churn population cross-check',!r3ex.length,
          `${zero.length} contracts at zero ACV, ${lab.length} labelled churn`,r3ex);
}

/* ============ review queue ============ */
function renderQueue(){
  const q=D.contracts.filter(c=>c.routed_to==='human_reviewed'), el=document.getElementById('queue');
  el.innerHTML=q.map(c=>{const dec=decisions[c.contract_id];
    const cls=dec?(dec.action==='override'?'over':'done'):'';
    const status=dec?(dec.action==='override'
        ?`<span class="pill p-fix">overridden → ${esc(dec.treatment)}</span>`:`<span class="pill p-auto">accepted</span>`)
      :(c.review_note?`<span class="pill p-hum">pre-reviewed · ${esc(c.reviewer)}</span>`:`<span class="pill p-hum">awaiting review</span>`);
    return `<div class="q-item ${cls}"><div class="q-head"><b>${c.contract_id} · ${esc(c.customer)}</b>${status}</div>
      <div style="font-size:11.5px;color:#4B5563;margin-top:5px">Model proposes <b>${esc(c.proposed_treatment)}</b>
        / ${esc(c.proposed_bucket)} at confidence ${c.confidence.toFixed(2)}.</div>
      ${c.rationale?`<div class="rat">${esc(c.rationale)}</div>`:''}
      ${c.flags.length?`<div class="flags">${c.flags.map(f=>`<span class="pill p-hum">${esc(f)}</span>`).join('')}</div>`:''}
      ${c.review_note?`<div class="hint"><b>Prior note:</b> ${esc(c.review_note)}</div>`:''}
      <div class="q-act"><button class="acc" data-a="accept" data-id="${c.contract_id}">Accept</button>
        <span style="font-size:11px;color:var(--mut)">or override to</span>
        <select data-id="${c.contract_id}">${D.treatments.map(t=>`<option ${t===c.proposed_treatment?'selected':''}>${t}</option>`).join('')}</select>
        <button data-a="override" data-id="${c.contract_id}">Override</button></div></div>`;}).join('');
  el.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{
    decisions[b.dataset.id]={action:b.dataset.a,treatment:el.querySelector(`select[data-id="${b.dataset.id}"]`).value};
    renderQueue();}));
  const done=Object.keys(decisions).length,ov=Object.values(decisions).filter(d=>d.action==='override').length;
  document.getElementById('qStat').textContent=`${done} of ${q.length} cleared · ${ov} overridden`;}

/* ============ render ============ */
function renderExec(){
  const F=facts(), rows=walk(F);
  if(!rows.length)return;
  const sel=drawWalkTable(rows);
  drawWaterfall(sel);drawRegister(sel);drawProv();
  const lad=ladder(sel.d,sel.beg);
  document.getElementById('kARR').textContent=fmtK(sel.end);
  document.getElementById('kARRb').textContent=`${sel.label} · from ${fmtK(sel.beg)}`;
  document.getElementById('kNDR').textContent=pct(lad[3].value);
  document.getElementById('kNDRb').textContent=`gross ${pct(lad[1].value)} · ${sel.label}`;
  document.getElementById('kCust').textContent=sel.endC;
  document.getElementById('kCustb').textContent=`from ${sel.begC} · avg ${fmtK(sel.end/(sel.endC||1))}`;
  const e=D.eval;
  document.getElementById('kEsc').textContent=e.auto_errors_escaped;
  document.getElementById('kEscb').textContent=
    `${D.contracts.filter(c=>c.routed_to==='agent_auto').length}/${D.contracts.length} auto-approved`
    +(e.gate_recall_vs_expert!=null?` · gate recall vs expert ${pct(e.gate_recall_vs_expert)}`:'');
  document.getElementById('wfT').textContent=sel.label;}
function renderRet(){
  const F=facts(), rows=walk(F);
  if(!rows.length)return;
  // Look the period up by month so this always matches the column highlighted on the
  // bridge exhibit, whichever period basis is active.
  const sel=rows.find(r=>r.m===S.selM)||rows[rows.length-1];
  const d=sel.d,base=sel.beg;
  let h='<thead><tr><th>Driver</th><th>ARR</th><th>% of base</th><th>Customers</th></tr></thead><tbody>';
  // Split by sign of the driver, not by a hardcoded list — the set differs by level.
  const K=DRVS(), losses=K.filter(k=>k.startsWith('Lost')||k===DOWN()),
        gains=K.filter(k=>!losses.includes(k));
  h+='<tr class="sec"><td>Losses</td><td></td><td></td><td></td></tr>';
  losses.forEach(k=>h+=`<tr><td>${k}</td><td class="neg">${fmtK(d[k]||0)}</td>
    <td class="neg">${pct((d[k]||0)/(base||1))}</td><td>${sel.cnt[k]||0}</td></tr>`);
  h+='<tr class="sec"><td>Gains</td><td></td><td></td><td></td></tr>';
  gains.forEach(k=>h+=`<tr><td>${k}</td><td class="pos">${fmtK(d[k]||0)}</td>
    <td class="pos">${pct((d[k]||0)/(base||1))}</td><td>${sel.cnt[k]||0}</td></tr>`);
  if(S.grain==='customer')
    h+=`<tr class="sub"><td colspan="4" style="text-align:left">Lost Product and Cross-Sell are
      not reported at customer level — they are unobservable when only account totals are
      compared, not zero.</td></tr>`;
  const net=DRVS().reduce((a,k)=>a+(d[k]||0),0);
  h+=`<tr class="tot"><td>Net movement</td><td class="${net<0?'neg':'pos'}">${fmtK(net)}</td>
      <td class="${net<0?'neg':'pos'}">${pct(net/(base||1))}</td><td></td></tr></tbody>`;
  document.getElementById('drivers').innerHTML=h;
  let l='<thead><tr><th>Rung</th><th>Effect</th><th>Rate</th></tr></thead><tbody>';
  ladder(d,base).forEach(x=>l+=`<tr${x.label.startsWith('Net retention, incl')?' class="tot"':''}>
    <td>${esc(x.label)}<div style="font-size:9.5px;color:#9AA2AE">${esc(x.note)}</div></td>
    <td class="${x.delta<0?'neg':(x.delta>0?'pos':'')}">${(x.delta*100).toFixed(1)}%</td><td>${pct(x.value)}</td></tr>`);
  document.getElementById('ladder').innerHTML=l+`<tr><td>Beginning base</td><td colspan="2">${fmtK(base)}</td></tr></tbody>`;
  document.getElementById('retSub').textContent=
    `${sel.label} · ${S.grain} grain`+(adjOn.size?` · ${adjOn.size} adjustment(s)`:'');

  /* ---- measures: dollar + logo + annualised + quick ratio ---- */
  const ppy=S.period==='M'?12:4, sm=summary(sel,ppy), t=ttm(F);
  const pr=v=>v==null?'n/a':pct(v);
  document.getElementById('measures').innerHTML=
   `<thead><tr><th>Measure</th><th>This period</th><th>Annualised</th></tr></thead><tbody>
    <tr class="sec"><td>Dollar retention</td><td></td><td></td></tr>
    <tr><td>Gross</td><td>${pr(sm.gross)}</td><td>${pr(sm.grossAnn)}</td></tr>
    <tr><td>Net, excl. cross-sell</td><td>${pr(sm.netx)}</td><td>—</td></tr>
    <tr><td>Net, incl. cross-sell</td><td>${pr(sm.net)}</td><td>${pr(sm.netAnn)}</td></tr>
    <tr><td>Gross dollar churn</td><td class="neg">${pr(sm.churn)}</td><td>—</td></tr>
    <tr class="sec"><td>Logo retention</td><td></td><td></td></tr>
    <tr><td>Excl. temporary lapses</td><td>${pr(sm.logo)}</td><td>${pr(sm.logoAnn)}</td></tr>
    <tr><td>Incl. temporary lapses</td><td>${pr(sm.logoTemp)}</td><td>—</td></tr>
    <tr class="sec"><td>Efficiency</td><td></td><td></td></tr>
    <tr><td>Quick ratio <span style="color:#9AA2AE">(gains ÷ losses)</span></td>
        <td colspan="2" class="${sm.quick&&sm.quick<1?'neg':'pos'}">${sm.quick==null?'n/a':(sm.quick>20?'&gt;20':sm.quick.toFixed(2))}</td></tr>
    <tr class="tot"><td>TTM net retention <span style="color:#9AA2AE">trailing 12 months</span></td>
        <td colspan="2">${t?pct(t.net):'n/a'}</td></tr></tbody>`;

  /* ---- concentration: does one account carry the retention rate? ---- */
  const con=concentration(F,3);
  document.getElementById('conc').innerHTML=
   `<thead><tr><th>TTM net retention</th><th>Rate</th><th>Swing</th></tr></thead><tbody>
    <tr class="tot"><td>All customers</td><td>${con.all==null?'n/a':pct(con.all)}</td><td>—</td></tr>`
   +con.rows.map(r=>`<tr><td>Excluding ${r.id} <span style="color:#9AA2AE">${esc(r.name)} · ${pct(r.share)} of ARR</span></td>
      <td>${r.net==null?'n/a':pct(r.net)}</td>
      <td class="${r.swing<-0.02?'neg':(r.swing>0.02?'pos':'')}">${r.swing==null?'—':(r.swing>=0?'+':'')+pct(r.swing)}</td></tr>`).join('')
   +'</tbody>';

  /* ---- grain comparison, on the TTM basis ----
     Deliberately NOT the selected period. Offsetting movements inside one account are
     rare in any single month or quarter, so a short window usually shows a zero gap and
     makes the effect look imaginary. Over twelve months it is the normal case, and the
     twelve-month figure is also the one that gets quoted. */
  const gd=(a,b,gr)=>{const {pl,tot}=series(F);const d={};DRVS(gr).forEach(x=>d[x]=0);
    const up=UP(gr), dn=DOWN(gr);
    for(const c in tot){const p=tot[c][a],q=tot[c][b];
      if(!p&&!q)continue;
      if(p>0&&q===0){for(const k in pl[c])d['Lost Customer']-=pl[c][k][a];}
      else if(p===0&&q>0){for(const k in pl[c])d['New Customer']+=pl[c][k][b];}
      else if(gr==='customer'){if(q>p)d[up]+=q-p;else if(q<p)d[dn]+=q-p;}
      else{for(const k in pl[c]){const x=pl[c][k][a],y=pl[c][k][b];
        if(x>0&&y===0)d['Lost Product']-=x; else if(x===0&&y>0)d['New Product (Cross-Sell)']+=y;
        else if(y>x)d[up]+=y-x; else if(y<x)d[dn]+=y-x;}}}
    let base=0;for(const c in tot)if(tot[c][a]>0)base+=tot[c][a];
    return {d,base};};
  const A=CUR-12,B=CUR, gc=gd(A,B,'customer'), gp=gd(A,B,'product');
  const lc=ladder(gc.d,gc.base,'customer'), lp=ladder(gp.d,gp.base,'product');
  const rowg=(name,i)=>{const gap=lc[i].value-lp[i].value;
    return `<tr${i===3?' class="tot"':''}><td>${name}</td><td>${pct(lc[i].value)}</td>
      <td>${pct(lp[i].value)}</td><td class="${Math.abs(gap)>0.001?'neg':''}">${gap>=0?'+':''}${(gap*100).toFixed(1)}pt</td></tr>`;};
  document.getElementById('grainSub').textContent=`${D.months[A]} → ${D.months[B]} · trailing 12 months`;
  document.getElementById('grain').innerHTML=
   `<thead><tr><th>Rung</th><th>Customer grain</th><th>Product grain</th><th>Overstated by</th></tr></thead><tbody>`
   +rowg('Lost-customer retention',0)+rowg('Gross retention',1)
   +rowg('Net, excl. cross-sell',2)+rowg('Net, incl. cross-sell',3)
   +`<tr class="sec"><td>What each grain can see</td><td></td><td></td><td></td></tr>
     <tr><td>Cross-sell</td><td class="neg">invisible</td><td class="pos">${fmtK(gp.d['New Product (Cross-Sell)'])}</td>
      <td>reported as upsell</td></tr>
     <tr><td>Lost product</td><td class="neg">invisible</td><td class="pos">${fmtK(gp.d['Lost Product'])}</td>
      <td>netted away entirely</td></tr></tbody>`;

  drawTrend(rows);drawCohort(F);drawTop(F);}
function renderAll(){renderExec();renderRet();renderAdj();renderEval();renderQueue();renderRecon();}

/* ============ controls ============ */
document.querySelectorAll('nav button').forEach(b=>b.addEventListener('click',()=>{
  document.querySelectorAll('nav button').forEach(x=>x.classList.remove('on'));
  document.querySelectorAll('.pane').forEach(x=>x.classList.remove('on'));
  b.classList.add('on');document.getElementById(b.dataset.pane).classList.add('on');}));
document.getElementById('perSeg').addEventListener('click',e=>{
  if(e.target.tagName!=='BUTTON')return;
  [...e.currentTarget.children].forEach(x=>x.classList.remove('on'));e.target.classList.add('on');
  S.period=e.target.dataset.v;S.sel=-1;selBucket=null;renderAll();});
document.getElementById('msrSeg').addEventListener('click',e=>{
  if(e.target.tagName!=='BUTTON')return;
  [...e.currentTarget.children].forEach(x=>x.classList.remove('on'));e.target.classList.add('on');
  S.measure=e.target.dataset.v;renderAll();});
document.getElementById('grnSeg').addEventListener('click',e=>{
  if(e.target.tagName!=='BUTTON')return;
  [...e.currentTarget.children].forEach(x=>x.classList.remove('on'));e.target.classList.add('on');
  S.grain=e.target.dataset.v;selBucket=null;renderAll();});
document.getElementById('fTw').addEventListener('change',e=>{S.tw=+e.target.value;renderAll();});
document.getElementById('fProd').addEventListener('change',e=>{S.prod=e.target.value;S.sel=-1;selBucket=null;renderAll();});
document.getElementById('dsSeg').addEventListener('click',e=>{
  if(e.target.tagName!=='BUTTON')return;
  [...e.currentTarget.children].forEach(x=>x.classList.remove('on'));e.target.classList.add('on');
  setDataset(e.target.dataset.v);renderAll();});

setDataset(RAW.active);renderAll();
"""

PLANTED = {
    "C001": ("A. Reviewer", "Hybrid licence with metered overages. Three performance obligations, "
             "not one — the usage royalty governs, so usage_variable. The model's licence-plus-"
             "support reading is defensible but incomplete."),
    "C005": ("A. Reviewer", "Consumption addendum agreed to the order form. Variable consideration "
             "constrained; treatment accepted."),
    "C012": ("M. Partner", "Perpetual-to-subscription migration. Contract modification — added "
             "services are distinct and priced at SSP, so prospective treatment."),
    "C017": ("A. Reviewer", "Side letter caps uplift at CPI. No concession affecting the "
             "transaction price this period; no adjustment required."),
}

ADJUSTMENTS = [
    ("side_letter", "Side-letter concession haircut",
     "Reduces contracts carrying a side letter by 10% for undisclosed price concessions. Side "
     "letters routinely contain credits, ramps, or MFN terms that lower the effective "
     "transaction price and never reach the billing system.",
     "ASC 606-10-32-25 — consideration payable to a customer"),
    ("usage", "Exclude usage / variable consideration",
     "Removes usage-based revenue. ARR is a contracted run-rate measure; metered overage is "
     "neither contracted nor committed, so including it turns a run-rate metric into a "
     "consumption forecast.",
     "ASC 606-10-32-5 to 32-14 — variable consideration and its constraint"),
    ("conversion", "Treat conversions as non-recurring",
     "Removes perpetual-to-subscription conversion ARR. That revenue is migrating between "
     "models, not newly won, so counting it as growth double-counts a relationship the "
     "company already had.",
     "ASC 606-10-25-10 — contract modifications"),
    ("hybrid_licence", "Strip the licence element from hybrid deals",
     "Removes 40% of hybrid contract value, leaving only support. A point-in-time licence is "
     "not recurring revenue; only the ratable support obligation belongs in ARR.",
     "ASC 606-10-25-19 to 25-22 — distinct performance obligations"),
    ("low_conf", "Defer contracts read at low confidence",
     "Removes any contract the extractor read below 0.90 confidence, pending manual review of "
     "the source document. Diligence-conservative: unverified is excluded, not assumed.",
     "Diligence convention, not an accounting rule"),
]


def _rows(contracts, result):
    by_id = {}
    for c in contracts:
        d = asdict(c) if not isinstance(c, dict) else c
        by_id[d["contract_id"]] = d
    maps = {m["contract_id"]: m for m in result["mappings"]}
    out = []
    for rec in result["audit"].records:
        cid = rec["contract_id"]
        src, mp = by_id[cid], maps[cid]
        reviewer, note = PLANTED.get(cid, ("", ""))
        out.append({
            "contract_id": cid, "customer": rec["customer"],
            "contract_text": src["contract_text"],
            "prior_acv": mp["prior_acv"], "current_acv": mp["current_acv"],
            "lines": src.get("lines", []),
            "read_license_model": rec["read_license_model"],
            "read_conversion": bool(rec["read_conversion"]), "read_usage": bool(rec["read_usage"]),
            "read_side_letter": bool(rec["read_side_letter"]),
            "read_confidence": rec["read_confidence"],
            "proposed_treatment": rec["proposed_treatment"], "proposed_bucket": rec["proposed_bucket"],
            "confidence": rec["confidence"], "rationale": rec.get("rationale", ""),
            "flags": list(rec["flags"]), "routed_to": rec["routed_to"],
            "final_treatment": rec["final_treatment"], "final_bucket": rec["final_bucket"],
            "reviewer": reviewer, "review_note": note,
            "corrected": (rec["routed_to"] == "human_reviewed"
                          and (rec["final_treatment"] != rec["proposed_treatment"]
                               or rec["final_bucket"] != rec["proposed_bucket"])),
        })
    return out


def build_dataset(contracts, result, ev, hist, label, note, is_evidence):
    """One dataset's payload. Both are embedded so the cockpit is a single file."""
    return {
        "label": label, "note": note, "is_evidence": is_evidence,
        "months": hist["months"], "facts": hist["facts"],
        "contracts": _rows(contracts, result), "eval": ev,
        "n_months": history.N_MONTHS, "current_m": history.CURRENT_M,
        "prior_m": history.PRIOR_M,
        "treatments": ["ratable_subscription", "point_in_time_license",
                       "license_plus_ratable_support", "ratable_conversion", "usage_variable"],
    }


def write_report(datasets, out_path, model_label="offline rule-based stubs", active="generated"):
    """
    One cockpit, both datasets, switchable in the browser.

    Two files meant a reviewer had to hold in their head which company they were looking at,
    and the failure mode was silent — every number on the page stays internally consistent
    when you open the wrong one. Embedding both and labelling the active one removes that
    class of mistake entirely.
    """
    esc = lambda s: html.escape(str(s))
    money = lambda v: ("-" if v < 0 else "") + "$" + f"{abs(v):,.0f}"
    first = datasets[active]
    products = sorted({l["product"] for r in first["contracts"] for l in (r["lines"] or [])})
    data = {"datasets": datasets, "active": active}

    ledger = [
        ("Monthly history is generated backwards from the classified period, anchored so the "
         "final month equals current ACV and month 23 equals prior ACV exactly.",
         "So the series is consistent with the measured results rather than a separate "
         "simulation. Both anchors are asserted in qoe/history.py; if either drifts the "
         "build fails rather than quietly reporting a different company."),
        ("The reviewer is simulated for unattended runs; four items carry pre-recorded "
         "decisions and the rest can be worked live in the Review queue.",
         "End-to-end pipeline accuracy is therefore 100% BY CONSTRUCTION and measures "
         "nothing. The defensible figures describe what the model did BEFORE the gate — "
         "escaped errors, gate recall, and the reading-versus-reasoning split."),
        ("Agent 2 never sees contract text — it reasons over agent 1's structured facts plus "
         "billing figures, and classifies each contract once, not per period.",
         "Treatment is a property of the contract, not the month. Running the model per "
         "period would multiply cost and invite the same contract to be classified two "
         "different ways in adjacent months."),
        ("The gate escalates on low confidence OR any flag, never confidence alone.",
         "C001 is the evidence: 0.95 confident and wrong against a 0.75 threshold. A pure "
         "confidence check would have auto-approved it."),
        ("Cohorts are acquisition cohorts with closed membership.",
         "A cohort that can gain members after formation measures recruitment, not "
         "retention, and reads well above 100% for that reason alone."),
        ("Contracts are synthetic, state terms plainly, and the rules writing the text also "
         "write the ground-truth label.",
         "Extraction accuracy therefore partly measures the generator's tidiness, and the "
         "grading is partly circular. A hand-written golden set would break that. It is the "
         "least trustworthy number here."),
    ]

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>QoE Diligence Cockpit</title><style>{_CSS}</style></head><body>
<header><h1>QoE Diligence Cockpit</h1>
  <div class="sub">36-month ARR bridge, retention, and adjustments — every number traced to a clause</div>
  <div class="tag">SYNTHETIC DATA · {esc(model_label).upper()}</div></header>
<nav>
  <button class="on" data-pane="p-exec">Executive</button><button data-pane="p-ret">Retention</button>
  <button data-pane="p-adj">Adjustments</button><button data-pane="p-rec">Reconciliations</button>
  <button data-pane="p-eval">Evaluation</button><button data-pane="p-q">Review queue</button>
</nav>
<div class="ctl" style="background:#E6E1D6;border-bottom:2px solid var(--amber-d)">
  <label style="font-weight:700;color:var(--ink)">Dataset</label>
  <div class="seg" id="dsSeg">
    <button data-v="generated" class="on">Generated · 20</button>
    <button data-v="golden">Golden · 10</button></div>
  <span class="dsnote fx" id="dsNote"></span>
</div>
<div class="ctl">
  <label>Periods</label>
  <div class="seg" id="perSeg"><button data-v="M">Monthly</button><button data-v="Q" class="on">Quarterly</button></div>
  <label style="margin-left:6px">Measure</label>
  <div class="seg" id="msrSeg"><button data-v="ARR" class="on">ARR</button><button data-v="MRR">MRR</button></div>
  <label style="margin-left:6px">Grain</label>
  <div class="seg" id="grnSeg"><button data-v="customer">Customer</button><button data-v="product" class="on">Product</button></div>
  <label style="margin-left:6px">Product</label>
  <select id="fProd"><option value="">All products</option>
    {''.join(f'<option>{esc(p)}</option>' for p in products)}</select>
  <label style="margin-left:6px">Lapse window</label>
  <select id="fTw"><option value="1">1 mo</option><option value="3" selected>3 mo</option>
    <option value="6">6 mo</option></select>
  <span style="color:var(--mut);font-size:11px;margin-left:auto">
    Every control reflows every exhibit. Reconciliations always run consolidated.</span>
</div>
<main>

<div class="pane on" id="p-exec">
  <div class="kpis">
    <div class="tile"><div class="lbl">Ending ARR</div><div class="val" id="kARR"></div>
      <div class="basis" id="kARRb"></div></div>
    <div class="tile"><div class="lbl">Net retention</div><div class="val" id="kNDR"></div>
      <div class="basis" id="kNDRb"></div></div>
    <div class="tile warn"><div class="lbl">Customers</div><div class="val" id="kCust"></div>
      <div class="basis" id="kCustb"></div></div>
    <div class="tile hero"><div class="lbl">Auto errors escaped</div>
      <div class="val" id="kEsc"></div>
      <div class="basis" id="kEscb"></div></div>
  </div>
  <div class="card"><h2>Retention bridge <span>click a period column to load it below</span></h2>
    <div class="xscroll"><table class="bx" id="walkT"></table></div></div>
  <div class="card"><h2>ARR bridge — <span id="wfT"></span>
    <span>click a movement to filter the register below</span></h2>
    <div id="wf"></div></div>
</div>

<div class="pane" id="p-ret">
  <div class="row2">
    <div class="card"><h2>Driver decomposition <span id="retSub"></span></h2><table id="drivers"></table>
      <div class="hint">Computed at product-line grain. At customer grain a cross-sell and an upsell
        are the same number, and a customer dropping one product of three looks like a price cut.</div></div>
    <div class="card"><h2>Retention ladder <span>running subtotal</span></h2><table id="ladder"></table>
      <div class="hint">Each rung adds one driver, so the step between rungs is that driver's
        contribution. Responds to the period, product filter, and any active adjustment.</div></div>
  </div>
  <div class="row2e">
    <div class="card"><h2>Retention measures <span>dollar, logo, efficiency</span></h2>
      <table id="measures"></table>
      <div class="hint">Dollar retention says how much revenue stayed; logo retention says how many
        customers did. They diverge in opposite directions — lose one large account and dollar
        collapses while logo barely moves. Annualised figures raise a single-period rate to a
        yearly one so monthly, quarterly and TTM can be compared honestly.</div></div>
    <div class="card"><h2>Concentration sensitivity <span>TTM, one account removed at a time</span></h2>
      <table id="conc"></table>
      <div class="hint">Retention carried by a single account is a different asset from the same
        rate spread across a book. A large negative swing means the headline depends on one
        customer renewing; a zero swing means that customer was not in the returning base.</div></div>
  </div>
  <div class="card"><h2>Grain comparison — customer vs product level <span id="grainSub"></span></h2>
    <table id="grain"></table>
    <div class="hint">Customer grain compares each account's total, so a dropped product and a
      cross-sell inside the same account cancel and neither is reported. Net retention is
      identical under both — the net movement has not changed — but the decomposition is not,
      and gross retention is overstated by exactly the amount that netted out. Customer grain is
      not a summary of product grain; it is a different measurement, and it always flatters.</div></div>
  <div class="row2e">
    <div class="card"><h2>Gross vs net retention <span>trailing periods</span></h2><div id="trend"></div></div>
    <div class="card"><h2>Top customers <span id="topSub"></span></h2><div id="top"></div></div>
  </div>
  <div class="card"><h2>Cohort retention <span>% of the cohort's first year-end run rate</span></h2>
    <table id="cohort"></table>
    <div class="hint">Acquisition cohorts with closed membership — nobody joins a cohort after it
      forms. Above 100% is genuine net expansion, not members arriving later.</div></div>
</div>

<div class="pane" id="p-adj">
  <div class="row2">
    <div class="card"><h2>Proposed adjustments <span>toggle to apply</span></h2>
      {''.join(f'''<div class="adj" data-k="{esc(k)}"><input type="checkbox"><div class="body">
        <div class="t">{esc(t)}</div><div class="d">{esc(d)}</div><div class="cite">{esc(ct)}</div></div>
        <div class="amt"></div></div>''' for k, t, d, ct in ADJUSTMENTS)}
      <div class="hint">Each toggle is an analyst position, not a correction. Applying one reflows
        the bridge, ladder, trend, cohorts and concentration on every other tab.</div></div>
    <div class="card"><h2>Reported to adjusted <span>current period</span></h2>
      <table><tbody id="adjOut"></tbody></table>
      <div class="hint">A QoE schedule shows reported, each adjustment, and adjusted — never one
        blended number with the judgement buried inside it.</div></div>
  </div>
</div>

<div class="pane" id="p-eval">
  <div class="row2">
    <div class="card"><h2>Evaluation <span id="evalSub"></span></h2>
      <table id="evalT"></table>
      <div class="hint">Two gate metrics, and only the second is worth believing. Recall on
        model errors counts contracts whose <b>label</b> came out wrong. A contract labelled
        correctly for entirely the wrong reason is invisible to it — which is the failure
        that matters, because nothing looks wrong. Recall vs expert judgement measures
        against which contracts a human said were judgemental, independent of whether the
        model's word happened to match.</div></div>
    <div class="card"><h2>Why there are two datasets <span>and only one is evidence</span></h2>
      <table><tbody>
        <tr class="sec"><td>Generated · 20 contracts</td><td></td></tr>
        <tr><td>Written by</td><td>rule, terms as labelled fields</td></tr>
        <tr><td>Labels from</td><td class="bad">the same rules that wrote the text</td></tr>
        <tr><td>Product lines</td><td>30 across 6 multi-product contracts</td></tr>
        <tr><td>Use for</td><td>bridge, grain, concentration, adjustments</td></tr>
        <tr class="sec"><td>Golden · 10 contracts</td><td></td></tr>
        <tr><td>Written by</td><td>hand, terms buried in prose</td></tr>
        <tr><td>Labels from</td><td class="ok">ASC 606, reasoned separately</td></tr>
        <tr><td>Product lines</td><td>10, one each — no grain difference possible</td></tr>
        <tr class="tot"><td>Use for</td><td class="ok">every measured claim</td></tr>
      </tbody></table>
      <div class="hint">Circularity affects the <b>labels</b>, not the arithmetic. The bridge,
        grain comparison, concentration and retention are calculations over ACV figures and
        never touch a treatment label — so they are valid on either set. Only the model's
        report card needs the golden labels.</div></div>
  </div>
</div>

<div class="pane" id="p-rec">
  <div class="row2">
    <div class="card"><h2>Reconciliations <span>independent of the model</span></h2>
      <table id="reconT"></table>
      <div class="hint">R1 matters most. A bridge built from bucket labels and checked against
        those same labels proves nothing — it ties out while being wrong. R1 compares it to the
        billing figures, which the labels never touch.</div></div>
    <div class="card"><h2>Working paper <span>assumptions and limitations</span></h2>
      <div class="ledger">{''.join(f'<div class="q">{esc(q)}</div><div class="a">{esc(a)}</div>' for q, a in ledger)}</div></div>
  </div>
</div>

<div class="pane" id="p-q">
  <div class="card"><h2>Review queue <span id="qStat"></span></h2>
    <div class="hint" style="margin:0 0 11px">Every item the gate escalated. Four carry pre-recorded
      decisions so a demo has a stable story; the rest are open. A production deployment records
      who signed and when.</div>
    <div id="queue"></div></div>
</div>

<!-- Persistent across every tab. The register is not an Executive-tab feature; it is the
     answer to "which contracts is this number made of", and that question follows you into
     the retention, adjustment and reconciliation views. Keeping it mounted means a click
     anywhere - a bridge movement, a top-customer bar - lands somewhere already visible. -->
<div class="persist">
  <div class="row2">
    <div class="card"><h2>Contract register <span id="regSub"></span></h2>
      <table id="reg"></table></div>
    <div class="card"><h2>Provenance <span>source → agent 1 → agent 2 → gate</span></h2>
      <div class="prov" id="prov"></div></div>
  </div>
</div>

</main>
<footer>Synthetic demonstration data generated by <code>qoe/generate.py</code> and expanded to 36
months by <code>qoe/history.py</code> — every customer, amount, and clause is fabricated. Revenue
treatments follow ASC 606; the bridge, driver decomposition, retention ladder, and cohort
construction follow the convention used in public SaaS filings and published benchmark literature.
No client data, engagement material, or proprietary methodology is used. Extraction run: {esc(model_label)}. Two datasets are embedded: 20 generated contracts
for volume, and 10 hand-written contracts whose labels were reasoned from ASC 606
independently of the text — the only set used for any measured claim.</footer>
<script>window.__QOE__={json.dumps(data)};</script>
<script>{_JS}</script>
</body></html>"""

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(page)
    return out_path
