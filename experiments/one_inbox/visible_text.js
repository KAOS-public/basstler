// Writes each page's visible text, with what every press reveals, for the reading test.
// Run: CHROME=<path> node visible_text.js <folder of the pages> <folder to write to>
const {chromium}=require('playwright');(async()=>{const b=await chromium.launch({executablePath:process.env.CHROME});const fs=require('fs');
const [d,o]=process.argv.slice(2);const p=await (await b.newContext({viewport:{width:390,height:844}})).newPage();
const label=()=>p.evaluate(()=>document.querySelectorAll('.track').forEach(t=>{t.textContent=`[picture: ${t.getAttribute('aria-label')}]`}));
for(const f of ['next','standstill','letter']){await p.goto('file://'+d+'/'+f+'.html');await p.waitForTimeout(300);
 await label();let t=await p.evaluate(()=>document.body.innerText);
 if(f=='next'){await p.click('#all-open');t+='\n\n[after pressing "All 12 that need you"]\n'+await p.evaluate(()=>document.querySelector('#list').innerText);
  for(let i=0;i<12;i++){t+=`\n\n[card ${i+1}]\n`+await p.evaluate(()=>document.querySelector('#card').innerText);await p.click('#later')}}
 if(f=='standstill')for(const l of await p.$$eval('[data-open]',x=>x.map(y=>y.id))){await p.click('#'+l);await label();t+=`\n\n[after pressing the line]\n`+await p.evaluate(i=>document.getElementById(i).closest('article').innerText,l);await p.click('#'+l)}
 fs.writeFileSync(`${o}/${f}.txt`,t)}
let t='';for(const r of ['goals','plans','hooks','orchestration','start','triage','issues']){await p.goto('about:blank');await p.goto('file://'+d+'/boards.html#'+r);for(const k of ['needs-you','plan-map','goals','insights','progress','decisions','log']){await p.click('#tab-'+k);t+=`\n\n=== board ${r}, tab ${k}\n`+await p.evaluate(()=>document.querySelector('#view').innerText)}}
fs.writeFileSync(`${o}/boards.txt`,t);await b.close()})()
