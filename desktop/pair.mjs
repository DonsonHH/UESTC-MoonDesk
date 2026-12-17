/** Generate on the admin's computer. Never overwrite an existing pairing. */
import {generateKeyPairSync} from 'node:crypto';
import {mkdirSync,writeFileSync,existsSync} from 'node:fs';
import {homedir} from 'node:os';
import {join} from 'node:path';

const dir=join(homedir(),'.moondesk');
mkdirSync(dir,{recursive:true,mode:0o700});
const device=join(dir,'desktop.pem');
const pub=join(dir,'desktop.pub');
if(existsSync(device)||existsSync(pub))throw Error('Device already initialized. Existing files were not modified.');
const pair=generateKeyPairSync('ed25519');
writeFileSync(device,pair.privateKey.export({type:'pkcs8',format:'pem'}),{flag:'wx',mode:0o600});
writeFileSync(pub,pair.publicKey.export({type:'spki',format:'pem'}),{flag:'wx',mode:0o600});
console.log('Device created. Copy only ~/.moondesk/desktop.pub to the server.');
