import {test} from 'node:test';
import assert from 'node:assert/strict';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {mkdtempSync,rmSync,rmdirSync,writeFileSync} from 'node:fs';
import {generateKeyPairSync} from 'node:crypto';
import {diagnostic,loadDevice} from '../desktop/device.mjs';
import {checkAdminPages} from '../desktop/verify.mjs';

test('Device checks distinguish missing, invalid and valid pairings',t=>{
  const folder=mkdtempSync(path.join(tmpdir(),'desk-test-'));
  const f=path.join(folder,'temporary.pem');
  t.after(()=>{rmSync(f,{force:true});rmdirSync(folder);});
  assert.throws(()=>loadDevice([f]),{code:'PAIR_MISSING'});
  writeFileSync(f,'unusable',{mode:0o600});
  assert.throws(()=>loadDevice([f]),{code:'PAIR_INVALID'});
  const {privateKey}=generateKeyPairSync('ed25519');
  writeFileSync(f,privateKey.export({type:'pkcs8',format:'pem'}));
  assert.equal(loadDevice([f]).asymmetricKeyType,'ed25519');
  assert.doesNotMatch(diagnostic('private-detail'),/private-detail/);
});

function adminFixture(ok){
  let closed=false;
  const calls=[];
  async function request(url,method='GET'){
    calls.push([method,url]);
    if(url==='/admin/api/logout'&&method==='POST'){
      closed=true;
      return Response.json({ok:true});
    }
    if(closed)return new Response(null,{status:401});
    if(url==='/admin')return new Response('<h1>账号管理</h1><script src="/admin/assets/admin.js"></script>');
    if(url==='/admin/api/me')return Response.json({admin:ok});
    if(method==='HEAD')return new Response(null,{status:200});
    throw Error('unexpected operation');
  }
  return {request,calls};
}
test('Admin diagnostics check only metadata and release their session',async()=>{
  const fixture=adminFixture(true);
  await checkAdminPages(fixture.request);
  assert.ok(fixture.calls.some(([method,p])=>method==='HEAD'&&p==='/admin/api/accounts'));
  assert.deepEqual(fixture.calls.filter(([method])=>method==='POST'),[['POST','/admin/api/logout']]);
});
test('Non-admin response fails the check and closes the session',async()=>{
  const fixture=adminFixture(false);
  await assert.rejects(checkAdminPages(fixture.request));
  assert.ok(fixture.calls.some(([,p])=>p==='/admin/api/logout'));
});
