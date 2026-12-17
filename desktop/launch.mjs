/* Loopback desktop launcher. The paired device key never leaves the user's profile. */
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {randomBytes,sign} from 'node:crypto';
import {homedir} from 'node:os';
import {once} from 'node:events';
import {diagnostic,loadDevice} from './device.mjs';

import path from 'node:path';

const local = 'http://127.0.0.1:8473';
let stage='PAIR_MISSING';
const verify = process.argv.includes('--verify');
const check = process.argv.includes('--check');
const random = () => randomBytes(24).toString('hex');

async function openDesk(){
  const key=loadDevice([path.join(homedir(),'.moondesk','desktop.pem')]);
  if(check){console.log('Device key available');return;}
  stage='SERVICE';
  const response=await fetch(local+'/api/desktop-challenge',{redirect:'error',signal:AbortSignal.timeout(8000)});
  if(!response.ok)throw Error('Private service unavailable');
  const {challenge}=await response.json();
  if(!/^[a-zA-Z0-9_-]{43}$/.test(challenge))throw Error('Invalid challenge');
  const route='/open/'+random();
  let used=false;
  const bridge=createServer((req,res)=>{
    const port=bridge.address()?.port;
    if(used||req.method!=='GET'||req.url!==route||req.headers.host!=='127.0.0.1:'+port){
      res.writeHead(404);res.end();return;
    }
    used=true;
    const origin='http://127.0.0.1:'+port;
    const signature=sign(null,Buffer.from('moon-desk-v1\n'+challenge+'\n'+origin),key).toString('hex');
    const nonce=random();
    res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
      'Referrer-Policy':'origin','X-Content-Type-Options':'nosniff',
      'Content-Security-Policy':"default-src 'none'; script-src 'nonce-"+nonce+"'; frame-ancestors 'none'; base-uri 'none'; form-action "+local});
    res.end('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>正在打开管理中心</title>'+
      '<form method="post" action="'+local+'/admin/enter"><input type="hidden" name="challenge" value="'+challenge+'">'+
      '<input type="hidden" name="signature" value="'+signature+'"><noscript><button>进入管理中心</button></noscript></form>'+
      '<script nonce="'+nonce+'">document.forms[0].submit()</script></html>');
    bridge.close();
  });
  await new Promise((ok,fail)=>{bridge.on('error',fail);bridge.listen(0,'127.0.0.1',ok);});
  const timeout=setTimeout(()=>bridge.close(),55000);
  timeout.unref();
  const origin='http://127.0.0.1:'+bridge.address().port;
  const address=origin+route;
  if(verify){
    const html=await (await fetch(address,{redirect:'error'})).text();
    const form=new URLSearchParams();
    for(const match of html.matchAll(/name="(challenge|signature)" value="([a-zA-Z0-9_-]+)"/g))form.set(match[1],match[2]);
    stage='PAIR_REJECTED';
    const result=await fetch(local+'/admin/enter',{method:'POST',body:form,headers:{Origin:origin},redirect:'manual',signal:AbortSignal.timeout(8000)});
    if(result.status!==303||result.headers.get('location')!=='/admin')throw Error('Device access rejected');
    stage='ADMIN_VIEW';
    const {verifyLocalDesktop}=await import('./verify.mjs');
    await verifyLocalDesktop(result);
    console.log('Verified pairing, private page, admin role, static assets and accounts HEAD. Test session revoked.');
  }else{
    stage='OPEN';
    const browser=spawn(process.platform==='win32' ? path.join(process.env.SystemRoot,'System32','rundll32.exe') :
      process.platform==='darwin'?'open':'xdg-open',
      process.platform==='win32'?['url.dll,FileProtocolHandler',address]:[address],
      {windowsHide:true,detached:true,stdio:'ignore'});
    try{ await once(browser,'spawn');browser.unref(); }catch(e){bridge.close();throw e;}
  }
}

openDesk().catch((error)=>{
  process.exitCode=1;
  const message=diagnostic(error.code==='PAIR_INVALID'?'PAIR_INVALID':stage);
  if(verify||check){
    console.error(message);
    if(verify&&stage==='ADMIN_VIEW'&&/^ADMIN_[A-Z_]+( \/admin\/[a-z./]+ [0-9]{3})?$/.test(error.message)){
      console.error(error.message);
    }
    return;
  }
  console.error(message);
});
