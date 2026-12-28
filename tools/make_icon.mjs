import {chromium} from 'playwright-core';import {pathToFileURL} from 'url';
const dir=process.argv[2],b=await chromium.launch({channel:'msedge'}),p=await b.newPage({viewport:{width:1024,height:1024}});
for(const n of ['big','small']){await p.goto(pathToFileURL(`${dir}/icon-${n}.html`).href);await p.screenshot({path:`${dir}/icon-${n}.png`,omitBackground:true})}await b.close();
