'use strict';
function showCode(name,result){
  modal('账号已准备好','账号 '+name+' · 激活码仅显示这一次，24 小时内有效。','复制信息',async()=>{
    await navigator.clipboard.writeText('晚安成电工作台\n'+me.staff_origin+'/desk/activate\n账号 '+name+'\n一次性激活码 '+result.code+'\n请在 24 小时内设置独立密码。');
    $('accept').textContent='已复制';
  });
  $('invite').hidden=false;$('invite').textContent=result.code;$('cancel').textContent='完成';
}
let accountFilter='all',directory;
function clearAccounts(){
  directory=null;accountFilter='all';
  $('accountSearch').value='';$('accountCount').textContent='0';
  $('create').reset();$('invite').textContent='';
  for(const filter of $('accountFilters').children)filter.querySelector('.filter-count')?.remove();
}
function accountState(u){
  return !u.enabled?'disabled':u.activated?'active':'pending';
}
function renderAccounts(v){
  directory=v;
  const list=$('users');list.replaceChildren();$('accountCount').textContent=v.accounts.length;
  for(const button of $('accountFilters').children){
    const key=button.dataset.key;
    const count=v.accounts.filter(u=>key==='all'||accountState(u)===key).length;
    const labels={all:'全部',active:'已启用',pending:'待激活',disabled:'已停用'};
    button.replaceChildren(document.createTextNode(labels[key]+' '),node('span',count,'filter-count'));
    button.setAttribute('aria-pressed',String(key===accountFilter));
  }
  if(!v.accounts.length){list.append(clear('还没有工作人员账号','admin'));return;}
  const query=$('accountSearch').value.trim().toLowerCase();
  for(const u of v.accounts){
    const mode=accountState(u);
    if(accountFilter!=='all'&&mode!==accountFilter)continue;
    if(query&&![u.label,u.user].some(s=>s.toLowerCase().includes(query)))continue;
    const e=node('div','','row'),who=node('div','','who'),meta=node('div','','person');
    meta.append(node('strong',u.label),node('small',u.user,'mobile-user'));

    who.append(avatar(u.label),meta);
    const expired=mode==='pending'&&u.expires*1000<Date.now();
    const label=expired?'激活码过期':{disabled:'已停用',active:'已启用',pending:'待激活'}[mode];
    const tools=node('div','','row-tools');
    function edit(act,title,detail){
      modal(title,detail,'确认'+title,async()=>{
        const r=await call('accounts/'+u.id,{action:act});
        if(!me)return;
        if(act==='reset')showCode(u.user,r);else{$('modal').close();say('已更新账号状态');}
        await refresh();
      });
    }
    if(u.enabled)tools.append(action('重置',()=>edit('reset','重置登录','为「'+u.user+'」生成新激活码，所有设备将退出登录。')));
    tools.append(action(u.enabled?'停用':'启用',()=>edit(u.enabled?'disable':'enable',u.enabled?'停用':'启用','账号「'+u.user+'」'+(u.enabled?'将立即退出所有设备，保留登记。':'将恢复登录。')),u.enabled?'plain danger':'plain'));
    for(const b of tools.children)b.setAttribute('aria-label',b.textContent+' '+u.label);
    e.append(who,node('span',u.user,'account-name'),node('span',label,'tag '+(expired?'exception':mode)),tools);
    list.append(e);
  }
  if(!list.childElementCount)list.append(noResults(()=>{accountFilter='all';$('accountSearch').value='';renderAccounts(v);}));
}
$('accountSearch').oninput=()=>{if(directory)renderAccounts(directory);};
$('accountFilters').onclick=e=>{
  const b=e.target.closest('button[data-key]');
  if(b&&directory){accountFilter=b.dataset.key;renderAccounts(directory);}
};


$('create').onsubmit=e=>{e.preventDefault();$('accept').click();};
$('open').onclick=()=>modal('开通账号','工作人员将自行设置密码。','生成激活码',async()=>{
  const form=$('create'); if(!form.reportValidity())return;
  const data=Object.fromEntries(new FormData(form));const r=await call('accounts',data);
  if(!me)return;
  showCode(data.user,r);await refresh();
},true);
