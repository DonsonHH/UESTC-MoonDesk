'use strict';
const $ = id => document.getElementById(id);
let me, state, saving=false, refreshing=false, replyAction, toastTimer;
const page=location.pathname;
const activating=page==='/desk/activate';
const calendar=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'long',day:'numeric',weekday:'long'});
if($('sceneDate'))$('sceneDate').textContent=calendar.format(new Date());
if($('showPassword')){
  const reveal=$('showPassword'),password=$('workPassword');
  function showPassword(visible){
    password.type=visible?'text':'password';
    reveal.setAttribute('aria-pressed',String(visible));
    reveal.setAttribute('aria-label',visible?'隐藏密码':'显示密码');
  }
  reveal.onclick=()=>showPassword(password.type==='password');
  window.addEventListener('pagehide',()=>showPassword(false));
  document.addEventListener('visibilitychange',()=>{if(document.hidden)showPassword(false);});
}
const desktop=page.startsWith('/admin');
const managing=page==='/admin';
const apiBase=desktop?'/admin/api/':'/desk/api/';
const toLogin=()=>location.replace(desktop?'/admin':'/desk');
const timeFmt=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
function node(type,text,cl=''){
  const el=document.createElement(type); el.textContent=text; if(cl) el.className=cl; return el;
}
function say(text){
  $('toast').textContent=text; $('toast').hidden=false; clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('toast').hidden=true,3400);
}
async function call(name,data){
  const options={method:data?'POST':'GET',headers:{'X-Moon-Desk':'1'},cache:'no-store',credentials:'same-origin',signal:AbortSignal.timeout(15000)};
  if(me?.user)options.headers['X-Moon-Account']=me.user;
  if(data){ options.headers['Content-Type']='application/json'; options.body=JSON.stringify(data); }
  let r,body;
  try{r=await fetch(apiBase+name,options); body=await r.json();}
  catch{throw Error('连接中断，请刷新核对后再操作。');}
  if(!r.ok){
    if(r.status===401 && me){clearView();toLogin();}
    let err=Error(body.error||'服务暂时不可用');err.status=r.status;err.endpoint=name;throw err;
  }
  return body;
}
function clearView(){
  me=null;state=null;serial++;$('rows').replaceChildren();$('users')?.replaceChildren();$('add').reset();
  for(const id of ['work','accounts','nav','logout'])if($(id))$(id).hidden=true;
  $('identity').textContent='';$('modal').close();if($('invite'))$('invite').textContent='';
}
function action(text,run,cl='plain'){
  const b=node('button',text,cl); b.type='button'; b.addEventListener('click',run); return b;
}
function clear(message,kind=''){
  const empty=node('div','','empty');const icon=node('div',kind==='admin'?'＋':'☾','empty-icon');
  empty.append(icon,node('h3',message),node('p',kind==='admin'?'开通后，将一次性激活码私下交给对应工作人员。':'有需要核对的成员时，在上方登记。'));
  return empty;
}
const statusLabels={pending:'待核对',normal:'情况正常',exception:'情况异常'};
let filter='all';
$('filters').addEventListener('click',e=>{
  const button=e.target.closest('button[data-status]');
  if(button&&state){filter=button.dataset.status;renderToday(state);}
});
function editStatus(row,view){
  modal('修改情况',row.name+' · 仅更新本站登记','保存',async()=>{
    const status=$('choices').querySelector('input:checked').value;
    if(status!==row.status)await change('edit',row.name,view,status);
    $('modal').close();
  });
  $('choices').hidden=false;
  for(const radio of $('choices').querySelectorAll('input'))radio.checked=radio.value===row.status;
  $('choices').querySelector('input:checked').focus();
}
function renderToday(v){
  if(state?.day!==v.day)filter='all';
  state=v;$('date').textContent=calendar.format(new Date(v.day+'T12:00:00+08:00'));
  $('total').textContent=v.rows.length;
  const list=$('rows'); list.replaceChildren();
  const labels={all:'全部',pending:'待核对',normal:'正常',exception:'异常'};
  for(const btn of $('filters').querySelectorAll('button')){
    const key=btn.dataset.status;
    btn.setAttribute('aria-pressed',String(filter===key));
    btn.replaceChildren(document.createTextNode(labels[key]+' '),node('span',v.rows.filter(r=>key==='all'||r.status===key).length,'filter-count'));
  }
  if(!v.rows.length){ list.append(clear('今天暂无登记')); return; }
  const visible=v.rows.filter(r=>filter==='all'||r.status===filter);
  if(!visible.length){list.append(node('div','当前筛选下没有登记','empty'));return;}
  for(const row of visible.reverse()){
    const item=node('div','','row');
    const meta=node('div','','person');
    meta.append(node('strong',row.name),node('small',row.via+' · '+timeFmt.format(new Date(row.at*1000))));
    const remove=action('撤销',()=>modal('撤销登记','从今天的登记中移除「'+row.name+'」？','撤销',async()=>{
      await change('remove',row.name,v); $('modal').close();
    }));
    const edit=action('修改',()=>editStatus(row,v));
    edit.setAttribute('aria-label','修改 '+row.name+' 的情况');
    remove.setAttribute('aria-label','撤销 '+row.name+' 的登记');
    item.append(node('span',row.name.match(/^\d/) ? '号' : row.name[0],'avatar'),meta,
      node('span',statusLabels[row.status],'tag '+row.status),edit,remove);
    list.append(item);
  }
}
let serial=0;
async function refresh(silent=false){
  if(!me||saving||(refreshing&&silent))return;
  const request=++serial;refreshing=true;
  try{
    const data=await call(managing?'accounts':'today');
    if(request!==serial||!me||saving)return;
    if(managing)renderAccounts(data);
    else if(!state||state.version!==data.version||state.day!==data.day)renderToday(data);
    $('problem').textContent='';
    if(!silent&&state&&$('refresh')===document.activeElement)say('已刷新');
  }catch(e){$('problem').textContent=e.message;}
  finally{if(request===serial)refreshing=false;}
}
function setSaving(active){
  saving=active;
  for(const button of document.querySelectorAll('#add button,#rows button,#filters button,#refresh'))button.disabled=active;
}
async function change(action,text,view,status){
  if(!view||saving)throw Error('上一条登记正在保存，请稍后再试。');
  setSaving(true);serial++;refreshing=false;
  let retry=false;
  try{
    const data=await call('today',{action,text,day:view.day,version:view.version,status});
    if(!me)return;
    if(action==='add')filter='all';
    renderToday(data);$('problem').textContent='';
    say({add:'已更新今日登记',edit:'已保存 · '+statusLabels[status],remove:'已撤销登记'}[action]);
  }catch(e){retry=e.status===409;throw e;}
  finally{setSaving(false);if(retry)await refresh();}
}
$('add').onsubmit=async e=>{
  e.preventDefault();if(!state||saving)return;
  const input=e.target.elements.text;
  const text=input.value.trim();if(!text)return;
  try{await change('add',text,state);if(input.value.trim()===text)input.value='';}
  catch(err){$('problem').textContent=err.message;}
};
function modal(title,message,accept,run,create=false){
  $('choices').hidden=true;
  $('modalTitle').textContent=title;$('message').textContent=message;
  $('modalError').textContent='';if($('create'))$('create').hidden=!create;$('create')?.reset();
  if($('invite'))$('invite').hidden=true;if($('invite'))$('invite').textContent='';$('cancel').textContent='取消';
  $('accept').textContent=accept;replyAction=run;
  if(!$('modal').open)$('modal').showModal();
  if(create)$('create').elements.label.focus();
}
$('modal').onclose=()=>{replyAction=null;if($('invite'))$('invite').textContent='';$('create')?.reset();};
$('modal').oncancel=e=>{if($('accept').disabled)e.preventDefault();};
$('cancel').onclick=()=>$('modal').close();
$('accept').onclick=async()=>{
  if(!replyAction||$('accept').disabled)return;
  $('accept').disabled=$('cancel').disabled=true;
  try{await replyAction();}
  catch(e){
    if(e.status===409&&e.endpoint==='today'){$('modal').close();$('problem').textContent=e.message;}
    else $('modalError').textContent=e.name==='NotAllowedError'?'请手动复制上方激活码。':e.message;
  }
  finally{$('accept').disabled=$('cancel').disabled=false;}
};
$('refresh').onclick=()=>refresh();
$('logout').onclick=async()=>{
  try{await call('logout',{});clearView();toLogin();}
  catch(e){$('problem').textContent=e.message;}
};
if(!desktop)$('login').onsubmit=async e=>{
  e.preventDefault();
  const b=$('loginButton');if(b.disabled)return;b.disabled=true;b.setAttribute('aria-busy','true');
  const data=Object.fromEntries(new FormData(e.target));
  if(!activating)delete data.code;
  try{await call(activating?'activate':'login',data);e.target.reset();location.replace('/desk/today');}
  catch(err){e.target.querySelector('.error').textContent=err.message;b.disabled=false;b.removeAttribute('aria-busy');}
};
async function start(){
  if(activating){
    $('loginTitle').textContent='激活账号';$('tip').textContent='使用管理员发给你的激活码';
    $('codeLabel').hidden=false;$('login').elements.code.required=true;
    $('passTitle').textContent='设置工作台密码';$('login').elements.password.placeholder='至少 10 位，请勿使用学校密码';
    $('login').elements.password.autocomplete='new-password';$('loginButton').querySelector('span').textContent='激活并登录';$('switchPrompt').hidden=true;
    $('switch').href='/desk';$('switch').textContent='返回登录';
  }
  try{me=await call('me');if(!me.user)me=null;}
  catch(e){if(e.status!==401)$('problem').textContent=e.message;}
  if(!me){if(desktop)$('problem').textContent='请双击桌面的 MoonDesk 管理中心重新进入。';else $('loginButton').disabled=false;return;}
  if(managing&&!me.admin){location.replace('/desk/today');return;}
  if(!desktop&&page!=='/desk/today')history.replaceState(null,'','/desk/today');
  $('logout').hidden=false;
  if(desktop){
    $('nav').hidden=$('qq').hidden=false;
    $('nav').querySelectorAll('a')[managing?1:0].setAttribute('aria-current','page');
  }else $('access').hidden=true;
  $('identity').textContent=me.label;
  $(managing?'accounts':'work').hidden=false;
  document.title=(managing?'账号管理':'今日登记')+' · 晚安成电';
  await refresh();
}
window.addEventListener('pageshow',e=>{if(e.persisted){clearView();location.reload();}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&me)refresh(true);});
setInterval(()=>{if(!document.hidden&&me&&!$('modal').open)refresh(true);},30000);
window.addEventListener('DOMContentLoaded',start);
