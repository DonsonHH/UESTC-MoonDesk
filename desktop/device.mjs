import {createPrivateKey} from 'node:crypto';
import {readFileSync} from 'node:fs';
import path from 'node:path';

const advice = new Map([
  ['PAIR_MISSING','找不到本机配对文件。请在已配对的用户账号中打开，或重新配对这台电脑。'],
  ['PAIR_INVALID','本机配对文件损坏或无法读取。请检查文件权限，必要时重新配对。'],
  ['SERVICE','已尝试连接专用通道，但管理服务未正常响应。请检查管理服务和 SSH 转发。'],
  ['PAIR_REJECTED','管理中心未接受这台电脑的配对。请重新打开快捷方式，仍失败时重新配对。'],
  ['ADMIN_VIEW','设备配对成功，但管理页、权限或测试会话退出检查未通过。请检查管理服务。'],
  ['OPEN','无法打开浏览器。请检查默认浏览器设置。']
]);
export function diagnostic(code){
  return advice.get(code) || '管理中心未能启动。请运行启动器的 --verify 检查连接。';
}
export function loadDevice(paths){
  for(const file of paths){
    try{
      const key=createPrivateKey(readFileSync(file));
      if(key.asymmetricKeyType!=='ed25519') throw Error('Unsupported key type');
      return key;
    }catch(e){
      if(e.code!=='ENOENT')throw Object.assign(new Error('Invalid device file'),{code:'PAIR_INVALID'});
    }
  }
  throw Object.assign(new Error('No device file'),{code:'PAIR_MISSING'});
}
