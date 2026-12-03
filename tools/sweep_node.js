// Headless sweep in plain Node (no browser): runs index.html's script with a stub DOM, drawing as no-ops.
//   node tools/sweep_node.js "dem=100&avc=20&seed=1" "camp=10&seed=2" ...   (one JSON line per run)
// Same metrics as tools/sweep.js, plus per-driver-type stats for human passenger cars
// (typ*, camp*, weave*: mph, lane changes and hard-brake events per vehicle-hour, left-lane share).
// Node's engine rounds a few math functions differently from browsers, and the model is chaotic, so a given seed
// gives a different (equally valid) evening here than in the page. 3-seed means agree within seed noise
// (checked Dec 2026). Run several processes in parallel to use more cores.
const fs=require('fs'),path=require('path');
const html=fs.readFileSync(process.env.PAGE||path.join(__dirname,'..','index.html'),'utf8');let src=html.match(/<script>([\s\S]*)<\/script>/)[1];
const anchor='fromHash();reset();save();sizeST();requestAnimationFrame(frame);';
if(!src.includes(anchor))throw new Error('index.html startup line changed; update tools/sweep_node.js');
src=src.replace(anchor,'fromHash();reset();\nglobalThis.__t={step,P,reset,fromHash,get t(){return t},get lanes(){return lanes},get RAMPS(){return RAMPS},get entryQ(){return entryQ},get ttHist(){return ttHist},get outLog(){return outLog},get hardN(){return hardN},get bumpN(){return bumpN}};');
// drawing is a no-op: one shared stub for every canvas/context; elements remember assigned props
const NOOP=new Proxy(function(){},{get(_,k){if(k===Symbol.toPrimitive)return()=>0;if(k==='then')return undefined;if(k===Symbol.iterator)return function*(){};return NOOP},set(){return true},apply(){return NOOP}});
function el(){const st={};return new Proxy(function(){},{get(_,k){if(k in st)return st[k];if(k===Symbol.toPrimitive)return()=>0;if(k==='then')return undefined;if(k==='getContext')return()=>NOOP;if(k===Symbol.iterator)return function*(){};return NOOP},set(_,k,v){st[k]=v;return true}})}
const els={};
globalThis.window=globalThis;
globalThis.document={getElementById:id=>els[id]||(els[id]=el()),createElement:()=>el(),querySelector:()=>NOOP,querySelectorAll:()=>[],body:NOOP};
globalThis.location={hash:'#seed=1',href:''};globalThis.history={replaceState:(a,b,h)=>{location.hash=h}};
globalThis.ResizeObserver=class{observe(){}};globalThis.getComputedStyle=()=>({color:'#000'});globalThis.devicePixelRatio=1;
globalThis.addEventListener=()=>{};globalThis.requestAnimationFrame=()=>{};
new Function(src)();
function runJob(job){const T=globalThis.__t;location.hash='#'+job;T.fromHash();T.reset();
  const t0=T.t,a=t0+2700,z=t0+8100;let slow=0,all=0,maxWait=0,maxBackup=0,out=0,h0=0,b0=0;const ty={0:{n:0,v:0,lc:0,hb:0,left:0},K:{n:0,v:0,lc:0,hb:0,left:0},V:{n:0,v:0,lc:0,hb:0,left:0}};
  for(let k=1;k<=240*150;k++){T.step();
    if(Math.abs(T.t-a)<0.01){h0=T.hardN;b0=T.bumpN;for(const l of T.lanes)for(const c of l){c._l=c.nlc;c._h=c.nhb}}
    if(k%40===0&&T.t>a&&T.t<=z){let w=T.entryQ,sb=0;for(const r of T.RAMPS){w+=r.q;sb+=Math.max(0,r.q-r.cap)}
      maxWait=Math.max(maxWait,w);maxBackup=Math.max(maxBackup,sb);
      for(const l of T.lanes)for(const c of l){all++;if(c.v<20*0.44704)slow++;
        if(!c.truck&&!c.av){const s=ty[c.bh];s.n++;s.v+=c.v;if(c.lane===0)s.left++;s.lc+=c.nlc-(c._l??c.nlc);s.hb+=c.nhb-(c._h??c.nhb)}c._l=c.nlc;c._h=c.nhb}}
    if(k%1200===0&&T.t>a&&T.t<=z)out+=T.outLog.filter(x=>x>T.t-300).length}
  const h=T.ttHist.filter(x=>x[0]>=a&&x[0]<=z).map(x=>x[1]/60),vehHours=all*10/3600;
  const r={scenario:job,meanTT:+(h.reduce((s,v)=>s+v,0)/h.length).toFixed(2),peakTT:+Math.max(...h).toFixed(2),slowShare:+(slow/all).toFixed(3),
    hardBrakes:+((T.hardN-h0)*0.25/vehHours).toFixed(1),outPerHour:Math.round(out/1.5),maxWait,maxBackup,overlaps:T.bumpN-b0};
  for(const k of['0','K','V']){const s=ty[k],vh=s.n*10/3600,p={0:'typ',K:'camp',V:'weave'}[k];
    r[p+'Mph']=s.n?+(s.v/s.n/0.44704).toFixed(1):'';r[p+'LcPerVh']=s.n?+(s.lc/vh).toFixed(2):'';r[p+'HbPerVh']=s.n?+(s.hb/vh).toFixed(2):'';r[p+'LeftShare']=s.n?+(s.left/s.n).toFixed(3):''}
  return r}
for(const j of process.argv.slice(2))console.log(JSON.stringify(runJob(j)));
