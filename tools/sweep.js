// Headless batch runs of the simulation, for questions like "what AV share smooths the PM rush?"
// Needs Node and Playwright with Chromium (`npm i -D playwright && npx playwright install chromium`).
//
//   node tools/sweep.js "W:0:1,W:20:1,C:20:1"      (style W|C : AV percent : seed)
//
// Each run: northbound weekday PM, 3:45-6:15 PM simulated. Prints one JSON line per run with
// metrics over 4:30-6:00 PM: mean and peak end-to-end trip time (min), share of vehicles under
// 20 mph, and the most vehicles waiting to get on at any moment. Runs in series; start several
// processes to use more cores.
const fs=require('fs'),os=require('os'),path=require('path');
const {chromium}=require('playwright');
const src=fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const anchor='fromHash();reset();save();sizeST();requestAnimationFrame(frame);';
if(!src.includes(anchor))throw new Error('index.html startup line changed; update tools/sweep.js');
const hook=anchor+'\nwindow.__t={step,P,reset,get t(){return t},get lanes(){return lanes},get RAMPS(){return RAMPS},get entryQ(){return entryQ},get ttHist(){return ttHist},stop(){running=false}};';
const tmp=path.join(fs.mkdtempSync(path.join(os.tmpdir(),'rtm-')),'test.html');
fs.writeFileSync(tmp,src.replace(anchor,hook));
(async()=>{
  const b=await chromium.launch(),p=await b.newPage({viewport:{width:800,height:600}});
  await p.goto('file://'+tmp+'#seed=1');await p.waitForTimeout(300);
  for(const job of (process.argv[2]||'W:0:1').split(',')){const[type,pct,seed]=job.split(':');
    const r=await p.evaluate(({type,pct,seed})=>{const T=window.__t;T.stop();
      Object.assign(T.P,{dir:'N',per:'pm',day:'wk',dem:1,variety:1,noise:0.5,truck:0.06,curves:true,alat:2.2,seed:+seed,avw:type==='W'?pct/100:0,avc:type==='C'?pct/100:0});
      T.reset();let slow=0,all=0,maxWait=0;const a=16.5*3600,z=18*3600;
      for(let k=1;k<=240*150;k++){T.step();
        if(k%40===0&&T.t>=a&&T.t<=z){let w=T.entryQ;for(const r of T.RAMPS)w+=r.q;maxWait=Math.max(maxWait,w);
          for(const l of T.lanes)for(const c of l){all++;if(c.v<20*0.44704)slow++}}}
      const h=T.ttHist.filter(x=>x[0]>=a&&x[0]<=z).map(x=>x[1]/60);
      return{type,pct:+pct,seed:+seed,meanTT:+(h.reduce((s,v)=>s+v,0)/h.length).toFixed(2),peakTT:+Math.max(...h).toFixed(2),slowShare:+(slow/all).toFixed(3),maxWait};
    },{type,pct,seed});
    console.log(JSON.stringify(r))}
  await b.close();
})();
