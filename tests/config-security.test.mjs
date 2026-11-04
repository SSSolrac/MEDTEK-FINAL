import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {transformSync} from 'esbuild';
const text=readFileSync(new URL('../src/services/config.ts',import.meta.url),'utf8');
for(const [mode,development,expected] of [[undefined,true,false],['preview',true,true],['preview',false,false],['api',true,false]]) {
 test(`preview authentication requires explicit development opt-in: ${mode}/${development}`,async()=>{
  const source=transformSync(text,{loader:'ts',format:'esm',define:{'import.meta.env':JSON.stringify({VITE_AUTH_MODE:mode,DEV:development})}}).code;
  const module=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
  assert.equal(module.previewAuth,expected);
 });
}
