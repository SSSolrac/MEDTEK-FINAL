import {defineConfig,loadEnv} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig(({mode})=>{
 const env=loadEnv(mode,process.cwd(),'');
 const sensitivityScenario=process.env.ENABLE_SENSITIVITY_SCENARIO??env.ENABLE_SENSITIVITY_SCENARIO??'true';
 const backend=env.MEDTEK_DEV_API_PROXY||'http://127.0.0.1:8033';
 const stagingBackend=env.MEDTEK_STAGING_API_PROXY||'http://127.0.0.1:8017';
 const revisedHistoryBackend=env.MEDTEK_REVISED_HISTORY_PROXY||'http://127.0.0.1:8018';
 const apiProxy={'/api':{target:backend,changeOrigin:false},'/staging-api':{target:stagingBackend,changeOrigin:false,rewrite:(path:string)=>path.replace(/^\/staging-api/,'')},'/revised-history-api':{target:revisedHistoryBackend,changeOrigin:false,rewrite:(path:string)=>path.replace(/^\/revised-history-api/,'')}};
 return {plugins:[react()],envPrefix:['VITE_'],define:{'import.meta.env.ENABLE_SENSITIVITY_SCENARIO':JSON.stringify(sensitivityScenario)},server:{host:'127.0.0.1',watch:{ignored:['**/backend/data/**','**/.local/**']},proxy:apiProxy},preview:{host:'127.0.0.1',proxy:apiProxy},build:{rollupOptions:{output:{manualChunks:{charts:['recharts']}}}}};
});
