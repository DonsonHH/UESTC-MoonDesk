'use strict';
function showCode(name,result){
  modal('账号已准备好','账号 '+name+' · 激活码仅显示这一次，24 小时内有效。','复制信息',async()=>{
    await navigator.clipboard.writeText('晚安成电工作台\n'+me.staff_origin+'/desk/activate\n账号 '+name+'\n一次性激活码 '+result.code+'\n请在 24 小时内设置独立密码。');
    $('accept').textContent='已复制';
  });
  $('invite').hidden=false;$('invite').textContent=result.code;$('cancel').textContent='完成';
}
function renderAccounts(v){
  const list=$('users');list.replaceChildren();$('accountCount').textContent=v.accounts.length;
  if(!v.accounts.length){list.append(clear('还没有工作人员账号','admin'));return;}
  for(const u of v.accounts){
    const e=node('div','','row');const meta=node('div','','person');
    meta.append(node('strong',u.label),node('small',u.user));
    const label=!u.enabled?'已停用':u.activated?'已启用':u.expires*1000<Date.now()?'激活码过期':'待激活';
    const controls=node('div','','controls');
    function edit(act,title,detail){
      modal(title,detail,'确认'+title,async()=>{
        const r=await call('accounts/'+u.id,{action:act});
        if(act==='reset')showCode(u.user,r);else{$('modal').close();say('已更新账号状态');}
        await refresh();
      });
    }
    if(u.enabled)controls.append(action('重置',()=>edit('reset','重置登录','为「'+u.user+'」重新生成激活码，所有设备将退出登录。')));
    controls.append(action(u.enabled?'停用':'启用',()=>edit(u.enabled?'disable':'enable',u.enabled?'停用':'启用','账号「'+u.user+'」'+(u.enabled?'将立即退出所有设备，名单保留。':'将恢复登录。')),u.enabled?'plain danger':'plain'));
    e.append(node('span',u.label[0],'avatar'),meta,node('small',label,'tag'+(label==='已启用'?' good':'')),controls);list.append(e);
  }
}
$('create').onsubmit=e=>{e.preventDefault();$('accept').click();};
$('open').onclick=()=>modal('开通账号','工作人员将自行设置密码。','生成激活码',async()=>{
  const form=$('create'); if(!form.reportValidity())return;
  const data=Object.fromEntries(new FormData(form));const r=await call('accounts',data);
  showCode(data.user,r);await refresh();
},true);
