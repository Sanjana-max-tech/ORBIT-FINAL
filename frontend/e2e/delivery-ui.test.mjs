// These focused UI regressions intercept every API call. They never use MySQL.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { after, before, test } from "node:test";
import { chromium } from "playwright";

let server;
let browser;
const origin = "http://127.0.0.1:4176";
before(async () => {
  server = spawn(process.execPath,["node_modules/vite/bin/vite.js","preview","--configLoader","runner","--host","127.0.0.1","--port","4176","--strictPort"],{cwd:process.cwd(),stdio:"ignore",windowsHide:true});
  for(let attempt=0;attempt<60;attempt++){
    try{if((await fetch(origin)).ok)break;}catch{}
    await new Promise(resolve=>setTimeout(resolve,250));
  }
  browser=await chromium.launch({executablePath:"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",headless:true});
});
after(async()=>{await browser?.close();if(server){server.kill();await Promise.race([once(server,"exit"),new Promise(resolve=>setTimeout(resolve,3000))]);}});

async function fixture(state){
  const page=await browser.newPage();
  page.setDefaultTimeout(8000);
  await page.route("**/api/v1/**",async route=>{
    const request=route.request();const path=new URL(request.url()).pathname;
    let value;
    if(path==="/api/v1/projects/")value=[{id:77,name:"Fixture IMS",description:"Temporary browser fixture",status:"active"}];
    if(path.endsWith("/development/delivery"))value=state;
    if(path.endsWith("/development/checks")){state.checks_current=true;state.checks={passed:true,count:2,output:"Ran 2 tests\nOK",created_at:"2026-11-18T04:00:00Z",duration_seconds:0.1};value=state;}
    if(path.endsWith("/preview/start")){state.preview.running=true;state.preview.current=true;value=state;}
    if(path.endsWith("/preview/stop")){state.preview.running=false;state.preview.current=false;value=state;}
    if(path.endsWith("/development/complete")){state.project_status="completed";value=state;}
    await route.fulfill(value?{status:200,json:value}:{status:404,json:{detail:"Unexpected fixture request"}});
  });
  return page;
}

test("project checks show verified output for the current source",async()=>{
  const state={configured:true,checks_current:false,source_revision:"fixture",checks:null,preview:{url:"http://127.0.0.1:18090",running:false,current:false}};
  const page=await fixture(state);await page.goto(origin+"/?project=77&stage=Testing");
  await page.getByRole("button",{name:"Run project checks",exact:true}).click();
  await page.getByText(/2 tests.*Current source verified/).waitFor();
  await page.getByText("Check output",{exact:true}).click();
  assert.match(await page.locator("main").innerText(),/Ran 2 tests/);
  await page.close();
});

test("preview start, stop and project completion use their real controls",async()=>{
  const state={configured:true,checks_current:true,source_revision:"fixture",checks:{passed:true,count:2,output:"OK",created_at:"2026-11-18T04:00:00Z",duration_seconds:0.1},preview:{url:"http://127.0.0.1:18090",running:false,current:false},project_status:"created"};
  const page=await fixture(state);await page.goto(origin+"/?project=77&stage=Deployment");
  assert.equal(await page.getByRole("button",{name:"Finish project",exact:true}).isEnabled(),false);
  await page.getByRole("button",{name:"Start local app",exact:true}).click();
  assert.equal(await page.getByRole("link",{name:"Open finished app",exact:true}).getAttribute("href"),state.preview.url);
  await page.getByRole("button",{name:"Stop local app",exact:true}).click();
  await page.getByText("The local app is stopped.",{exact:true}).waitFor();
  await page.getByRole("button",{name:"Start local app",exact:true}).click();
  await page.getByRole("button",{name:"Finish project",exact:true}).click();
  await page.getByText("Project completed. The verified app is ready to use.",{exact:true}).waitFor();
  await page.close();
});
