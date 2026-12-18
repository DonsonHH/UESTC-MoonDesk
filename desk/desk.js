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
  closeWorkspace();
  if(desktop)clearAccounts();
  me=null;state=null;serial++;$('rows').replaceChildren();$('users')?.replaceChildren();$('add').reset();
  for(const id of ['work','accounts','nav','logout'])if($(id))$(id).hidden=true;
  $('identity').textContent='';$('modal').close();if($('invite'))$('invite').textContent='';
}
function action(text,run,cl='plain'){
  const b=node('button',text,cl); b.type='button'; b.addEventListener('click',run); return b;
}
// Local SVG icons share one stroke weight. No font, network or HTML injection.
const icons={
  home:'M3 4h7v7H3zM14 4h7v4h-7zM3 15h7v5H3zM14 12h7v8h-7z',
  users:'M15 20v-1a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v1M8.5 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8M16 4a3.5 3.5 0 0 1 0 7m2 3a5 5 0 0 1 4 5v1',
  history:'M3 4v5h5M3 9a9.2 9.2 0 1 1 .2 7M12 7v5l3 2',
  sliders:'M3 7h3m5 0h10M3 17h10m5 0h3M8.5 4.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 1 0 0-5m7 10a2.5 2.5 0 1 0 0 5 2.5 2.5 0 1 0 0-5',
  help:'M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20M9 9a3 3 0 1 1 4.5 2.6C12 12.5 12 13 12 14m0 3h.01',
  shield:'m12 2 8 3v6c0 5-3 8-8 11-5-3-8-6-8-11V5zM8.5 12l2.5 2.5 5-5',
  sidebar:'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM9 4v16',
  calendar:'M6 5h12q3 0 3 3v10q0 3-3 3H6q-3 0-3-3V8q0-3 3-3ZM7 3v4m10-4v4M3 10h18m-13 5h.1m4 0h.1m4 0h.1',
  monitor:'M5 4h14q2 0 2 2v10H3V6q0-2 2-2ZM12 16v4M8 20h8',
  sun:'M12 7a5 5 0 1 0 0 10 5 5 0 1 0 0-10m0-5v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  moon:'M20.5 14.7A9 9 0 0 1 9.3 3.5a9 9 0 1 0 11.2 11.2Z',
  logout:'M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5m-1-8h12m-5-5 5 5-5 5',
  refresh:'M20 4v6h-6m6.2-.5A8.5 8.5 0 1 0 20 16',
  plus:'M5 12h14M12 5v14', search:'M10 3a7 7 0 1 0 0 14 7 7 0 1 0 0-14m5 12 6 6',
  edit:'m4 16 12-12a2.83 2.83 0 0 1 4 4L8 20l-5 1ZM14 6l4 4',
  trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  clock:'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18M12 7v5l3.5 2',
  next:'m9 6 6 6-6 6', external:'M6 18 18 6M7 6h11v11',
  book:'M12 6C8 4 6 4 2 4v15c4 0 6 0 10 2 4-2 6-2 10-2V4c-4 0-6 0-10 2Zm0 0v15',
  check:'m5 12 4 4L19 6',link:'m10 14 4-4m-4-3 2-2a5 5 0 0 1 7 7l-2 2m-3 3-2 2a5 5 0 0 1-7-7l2-2',
};
function svgPart(tag,attrs){
  const part=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const [key,value] of Object.entries(attrs))part.setAttribute(key,value);
  return part;
}
function glyph(name){
  const svg=svgPart('svg',{viewBox:'0 0 24 24',width:20,height:20,'aria-hidden':true,class:'ico'});
  svg.append(svgPart('path',{d:icons[name]}));return svg;
}
function avatar(label){
  const initial=/^\d/.test(label)?'号':Array.from(label)[0]||'·';
  return node('span',initial,'avatar hue-'+(initial.codePointAt(0)%5));
}
function emptyArt(){
  const s=svgPart('svg',{viewBox:'0 0 154 112',width:154,height:112,'aria-hidden':true,class:'empty-art'});
  for(const [d,fill] of [
    ['M12 81Q7 62 25 45t42-16q30-25 58-4t10 58Q92 112 12 81','var(--wash)'],
    ['M31 89l9-66q1-6 8-6h49q6 0 8 7l8 67Z','#a09ae5'],
    ['M33 83l9-51q1-8 8-8h47q5 0 6 7l-9 58Z','var(--white)'],
    ['M51 14q1-4 5-4h21q4 0 4 5l-1 10H49Z','#635ad0'],
    ['M24 69h31l7 10h28l8-10h31l-3 19q-1 8-10 8H38q-9 0-10-8Z','#756ed3'],
    ['M96 58l27-33 9 8-28 32-12 4Z','#ffc76b'],
    ['M93 64l4 4-6 2Z','#343465'],
    ['M22 20l2 7 7 2-7 2-2 7-2-7-7-2 7-2zm106 28 2 4 4 2-4 1-2 5-1-5-5-1 5-2Z','#f5b451'],
  ])s.append(svgPart('path',{d,fill}));
  s.append(svgPart('path',{d:'M53 40h36M51 51h28M49 62h17',stroke:'#afa8e5','stroke-width':3,'stroke-linecap':'round'}));
  return s;
}
function clear(message,kind=''){
  const empty=node('div','','empty');
  empty.append(emptyArt(),node('h3',message),node('p',kind==='admin'?'开通后，将激活码私下交给工作人员。':'需要核对情况时，可登记姓名或学号。'));
  return empty;
}
function noResults(reset){
  const empty=node('div','','empty simple');
  empty.append(glyph('search'),node('h3','没有符合条件的记录'),action('清除筛选',reset,'plain'));
  return empty;
}
function setTheme(mode){
  if(!['dark','light','system'].includes(mode))mode='system';
  document.body.dataset.appearance=mode;
  $('appearance').replaceChildren(glyph(({dark:'moon',light:'sun',system:'monitor'})[mode]));
  for(const option of $('themeMenu').children)option.setAttribute('aria-pressed',String(mode===option.dataset.theme));
}
const workspaceMenus=[['appearance','themeMenu'],['mobileProfile','profileMenu']];
function closeMenus(focus=false){
  for(const [trigger,menu] of workspaceMenus){
    if(!$(menu).hidden&&focus)$(trigger).focus();
    $(menu).hidden=true;$(trigger).setAttribute('aria-expanded','false');
  }
}
function activateView(move=false){
  if(!me)return;
  const key=location.hash.slice(1);
  const views=[...document.querySelectorAll('[data-screen]')];
  const view=views.find(v=>v.dataset.screen===key && key!=='accounts'&&!managing)?.dataset.screen||
    (key==='help'?'help':managing?'accounts':'today');
  for(const panel of views)panel.hidden=panel.dataset.screen!==view;
  $('work').hidden=managing||view==='help';
  for(const link of $('nav').children){
    if(link.dataset.view===view)link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  const current=views.find(v=>v.dataset.screen===view);
  const title=current.querySelector('h1');
  document.body.dataset.view=view;
  if(move)$('toast').hidden=true;
  document.title=title.textContent.trim()+' · 晚安成电';
  closeMenus();
  if(move){window.scrollTo(0,0);title.focus({preventScroll:true});}
}
function openWorkspace(){
  if(desktop&&!managing)document.querySelector('.rail .brand').href='#today';
  $('gate').hidden=true;
  if($('access'))$('access').hidden=true;
  document.body.classList.add('signed');
  $('workspace').hidden=$('nav').hidden=$('logout').hidden=false;
  $('identity').textContent=$('mobileName').textContent=me.label;
  $('profileLetter').textContent=$('mobileProfile').textContent=Array.from(me.label||'我')[0];
  $('date').textContent=$('mobileDate').textContent=calendar.format(new Date());
  let mode='system';
  try{mode=localStorage.getItem('moondesk-display');}catch{}
  setTheme(mode);
  activateView();
}
function closeWorkspace(){
  closeMenus();
  $('workspace').hidden=$('helpView').hidden=true;
  $('message').textContent=$('modalError').textContent=$('problem').textContent='';
  $('toast').hidden=true;$('toast').textContent='';
  $('entryError').textContent='';
  replyAction=null;filter='all';
  $('addDialog').close();$('entryText').value='';$('listSearch').value='';
  $('mobileName').textContent=$('profileLetter').textContent=$('mobileProfile').textContent='';
  $('progressCard').replaceChildren();$('summaryCard').replaceChildren();
  document.body.classList.remove('signed');
}
function markUpdated(){
  $('updated').textContent='上次同步 '+timeFmt.format(new Date());
  if(state)$('mobileDate').textContent=$('date').textContent;
}
function ring(done,total,caption='已确认'){
  const wrap=node('div','','ring');
  const svg=svgPart('svg',{viewBox:'0 0 100 100','aria-hidden':true});
  const shape={cx:50,cy:50,r:43,fill:'none','stroke-width':9};
  svg.append(svgPart('circle',{...shape,stroke:'var(--track)'}));
  if(total&&done)svg.append(svgPart('circle',{...shape,stroke:'var(--ring)',pathLength:100,
    'stroke-dasharray':(100*done/total)+' 100',transform:'rotate(-90 50 50)','stroke-linecap':'round'}));
  const centre=node('div');
  centre.append(node('strong',total?Math.floor(100*done/total)+'%':'—'),node('small',caption));
  wrap.append(svg,centre);return wrap;
}
function lineItem(label,value,cl=''){
  const item=node('div','','metric '+cl);
  item.append(node('span',label),node('strong',value));return item;
}
function renderCounts(rows){
  if($('schoolSection'))return;
  const box=$('progressCard');
  box.replaceChildren(node('h2','登记概况'));
  const content=node('div','','progress-content breakdown');
  const metrics=node('div','','metrics');
  const checked=rows.filter(r=>r.status==='normal'||r.status==='exception').length;
  content.append(ring(checked,rows.length,'已核对'),metrics);
  for(const [id,label] of Object.entries(statusLabels)){
    metrics.append(lineItem(label,rows.filter(r=>r.status===id).length,id));
  }
  box.append(content);
}

for(const i of document.querySelectorAll('[data-i]'))i.replaceWith(glyph(i.dataset.i));
for(const [trigger,menu] of workspaceMenus){
  $(trigger).onclick=()=>{
    const open=$(menu).hidden;
    closeMenus();
    $(menu).hidden=!open;$(trigger).setAttribute('aria-expanded',String(open));
    if(open)$(menu).querySelector('button[aria-pressed=true],button').focus();
  };
}
$('themeMenu').onclick=e=>{
  const option=e.target.closest('button[data-theme]');
  if(!option)return;
  setTheme(option.dataset.theme);
  try{localStorage.setItem('moondesk-display',option.dataset.theme);}catch{}
  closeMenus(true);
};
document.addEventListener('click',e=>{if(!e.target.closest('#appearance,#mobileProfile,#themeMenu,#profileMenu'))closeMenus();});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeMenus(true);});
window.addEventListener('hashchange',()=>activateView(true));
$('collapse').onclick=()=>{
  const compact=document.body.classList.toggle('narrow');
  const btn=$('collapse');
  btn.title=compact?'展开侧栏':'收起侧栏';
  btn.setAttribute('aria-label',btn.title);btn.setAttribute('aria-expanded',String(!compact));
};
$('mobileLogout').onclick=()=>$('logout').click();
$('aboutList').onclick=$('helpButton').onclick=()=>{
  if(location.hash==='#help')location.hash=managing?'accounts':'today';
  else location.hash='help';
};
$('listSearch').oninput=()=>{if(state)renderToday(state);};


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
  if(state?.day!==v.day){filter='all';$('listSearch').value='';}
  state=v;$('date').textContent=calendar.format(new Date(v.day+'T12:00:00+08:00'));
  $('total').textContent=v.rows.length;
  renderCounts(v.rows);
  const list=$('rows'); list.replaceChildren();
  const labels={all:'全部',pending:'待核对',normal:'正常',exception:'异常'};
  for(const btn of $('filters').querySelectorAll('button')){
    const key=btn.dataset.status;
    btn.setAttribute('aria-pressed',String(filter===key));
    btn.replaceChildren(document.createTextNode(labels[key]+' '),node('span',v.rows.filter(r=>key==='all'||r.status===key).length,'filter-count'));
  }
  if(!v.rows.length){list.append(clear('今天还没有登记'));return;}
  const query=$('listSearch').value.trim().toLowerCase();
  const visible=v.rows.filter(r=>(filter==='all'||r.status===filter)&&r.name.toLowerCase().includes(query));
  if(!visible.length){list.append(noResults(()=>{filter='all';$('listSearch').value='';renderToday(v);}));return;}
  for(const row of visible.reverse()){
    const item=node('div','','row');
    const meta=node('div','','person');
    meta.append(node('strong',row.name),node('small',row.via+'更新'));
    const stamp=node('time',timeFmt.format(new Date(row.at*1000)),'stamp');
    const remove=action('撤销',()=>modal('撤销登记','从今天的登记中移除「'+row.name+'」？','撤销',async()=>{
      await change('remove',row.name,v); $('modal').close();
    }));
    const edit=action('修改',()=>editStatus(row,v));
    edit.setAttribute('aria-label','修改 '+row.name+' 的情况');
    remove.setAttribute('aria-label','撤销 '+row.name+' 的登记');
    const tools=node('div','','row-tools');
    edit.prepend(glyph('edit'));
    remove.title='撤销登记';
    remove.replaceChildren(glyph('trash'));
    tools.append(edit,remove);
    const who=node('div','','who');
    who.append(avatar(row.name),meta);
    item.append(who,stamp,node('span',statusLabels[row.status],'tag '+row.status),tools);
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
    markUpdated();
    if(!silent&&state&&$('refresh')===document.activeElement)say('已刷新');
  }catch(e){$('problem').textContent=e.message;}
  finally{if(request===serial)refreshing=false;}
}
function setSaving(active){
  saving=active;$('entryText').disabled=active;
  for(const button of document.querySelectorAll('#add button,#rows button,#filters button,#refresh'))button.disabled=active;
}
async function change(action,text,view,status){
  if(!view||saving)throw Error('上一条登记正在保存，请稍后再试。');
  setSaving(true);serial++;refreshing=false;
  let retry=false;
  try{
    const data=await call('today',{action,text,day:view.day,version:view.version,status});
    if(!me)return;
    if(action==='add'){filter='all';$('listSearch').value='';}
    renderToday(data);markUpdated();$('problem').textContent='';
    say({add:'已更新今日登记',edit:'已保存 · '+statusLabels[status],remove:'已撤销登记'}[action]);
  }catch(e){retry=e.status===409;throw e;}
  finally{setSaving(false);if(retry)await refresh();}
}
const addDialog=$('addDialog');
let entryDay;
$('newEntry').onclick=()=>{
  if(!state){say('名单尚未加载，请先刷新。');return;}
  $('entryError').textContent='';
  entryDay=state.day;addDialog.showModal();
};
$('closeEntry').onclick=()=>addDialog.close();
addDialog.oncancel=e=>{if(saving)e.preventDefault();};
addDialog.onclose=()=>{$('add').reset();$('entryError').textContent='';};
$('add').onsubmit=async e=>{
  e.preventDefault();if(!state||saving)return;
  if(entryDay!==state.day){$('entryError').textContent='日期已变化，请关闭后重新登记。';return;}
  const text=$('entryText').value.trim();
  if(!text){$('entryError').textContent='请填写姓名或学号。';return;}
  const day=state.day;
  $('entryError').textContent='';
  try{
    await change('add',text,state);
    if(me&&state?.day===day){markUpdated();addDialog.close();}
  }catch(err){$('entryError').textContent=err.message;}
};

function modal(title,message,accept,run,create=false){
  $('modal').classList.toggle('destructive',accept==='撤销'||accept==='确认停用');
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
  if(!desktop&&page!=='/desk/today')history.replaceState(null,'','/desk/today'+location.hash);
  openWorkspace();
  await refresh();
}
window.addEventListener('pageshow',e=>{if(e.persisted){clearView();location.reload();}});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&me)refresh(true);});
setInterval(()=>{if(!document.hidden&&me&&!$('modal').open&&!$('addDialog').open)refresh(true);},30000);
window.addEventListener('DOMContentLoaded',start);
