/* Only --verify uses this short-lived, local desktop session. */
export async function checkAdminPages(request){
  try{
    const page=await request('/admin');
    if(page.status!==200)throw Error('ADMIN_PAGE');
    const html=await page.text();
    if(!html.includes('账号管理')||!html.includes('/admin/assets/admin.js'))throw Error('ADMIN_VIEW');
    const me=await request('/admin/api/me');
    if(me.status!==200||(await me.json()).admin!==true)throw Error('ADMIN_ROLE');
    for(const path of ['/admin/assets/desk.js','/admin/assets/admin.js','/admin/assets/desk.css','/admin/api/accounts']){
      const status=(await request(path,'HEAD')).status;
      if(status!==200)throw Error('ADMIN_RESOURCE '+path+' '+status);
    }
  }finally{
    const logout=await request('/admin/api/logout','POST');
    if(logout.status!==200||(await logout.json()).ok!==true)throw Error('ADMIN_LOGOUT');
    if((await request('/admin/api/me','HEAD')).status!==401)throw Error('ADMIN_SESSION_ACTIVE');
  }
}

export async function verifyLocalDesktop(response){
  const cookie=response.headers.getSetCookie().find(line=>line.startsWith('moon_private_desktop='));
  if(!cookie)throw Error('ADMIN_SESSION_MISSING');
  const host='http://127.0.0.1:8473';
  await checkAdminPages((path,method='GET')=>{
    const headers={Cookie:cookie.split(';',1)[0],'X-Moon-Desk':'1'};
    const options={headers,method,redirect:'error',signal:AbortSignal.timeout(8000)};
    if(method==='POST'){
      headers.Origin=host;
      headers['Content-Type']='application/json';
      options.body='{}';
    }
    return fetch(host+path,options);
  });
}
