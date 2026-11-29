// Headless batch runs of the simulation.
// Needs Node and Playwright with Chromium (`npm i -D playwright && npx playwright install chromium`).
//
//   node tools/sweep.js "seed=1" "avd=20&seed=1" "avc=20&dem=90&seed=2" ...
//
// Each argument is a scenario written the same way as the page's URL hash (so any shared link's
// hash works). Unset keys take the page defaults: northbound, weekday PM rush.
// The run starts at the period's start time and lasts 2.5 simulated hours; metrics cover
// 45 min after the start through 2h15 (4:30-6:00 PM for the PM rush). One JSON line per run:
//   meanTT, peakTT  end-to-end trip time, minutes (median of recent through trips, every 10 s)
//   slowShare       share of vehicle-time on the mainline under 20 mph
//   hardBrakes      braking harder than 2 m/s², vehicle-seconds per vehicle-hour
//   outPerHour      vehicles leaving the far end, per hour
//   maxWait         most vehicles waiting to get on at once (upstream end + all ramps)
//   maxBackup       most vehicles backed up past full on-ramps at once
//   overlaps        sanity check: cars that ran into the car ahead and had to be pushed back
// Runs in series; start several processes to use more cores.
const fs=require('fs'),os=require('os'),path=require('path');
const {chromium}=require('playwright');
const src=fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const anchor='fromHash();reset();save();sizeST();requestAnimationFrame(frame);';
if(!src.includes(anchor))throw new Error('index.html startup line changed; update tools/sweep.js');
const hook=anchor+'\nwindow.__t={step,P,reset,fromHash,get t(){return t},get lanes(){return lanes},get RAMPS(){return RAMPS},get entryQ(){return entryQ},get ttHist(){return ttHist},get outLog(){return outLog},get hardN(){return hardN},get bumpN(){return bumpN},stop(){running=false}};';
const tmp=path.join(fs.mkdtempSync(path.join(os.tmpdir(),'rtm-')),'test.html');
fs.writeFileSync(tmp,src.replace(anchor,hook));
(async()=>{
  const b=await chromium.launch(),p=await b.newPage({viewport:{width:800,height:600}});
  await p.goto('file://'+tmp+'#seed=1');await p.waitForTimeout(300);
  const jobs=process.argv.slice(2);if(!jobs.length)jobs.push('seed=1');
  for(const job of jobs){
    const r=await p.evaluate(job=>{const T=window.__t;T.stop();history.replaceState(null,'','#'+job);T.fromHash();T.reset();
      const t0=T.t,a=t0+2700,z=t0+8100;let slow=0,all=0,maxWait=0,maxBackup=0,out=0,h0=0,b0=0;
      for(let k=1;k<=240*150;k++){T.step();
        if(Math.abs(T.t-a)<0.01){h0=T.hardN;b0=T.bumpN}
        if(k%40===0&&T.t>a&&T.t<=z){let w=T.entryQ,sb=0;for(const r of T.RAMPS){w+=r.q;sb+=Math.max(0,r.q-r.cap)}
          maxWait=Math.max(maxWait,w);maxBackup=Math.max(maxBackup,sb);for(const l of T.lanes)for(const c of l){all++;if(c.v<20*0.44704)slow++}}
        if(k%1200===0&&T.t>a&&T.t<=z)out+=T.outLog.filter(x=>x>T.t-300).length}
      const h=T.ttHist.filter(x=>x[0]>=a&&x[0]<=z).map(x=>x[1]/60),vehHours=all*10/3600;
      return{scenario:job,meanTT:+(h.reduce((s,v)=>s+v,0)/h.length).toFixed(2),peakTT:+Math.max(...h).toFixed(2),slowShare:+(slow/all).toFixed(3),
        hardBrakes:+((T.hardN-h0)*0.25/vehHours).toFixed(1),outPerHour:Math.round(out/1.5),maxWait,maxBackup,overlaps:T.bumpN-b0};
    },job);
    console.log(JSON.stringify(r))}
  await b.close();
})();
