// node make_calico.mjs CARPETA   (necesita playwright-core y Edge)
import {chromium} from 'playwright-core';import {readFileSync} from 'fs';import {pathToFileURL} from 'url';
const dir=process.argv[2],states=JSON.parse(readFileSync(dir+'/calico-states.json')),b=await chromium.launch({channel:'msedge'});
await Promise.all(Object.entries(states).map(async([s,n])=>{const p=await b.newPage({viewport:{width:340,height:340}});await p.goto(pathToFileURL(dir+'/calico.html').href);await p.evaluate(()=>document.fonts.load('20px Fredoka'));
for(let f=0;f<n;f++){await p.evaluate(([s,f,n])=>draw(s,f,n),[s,f,n]);await p.screenshot({path:`${dir}/${s}-${f}.png`,omitBackground:true})}}));{const p=await b.newPage({viewport:{width:2400,height:96}});await p.goto(pathToFileURL(dir+'/icons.html').href);await p.locator('body').screenshot({path:dir+'/icons.png',omitBackground:true})}
await b.close();
